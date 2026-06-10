"""Integration tests — full skill loading + matching + prompt pipeline."""

import os
import textwrap

import pytest

from skills.base import SkillDefinition
from skills.loader import SkillRegistry


SKILLS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "skills")


class TestBuiltinSkillPipeline:
    """I-01: Load built-in skills → match → inject prompt."""

    def _builtin_registry(self) -> SkillRegistry:
        registry = SkillRegistry()
        registry.load_directory(SKILLS_DIR)
        return registry

    def test_blog_query_activates_blog_writer(self) -> None:
        registry = self._builtin_registry()
        prompt, active = registry.build_prompt("写一篇关于 RAG 的博客")
        assert "blog-writer" in active
        assert "标题" in prompt or "博客" in prompt or "blog" in prompt.lower()

    def test_review_query_activates_code_reviewer(self) -> None:
        registry = self._builtin_registry()
        prompt, active = registry.build_prompt("review this PR for bugs")
        assert "code-reviewer" in active

    def test_dify_query_activates_architect(self) -> None:
        registry = self._builtin_registry()
        prompt, active = registry.build_prompt("设计一个 dify workflow")
        assert "dify-architect" in active

    def test_unrelated_query_no_activation(self) -> None:
        registry = self._builtin_registry()
        prompt, active = registry.build_prompt("量子纠缠的数学描述是什么")
        assert prompt == ""
        assert active == []


class TestCustomSkillPipeline:
    """I-02: Built-in + custom skills together."""

    def test_custom_skill_matches_alongside_builtin(self) -> None:
        registry = SkillRegistry()
        registry.load_directory(SKILLS_DIR)

        custom_yaml = textwrap.dedent("""\
            name: meeting-notes
            description: Organize meeting notes
            triggers:
              - 会议纪要
              - meeting notes
            priority: 8
            instructions: |
              Identify goals, conclusions, action items.
        """)
        count, error = registry.register_yaml(custom_yaml)
        assert count == 1
        assert error is None

        prompt, active = registry.build_prompt("整理这份会议纪要")
        assert "meeting-notes" in active
        assert "action items" in prompt

    def test_custom_skill_overrides_same_name(self) -> None:
        registry = SkillRegistry()
        registry.load_directory(SKILLS_DIR)

        custom_yaml = textwrap.dedent("""\
            name: blog-writer
            description: Custom blog writer
            triggers:
              - 写博客
              - blog
            priority: 10
            instructions: |
              Use the CUSTOM method for blogs.
        """)
        registry.register_yaml(custom_yaml)

        prompt, active = registry.build_prompt("写博客")
        assert "blog-writer" in active
        assert "CUSTOM method" in prompt


class TestEnabledSkillsFilter:
    """I-03: enabled_skills restricts which skills are matched."""

    def test_only_enabled_skills_returned(self) -> None:
        registry = SkillRegistry()
        registry.load_directory(SKILLS_DIR)

        matches = registry.match(
            "review blog dify",
            enabled_names=["blog-writer"],
        )
        names = [m.skill.name for m in matches]
        assert "blog-writer" in names
        assert "code-reviewer" not in names
        assert "dify-architect" not in names

    def test_enabled_skills_none_allows_all(self) -> None:
        registry = SkillRegistry()
        registry.load_directory(SKILLS_DIR)

        matches = registry.match("review blog dify", enabled_names=None)
        names = [m.skill.name for m in matches]
        assert len(names) >= 2


class TestMaxActiveSkills:
    """I-05: max_active_skills caps output."""

    def test_max_one(self) -> None:
        registry = SkillRegistry()
        registry.load_directory(SKILLS_DIR)

        matches = registry.match("review blog dify", max_skills=1)
        assert len(matches) == 1

    def test_max_exceeds_available(self) -> None:
        registry = SkillRegistry()
        registry.load_directory(SKILLS_DIR)

        matches = registry.match("review blog dify", max_skills=8)
        assert len(matches) <= 8
        assert len(matches) >= 1


class TestEdgeCases:
    """EDGE-01 ~ EDGE-07: boundary conditions."""

    def test_skill_md_no_frontmatter_records_error(self, tmp_path) -> None:
        skill_dir = tmp_path / "no_fm"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text("Just plain text, no frontmatter.", encoding="utf-8")

        registry = SkillRegistry()
        count = registry.load_directory(tmp_path)
        assert count == 0
        assert len(registry.errors) >= 1

    def test_skill_md_missing_name_records_error(self, tmp_path) -> None:
        skill_dir = tmp_path / "bad"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(
            "---\npriority: 5\n---\nNo name here.", encoding="utf-8"
        )

        registry = SkillRegistry()
        count = registry.load_directory(tmp_path)
        assert count == 0
        assert len(registry.errors) == 1

    def test_custom_yaml_pure_number(self) -> None:
        registry = SkillRegistry()
        count, error = registry.register_yaml("42")
        assert count == 0
        assert error is not None

    def test_empty_query_no_match(self) -> None:
        registry = SkillRegistry()
        registry.load_directory(SKILLS_DIR)
        matches = registry.match("")
        assert matches == []

    def test_regex_special_chars_in_trigger(self) -> None:
        registry = SkillRegistry()
        registry.register(SkillDefinition(
            name="cpp", description="C++ skill", instructions="x",
            triggers=["c++", "c#"],
        ))
        matches = registry.match("how to use c++")
        assert len(matches) == 1
        assert matches[0].skill.name == "cpp"

    def test_priority_clamped_high(self) -> None:
        skill = SkillDefinition(
            name="t", description="", instructions="x",
            triggers=["test"], priority=100,
        )
        score = skill.match_score("test")
        assert score <= 1.0

    def test_priority_clamped_low(self) -> None:
        skill = SkillDefinition(
            name="t", description="", instructions="x",
            triggers=["test"], priority=-5,
        )
        score = skill.match_score("test")
        assert score > 0.0

    def test_config_yaml_file_alongside_skill_md(self, tmp_path) -> None:
        skill_dir = tmp_path / "with_config"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(
            "---\nname: cfg-test\n---\nInstructions here.",
            encoding="utf-8",
        )
        (skill_dir / "config.yaml").write_text(
            "triggers:\n  - cfg\npriority: 7\n",
            encoding="utf-8",
        )

        registry = SkillRegistry()
        count = registry.load_directory(tmp_path)
        assert count == 1
        matches = registry.match("cfg test")
        assert len(matches) == 1
        assert matches[0].skill.priority == 7

    def test_dir_without_skill_md_skipped(self, tmp_path) -> None:
        (tmp_path / "empty_dir").mkdir()
        (tmp_path / "has_other_file").mkdir()
        (tmp_path / "has_other_file" / "README.md").write_text("hi", encoding="utf-8")

        registry = SkillRegistry()
        count = registry.load_directory(tmp_path)
        assert count == 0
        assert registry.errors == []
