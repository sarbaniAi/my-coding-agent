"""Skill engine — match user input to skills and expand prompt templates.

Skills are reusable prompt templates that encode expert workflows.
They are defined as YAML files and loaded at startup.

Example skill (skills/code_review.yaml):
    name: code-review
    description: Review code for bugs, security, and best practices
    trigger_patterns:
      - "review"
      - "code review"
      - "check my (code|changes)"
    prompt_template: |
      Review the code changes in this repository. Focus on:
      1. Bugs and logic errors
      2. Security vulnerabilities (OWASP Top 10)
      3. Performance issues
      4. Code style and maintainability
      User request: {user_message}
    tools_required:
      - ReadFile
      - Grep
      - GitOps
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Skill:
    """A reusable agent skill."""

    name: str
    description: str
    trigger_patterns: list[str]
    prompt_template: str
    tools_required: list[str] = field(default_factory=list)
    examples: list[str] = field(default_factory=list)

    def matches(self, text: str) -> bool:
        """Check if user input triggers this skill."""
        for pattern in self.trigger_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False


class SkillEngine:
    """Registry and matcher for agent skills."""

    def __init__(self):
        self._skills: dict[str, Skill] = {}

    def register(self, skill: Skill) -> None:
        """Register a skill."""
        self._skills[skill.name] = skill

    def load_from_directory(self, directory: str | Path) -> int:
        """Load all YAML skill definitions from a directory.

        Returns the number of skills loaded.
        """
        skill_dir = Path(directory)
        if not skill_dir.exists():
            return 0

        count = 0
        for f in skill_dir.glob("*.yaml"):
            try:
                data = yaml.safe_load(f.read_text())
                skill = Skill(
                    name=data["name"],
                    description=data["description"],
                    trigger_patterns=data.get("trigger_patterns", []),
                    prompt_template=data.get("prompt_template", ""),
                    tools_required=data.get("tools_required", []),
                    examples=data.get("examples", []),
                )
                self.register(skill)
                count += 1
            except Exception:
                continue

        return count

    def match(self, user_input: str) -> Skill | None:
        """Find the best matching skill for user input.

        Returns None if no skill matches.
        Uses slash-command matching first (e.g., /review), then pattern matching.
        """
        # Slash command match: /skill-name
        if user_input.startswith("/"):
            cmd = user_input.split()[0][1:]  # Remove leading /
            if cmd in self._skills:
                return self._skills[cmd]

        # Pattern match
        for skill in self._skills.values():
            if skill.matches(user_input):
                return skill

        return None

    def expand(self, skill: Skill, context: dict[str, Any]) -> str:
        """Expand a skill's prompt template with context variables."""
        try:
            return skill.prompt_template.format(**context)
        except KeyError:
            # If template has variables not in context, return as-is with user_message appended
            return f"{skill.prompt_template}\n\nUser request: {context.get('user_message', '')}"

    def list_skills(self) -> list[Skill]:
        """Return all registered skills."""
        return list(self._skills.values())

    def get(self, name: str) -> Skill | None:
        """Get a skill by name."""
        return self._skills.get(name)
