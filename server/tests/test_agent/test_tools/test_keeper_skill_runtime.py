"""Tests for Keeper-installed skill assignment and execution support."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

from hive.agent.providers.base import ToolCall
from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import (
    InstallKeeperSkillTool,
    RemoveKeeperSkillTool,
    RunKeeperSkillTool,
    UpgradeKeeperSkillTool,
)
from hive.agent.tools.registry import ToolRegistry


def _scope(project_id: str = "test_proj") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


def _write_project_config(project_root: Path) -> None:
    (project_root / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": project_root.name, "name": "Test Project"},
                "keeper_identity": {"name": "Keeper"},
            }
        ),
        encoding="utf-8",
    )


def _write_skill(
    root: Path,
    *,
    skill_name: str,
    version: str = "1.0.0",
    compatible_roles: list[str] | None = None,
) -> Path:
    skill_dir = root / skill_name
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    role_lines = ""
    if compatible_roles is not None:
        role_lines = "compatible_agent_roles:\n" + "".join(f"  - {role}\n" for role in compatible_roles)
    (skill_dir / "SKILL.md").write_text(
        (
            f"---\nname: {skill_name}\nversion: {version}\ndescription: x\n"
            f"skill_type: handler\n{role_lines}---\n"
        ),
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")
    return skill_dir


@pytest.mark.asyncio
async def test_install_keeper_skill_updates_project_config(tmp_path: Path) -> None:
    scope = _scope()
    project_root = tmp_path / "test_proj"
    project_root.mkdir(parents=True)
    _write_project_config(project_root)
    _write_skill(
        project_root / "skills" / "promoted",
        skill_name="project-planner",
        version="2.1.0",
        compatible_roles=["keeper"],
    )

    tool = InstallKeeperSkillTool(scope=scope, workspace=tmp_path)

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        result = await tool.execute(
            skill_name="project-planner",
            source="project-local",
            actor_role="admin",
        )

    updated = yaml.safe_load((project_root / "config.yaml").read_text())
    assert updated["keeper"]["installed_skills"][0]["name"] == "project-planner"
    assert updated["keeper"]["installed_skills"][0]["template_name"] == "project-planner"
    assert updated["keeper"]["installed_skills"][0]["version"] == "2.1.0"
    assert updated["keeper"]["installed_skills"][0]["source"] == "project-local"
    assert updated["keeper"]["installed_skills"][0]["local_path"].startswith("agents/keeper__test_proj/skills/")
    assert "installed" in result.lower()


@pytest.mark.asyncio
async def test_install_keeper_skill_rejects_incompatible_skill(tmp_path: Path) -> None:
    scope = _scope()
    project_root = tmp_path / "test_proj"
    project_root.mkdir(parents=True)
    _write_project_config(project_root)
    _write_skill(
        project_root / "skills" / "promoted",
        skill_name="scout-only",
        compatible_roles=["scout"],
    )

    tool = InstallKeeperSkillTool(scope=scope, workspace=tmp_path)

    result = await tool.execute(skill_name="scout-only", source="project-local")

    assert "not compatible with Keeper" in result


@pytest.mark.asyncio
async def test_install_keeper_skill_honors_allowlist_and_admin_override(tmp_path: Path) -> None:
    scope = _scope()
    project_root = tmp_path / "test_proj"
    project_root.mkdir(parents=True)
    (project_root / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "test_proj", "name": "Test Project"},
                "skill_policy": {
                    "install_grants": {
                        "pm": {
                            "keeper": {
                                "allow_any": False,
                                "allow_override": False,
                                "allowed_skills": ["keeper-safe"],
                            }
                        },
                        "admin": {
                            "keeper": {
                                "allow_any": False,
                                "allow_override": True,
                                "allowed_skills": [],
                            }
                        },
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    _write_skill(
        project_root / "skills" / "promoted",
        skill_name="keeper-override",
        compatible_roles=["keeper"],
    )

    tool = InstallKeeperSkillTool(scope=scope, workspace=tmp_path)

    denied = await tool.execute(
        skill_name="keeper-override",
        source="project-local",
        actor_role="pm",
    )
    assert "Policy denied" in denied

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        allowed = await tool.execute(
            skill_name="keeper-override",
            source="project-local",
            actor_role="admin",
            install_mode="override",
            override_reason="Emergency Keeper workflow bootstrap",
        )

    assert "installed" in allowed.lower()


@pytest.mark.asyncio
async def test_upgrade_keeper_skill_updates_project_config(tmp_path: Path) -> None:
    scope = _scope()
    project_root = tmp_path / "test_proj"
    project_root.mkdir(parents=True)
    (project_root / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "test_proj"},
                "keeper": {"installed_skills": [{"name": "project-planner", "version": "1.0.0"}]},
            }
        ),
        encoding="utf-8",
    )
    _write_skill(
        project_root / "skills" / "promoted",
        skill_name="project-planner",
        version="2.0.0",
        compatible_roles=["keeper"],
    )

    tool = UpgradeKeeperSkillTool(scope=scope, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        result = await tool.execute(
            skill_name="project-planner",
            target_version="2.0.0",
            actor_role="admin",
        )

    updated = yaml.safe_load((project_root / "config.yaml").read_text())
    assert updated["keeper"]["installed_skills"][0]["version"] == "2.0.0"
    assert updated["keeper"]["installed_skills"][0]["template_name"] == "project-planner"
    assert "2.0.0" in result


@pytest.mark.asyncio
async def test_remove_keeper_skill_updates_project_config(tmp_path: Path) -> None:
    scope = _scope()
    project_root = tmp_path / "test_proj"
    project_root.mkdir(parents=True)
    (project_root / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "test_proj"},
                "keeper": {
                    "installed_skills": [
                        {"name": "project-planner", "version": "2.0.0"},
                        {"name": "release-checklist", "version": "1.1.0"},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    tool = RemoveKeeperSkillTool(scope=scope, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        result = await tool.execute(skill_name="project-planner", actor_role="admin")

    updated = yaml.safe_load((project_root / "config.yaml").read_text())
    assert updated["keeper"]["installed_skills"] == [{"name": "release-checklist", "version": "1.1.0"}]
    assert "removed" in result.lower()


@pytest.mark.asyncio
async def test_run_keeper_skill_delegates_to_pipeline() -> None:
    scope = _scope()
    pipeline_mock = MagicMock()
    pipeline_mock.run_skill = AsyncMock(return_value={"reply": "planned", "error": None})

    tool = RunKeeperSkillTool(
        scope=scope,
        pipeline=pipeline_mock,
        installed_skills=[
            {
                "name": "project-planner",
                "version": "2.1.0",
                "source": "project-local",
                "config": {"mode": "strict"},
            }
        ],
    )

    result = await tool.execute(
        skill_name="project-planner",
        input_data={"task": "plan release", "config": {"temperature": 0}},
    )

    pipeline_mock.run_skill.assert_called_once_with(
        skill_name="project-planner",
        input_data={"task": "plan release", "config": {"mode": "strict", "temperature": 0}},
        scope=scope,
        tool_use_id=None,
        version="2.1.0",
        provenance="project-local",
        skill_path=None,
    )
    parsed = json.loads(result)
    assert parsed["reply"] == "planned"


@pytest.mark.asyncio
async def test_run_keeper_skill_rejects_uninstalled_skill() -> None:
    scope = _scope()
    pipeline_mock = MagicMock()
    pipeline_mock.run_skill = AsyncMock()

    tool = RunKeeperSkillTool(scope=scope, pipeline=pipeline_mock, installed_skills=[])

    result = await tool.execute(skill_name="project-planner", input_data={"task": "plan release"})

    pipeline_mock.run_skill.assert_not_called()
    assert "Policy denied" in result
    assert "not installed" in result


@pytest.mark.asyncio
async def test_tool_registry_refreshes_keeper_skill_assignments_after_install(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HIVE_WORKSPACE", str(tmp_path))
    scope = _scope()
    project_root = tmp_path / "projects" / "test_proj"
    project_root.mkdir(parents=True)
    _write_project_config(project_root)
    _write_skill(
        project_root / "skills" / "promoted",
        skill_name="project-planner",
        version="2.1.0",
        compatible_roles=["keeper"],
    )

    registry = ToolRegistry(
        tool_names=["install_keeper_skill", "run_keeper_skill"],
        scope=scope,
    )
    pipeline_mock = MagicMock()
    pipeline_mock.run_skill = AsyncMock(return_value={"reply": "planned", "error": None})
    registry._tools["run_keeper_skill"]._pipeline = pipeline_mock

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        install_results = await registry.execute_envelopes(
            [
                ToolCall(
                    id="install_keeper_skill_1",
                    name="install_keeper_skill",
                    arguments={
                        "skill_name": "project-planner",
                        "source": "project-local",
                        "actor_role": "admin",
                    },
                )
            ]
        )
        run_results = await registry.execute_envelopes(
            [
                ToolCall(
                    id="run_keeper_skill_1",
                    name="run_keeper_skill",
                    arguments={
                        "skill_name": "project-planner",
                        "input_data": {"task": "plan release"},
                    },
                )
            ]
        )

    assert "installed" in install_results[0].content.lower()
    parsed = json.loads(run_results[0].content)
    assert parsed["reply"] == "planned"

    pipeline_mock.run_skill.assert_called_once()
    call_kwargs = pipeline_mock.run_skill.await_args.kwargs
    assert call_kwargs["skill_name"] == "project-planner"
    assert call_kwargs["input_data"] == {"task": "plan release"}
    assert call_kwargs["version"] == "2.1.0"
    assert call_kwargs["provenance"] == "project-local"
    assert str(call_kwargs["skill_path"]).endswith("agents/keeper__test_proj/skills/project-planner")
