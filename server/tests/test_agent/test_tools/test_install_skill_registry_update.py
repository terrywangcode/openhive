"""Tests for InstallSkillTool SCOUTS_REGISTRY.md update path and config_overrides."""

from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import InstallSkillTool
from hive.skills.registry import SkillRegistry


def _scope() -> AgentScope:
    return AgentScope(project_id="test_proj", agent_id="keeper:test_proj")


def _target_agent_id(group_id: str) -> str:
    return f"scout:test_proj:{group_id}"


def _make_workspace(tmp_path: Path):
    """Return (workspace, skills_root) where workspace/.. / skills = skills_root."""
    workspace = tmp_path / "projects"
    workspace.mkdir(parents=True)
    skills_root = tmp_path / "skills"
    skills_root.mkdir(parents=True)
    return workspace, skills_root


def _write_project_config(project_dir: Path) -> None:
    (project_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": project_dir.name}}, sort_keys=False),
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_install_skill_updates_registry_skill_list(tmp_path):
    """When registry already lists the Scout, installed_skills line is updated."""
    workspace, skills_root = _make_workspace(tmp_path)
    scope = _scope()

    group_dir = workspace / "test_proj" / "groups" / "oc_g1"
    group_dir.mkdir(parents=True)
    _write_project_config(workspace / "test_proj")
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
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: data-query-basic\nversion: 1.0.0\ndescription: x\nskill_type: handler\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    tool = InstallSkillTool(scope=scope, workspace=workspace)

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        with patch(
            "hive.agent.tools.keeper_tools.SkillRegistry.for_project",
            return_value=SkillRegistry(skills_root=skills_root),
        ):
            await tool.execute(
                group_id="oc_g1",
                target_agent_id=_target_agent_id("oc_g1"),
                skill_name="data-query-basic",
                actor_role="admin",
            )

    content = registry.read_text(encoding="utf-8")
    assert "data-query-basic" in content


@pytest.mark.asyncio
async def test_install_skill_with_config_overrides_stores_dict(tmp_path):
    workspace, skills_root = _make_workspace(tmp_path)
    scope = _scope()

    group_dir = workspace / "test_proj" / "groups" / "oc_g2"
    group_dir.mkdir(parents=True)
    _write_project_config(workspace / "test_proj")
    group_config = {
        "group": {"id": "oc_g2"},
        "scout": {"role": "x"},
        "installed_skills": [],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(group_config), encoding="utf-8")

    # Create skill
    skill_dir = skills_root / "intent-classifier"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: intent-classifier\nversion: 1.0.0\ndescription: x\nskill_type: handler\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    tool = InstallSkillTool(scope=scope, workspace=workspace)

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        with patch(
            "hive.agent.tools.keeper_tools.SkillRegistry.for_project",
            return_value=SkillRegistry(skills_root=skills_root),
        ):
            await tool.execute(
                group_id="oc_g2",
                target_agent_id=_target_agent_id("oc_g2"),
                skill_name="intent-classifier",
                config_overrides={"llm_model": "claude-haiku-4-5-20251001"},
                actor_role="admin",
            )

    config = yaml.safe_load((group_dir / "config.yaml").read_text())
    installed = config["installed_skills"]
    assert any(
        isinstance(s, dict)
        and s["name"] == "intent-classifier"
        and s["source"] == "builtin"
        and s["template_name"] == "intent-classifier"
        and s["local_path"].startswith("agents/scout__test_proj__oc_g2/skills/intent-classifier")
        and s["config"]["llm_model"] == "claude-haiku-4-5-20251001"
        for s in installed
    )
