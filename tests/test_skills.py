"""Unit tests for the Skill Agent plugin core logic."""

import textwrap

import pytest

from skills.base import SkillDefinition, SkillMatch, dict_to_skill
from skills.loader import SkillRegistry


class TestSkillDefinition:
    def test_match_score_with_matching_trigger(self) -> None:
        skill = SkillDefinition(
            name="code-reviewer",
            description="Review code",
            instructions="Do review",
            triggers=["review", "代码审查", "pr", "diff"],
            priority=7,
        )
        score = skill.match_score("请帮我 review 这段代码")
        assert score > 0.4, f"Expected score > 0.4, got {score}"

    def test_match_score_zero_for_unrelated_query(self) -> None:
        skill = SkillDefinition(
            name="code-reviewer",
            description="Review code",
            instructions="Do review",
            triggers=["review", "代码审查"],
            priority=7,
        )
        score = skill.match_score("今天天气怎么样")
        assert score == 0.0

    def test_match_score_multiple_triggers(self) -> None:
        skill = SkillDefinition(
            name="blog-writer",
            description="Write blogs",
            instructions="Write it",
            triggers=["写博客", "技术文章", "博文"],
            priority=8,
        )
        score_single = skill.match_score("写博客")
        score_multi = skill.match_score("写博客 技术文章")
        assert score_multi > score_single

    def test_matched_triggers(self) -> None:
        skill = SkillDefinition(
            name="test",
            description="test",
            instructions="test",
            triggers=["dify", "workflow", "agent"],
        )
        matches = skill.matched_triggers("帮我设计一个 dify agent 方案")
        assert "dify" in matches
        assert "agent" in matches
        assert "workflow" not in matches

    def test_format_for_prompt(self) -> None:
        skill = SkillDefinition(
            name="test-skill",
            description="A test skill",
            instructions="Follow these steps:\n1. Step one\n2. Step two",
            triggers=["test"],
            category="testing",
            source="built-in",
        )
        prompt = skill.format_for_prompt("run test")
        assert "## Skill: test-skill" in prompt
        assert "Description: A test skill" in prompt
        assert "Category: testing" in prompt
        assert "Step one" in prompt

    def test_triggers_normalized_to_lowercase(self) -> None:
        skill = SkillDefinition(
            name="test",
            description="test",
            instructions="test",
            triggers=["Review", "PR", "DIFF"],
        )
        assert skill.triggers == ["review", "pr", "diff"]

    def test_allowed_tools_in_prompt(self) -> None:
        skill = SkillDefinition(
            name="test",
            description="test",
            instructions="test",
            triggers=["test"],
            allowed_tools=["google_search", "web_reader"],
        )
        prompt = skill.format_for_prompt("test this")
        assert "google_search" in prompt
        assert "web_reader" in prompt


class TestSkillMatch:
    def test_sorting_by_score_desc(self) -> None:
        s1 = SkillDefinition(name="a", description="", instructions="x", triggers=["x"], priority=5)
        s2 = SkillDefinition(name="b", description="", instructions="x", triggers=["x"], priority=9)
        m1 = SkillMatch(skill=s1, score=0.6)
        m2 = SkillMatch(skill=s2, score=0.9)
        result = sorted([m1, m2])
        assert result[0].skill.name == "b"


class TestDictToSkill:
    def test_valid_config(self) -> None:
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
        assert len(skill.triggers) == 2

    def test_missing_name_raises(self) -> None:
        with pytest.raises(ValueError, match="non-empty name"):
            dict_to_skill({"instructions": "test"}, source="test")

    def test_missing_instructions_raises(self) -> None:
        with pytest.raises(ValueError, match="must include instructions"):
            dict_to_skill({"name": "x"}, source="test")

    def test_string_triggers(self) -> None:
        skill = dict_to_skill(
            {"name": "x", "instructions": "y", "triggers": "single"},
            source="test",
        )
        assert skill.triggers == ["single"]


class TestSkillRegistry:
    def _make_registry(self) -> SkillRegistry:
        registry = SkillRegistry()
        registry.register(SkillDefinition(
            name="code-reviewer",
            description="Review code",
            instructions="Do code review",
            triggers=["review", "代码审查", "pr", "diff"],
            priority=7,
            category="engineering",
        ))
        registry.register(SkillDefinition(
            name="blog-writer",
            description="Write blogs",
            instructions="Write a blog",
            triggers=["写博客", "博文", "技术文章", "blog"],
            priority=8,
            category="writing",
        ))
        registry.register(SkillDefinition(
            name="dify-architect",
            description="Design Dify apps",
            instructions="Design Dify architecture",
            triggers=["dify", "workflow", "chatflow", "agent", "插件"],
            priority=9,
            category="ai-application",
        ))
        return registry

    def test_names(self) -> None:
        registry = self._make_registry()
        assert registry.names() == ["blog-writer", "code-reviewer", "dify-architect"]

    def test_match_returns_relevant_skills(self) -> None:
        registry = self._make_registry()
        matches = registry.match("帮我 review 这个 PR")
        names = [m.skill.name for m in matches]
        assert "code-reviewer" in names

    def test_match_respects_max_skills(self) -> None:
        registry = self._make_registry()
        matches = registry.match("review blog dify", max_skills=2)
        assert len(matches) <= 2

    def test_match_with_enabled_names_filter(self) -> None:
        registry = self._make_registry()
        matches = registry.match("review blog", enabled_names=["blog-writer"])
        names = [m.skill.name for m in matches]
        assert "code-reviewer" not in names

    def test_build_prompt_includes_active_skills(self) -> None:
        registry = self._make_registry()
        prompt, active = registry.build_prompt("帮我写博客")
        assert "blog-writer" in active
        assert "# Active Skills" in prompt
        assert "Write a blog" in prompt

    def test_build_prompt_empty_for_no_match(self) -> None:
        registry = self._make_registry()
        prompt, active = registry.build_prompt("量子物理学原理")
        assert prompt == ""
        assert active == []

    def test_register_yaml_single(self) -> None:
        registry = SkillRegistry()
        yaml_text = textwrap.dedent("""\
            name: custom-skill
            description: A custom skill
            triggers:
              - custom
              - test
            priority: 5
            instructions: |
              Do custom things.
        """)
        count, error = registry.register_yaml(yaml_text)
        assert count == 1
        assert error is None
        assert "custom-skill" in registry.names()

    def test_register_yaml_list(self) -> None:
        registry = SkillRegistry()
        yaml_text = textwrap.dedent("""\
            - name: skill-a
              description: Skill A
              triggers: [a]
              instructions: Do A
            - name: skill-b
              description: Skill B
              triggers: [b]
              instructions: Do B
        """)
        count, error = registry.register_yaml(yaml_text)
        assert count == 2
        assert error is None

    def test_register_yaml_invalid(self) -> None:
        registry = SkillRegistry()
        count, error = registry.register_yaml("not: valid: yaml: [[[")
        assert count == 0
        assert error is not None

    def test_register_yaml_empty(self) -> None:
        registry = SkillRegistry()
        count, error = registry.register_yaml("")
        assert count == 0
        assert error is None

    def test_load_directory(self) -> None:
        import os
        skills_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "skills")
        registry = SkillRegistry()
        count = registry.load_directory(skills_dir)
        assert count >= 3, f"Expected at least 3 built-in skills, got {count}"
        assert "code-reviewer" in registry.names()
        assert "blog-writer" in registry.names()
        assert "dify-architect" in registry.names()

    def test_load_directory_nonexistent(self) -> None:
        registry = SkillRegistry()
        count = registry.load_directory("/nonexistent/path")
        assert count == 0
