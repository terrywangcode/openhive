"""Tests for Keeper tool version pinning — #17 skill version isolation."""

from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import InstallSkillTool, RemoveSkillTool, UpgradeSkillTool
from hive.skills.registry import SkillRegistry


def _scope(project_id: str = "test_proj") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


def _target_agent_id(group_id: str, project_id: str = "test_proj") -> str:
    return f"scout:{project_id}:{group_id}"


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
        f"---\nname: {skill_name}\nversion: {version}\ndescription: x\nskill_type: handler\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")
    return skill_dir


def _make_group_config(proj_dir: Path, group_id: str) -> Path:
    proj_dir.mkdir(parents=True, exist_ok=True)
    (proj_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": proj_dir.name}}, sort_keys=False),
        encoding="utf-8",
    )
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
    _make_skill_dir(tmp_path, "intent-classifier", "1.2.0")

    tool = InstallSkillTool(scope=scope, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        with patch(
            "hive.agent.tools.keeper_tools.SkillRegistry.for_project",
            return_value=SkillRegistry(skills_root=tmp_path),
        ):
            result = await tool.execute(
                group_id="oc_g1",
                target_agent_id=_target_agent_id("oc_g1"),
                skill_name="intent-classifier",
                actor_role="admin",
            )

    updated = yaml.safe_load((group_dir / "config.yaml").read_text())
    skill_entry = updated["installed_skills"][0]
    assert isinstance(skill_entry, dict)
    assert skill_entry["name"] == "intent-classifier"
    assert skill_entry["template_name"] == "intent-classifier"
    assert skill_entry["version"] == "1.2.0"
    assert skill_entry["source"] == "builtin"
    assert skill_entry["local_path"].startswith("agents/scout__test_proj__oc_g1/skills/intent-classifier")
    assert "installed" in result.lower() or "intent" in result


@pytest.mark.asyncio
async def test_install_skill_respects_explicit_version(tmp_path):
    """install_skill stores the explicitly requested version."""
    scope = _scope()
    proj_dir = tmp_path / "test_proj"
    group_dir = _make_group_config(proj_dir, "oc_g1")

    _make_skill_dir(tmp_path, "intent-classifier", "1.0.0")

    tool = InstallSkillTool(scope=scope, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        with patch(
            "hive.agent.tools.keeper_tools.SkillRegistry.for_project",
            return_value=SkillRegistry(skills_root=tmp_path),
        ):
            await tool.execute(
                group_id="oc_g1",
                target_agent_id=_target_agent_id("oc_g1"),
                skill_name="intent-classifier",
                version="1.0.0",
                actor_role="admin",
            )

    updated = yaml.safe_load((group_dir / "config.yaml").read_text())
    skill_entry = updated["installed_skills"][0]
    assert skill_entry["version"] == "1.0.0"
    assert skill_entry["source"] == "builtin"


@pytest.mark.asyncio
async def test_install_skill_can_pin_project_local_promoted_skill(tmp_path):
    scope = _scope()
    proj_dir = tmp_path / "test_proj"
    group_dir = _make_group_config(proj_dir, "oc_g1")
    promoted_dir = proj_dir / "skills" / "promoted" / "intent-classifier"
    (promoted_dir / "scripts").mkdir(parents=True)
    (promoted_dir / "SKILL.md").write_text(
        "---\nname: intent-classifier\nversion: 3.0.0\ndescription: local\nskill_type: handler\n---\n",
        encoding="utf-8",
    )
    (promoted_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    tool = InstallSkillTool(scope=scope, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        await tool.execute(
            group_id="oc_g1",
            target_agent_id=_target_agent_id("oc_g1"),
            skill_name="intent-classifier",
            source="project-local",
            actor_role="admin",
        )

    updated = yaml.safe_load((group_dir / "config.yaml").read_text())
    skill_entry = updated["installed_skills"][0]
    assert skill_entry["version"] == "3.0.0"
    assert skill_entry["source"] == "project-local"
    assert skill_entry["template_name"] == "intent-classifier"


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
        "installed_skills": [{"name": "intent-classifier", "version": "1.0.0", "source": "project-local"}],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")
    promoted_dir = proj_dir / "skills" / "promoted" / "intent-classifier"
    (promoted_dir / "scripts").mkdir(parents=True)
    (promoted_dir / "SKILL.md").write_text(
        "---\nname: intent-classifier\nversion: 2.0.0\ndescription: upgraded\nskill_type: handler\n"
        "compatible_agent_roles:\n  - scout\n---\n",
        encoding="utf-8",
    )
    (promoted_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    tool = UpgradeSkillTool(scope=scope, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        result = await tool.execute(
            group_id="oc_g1",
            target_agent_id=_target_agent_id("oc_g1"),
            skill_name="intent-classifier",
            target_version="2.0.0",
            actor_role="admin",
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
        target_agent_id=_target_agent_id("oc_g1"),
        skill_name="nonexistent-skill",
        target_version="2.0.0",
        actor_role="admin",
    )
    assert "not installed" in result.lower() or "not found" in result.lower()


@pytest.mark.asyncio
async def test_upgrade_skill_missing_group(tmp_path):
    """upgrade_skill returns an error when the group config doesn't exist."""
    scope = _scope()
    tool = UpgradeSkillTool(scope=scope, workspace=tmp_path)
    result = await tool.execute(
        group_id="nonexistent-group",
        target_agent_id=_target_agent_id("nonexistent-group"),
        skill_name="intent-classifier",
        target_version="2.0.0",
        actor_role="admin",
    )
    assert "not found" in result.lower() or "create" in result.lower()


@pytest.mark.asyncio
async def test_remove_skill_deletes_assignment(tmp_path):
    scope = _scope()
    proj_dir = tmp_path / "test_proj"
    group_dir = proj_dir / "groups" / "oc_g1"
    group_dir.mkdir(parents=True)
    config = {
        "group": {"id": "oc_g1"},
        "scout": {"role": "assistant"},
        "installed_skills": [
            {"name": "intent-classifier", "version": "1.0.0"},
            {"name": "feedback-detector", "version": "1.1.0"},
        ],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")

    tool = RemoveSkillTool(scope=scope, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        result = await tool.execute(
            group_id="oc_g1",
            target_agent_id=_target_agent_id("oc_g1"),
            skill_name="intent-classifier",
            actor_role="admin",
        )

    updated = yaml.safe_load((group_dir / "config.yaml").read_text())
    assert updated["installed_skills"] == [{"name": "feedback-detector", "version": "1.1.0"}]
    assert "removed" in result.lower()
