"""Tests for InstallSkillTool SCOUTS_REGISTRY.md update path and config_overrides."""

from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import InstallSkillTool


def _scope() -> AgentScope:
    return AgentScope(project_id="test_proj", agent_id="keeper:test_proj")


def _make_workspace(tmp_path: Path):
    """Return (workspace, skills_root) where workspace/.. / skills = skills_root."""
    workspace = tmp_path / "projects"
    workspace.mkdir(parents=True)
    skills_root = tmp_path / "skills"
    skills_root.mkdir(parents=True)
    return workspace, skills_root


@pytest.mark.asyncio
async def test_install_skill_updates_registry_skill_list(tmp_path):
    """When registry already lists the Scout, installed_skills line is updated."""
    workspace, skills_root = _make_workspace(tmp_path)
    scope = _scope()

    group_dir = workspace / "test_proj" / "groups" / "oc_g1"
    group_dir.mkdir(parents=True)
    group_config = {
        "group": {"id": "oc_g1", "name": "Inner", "type": "internal"},
        "scout": {"role": "assistant"},
        "installed_skills": [],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(group_config), encoding="utf-8")

    # Registry already has an entry for this Scout
    proj_dir = workspace / "test_proj"
    registry = proj_dir / "SCOUTS_REGISTRY.md"
    registry.write_text(
        "# Scout Registry\n\n"
        "### Scout: Inner\n"
        "- agent_id: scout:test_proj:oc_g1\n"
        "- group_id: oc_g1\n"
        "- installed_skills: (none)\n",
        encoding="utf-8",
    )

    # Create skill in skills_root so rglob finds it
    skill_dir = skills_root / "data-query-basic"
    skill_dir.mkdir()

    tool = InstallSkillTool(scope=scope, workspace=workspace)

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        await tool.execute(group_id="oc_g1", skill_name="data-query-basic")

    content = registry.read_text(encoding="utf-8")
    assert "data-query-basic" in content


@pytest.mark.asyncio
async def test_install_skill_with_config_overrides_stores_dict(tmp_path):
    workspace, skills_root = _make_workspace(tmp_path)
    scope = _scope()

    group_dir = workspace / "test_proj" / "groups" / "oc_g2"
    group_dir.mkdir(parents=True)
    group_config = {
        "group": {"id": "oc_g2"},
        "scout": {"role": "x"},
        "installed_skills": [],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(group_config), encoding="utf-8")

    # Create skill
    (skills_root / "intent-classifier").mkdir()

    tool = InstallSkillTool(scope=scope, workspace=workspace)

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        await tool.execute(
            group_id="oc_g2",
            skill_name="intent-classifier",
            config_overrides={"llm_model": "claude-haiku-4-5-20251001"},
        )

    config = yaml.safe_load((group_dir / "config.yaml").read_text())
    installed = config["installed_skills"]
    assert any(
        isinstance(s, dict)
        and s["name"] == "intent-classifier"
        and s["config"]["llm_model"] == "claude-haiku-4-5-20251001"
        for s in installed
    )
