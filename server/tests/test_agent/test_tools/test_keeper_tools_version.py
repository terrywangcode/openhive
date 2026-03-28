"""Tests for Keeper tool version pinning — #17 skill version isolation."""

from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import InstallSkillTool, UpgradeSkillTool


def _scope(project_id: str = "test_proj") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


def _make_skill_dir(tmp_path: Path, skill_name: str, version: str = "1.0.0") -> Path:
    """Create a minimal skill directory that SkillRegistry can parse.

    The skill dir is created under tmp_path (unique per test). We also ensure
    tmp_path.parent / "skills" exists so that InstallSkillTool's skills_root
    existence check passes (skills_root = workspace / project_id / .. / .. / skills
    = tmp_path.parent / "skills" when workspace=tmp_path and project_id="test_proj").
    The rglob mock then returns this skill_dir regardless of actual filesystem layout.
    """
    # Ensure the skills_root exists for skills_root.exists() check in execute()
    (tmp_path.parent / "skills").mkdir(parents=True, exist_ok=True)
    # Place actual skill dir under tmp_path (unique per test)
    skill_dir = tmp_path / skill_name
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {skill_name}\nversion: {version}\ndescription: x\n"
        f"skill_type: handler\n---\n",
        encoding="utf-8",
    )
    return skill_dir


def _make_group_config(proj_dir: Path, group_id: str) -> Path:
    group_dir = proj_dir / "groups" / group_id
    group_dir.mkdir(parents=True)
    config = {
        "group": {"id": group_id, "name": "Test", "type": "internal"},
        "scout": {"role": "assistant"},
        "installed_skills": [],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")
    return group_dir


# ---------------------------------------------------------------------------
# install_skill — version pinning
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_install_skill_pins_version(tmp_path):
    """install_skill stores version dict entry when skill has a version in SKILL.md."""
    scope = _scope()
    proj_dir = tmp_path / "test_proj"
    group_dir = _make_group_config(proj_dir, "oc_g1")

    # Create skill directory under tmp_path (returned by mock rglob)
    skill_dir = _make_skill_dir(tmp_path, "intent-classifier", "1.2.0")

    tool = InstallSkillTool(scope=scope, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        with patch.object(Path, "rglob", return_value=[skill_dir]):
            result = await tool.execute(
                group_id="oc_g1",
                skill_name="intent-classifier",
            )

    updated = yaml.safe_load((group_dir / "config.yaml").read_text())
    skill_entry = updated["installed_skills"][0]
    assert isinstance(skill_entry, dict)
    assert skill_entry["name"] == "intent-classifier"
    assert skill_entry["version"] == "1.2.0"
    assert "installed" in result.lower() or "intent" in result


@pytest.mark.asyncio
async def test_install_skill_respects_explicit_version(tmp_path):
    """install_skill stores the explicitly requested version."""
    scope = _scope()
    proj_dir = tmp_path / "test_proj"
    group_dir = _make_group_config(proj_dir, "oc_g1")

    skill_dir = _make_skill_dir(tmp_path, "intent-classifier", "1.0.0")

    tool = InstallSkillTool(scope=scope, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        with patch.object(Path, "rglob", return_value=[skill_dir]):
            await tool.execute(
                group_id="oc_g1",
                skill_name="intent-classifier",
                version="1.0.0",
            )

    updated = yaml.safe_load((group_dir / "config.yaml").read_text())
    skill_entry = updated["installed_skills"][0]
    assert skill_entry["version"] == "1.0.0"


# ---------------------------------------------------------------------------
# upgrade_skill — updates version in config.yaml
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_upgrade_skill_updates_version(tmp_path):
    """upgrade_skill changes the pinned version in config.yaml."""
    scope = _scope()
    proj_dir = tmp_path / "test_proj"
    group_dir = proj_dir / "groups" / "oc_g1"
    group_dir.mkdir(parents=True)
    config = {
        "group": {"id": "oc_g1"},
        "scout": {"role": "assistant"},
        "installed_skills": [{"name": "intent-classifier", "version": "1.0.0"}],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")

    tool = UpgradeSkillTool(scope=scope, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        result = await tool.execute(
            group_id="oc_g1",
            skill_name="intent-classifier",
            target_version="2.0.0",
        )

    updated = yaml.safe_load((group_dir / "config.yaml").read_text())
    skill_entry = updated["installed_skills"][0]
    assert skill_entry["version"] == "2.0.0"
    assert "2.0.0" in result


@pytest.mark.asyncio
async def test_upgrade_skill_not_installed_returns_error(tmp_path):
    """upgrade_skill returns an error message when skill is not installed."""
    scope = _scope()
    proj_dir = tmp_path / "test_proj"
    group_dir = proj_dir / "groups" / "oc_g1"
    group_dir.mkdir(parents=True)
    config = {
        "group": {"id": "oc_g1"},
        "installed_skills": [],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")

    tool = UpgradeSkillTool(scope=scope, workspace=tmp_path)
    result = await tool.execute(
        group_id="oc_g1",
        skill_name="nonexistent-skill",
        target_version="2.0.0",
    )
    assert "not installed" in result.lower() or "not found" in result.lower()


@pytest.mark.asyncio
async def test_upgrade_skill_missing_group(tmp_path):
    """upgrade_skill returns an error when the group config doesn't exist."""
    scope = _scope()
    tool = UpgradeSkillTool(scope=scope, workspace=tmp_path)
    result = await tool.execute(
        group_id="nonexistent-group",
        skill_name="intent-classifier",
        target_version="2.0.0",
    )
    assert "not found" in result.lower() or "create" in result.lower()
