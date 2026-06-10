"""Unit tests for skills/base.py — SkillDefinition, SkillMatch, dict_to_skill."""

import pytest

from skills.base import SkillDefinition, SkillMatch, dict_to_skill


# ---------------------------------------------------------------------------
# SkillDefinition
# ---------------------------------------------------------------------------

class TestSkillDefinitionInit:
    """U-BASE-01 ~ U-BASE-03: __post_init__ normalization."""

    def test_full_fields_assigned(self) -> None:
        skill = SkillDefinition(
            name="test",
            description="desc",
            instructions="do it",
            triggers=["Review", " PR "],
            priority=7,
            category="eng",
            allowed_tools=["search", "reader"],
            source="built-in",
        )
        assert skill.name == "test"
        assert skill.description == "desc"
        assert skill.instructions == "do it"
        assert skill.triggers == ["review", "pr"]
        assert skill.priority == 7
        assert skill.category == "eng"
        assert skill.allowed_tools == ["search", "reader"]
        assert skill.source == "built-in"

    def test_triggers_strips_and_lowercases(self) -> None:
        skill = SkillDefinition(
            name="t", description="", instructions="x",
            triggers=["  Review  ", "PR", "DIFF"],
        )
        assert skill.triggers == ["review", "pr", "diff"]

    def test_triggers_filters_empty_strings(self) -> None:
        skill = SkillDefinition(
            name="t", description="", instructions="x",
            triggers=["review", "", "  ", "pr"],
        )
        assert skill.triggers == ["review", "pr"]

    def test_allowed_tools_filters_empty(self) -> None:
        skill = SkillDefinition(
            name="t", description="", instructions="x",
            triggers=["x"],
            allowed_tools=["tool1", "", "  ", "tool2"],
        )
        assert skill.allowed_tools == ["tool1", "tool2"]

    def test_allowed_tools_none_stays_none(self) -> None:
        skill = SkillDefinition(
            name="t", description="", instructions="x", triggers=["x"],
        )
        assert skill.allowed_tools is None


class TestSkillDefinitionMatchScore:
    """U-BASE-04 ~ U-BASE-09: match_score behavior."""

    def _skill(self, triggers: list[str], priority: int = 0) -> SkillDefinition:
        return SkillDefinition(
            name="s", description="", instructions="x",
            triggers=triggers, priority=priority,
        )

    def test_single_trigger_hit(self) -> None:
        score = self._skill(["review", "pr", "diff"]).match_score("请 review 代码")
        assert score > 0.4

    def test_all_triggers_hit_high_score(self) -> None:
        score = self._skill(["review", "pr"]).match_score("review this pr")
        assert score > 0.8

    def test_no_match_returns_zero(self) -> None:
        assert self._skill(["review", "pr"]).match_score("今天天气") == 0.0

    def test_empty_triggers_returns_zero(self) -> None:
        assert self._skill([]).match_score("anything") == 0.0

    def test_wildcard_trigger(self) -> None:
        score = self._skill(["code*"]).match_score("code-review is needed")
        assert score > 0.0

    def test_priority_bonus(self) -> None:
        low = self._skill(["review"], priority=0).match_score("review")
        high = self._skill(["review"], priority=10).match_score("review")
        assert high > low

    def test_score_never_exceeds_one(self) -> None:
        score = self._skill(["a"], priority=10).match_score("a")
        assert score <= 1.0

    def test_regex_special_chars_escaped(self) -> None:
        score = self._skill(["c++"]).match_score("learn c++ today")
        assert score > 0.0

    def test_case_insensitive_matching(self) -> None:
        score = self._skill(["review"]).match_score("REVIEW THIS")
        assert score > 0.0

    def test_empty_query_returns_zero(self) -> None:
        assert self._skill(["review"]).match_score("") == 0.0


class TestSkillDefinitionMatchedTriggers:
    """U-BASE-10: matched_triggers."""

    def test_returns_matched_only(self) -> None:
        skill = SkillDefinition(
            name="t", description="", instructions="x",
            triggers=["dify", "workflow", "agent"],
        )
        matches = skill.matched_triggers("设计 dify agent")
        assert "dify" in matches
        assert "agent" in matches
        assert "workflow" not in matches

    def test_empty_query(self) -> None:
        skill = SkillDefinition(
            name="t", description="", instructions="x",
            triggers=["dify"],
        )
        assert skill.matched_triggers("") == []


class TestSkillDefinitionFormatForPrompt:
    """U-BASE-11 ~ U-BASE-12: format_for_prompt."""

    def test_includes_header_fields(self) -> None:
        skill = SkillDefinition(
            name="my-skill", description="My desc",
            instructions="Step 1\nStep 2",
            triggers=["test"], category="testing", source="built-in",
        )
        prompt = skill.format_for_prompt("test this")
        assert "## Skill: my-skill" in prompt
        assert "Description: My desc" in prompt
        assert "Category: testing" in prompt
        assert "Source: built-in" in prompt
        assert "Step 1" in prompt

    def test_includes_matched_triggers(self) -> None:
        skill = SkillDefinition(
            name="s", description="", instructions="x",
            triggers=["review", "pr"],
        )
        prompt = skill.format_for_prompt("review code")
        assert "Matched triggers:" in prompt
        assert "review" in prompt

    def test_includes_allowed_tools(self) -> None:
        skill = SkillDefinition(
            name="s", description="", instructions="x",
            triggers=["test"],
            allowed_tools=["google_search"],
        )
        prompt = skill.format_for_prompt("test")
        assert "Allowed tools hint" in prompt
        assert "google_search" in prompt

    def test_no_allowed_tools_omits_line(self) -> None:
        skill = SkillDefinition(
            name="s", description="", instructions="x",
            triggers=["test"],
        )
        prompt = skill.format_for_prompt("test")
        assert "Allowed tools hint" not in prompt


# ---------------------------------------------------------------------------
# SkillMatch
# ---------------------------------------------------------------------------

class TestSkillMatch:
    """U-MATCH-01 ~ U-MATCH-02: sorting."""

    def _skill(self, name: str, priority: int = 0) -> SkillDefinition:
        return SkillDefinition(
            name=name, description="", instructions="x",
            triggers=["x"], priority=priority,
        )

    def test_higher_score_sorts_first(self) -> None:
        m1 = SkillMatch(skill=self._skill("a"), score=0.5)
        m2 = SkillMatch(skill=self._skill("b"), score=0.9)
        result = sorted([m1, m2])
        assert result[0].skill.name == "b"

    def test_same_score_higher_priority_first(self) -> None:
        m1 = SkillMatch(skill=self._skill("low", priority=2), score=0.7)
        m2 = SkillMatch(skill=self._skill("high", priority=9), score=0.7)
        result = sorted([m1, m2])
        assert result[0].skill.name == "high"

    def test_three_way_sort(self) -> None:
        m1 = SkillMatch(skill=self._skill("c", 5), score=0.3)
        m2 = SkillMatch(skill=self._skill("a", 9), score=0.9)
        m3 = SkillMatch(skill=self._skill("b", 7), score=0.6)
        result = sorted([m1, m2, m3])
        assert [r.skill.name for r in result] == ["a", "b", "c"]


# ---------------------------------------------------------------------------
# dict_to_skill
# ---------------------------------------------------------------------------

class TestDictToSkill:
    """U-DICT-01 ~ U-DICT-07."""

    def test_full_config(self) -> None:
        config = {
            "name": "my-skill",
            "description": "Desc",
            "instructions": "Do stuff",
            "triggers": ["hello", "world"],
            "priority": 5,
            "category": "test",
        }
        skill = dict_to_skill(config, source="custom")
        assert skill.name == "my-skill"
        assert skill.source == "custom"
        assert skill.priority == 5
        assert skill.triggers == ["hello", "world"]

    def test_missing_name_raises(self) -> None:
        with pytest.raises(ValueError, match="non-empty name"):
            dict_to_skill({"instructions": "x"}, source="test")

    def test_empty_name_raises(self) -> None:
        with pytest.raises(ValueError, match="non-empty name"):
            dict_to_skill({"name": "  ", "instructions": "x"}, source="test")

    def test_missing_instructions_raises(self) -> None:
        with pytest.raises(ValueError, match="must include instructions"):
            dict_to_skill({"name": "x"}, source="test")

    def test_string_triggers_wrapped(self) -> None:
        skill = dict_to_skill(
            {"name": "x", "instructions": "y", "triggers": "single"},
            source="test",
        )
        assert skill.triggers == ["single"]

    def test_invalid_triggers_type_raises(self) -> None:
        with pytest.raises(ValueError, match="triggers must be a string or list"):
            dict_to_skill(
                {"name": "x", "instructions": "y", "triggers": 42},
                source="test",
            )

    def test_allowed_tools_string_wrapped(self) -> None:
        skill = dict_to_skill(
            {"name": "x", "instructions": "y", "allowed_tools": "search"},
            source="test",
        )
        assert skill.allowed_tools == ["search"]

    def test_content_field_as_instructions(self) -> None:
        skill = dict_to_skill(
            {"name": "x", "content": "my content"},
            source="test",
        )
        assert skill.instructions == "my content"

    def test_defaults(self) -> None:
        skill = dict_to_skill(
            {"name": "x", "instructions": "y"},
            source="test",
        )
        assert skill.priority == 0
        assert skill.category == "general"
        assert skill.allowed_tools is None
        assert skill.triggers == []
