import json
import os
import time
from typing import Any, Generator, Optional

from pydantic import BaseModel, Field

from dify_plugin.entities.agent import AgentInvokeMessage
from dify_plugin.entities.model.message import (
    AssistantPromptMessage,
    PromptMessage,
    SystemPromptMessage,
    ToolPromptMessage,
    UserPromptMessage,
)
from dify_plugin.entities.tool import ToolInvokeMessage, ToolProviderType
from dify_plugin.interfaces.agent import AgentModelConfig, AgentStrategy, ToolEntity

from skills import SkillRegistry


class SkillAgentParams(BaseModel):
    model: AgentModelConfig
    tools: Optional[list[ToolEntity]] = None
    query: str
    enabled_skills: str = "all"
    custom_skills: str = ""
    max_active_skills: int = Field(default=3, ge=1, le=8)
    maximum_iterations: int = Field(default=8, ge=1, le=30)
    debug_mode: bool = False


class AimaliSkillAgentAgentStrategy(AgentStrategy):
    BASE_SYSTEM_PROMPT = """You are AI码力 Skill Agent.

Producer: AI码力.

You can use reusable skills as operating playbooks. A skill is not a fact source by itself; it is a method for doing a task well. When a skill is activated:
1. Follow its workflow and output requirements.
2. Use external tools only when they are useful for the user request.
3. If evidence is missing, say what is missing instead of inventing details.
4. Keep the final answer direct, structured, and actionable.
5. Do not mention internal implementation details unless the user asks.
"""

    def _invoke(self, parameters: dict[str, Any]) -> Generator[AgentInvokeMessage, None, None]:
        params = SkillAgentParams(**parameters)

        registry = self._build_registry()
        if params.custom_skills:
            count, error = registry.register_yaml(params.custom_skills)
            if error:
                yield self.create_text_message(f"[Skill Agent] Custom Skill error: {error}\n")
            elif params.debug_mode:
                yield self.create_text_message(f"[Skill Agent] Loaded {count} custom skill(s).\n")

        enabled_names = self._parse_enabled_skills(params.enabled_skills)
        skill_prompt, active_skills = registry.build_prompt(
            query=params.query,
            enabled_names=enabled_names,
            max_skills=params.max_active_skills,
        )

        if params.debug_mode:
            loaded = ", ".join(registry.names()) or "none"
            active = ", ".join(active_skills) or "none"
            yield self.create_text_message(f"[Skill Agent] Loaded skills: {loaded}\n")
            yield self.create_text_message(f"[Skill Agent] Active skills: {active}\n")
            tool_names = [t.identity.name for t in (params.tools or [])]
            yield self.create_text_message(f"[Skill Agent] Tools: {tool_names or 'none'}\n\n")
            for error in registry.errors:
                yield self.create_text_message(f"[Skill Agent] Load warning: {error}\n")

        system_prompt = self.BASE_SYSTEM_PROMPT
        if skill_prompt:
            system_prompt += "\n\n" + skill_prompt

        messages: list[PromptMessage] = [
            SystemPromptMessage(content=system_prompt),
            UserPromptMessage(content=params.query),
        ]

        tool_entities = {tool.identity.name: tool for tool in params.tools or []}
        tool_defs = self._build_tool_definitions(params.tools or [])

        for iteration in range(1, params.maximum_iterations + 1):
            iteration_started = time.perf_counter()
            iteration_log = self.create_log_message(
                label=f"Skill Agent iteration {iteration}",
                data={"iteration": iteration, "active_skills": active_skills},
                metadata={"started_at": iteration_started},
                status=ToolInvokeMessage.LogMessage.LogStatus.START,
            )
            yield iteration_log

            model_log = self.create_log_message(
                label=f"{params.model.model} thinking",
                data={},
                metadata={"provider": params.model.provider, "started_at": time.perf_counter()},
                status=ToolInvokeMessage.LogMessage.LogStatus.START,
                parent=iteration_log,
            )
            yield model_log

            try:
                response_text, tool_calls = yield from self._call_model(
                    params=params,
                    messages=messages,
                    tool_defs=tool_defs,
                )
            except Exception as exc:
                yield self.finish_log_message(
                    log=model_log,
                    data={"error": str(exc)},
                    metadata={"finished_at": time.perf_counter()},
                    status=ToolInvokeMessage.LogMessage.LogStatus.ERROR,
                )
                yield self.finish_log_message(
                    log=iteration_log,
                    data={"error": str(exc)},
                    metadata={"finished_at": time.perf_counter()},
                    status=ToolInvokeMessage.LogMessage.LogStatus.ERROR,
                )
                yield self.create_text_message(f"\n[Skill Agent] Model error: {exc}")
                return

            yield self.finish_log_message(
                log=model_log,
                data={"response_length": len(response_text), "tool_calls": [call["name"] for call in tool_calls]},
                metadata={"finished_at": time.perf_counter()},
            )

            if not tool_calls:
                yield self.finish_log_message(
                    log=iteration_log,
                    data={"status": "completed"},
                    metadata={
                        "finished_at": time.perf_counter(),
                        "elapsed_time": time.perf_counter() - iteration_started,
                    },
                )
                return

            messages.append(
                AssistantPromptMessage(
                    content=response_text,
                    tool_calls=[
                        AssistantPromptMessage.ToolCall(
                            id=call["id"],
                            type="function",
                            function=AssistantPromptMessage.ToolCall.ToolCallFunction(
                                name=call["name"],
                                arguments=json.dumps(call["arguments"])
                                if isinstance(call["arguments"], dict)
                                else str(call["arguments"] or ""),
                            ),
                        )
                        for call in tool_calls
                    ],
                )
            )

            for call in tool_calls:
                result = yield from self._invoke_tool(tool_entities, call, iteration_log)
                messages.append(ToolPromptMessage(content=result, tool_call_id=call["id"]))

            yield self.finish_log_message(
                log=iteration_log,
                data={"status": "tools_completed", "tools": [call["name"] for call in tool_calls]},
                metadata={
                    "finished_at": time.perf_counter(),
                    "elapsed_time": time.perf_counter() - iteration_started,
                },
            )

        yield self.create_text_message(f"\n[Skill Agent] Reached maximum iterations: {params.maximum_iterations}")

    def _build_registry(self) -> SkillRegistry:
        current_dir = os.path.dirname(os.path.abspath(__file__))
        plugin_dir = os.path.dirname(current_dir)
        skills_dir = os.path.join(plugin_dir, "skills")
        registry = SkillRegistry()
        registry.load_directory(skills_dir)
        return registry

    @staticmethod
    def _parse_enabled_skills(value: str) -> Optional[list[str]]:
        if not value or value.strip().lower() == "all":
            return None
        return [item.strip() for item in value.split(",") if item.strip()]

    @staticmethod
    def _build_tool_definitions(tools: list[ToolEntity]) -> list[dict[str, Any]]:
        type_map = {
            "string": "string",
            "number": "number",
            "boolean": "boolean",
            "select": "string",
            "secret-input": "string",
            "file": "string",
            "files": "array",
        }
        definitions: list[dict[str, Any]] = []
        for tool in tools:
            description = ""
            if getattr(tool, "description", None):
                desc_obj = tool.description
                description = getattr(desc_obj, "llm", "") or ""
                if not description:
                    human = getattr(desc_obj, "human", None)
                    if human:
                        description = getattr(human, "en_US", "") or str(human)

            properties: dict[str, Any] = {}
            required: list[str] = []
            raw_params = getattr(tool, "parameters", None) or []

            if isinstance(raw_params, list):
                for param in raw_params:
                    form = getattr(param, "form", "")
                    if str(form) not in ("llm", "ToolParameterForm.llm"):
                        continue
                    param_name = getattr(param, "name", "")
                    if not param_name:
                        continue
                    param_type = str(getattr(param, "type", "string"))
                    param_type = param_type.replace("ToolParameterType.", "")
                    json_type = type_map.get(param_type, "string")

                    prop: dict[str, Any] = {"type": json_type}
                    llm_desc = getattr(param, "llm_description", None)
                    if not llm_desc:
                        human_desc = getattr(param, "human_description", None)
                        if human_desc:
                            llm_desc = getattr(human_desc, "en_US", "") or str(human_desc)
                    if llm_desc:
                        prop["description"] = str(llm_desc)

                    options = getattr(param, "options", None)
                    if options and param_type == "select":
                        prop["enum"] = [getattr(o, "value", str(o)) for o in options]

                    properties[param_name] = prop
                    if getattr(param, "required", False):
                        required.append(param_name)
            elif isinstance(raw_params, dict):
                properties = raw_params

            params_schema: dict[str, Any] = {
                "type": "object",
                "properties": properties,
            }
            if required:
                params_schema["required"] = required

            definitions.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool.identity.name,
                        "description": description,
                        "parameters": params_schema,
                    },
                }
            )
        return definitions

    def _call_model(
        self,
        params: SkillAgentParams,
        messages: list[PromptMessage],
        tool_defs: list[dict[str, Any]],
    ) -> Generator[AgentInvokeMessage, None, tuple[str, list[dict[str, Any]]]]:
        response_text = ""
        tool_calls: list[dict[str, Any]] = []

        chunks = self.session.model.llm.invoke(
            model_config=params.model,
            prompt_messages=messages,
            tools=tool_defs or None,
            stream=True,
        )

        for chunk in chunks:
            delta = getattr(chunk, "delta", chunk)
            message = getattr(delta, "message", delta)

            content = getattr(message, "content", None)
            if content:
                response_text += str(content)
                yield self.create_text_message(str(content))

            extracted = self._extract_tool_calls(delta)
            if not extracted:
                extracted = self._extract_tool_calls(message)
            if extracted:
                tool_calls = extracted

        return response_text, tool_calls

    def _invoke_tool(
        self,
        tool_entities: dict[str, ToolEntity],
        call: dict[str, Any],
        parent_log: ToolInvokeMessage,
    ) -> Generator[AgentInvokeMessage, None, str]:
        tool_name = call["name"]
        arguments = call.get("arguments") or {}
        tool_log = self.create_log_message(
            label=f"Tool: {tool_name}",
            data={"arguments": arguments},
            metadata={"started_at": time.perf_counter()},
            status=ToolInvokeMessage.LogMessage.LogStatus.START,
            parent=parent_log,
        )
        yield tool_log

        if tool_name not in tool_entities:
            error = f"Unknown tool: {tool_name}"
            yield self.finish_log_message(
                log=tool_log,
                data={"error": error},
                metadata={"finished_at": time.perf_counter()},
                status=ToolInvokeMessage.LogMessage.LogStatus.ERROR,
            )
            return error

        tool = tool_entities[tool_name]
        runtime_parameters = getattr(tool, "runtime_parameters", None) or {}
        provider_type = getattr(getattr(tool, "identity", None), "provider_type", None) or ToolProviderType.BUILT_IN
        provider = getattr(getattr(tool, "identity", None), "provider", None)

        try:
            results: list[str] = []
            for item in self.session.tool.invoke(
                provider_type=provider_type,
                provider=provider,
                tool_name=tool.identity.name,
                parameters={**runtime_parameters, **arguments},
            ):
                results.append(self._stringify_tool_result(item))

            result = "\n".join(part for part in results if part).strip() or "Tool executed successfully."
            yield self.finish_log_message(
                log=tool_log,
                data={"result": result[:1000]},
                metadata={"finished_at": time.perf_counter()},
            )
            return result
        except Exception as exc:
            error = f"Tool error: {exc}"
            yield self.finish_log_message(
                log=tool_log,
                data={"error": error},
                metadata={"finished_at": time.perf_counter()},
                status=ToolInvokeMessage.LogMessage.LogStatus.ERROR,
            )
            return error

    @staticmethod
    def _extract_tool_calls(value: Any) -> list[dict[str, Any]]:
        raw_calls = getattr(value, "tool_calls", None) or []
        calls: list[dict[str, Any]] = []

        for index, raw in enumerate(raw_calls):
            function = getattr(raw, "function", raw)
            name = getattr(function, "name", None) or getattr(raw, "name", None)
            if not name:
                continue

            arguments = getattr(function, "arguments", None)
            if arguments is None:
                arguments = getattr(raw, "arguments", {}) or {}
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except json.JSONDecodeError:
                    arguments = {"input": arguments}

            calls.append(
                {
                    "id": getattr(raw, "id", None) or f"call_{index + 1}",
                    "name": name,
                    "arguments": arguments or {},
                }
            )

        return calls

    @staticmethod
    def _stringify_tool_result(item: Any) -> str:
        message = getattr(item, "message", None)
        if message is not None:
            return str(message)

        if isinstance(item, (str, int, float, bool)):
            return str(item)

        try:
            return json.dumps(item, ensure_ascii=False)
        except TypeError:
            return str(item)
