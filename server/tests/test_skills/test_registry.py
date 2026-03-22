"""Tests for SkillRegistry — loading SKILL.md and metadata parsing."""

from pathlib import Path

import pytest
import yaml

from hive.errors import NotFoundError, SkillError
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
    assert "skill-a" in skills
    assert "skill-b" in skills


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
    assert "bad-skill" not in skills


def test_load_all_skips_skill_without_frontmatter(tmp_path):
    skill_dir = tmp_path / "no-frontmatter"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Just a header\nNo YAML here.", encoding="utf-8")
    (skill_dir / "scripts" / "run.py").write_text("", encoding="utf-8")
    registry = SkillRegistry(skills_root=tmp_path)
    registry.load_all()
    assert "no-frontmatter" not in registry._cache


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


def test_list_names_triggers_scan(tmp_path):
    _make_skill(tmp_path, "skill-x")
    _make_skill(tmp_path, "skill-y")
    registry = SkillRegistry(skills_root=tmp_path)
    names = registry.list_names()
    assert "skill-x" in names
    assert "skill-y" in names
