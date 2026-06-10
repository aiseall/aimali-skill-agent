import re
from pathlib import Path
from typing import Any, Optional

import yaml

from .base import SkillDefinition, SkillMatch, dict_to_skill


class SkillRegistry:
    def __init__(self) -> None:
        self._skills: dict[str, SkillDefinition] = {}
        self._errors: list[str] = []

    @property
    def errors(self) -> list[str]:
        return list(self._errors)

    def register(self, skill: SkillDefinition) -> None:
        self._skills[skill.name] = skill

    def names(self) -> list[str]:
        return sorted(self._skills)

    def load_directory(self, directory: str | Path) -> int:
        base = Path(directory)
        if not base.exists():
            return 0

        count = 0
        for skill_dir in sorted(item for item in base.iterdir() if item.is_dir()):
            skill_file = skill_dir / "SKILL.md"
            if not skill_file.exists():
                continue
            try:
                skill = self._load_markdown_skill(skill_file)
                self.register(skill)
                count += 1
            except Exception as exc:
                self._errors.append(f"{skill_file}: {exc}")
        return count

    def register_yaml(self, yaml_text: str) -> tuple[int, Optional[str]]:
        if not yaml_text or not yaml_text.strip():
            return 0, None

        try:
            payload = yaml.safe_load(yaml_text)
        except yaml.YAMLError as exc:
            return 0, f"Custom Skill YAML parse failed: {exc}"

        if payload is None:
            return 0, None
        if isinstance(payload, dict):
            payload = [payload]
        if not isinstance(payload, list):
            return 0, "Custom Skill YAML must be an object or a list of objects"

        count = 0
        errors: list[str] = []
        for index, item in enumerate(payload):
            if not isinstance(item, dict):
                errors.append(f"Item {index + 1} is not an object")
                continue
            try:
                self.register(dict_to_skill(item, source="custom"))
                count += 1
            except Exception as exc:
                errors.append(str(exc))

        return count, "; ".join(errors) if errors else None

    def match(
        self,
        query: str,
        enabled_names: Optional[list[str]] = None,
        max_skills: int = 3,
        threshold: float = 0.1,
    ) -> list[SkillMatch]:
        enabled_lookup = {name.strip() for name in enabled_names or [] if name.strip()}
        matches: list[SkillMatch] = []

        for skill in self._skills.values():
            if enabled_lookup and skill.name not in enabled_lookup:
                continue
            score = skill.match_score(query)
            if score >= threshold:
                matches.append(SkillMatch(skill=skill, score=score))

        return sorted(matches)[: max(1, max_skills)]

    def build_prompt(
        self,
        query: str,
        enabled_names: Optional[list[str]] = None,
        max_skills: int = 3,
    ) -> tuple[str, list[str]]:
        matches = self.match(query=query, enabled_names=enabled_names, max_skills=max_skills)
        if not matches:
            return "", []

        active_names = [match.skill.name for match in matches]
        body = "\n\n---\n\n".join(match.skill.format_for_prompt(query) for match in matches)
        header = [
            "# Active Skills",
            "",
            "Use these skills as operating playbooks. Follow them only when they fit the user request, and keep the final answer concise and useful.",
            "",
            "Activated skills:",
            *[f"- {name}" for name in active_names],
            "",
            "---",
            "",
        ]
        return "\n".join(header) + body, active_names

    def _load_markdown_skill(self, skill_file: Path) -> SkillDefinition:
        raw = skill_file.read_text(encoding="utf-8")
        frontmatter, body = self._split_frontmatter(raw)
        config_file = skill_file.parent / "config.yaml"
        if config_file.exists():
            extra = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}
            if isinstance(extra, dict):
                frontmatter.update(extra)

        frontmatter["instructions"] = body
        return dict_to_skill(frontmatter, source=skill_file.parent.name)

    @staticmethod
    def _split_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
        match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, flags=re.DOTALL)
        if not match:
            return {}, raw.strip()

        meta = yaml.safe_load(match.group(1)) or {}
        if not isinstance(meta, dict):
            meta = {}
        return meta, match.group(2).strip()
