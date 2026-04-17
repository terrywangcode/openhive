"""Tests for SkillRegistry version-aware loading — #17 skill version isolation."""

from pathlib import Path

import pytest

from hive.errors import NotFoundError
from hive.skills.registry import SkillRegistry, SkillSearchLayer


def _make_skill(root: Path, name: str, version: str = "1.0.0") -> Path:
    """Create a minimal skill directory with a specific version in SKILL.md."""
    skill_dir = root / name
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\nversion: {version}\ndescription: Test skill\n"
        f"skill_type: handler\ncompatible_group_types:\n  - internal\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')", encoding="utf-8")
    return skill_dir


def _make_skill_versioned(root: Path, name: str, dir_suffix: str, version: str) -> Path:
    """Create a versioned skill in a subdirectory (for multi-version co-existence)."""
    skill_dir = root / f"{name}-{dir_suffix}"
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\nversion: {version}\ndescription: Test skill v{version}\n"
        f"skill_type: handler\ncompatible_group_types:\n  - internal\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')", encoding="utf-8")
    return skill_dir


def _make_skill_versioned_with_roles(
    root: Path,
    name: str,
    dir_suffix: str,
    version: str,
    compatible_roles: list[str],
) -> Path:
    skill_dir = root / f"{name}-{dir_suffix}"
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    role_lines = "".join(f"  - {role}\n" for role in compatible_roles)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\nversion: {version}\ndescription: Test skill v{version}\n"
        f"skill_type: handler\ncompatible_agent_roles:\n{role_lines}---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')", encoding="utf-8")
    return skill_dir


# ---------------------------------------------------------------------------
# load_all returns (name, version, provenance) keyed dict
# ---------------------------------------------------------------------------


def test_load_all_uses_version_key(tmp_path):
    """load_all() keys results by (name, version, provenance) tuple."""
    _make_skill(tmp_path, "my-skill", version="1.0.0")
    registry = SkillRegistry(skills_root=tmp_path)
    skills = registry.load_all()
    assert ("my-skill", "1.0.0", "builtin") in skills


def test_load_all_multi_version_coexistence(tmp_path):
    """Two directories with the same skill name but different versions both load."""
    _make_skill_versioned(tmp_path, "my-skill", "v1", "1.0.0")
    _make_skill_versioned(tmp_path, "my-skill", "v2", "2.0.0")
    registry = SkillRegistry(skills_root=tmp_path)
    registry.load_all()
    assert ("my-skill", "1.0.0", "builtin") in registry._cache
    assert ("my-skill", "2.0.0", "builtin") in registry._cache


# ---------------------------------------------------------------------------
# get() with version parameter
# ---------------------------------------------------------------------------


def test_get_with_exact_version(tmp_path):
    """get(name, version='x.y.z') returns the skill at that exact version."""
    _make_skill(tmp_path, "my-skill", version="1.2.3")
    registry = SkillRegistry(skills_root=tmp_path)
    meta = registry.get("my-skill", version="1.2.3")
    assert meta.version == "1.2.3"
    assert meta.name == "my-skill"


def test_get_wrong_version_raises_not_found(tmp_path):
    """get(name, version=X) raises NotFoundError when version does not exist."""
    _make_skill(tmp_path, "my-skill", version="1.0.0")
    registry = SkillRegistry(skills_root=tmp_path)
    with pytest.raises(NotFoundError):
        registry.get("my-skill", version="9.9.9")


def test_get_latest_resolves_highest_semver(tmp_path):
    """get(name, 'latest') returns the skill with the highest semver."""
    _make_skill_versioned(tmp_path, "multi-skill", "v1", "1.0.0")
    _make_skill_versioned(tmp_path, "multi-skill", "v2", "2.0.0")
    _make_skill_versioned(tmp_path, "multi-skill", "v3", "1.5.0")
    registry = SkillRegistry(skills_root=tmp_path)
    registry.load_all()
    meta = registry.get("multi-skill", version="latest")
    assert meta.version == "2.0.0"


def test_get_default_version_is_latest(tmp_path):
    """get(name) with no version kwarg resolves to latest."""
    _make_skill_versioned(tmp_path, "skill-x", "v1", "1.0.0")
    _make_skill_versioned(tmp_path, "skill-x", "v2", "3.0.0")
    registry = SkillRegistry(skills_root=tmp_path)
    registry.load_all()
    meta = registry.get("skill-x")
    assert meta.version == "3.0.0"


# ---------------------------------------------------------------------------
# list_names returns unique names (no version duplicates)
# ---------------------------------------------------------------------------


def test_list_names_deduplicates_versions(tmp_path):
    """list_names() returns each skill name once, even when multi-versioned."""
    _make_skill_versioned(tmp_path, "shared-skill", "v1", "1.0.0")
    _make_skill_versioned(tmp_path, "shared-skill", "v2", "2.0.0")
    _make_skill(tmp_path, "other-skill")
    registry = SkillRegistry(skills_root=tmp_path)
    names = registry.list_names()
    assert names.count("shared-skill") == 1
    assert "other-skill" in names


def test_get_can_resolve_project_local_skill_by_provenance(tmp_path):
    builtin_root = tmp_path / "builtin"
    project_root = tmp_path / "project" / "skills" / "promoted"
    _make_skill_versioned(builtin_root, "shared-skill", "builtin", "1.0.0")
    _make_skill_versioned(project_root, "shared-skill", "local", "1.0.0")

    registry = SkillRegistry(
        search_layers=(
            SkillSearchLayer(root=project_root, provenance="project-local"),
            SkillSearchLayer(root=builtin_root, provenance="builtin"),
        )
    )

    assert registry.get("shared-skill", version="1.0.0", provenance="builtin").provenance == "builtin"
    assert registry.get("shared-skill", version="1.0.0", provenance="project-local").provenance == "project-local"


def test_get_for_agent_role_prefers_compatible_candidate(tmp_path):
    builtin_root = tmp_path / "skills"
    project_root = tmp_path / "project" / "skills" / "promoted"
    _make_skill_versioned_with_roles(builtin_root, "shared-skill", "builtin", "1.0.0", ["keeper"])
    _make_skill_versioned_with_roles(project_root, "shared-skill", "local", "2.0.0", ["scout"])

    registry = SkillRegistry.for_project(tmp_path / "project", builtin_root=builtin_root)

    meta = registry.get_for_agent_role("shared-skill", agent_role="keeper")

    assert meta.version == "1.0.0"
    assert meta.provenance == "builtin"


def test_get_prefers_project_local_layer_when_versions_match(tmp_path):
    builtin_root = tmp_path / "builtin"
    project_root = tmp_path / "project" / "skills" / "promoted"
    _make_skill_versioned(builtin_root, "shared-skill", "builtin", "1.0.0")
    _make_skill_versioned(project_root, "shared-skill", "local", "1.0.0")

    registry = SkillRegistry(
        search_layers=(
            SkillSearchLayer(root=project_root, provenance="project-local"),
            SkillSearchLayer(root=builtin_root, provenance="builtin"),
        )
    )

    meta = registry.get("shared-skill", version="1.0.0")
    assert meta.provenance == "project-local"
