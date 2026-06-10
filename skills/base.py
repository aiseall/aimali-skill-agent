import re
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class SkillDefinition:
    name: str
    description: str
    instructions: str
    triggers: list[str] = field(default_factory=list)
    priority: int = 0
    category: str = "general"
    allowed_tools: Optional[list[str]] = None
    source: str = "built-in"

    def __post_init__(self) -> None:
        self.triggers = [str(item).strip().lower() for item in self.triggers if str(item).strip()]
        if self.allowed_tools is not None:
            self.allowed_tools = [str(item).strip() for item in self.allowed_tools if str(item).strip()]

    def match_score(self, query: str) -> float:
        if not self.triggers:
            return 0.0

        query_lower = query.lower()
        matched = 0
        for trigger in self.triggers:
            pattern = re.escape(trigger).replace(r"\*", ".*")
            if re.search(pattern, query_lower, flags=re.IGNORECASE):
                matched += 1

        if matched == 0:
            return 0.0

        trigger_factor = min(1.0, matched / max(len(self.triggers), 1))
        priority_bonus = min(max(self.priority, 0), 10) / 50
        return min(1.0, 0.45 + trigger_factor * 0.45 + priority_bonus)

    def matched_triggers(self, query: str) -> list[str]:
        query_lower = query.lower()
        matches: list[str] = []
        for trigger in self.triggers:
            pattern = re.escape(trigger).replace(r"\*", ".*")
            if re.search(pattern, query_lower, flags=re.IGNORECASE):
                matches.append(trigger)
        return matches

    def format_for_prompt(self, query: str) -> str:
        parts = [
            f"## Skill: {self.name}",
            f"Description: {self.description}",
            f"Category: {self.category}",
            f"Source: {self.source}",
        ]

        triggers = self.matched_triggers(query)
        if triggers:
            parts.append(f"Matched triggers: {', '.join(triggers)}")

        if self.allowed_tools:
            parts.append(f"Allowed tools hint: {', '.join(self.allowed_tools)}")

        parts.extend(["", self.instructions.strip()])
        return "\n".join(parts).strip()


@dataclass(order=True)
class SkillMatch:
    sort_key: tuple[float, int] = field(init=False, repr=False)
    skill: SkillDefinition
    score: float

    def __post_init__(self) -> None:
        self.sort_key = (-self.score, -self.skill.priority)


def dict_to_skill(config: dict[str, Any], source: str) -> SkillDefinition:
    name = str(config.get("name", "")).strip()
    if not name:
        raise ValueError("Skill must include a non-empty name")

    instructions = str(config.get("instructions") or config.get("content") or "").strip()
    if not instructions:
        raise ValueError(f"Skill '{name}' must include instructions")

    triggers = config.get("triggers") or []
    if isinstance(triggers, str):
        triggers = [triggers]
    if not isinstance(triggers, list):
        raise ValueError(f"Skill '{name}' triggers must be a string or list")

    allowed_tools = config.get("allowed_tools")
    if isinstance(allowed_tools, str):
        allowed_tools = [allowed_tools]

    return SkillDefinition(
        name=name,
        description=str(config.get("description", "")).strip(),
        instructions=instructions,
        triggers=triggers,
        priority=int(config.get("priority", 0) or 0),
        category=str(config.get("category", "general")).strip() or "general",
        allowed_tools=allowed_tools,
        source=source,
    )
