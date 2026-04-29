"""Unit tests for the skill engine."""

import pytest

from devagent.skills.engine import Skill, SkillEngine


@pytest.fixture
def engine():
    e = SkillEngine()
    e.register(Skill(
        name="review",
        description="Code review",
        trigger_patterns=["review", "code review", "check my code"],
        prompt_template="Review the code. User: {user_message}",
        tools_required=["ReadFile", "Grep"],
    ))
    e.register(Skill(
        name="debug",
        description="Debug issues",
        trigger_patterns=["debug", "fix the error"],
        prompt_template="Debug: {user_message}",
    ))
    return e


class TestSkillEngine:
    def test_slash_command_match(self, engine):
        skill = engine.match("/review")
        assert skill is not None
        assert skill.name == "review"

    def test_pattern_match(self, engine):
        skill = engine.match("please review my code")
        assert skill is not None
        assert skill.name == "review"

    def test_no_match(self, engine):
        skill = engine.match("deploy to production")
        assert skill is None

    def test_expand_template(self, engine):
        skill = engine.get("review")
        result = engine.expand(skill, {"user_message": "check the auth module"})
        assert "check the auth module" in result

    def test_list_skills(self, engine):
        skills = engine.list_skills()
        assert len(skills) == 2
        names = {s.name for s in skills}
        assert "review" in names
        assert "debug" in names

    def test_load_from_directory(self, tmp_path):
        # Create a skill YAML file
        skill_yaml = tmp_path / "test_skill.yaml"
        skill_yaml.write_text("""
name: test
description: A test skill
trigger_patterns:
  - "test"
prompt_template: "Test: {user_message}"
tools_required:
  - Bash
""")
        engine = SkillEngine()
        count = engine.load_from_directory(tmp_path)
        assert count == 1
        assert engine.get("test") is not None
