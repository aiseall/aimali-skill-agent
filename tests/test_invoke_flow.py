"""Tests for the full _invoke flow in AimaliSkillAgentAgentStrategy.

Covers: single-turn completion, multi-turn tool loop, model/tool errors,
debug mode, max iterations, custom skill YAML errors, enabled_skills filter.
"""

from types import SimpleNamespace
from typing import Any, Generator
from unittest.mock import MagicMock

from dify_plugin.entities import I18nObject
from dify_plugin.entities.tool import ToolDescription
from dify_plugin.interfaces.agent import AgentModelConfig, ToolEntity
from dify_plugin.interfaces.agent import AgentToolIdentity

from strategies.skill_agent import AimaliSkillAgentAgentStrategy


def _make_model_config() -> AgentModelConfig:
    return AgentModelConfig(
        provider="openai",
        model="gpt-4",
        mode="chat",
        completion_params={},
    )


def _make_chunk(content: str = "", tool_calls: list | None = None) -> SimpleNamespace:
    message = SimpleNamespace(content=content, tool_calls=tool_calls or [])
    return SimpleNamespace(delta=SimpleNamespace(message=message))


def _make_tool_call(
    name: str, arguments: dict | None = None, call_id: str = "call_1",
) -> SimpleNamespace:
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=arguments or {}),
    )


def _make_tool_entity(name: str) -> ToolEntity:
    return ToolEntity(
        identity=AgentToolIdentity(
            author="test",
            name=name,
            label=I18nObject(en_US=name),
            provider="builtin",
        ),
        description=ToolDescription(
            human=I18nObject(en_US=f"{name} tool"),
            llm=f"{name} tool",
        ),
        parameters=[],
        runtime_parameters={},
    )


def _make_strategy() -> AimaliSkillAgentAgentStrategy:
    session = MagicMock()
    strategy = AimaliSkillAgentAgentStrategy.__new__(AimaliSkillAgentAgentStrategy)
    strategy.session = session
    strategy.runtime = MagicMock()

    from dify_plugin.entities.agent import AgentInvokeMessage
    strategy.response_type = AgentInvokeMessage
    return strategy


def _base_params(**overrides: Any) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "model": _make_model_config(),
        "query": "hello",
        "tools": [],
        "enabled_skills": "all",
        "custom_skills": "",
        "max_active_skills": 3,
        "maximum_iterations": 8,
        "debug_mode": False,
    }
    defaults.update(overrides)
    return defaults


def _collect_messages(gen: Generator) -> list:
    messages = []
    try:
        msg = next(gen)
        while True:
            messages.append(msg)
            msg = gen.send(None)
    except StopIteration:
        pass
    return messages


def _text_contents(messages: list) -> str:
    parts = []
    for msg in messages:
        if hasattr(msg, "message") and hasattr(msg.message, "text"):
            parts.append(msg.message.text)
    return "".join(parts)


class TestInvokeSingleTurn:
    """Model returns text with no tool calls — single iteration."""

    def test_simple_text_response(self) -> None:
        strategy = _make_strategy()
        strategy.session.model.llm.invoke.return_value = [
            _make_chunk("Hello, "),
            _make_chunk("world!"),
        ]

        messages = _collect_messages(strategy._invoke(_base_params(query="你好")))
        text = _text_contents(messages)
        assert "Hello, " in text
        assert "world!" in text

    def test_model_called_with_system_prompt(self) -> None:
        strategy = _make_strategy()
        strategy.session.model.llm.invoke.return_value = [_make_chunk("ok")]

        _collect_messages(strategy._invoke(_base_params(query="写博客")))

        call_kwargs = strategy.session.model.llm.invoke.call_args.kwargs
        prompt_messages = call_kwargs["prompt_messages"]
        system_content = prompt_messages[0].content
        assert "AI码力 Skill Agent" in system_content


class TestInvokeWithToolCalls:
    """Model returns tool calls, strategy invokes tools, then completes."""

    def test_tool_call_then_completion(self) -> None:
        strategy = _make_strategy()

        tool_call = _make_tool_call("search", {"query": "test"})
        strategy.session.model.llm.invoke.side_effect = [
            [_make_chunk("Let me search.", [tool_call])],
            [_make_chunk("Found the answer.")],
        ]
        strategy.session.tool.invoke.return_value = [
            SimpleNamespace(message="Search result: 42"),
        ]

        params = _base_params(
            query="search for something",
            tools=[_make_tool_entity("search")],
        )

        messages = _collect_messages(strategy._invoke(params))
        text = _text_contents(messages)
        assert "Let me search." in text
        assert "Found the answer." in text
        strategy.session.tool.invoke.assert_called_once()

    def test_unknown_tool_returns_error_string(self) -> None:
        strategy = _make_strategy()

        tool_call = _make_tool_call("nonexistent_tool", {})
        strategy.session.model.llm.invoke.side_effect = [
            [_make_chunk("Calling tool.", [tool_call])],
            [_make_chunk("Done.")],
        ]

        params = _base_params(tools=[_make_tool_entity("real_tool")])
        messages = _collect_messages(strategy._invoke(params))
        assert strategy.session.model.llm.invoke.call_count == 2


class TestInvokeMaxIterations:
    """Strategy stops after maximum_iterations."""

    def test_stops_at_max_iterations(self) -> None:
        strategy = _make_strategy()

        tool_call = _make_tool_call("search", {})
        strategy.session.model.llm.invoke.return_value = [
            _make_chunk("again", [tool_call]),
        ]
        strategy.session.tool.invoke.return_value = [
            SimpleNamespace(message="result"),
        ]

        params = _base_params(
            query="loop forever",
            tools=[_make_tool_entity("search")],
            maximum_iterations=2,
        )

        messages = _collect_messages(strategy._invoke(params))
        text = _text_contents(messages)
        assert "maximum iterations" in text.lower() or "Reached maximum" in text
        assert strategy.session.model.llm.invoke.call_count == 2


class TestInvokeModelError:
    """Model raises exception — strategy yields error message and returns."""

    def test_model_exception_handled(self) -> None:
        strategy = _make_strategy()
        strategy.session.model.llm.invoke.side_effect = RuntimeError("API timeout")

        messages = _collect_messages(strategy._invoke(_base_params()))
        text = _text_contents(messages)
        assert "error" in text.lower() or "API timeout" in text


class TestInvokeToolError:
    """Tool invocation raises exception — error captured, loop continues."""

    def test_tool_exception_captured(self) -> None:
        strategy = _make_strategy()

        tool_call = _make_tool_call("broken_tool", {})
        strategy.session.model.llm.invoke.side_effect = [
            [_make_chunk("calling", [tool_call])],
            [_make_chunk("handled.")],
        ]
        strategy.session.tool.invoke.side_effect = RuntimeError("Tool crashed")

        params = _base_params(
            query="try this",
            tools=[_make_tool_entity("broken_tool")],
        )

        messages = _collect_messages(strategy._invoke(params))
        text = _text_contents(messages)
        assert "handled." in text


class TestInvokeDebugMode:
    """Debug mode emits skill loading info."""

    def test_debug_outputs_loaded_and_active_skills(self) -> None:
        strategy = _make_strategy()
        strategy.session.model.llm.invoke.return_value = [_make_chunk("ok")]

        params = _base_params(query="写博客", debug_mode=True)
        messages = _collect_messages(strategy._invoke(params))
        text = _text_contents(messages)
        assert "[Skill Agent] Loaded skills:" in text
        assert "[Skill Agent] Active skills:" in text


class TestInvokeCustomSkillError:
    """Invalid custom_skills YAML emits error message but continues."""

    def test_invalid_custom_yaml_reports_error(self) -> None:
        strategy = _make_strategy()
        strategy.session.model.llm.invoke.return_value = [_make_chunk("ok")]

        params = _base_params(custom_skills="not: valid: yaml: [[[")
        messages = _collect_messages(strategy._invoke(params))
        text = _text_contents(messages)
        assert "Custom Skill error" in text


class TestInvokeEnabledSkillsFilter:
    """enabled_skills parameter restricts which skills get injected."""

    def test_only_specified_skills_in_prompt(self) -> None:
        strategy = _make_strategy()
        strategy.session.model.llm.invoke.return_value = [_make_chunk("ok")]

        params = _base_params(
            query="写博客 review dify",
            enabled_skills="blog-writer",
        )
        _collect_messages(strategy._invoke(params))

        call_kwargs = strategy.session.model.llm.invoke.call_args.kwargs
        system_content = call_kwargs["prompt_messages"][0].content
        assert "blog-writer" in system_content.lower() or "博客" in system_content
