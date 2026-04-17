"""Tests for SkillRegistry — loading SKILL.md and metadata parsing."""

from pathlib import Path

import pytest

from hive.errors import NotFoundError
from hive.skills.registry import SkillRegistry


def _make_skill(root: Path, name: str, skill_type: str = "handler") -> Path:
    """Create a minimal skill directory with SKILL.md + scripts/run.py."""
    skill_dir = root / name
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\nversion: 1.0.0\ndescription: Test skill\n"
        f"skill_type: {skill_type}\ncompatible_group_types:\n  - internal\n  - client\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')", encoding="utf-8")
    return skill_dir


# ---------------------------------------------------------------------------
# load_all
# ---------------------------------------------------------------------------


def test_load_all_discovers_skills(tmp_path):
    _make_skill(tmp_path, "skill-a")
    _make_skill(tmp_path, "skill-b", skill_type="classifier")
    registry = SkillRegistry(skills_root=tmp_path)
    skills = registry.load_all()
    assert ("skill-a", "1.0.0", "builtin") in skills
    assert ("skill-b", "1.0.0", "builtin") in skills


def test_load_all_returns_empty_for_missing_root(tmp_path):
    registry = SkillRegistry(skills_root=tmp_path / "nonexistent")
    assert registry.load_all() == {}


def test_load_all_skips_skill_with_missing_script(tmp_path):
    skill_dir = tmp_path / "bad-skill"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        "---\nname: bad-skill\nversion: 1.0.0\ndescription: x\nskill_type: handler\n---\n",
        encoding="utf-8",
    )
    # no scripts/run.py
    registry = SkillRegistry(skills_root=tmp_path)
    skills = registry.load_all()
    assert not any(key[0] == "bad-skill" for key in skills)


def test_load_all_skips_skill_without_frontmatter(tmp_path):
    skill_dir = tmp_path / "no-frontmatter"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Just a header\nNo YAML here.", encoding="utf-8")
    (skill_dir / "scripts" / "run.py").write_text("", encoding="utf-8")
    registry = SkillRegistry(skills_root=tmp_path)
    registry.load_all()
    assert not any(key[0] == "no-frontmatter" for key in registry._cache)


# ---------------------------------------------------------------------------
# get
# ---------------------------------------------------------------------------


def test_get_returns_skill_meta(tmp_path):
    _make_skill(tmp_path, "my-skill")
    registry = SkillRegistry(skills_root=tmp_path)
    meta = registry.get("my-skill")
    assert meta.name == "my-skill"
    assert meta.script_path.name == "run.py"
    assert meta.skill_type == "handler"


def test_get_raises_not_found_for_unknown_skill(tmp_path):
    registry = SkillRegistry(skills_root=tmp_path)
    with pytest.raises(NotFoundError):
        registry.get("does-not-exist")


def test_get_caches_result(tmp_path):
    _make_skill(tmp_path, "cached-skill")
    registry = SkillRegistry(skills_root=tmp_path)
    m1 = registry.get("cached-skill")
    m2 = registry.get("cached-skill")
    assert m1 is m2


# ---------------------------------------------------------------------------
# Metadata parsing
# ---------------------------------------------------------------------------


def test_parses_config_schema(tmp_path):
    skill_dir = tmp_path / "schema-skill"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: schema-skill\nversion: 2.0.0\ndescription: x\n"
        "skill_type: classifier\nconfig_schema:\n  model:\n    type: string\n    default: haiku\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("", encoding="utf-8")
    registry = SkillRegistry(skills_root=tmp_path)
    meta = registry.get("schema-skill")
    assert meta.config_schema["model"]["default"] == "haiku"


def test_parses_compatible_group_types(tmp_path):
    skill_dir = tmp_path / "typed-skill"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: typed-skill\nversion: 1.0.0\ndescription: x\n"
        "skill_type: handler\ncompatible_group_types:\n  - internal\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("", encoding="utf-8")
    registry = SkillRegistry(skills_root=tmp_path)
    meta = registry.get("typed-skill")
    assert meta.compatible_group_types == ["internal"]


def test_parses_compatible_agent_roles(tmp_path):
    skill_dir = tmp_path / "keeper-skill"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: keeper-skill\nversion: 1.0.0\ndescription: x\n"
        "skill_type: handler\ncompatible_agent_roles:\n  - keeper\n  - scout\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("", encoding="utf-8")
    registry = SkillRegistry(skills_root=tmp_path)
    meta = registry.get("keeper-skill")
    assert meta.compatible_agent_roles == ["keeper", "scout"]
    assert meta.supports_agent_role("keeper") is True


def test_compatible_agent_roles_default_to_scout(tmp_path):
    _make_skill(tmp_path, "default-role-skill")
    registry = SkillRegistry(skills_root=tmp_path)
    meta = registry.get("default-role-skill")
    assert meta.compatible_agent_roles == ["scout"]


def test_parses_rich_runtime_metadata(tmp_path):
    skill_dir = tmp_path / "rich-skill"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: rich-skill\n"
        "metadata_version: 2\n"
        "version: 1.2.3\n"
        "description: x\n"
        "skill_type: pipeline\n"
        "pipeline_stage: report\n"
        "required_credentials:\n"
        "  - FEISHU_APP_ID\n"
        "  - FEISHU_APP_SECRET\n"
        "required_tools:\n"
        "  - keeper_proxy\n"
        "timeout_seconds: 75\n"
        "safe_for_parallel: true\n"
        "estimated_cost: high\n"
        "preferred_model: claude-haiku-4-5-20251001\n"
        "produces_artifacts: true\n"
        "artifact_types:\n"
        "  - report_markdown\n"
        "capabilities:\n"
        "  - reporting\n"
        "  - feishu_delivery\n"
        "provenance: builtin\n"
        "---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("", encoding="utf-8")

    registry = SkillRegistry(skills_root=tmp_path)
    meta = registry.get("rich-skill")

    assert meta.metadata_version == 2
    assert meta.pipeline_stage == "report"
    assert meta.required_credentials == ["FEISHU_APP_ID", "FEISHU_APP_SECRET"]
    assert meta.required_tools == ["keeper_proxy"]
    assert meta.timeout_seconds == 75
    assert meta.safe_for_parallel is True
    assert meta.estimated_cost == "high"
    assert meta.preferred_model == "claude-haiku-4-5-20251001"
    assert meta.produces_artifacts is True
    assert meta.artifact_types == ["report_markdown"]
    assert meta.capabilities == ["reporting", "feishu_delivery"]
    assert meta.provenance == "builtin"


def test_load_all_skips_skill_with_invalid_rich_metadata(tmp_path):
    skill_dir = tmp_path / "bad-metadata"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: bad-metadata\n"
        "version: 1.0.0\n"
        "description: x\n"
        "skill_type: handler\n"
        "required_credentials: 123\n"
        "---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("", encoding="utf-8")

    registry = SkillRegistry(skills_root=tmp_path)

    assert registry.load_all() == {}


def test_list_names_triggers_scan(tmp_path):
    _make_skill(tmp_path, "skill-x")
    _make_skill(tmp_path, "skill-y")
    registry = SkillRegistry(skills_root=tmp_path)
    names = registry.list_names()
    assert "skill-x" in names
    assert "skill-y" in names


def test_get_usage_hint_reads_bounded_skill_body_on_demand(tmp_path):
    skill_dir = tmp_path / "guided-skill"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: guided-skill\n"
        "version: 1.0.0\n"
        "description: x\n"
        "skill_type: handler\n"
        "---\n"
        "# guided-skill\n\n"
        "Ask for the affected order number first.\n"
        "- Confirm the user's target environment.\n"
        "- Summarize the next action before execution.\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("", encoding="utf-8")

    registry = SkillRegistry(skills_root=tmp_path)

    hint = registry.get_usage_hint("guided-skill")

    assert "Ask for the affected order number first." in hint.text
    assert "Summarize the next action before execution." in hint.text
    assert hint.truncated is False


def test_get_usage_hint_truncates_large_skill_body(tmp_path):
    skill_dir = tmp_path / "large-skill"
    (skill_dir / "scripts").mkdir(parents=True)
    body = "\n".join(f"- step {index}: collect detailed context before acting" for index in range(1, 12))
    (skill_dir / "SKILL.md").write_text(
        "---\nname: large-skill\nversion: 1.0.0\ndescription: x\nskill_type: handler\n---\n"
        f"{body}\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("", encoding="utf-8")

    registry = SkillRegistry(skills_root=tmp_path)

    hint = registry.get_usage_hint("large-skill", max_lines=3, max_chars=80)

    assert hint.truncated is True
    assert hint.text.endswith("…")
    assert "step 1" in hint.text
