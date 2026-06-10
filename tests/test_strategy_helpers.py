"""Unit tests for strategies/skill_agent.py — static/class helper methods."""

import json
from types import SimpleNamespace
from typing import Any

import pytest

from strategies.skill_agent import AimaliSkillAgentAgentStrategy


class TestParseEnabledSkills:
    """U-STRAT-01 ~ U-STRAT-03."""

    def test_all_returns_none(self) -> None:
        assert AimaliSkillAgentAgentStrategy._parse_enabled_skills("all") is None

    def test_all_case_insensitive(self) -> None:
        assert AimaliSkillAgentAgentStrategy._parse_enabled_skills("ALL") is None
        assert AimaliSkillAgentAgentStrategy._parse_enabled_skills(" All ") is None

    def test_comma_separated(self) -> None:
        result = AimaliSkillAgentAgentStrategy._parse_enabled_skills("blog-writer,code-reviewer")
        assert result == ["blog-writer", "code-reviewer"]

    def test_comma_separated_with_spaces(self) -> None:
        result = AimaliSkillAgentAgentStrategy._parse_enabled_skills(" blog-writer , code-reviewer ")
        assert result == ["blog-writer", "code-reviewer"]

    def test_empty_string_returns_none(self) -> None:
        assert AimaliSkillAgentAgentStrategy._parse_enabled_skills("") is None

    def test_single_skill(self) -> None:
        result = AimaliSkillAgentAgentStrategy._parse_enabled_skills("blog-writer")
        assert result == ["blog-writer"]

    def test_trailing_comma_filtered(self) -> None:
        result = AimaliSkillAgentAgentStrategy._parse_enabled_skills("blog-writer,")
        assert result == ["blog-writer"]


class TestExtractToolCalls:
    """U-STRAT-04 ~ U-STRAT-07."""

    def test_empty_tool_calls(self) -> None:
        obj = SimpleNamespace(tool_calls=[])
        assert AimaliSkillAgentAgentStrategy._extract_tool_calls(obj) == []

    def test_no_tool_calls_attr(self) -> None:
        obj = SimpleNamespace()
        assert AimaliSkillAgentAgentStrategy._extract_tool_calls(obj) == []

    def test_valid_function_call(self) -> None:
        call = SimpleNamespace(
            id="call_1",
            function=SimpleNamespace(name="search", arguments={"query": "test"}),
        )
        obj = SimpleNamespace(tool_calls=[call])
        result = AimaliSkillAgentAgentStrategy._extract_tool_calls(obj)
        assert len(result) == 1
        assert result[0]["name"] == "search"
        assert result[0]["id"] == "call_1"
        assert result[0]["arguments"] == {"query": "test"}

    def test_arguments_json_string(self) -> None:
        call = SimpleNamespace(
            id="call_1",
            function=SimpleNamespace(
                name="search",
                arguments='{"query": "hello"}',
            ),
        )
        obj = SimpleNamespace(tool_calls=[call])
        result = AimaliSkillAgentAgentStrategy._extract_tool_calls(obj)
        assert result[0]["arguments"] == {"query": "hello"}

    def test_arguments_invalid_json_string(self) -> None:
        call = SimpleNamespace(
            id="call_1",
            function=SimpleNamespace(
                name="search",
                arguments="not json at all",
            ),
        )
        obj = SimpleNamespace(tool_calls=[call])
        result = AimaliSkillAgentAgentStrategy._extract_tool_calls(obj)
        assert result[0]["arguments"] == {"input": "not json at all"}

    def test_missing_name_skipped(self) -> None:
        call = SimpleNamespace(
            id="call_1",
            function=SimpleNamespace(name=None, arguments={}),
        )
        obj = SimpleNamespace(tool_calls=[call])
        result = AimaliSkillAgentAgentStrategy._extract_tool_calls(obj)
        assert result == []

    def test_missing_id_gets_fallback(self) -> None:
        call = SimpleNamespace(
            function=SimpleNamespace(name="tool", arguments={}),
        )
        obj = SimpleNamespace(tool_calls=[call])
        result = AimaliSkillAgentAgentStrategy._extract_tool_calls(obj)
        assert result[0]["id"] == "call_1"

    def test_multiple_tool_calls(self) -> None:
        calls = [
            SimpleNamespace(
                id=f"call_{i}",
                function=SimpleNamespace(name=f"tool_{i}", arguments={}),
            )
            for i in range(3)
        ]
        obj = SimpleNamespace(tool_calls=calls)
        result = AimaliSkillAgentAgentStrategy._extract_tool_calls(obj)
        assert len(result) == 3
        assert [r["name"] for r in result] == ["tool_0", "tool_1", "tool_2"]

    def test_name_on_raw_not_function(self) -> None:
        call = SimpleNamespace(
            id="call_1",
            name="direct_name",
            function=SimpleNamespace(name=None, arguments={}),
        )
        obj = SimpleNamespace(tool_calls=[call])
        result = AimaliSkillAgentAgentStrategy._extract_tool_calls(obj)
        assert result[0]["name"] == "direct_name"

    def test_arguments_none_becomes_empty_dict(self) -> None:
        call = SimpleNamespace(
            id="call_1",
            function=SimpleNamespace(name="tool", arguments=None),
        )
        obj = SimpleNamespace(tool_calls=[call])
        result = AimaliSkillAgentAgentStrategy._extract_tool_calls(obj)
        assert result[0]["arguments"] == {}


class TestStringifyToolResult:
    """U-STRAT-08 ~ U-STRAT-10."""

    def test_with_message_attr(self) -> None:
        item = SimpleNamespace(message="hello world")
        assert AimaliSkillAgentAgentStrategy._stringify_tool_result(item) == "hello world"

    def test_string_value(self) -> None:
        assert AimaliSkillAgentAgentStrategy._stringify_tool_result("raw text") == "raw text"

    def test_int_value(self) -> None:
        assert AimaliSkillAgentAgentStrategy._stringify_tool_result(42) == "42"

    def test_float_value(self) -> None:
        assert AimaliSkillAgentAgentStrategy._stringify_tool_result(3.14) == "3.14"

    def test_bool_value(self) -> None:
        assert AimaliSkillAgentAgentStrategy._stringify_tool_result(True) == "True"

    def test_dict_value_json(self) -> None:
        result = AimaliSkillAgentAgentStrategy._stringify_tool_result({"key": "value"})
        parsed = json.loads(result)
        assert parsed == {"key": "value"}

    def test_list_value_json(self) -> None:
        result = AimaliSkillAgentAgentStrategy._stringify_tool_result([1, 2, 3])
        assert json.loads(result) == [1, 2, 3]

    def test_non_serializable_falls_back_to_str(self) -> None:
        obj = object()
        result = AimaliSkillAgentAgentStrategy._stringify_tool_result(obj)
        assert "object" in result

    def test_message_none_falls_through(self) -> None:
        item = SimpleNamespace(message=None)
        result = AimaliSkillAgentAgentStrategy._stringify_tool_result(item)
        assert "namespace" in result or "None" in result

    def test_chinese_in_dict(self) -> None:
        result = AimaliSkillAgentAgentStrategy._stringify_tool_result({"name": "测试"})
        assert "测试" in result


class TestBuildToolDefinitions:
    """U-STRAT: _build_tool_definitions."""

    def _make_tool(
        self,
        name: str = "my_tool",
        description: str = "A tool",
        params: list[Any] | None = None,
    ) -> SimpleNamespace:
        identity = SimpleNamespace(name=name)
        desc = SimpleNamespace(llm=description, human=None)
        return SimpleNamespace(
            identity=identity,
            description=desc,
            parameters=params or [],
        )

    def test_empty_tools(self) -> None:
        result = AimaliSkillAgentAgentStrategy._build_tool_definitions([])
        assert result == []

    def test_single_tool_structure(self) -> None:
        tool = self._make_tool()
        result = AimaliSkillAgentAgentStrategy._build_tool_definitions([tool])
        assert len(result) == 1
        assert result[0]["type"] == "function"
        assert result[0]["function"]["name"] == "my_tool"
        assert result[0]["function"]["description"] == "A tool"

    def test_tool_with_llm_params(self) -> None:
        param = SimpleNamespace(
            form="llm",
            name="query",
            type="string",
            required=True,
            llm_description="The search query",
            human_description=None,
            options=None,
        )
        tool = self._make_tool(params=[param])
        result = AimaliSkillAgentAgentStrategy._build_tool_definitions([tool])
        func = result[0]["function"]
        assert "query" in func["parameters"]["properties"]
        assert func["parameters"]["required"] == ["query"]

    def test_non_llm_params_excluded(self) -> None:
        param = SimpleNamespace(
            form="form",
            name="api_key",
            type="string",
            required=True,
            llm_description=None,
            human_description=None,
            options=None,
        )
        tool = self._make_tool(params=[param])
        result = AimaliSkillAgentAgentStrategy._build_tool_definitions([tool])
        assert result[0]["function"]["parameters"]["properties"] == {}

    def test_select_type_with_options(self) -> None:
        options = [
            SimpleNamespace(value="opt1"),
            SimpleNamespace(value="opt2"),
        ]
        param = SimpleNamespace(
            form="llm",
            name="mode",
            type="select",
            required=False,
            llm_description="Select mode",
            human_description=None,
            options=options,
        )
        tool = self._make_tool(params=[param])
        result = AimaliSkillAgentAgentStrategy._build_tool_definitions([tool])
        prop = result[0]["function"]["parameters"]["properties"]["mode"]
        assert prop["enum"] == ["opt1", "opt2"]

    def test_fallback_to_human_description(self) -> None:
        tool = SimpleNamespace(
            identity=SimpleNamespace(name="t"),
            description=SimpleNamespace(llm="", human=SimpleNamespace(en_US="Human desc")),
            parameters=[],
        )
        result = AimaliSkillAgentAgentStrategy._build_tool_definitions([tool])
        assert result[0]["function"]["description"] == "Human desc"
