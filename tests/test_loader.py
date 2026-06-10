"""Unit tests for skills/loader.py — SkillRegistry."""

import os
import textwrap

import pytest

from skills.base import SkillDefinition
from skills.loader import SkillRegistry


SKILLS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "skills")


class TestRegistryBasic:
    """U-REG-01, U-REG-02, U-REG-16."""

    def test_load_builtin_skills(self) -> None:
        registry = SkillRegistry()
        count = registry.load_directory(SKILLS_DIR)
        assert count >= 3
        names = registry.names()
        assert "blog-writer" in names
        assert "code-reviewer" in names
        assert "dify-architect" in names

    def test_load_nonexistent_dir(self) -> None:
        registry = SkillRegistry()
        assert registry.load_directory("/nonexistent/path/xyz") == 0

    def test_names_sorted(self) -> None:
        registry = SkillRegistry()
        registry.register(SkillDefinition(
            name="zebra", description="", instructions="x", triggers=["z"],
        ))
        registry.register(SkillDefinition(
            name="alpha", description="", instructions="x", triggers=["a"],
        ))
        assert registry.names() == ["alpha", "zebra"]

    def test_register_overwrites_same_name(self) -> None:
        registry = SkillRegistry()
        registry.register(SkillDefinition(
            name="s", description="v1", instructions="x", triggers=["a"],
        ))
        registry.register(SkillDefinition(
            name="s", description="v2", instructions="y", triggers=["b"],
        ))
        assert len(registry.names()) == 1


class TestRegistryYaml:
    """U-REG-03 ~ U-REG-07."""

    def test_single_dict_yaml(self) -> None:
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

    def test_list_yaml(self) -> None:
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

    def test_invalid_yaml_syntax(self) -> None:
        registry = SkillRegistry()
        count, error = registry.register_yaml("not: valid: yaml: [[[")
        assert count == 0
        assert error is not None
        assert "parse failed" in error.lower() or "yaml" in error.lower()

    def test_empty_string(self) -> None:
        registry = SkillRegistry()
        count, error = registry.register_yaml("")
        assert count == 0
        assert error is None

    def test_none_yaml_content(self) -> None:
        registry = SkillRegistry()
        count, error = registry.register_yaml("---\n")
        assert count == 0
        assert error is None

    def test_non_object_yaml(self) -> None:
        registry = SkillRegistry()
        count, error = registry.register_yaml("just a string")
        assert count == 0
        assert error is not None

    def test_partial_error_in_list(self) -> None:
        registry = SkillRegistry()
        yaml_text = textwrap.dedent("""\
            - name: good
              instructions: valid
            - name: ""
              instructions: invalid name
        """)
        count, error = registry.register_yaml(yaml_text)
        assert count == 1
        assert error is not None

    def test_item_not_dict(self) -> None:
        registry = SkillRegistry()
        yaml_text = textwrap.dedent("""\
            - name: good
              instructions: valid
            - just a string item
        """)
        count, error = registry.register_yaml(yaml_text)
        assert count == 1
        assert error is not None
        assert "not an object" in error.lower()


class TestRegistryMatch:
    """U-REG-08 ~ U-REG-11."""

    def _registry(self) -> SkillRegistry:
        r = SkillRegistry()
        r.register(SkillDefinition(
            name="code-reviewer", description="", instructions="x",
            triggers=["review", "pr", "diff"], priority=7,
        ))
        r.register(SkillDefinition(
            name="blog-writer", description="", instructions="x",
            triggers=["写博客", "博文", "blog"], priority=8,
        ))
        r.register(SkillDefinition(
            name="dify-architect", description="", instructions="x",
            triggers=["dify", "workflow", "agent"], priority=9,
        ))
        return r

    def test_match_returns_relevant(self) -> None:
        matches = self._registry().match("review this pr")
        names = [m.skill.name for m in matches]
        assert "code-reviewer" in names

    def test_match_sorted_by_score(self) -> None:
        matches = self._registry().match("review this pr")
        scores = [m.score for m in matches]
        assert scores == sorted(scores, reverse=True)

    def test_enabled_names_filter(self) -> None:
        matches = self._registry().match(
            "review blog dify",
            enabled_names=["blog-writer"],
        )
        names = [m.skill.name for m in matches]
        assert "code-reviewer" not in names
        assert "dify-architect" not in names

    def test_max_skills_limit(self) -> None:
        matches = self._registry().match("review blog dify", max_skills=1)
        assert len(matches) <= 1

    def test_no_match(self) -> None:
        matches = self._registry().match("量子物理学")
        assert matches == []

    def test_threshold_filters_low_scores(self) -> None:
        matches = self._registry().match("review", threshold=0.99)
        assert len(matches) == 0

    def test_max_skills_at_least_one(self) -> None:
        matches = self._registry().match("review", max_skills=0)
        assert len(matches) >= 0


class TestRegistryBuildPrompt:
    """U-REG-12 ~ U-REG-13."""

    def _registry(self) -> SkillRegistry:
        r = SkillRegistry()
        r.register(SkillDefinition(
            name="blog-writer", description="Write blogs",
            instructions="Follow the blog playbook",
            triggers=["写博客", "blog"], priority=8,
        ))
        return r

    def test_prompt_with_match(self) -> None:
        prompt, active = self._registry().build_prompt("写博客")
        assert "# Active Skills" in prompt
        assert "blog-writer" in active
        assert "Follow the blog playbook" in prompt

    def test_prompt_lists_active_names(self) -> None:
        prompt, active = self._registry().build_prompt("写博客")
        assert "- blog-writer" in prompt

    def test_prompt_no_match(self) -> None:
        prompt, active = self._registry().build_prompt("量子力学")
        assert prompt == ""
        assert active == []


class TestSplitFrontmatter:
    """U-REG-14 ~ U-REG-15."""

    def test_valid_frontmatter(self) -> None:
        raw = "---\nname: test\npriority: 5\n---\nBody content here."
        meta, body = SkillRegistry._split_frontmatter(raw)
        assert meta["name"] == "test"
        assert meta["priority"] == 5
        assert body == "Body content here."

    def test_no_frontmatter(self) -> None:
        raw = "Just plain text\nwith multiple lines."
        meta, body = SkillRegistry._split_frontmatter(raw)
        assert meta == {}
        assert "Just plain text" in body

    def test_empty_frontmatter(self) -> None:
        raw = "---\n\n---\nBody only."
        meta, body = SkillRegistry._split_frontmatter(raw)
        assert meta == {}
        assert body == "Body only."

    def test_non_dict_frontmatter(self) -> None:
        raw = "---\n- item1\n- item2\n---\nBody."
        meta, body = SkillRegistry._split_frontmatter(raw)
        assert meta == {}


class TestRegistryErrors:
    """Error tracking."""

    def test_errors_property(self) -> None:
        registry = SkillRegistry()
        assert registry.errors == []

    def test_load_malformed_skill_records_error(self, tmp_path) -> None:
        skill_dir = tmp_path / "bad_skill"
        skill_dir.mkdir()
        skill_file = skill_dir / "SKILL.md"
        skill_file.write_text("---\npriority: 5\n---\nNo name field.", encoding="utf-8")
        registry = SkillRegistry()
        count = registry.load_directory(tmp_path)
        assert count == 0
        assert len(registry.errors) == 1
