"""Acceptance: installed local skill copies can be edited and executed."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

import hive.gateway.api.projects as projects_api
from hive.agent.config import build_scout_config
from hive.agent.scope import AgentScope
from hive.agent.tools.scout_tools import RunSkillTool
from hive.gateway.api.projects import (
    get_current_user,
    get_db_session,
    get_workspace,
    router,
)
from hive.governance.change_control import ChangeApplicationEngine


def _make_project(id: str = "proj1", pm_user_id: str = "ou_pm1") -> MagicMock:
    project = MagicMock()
    project.id = id
    project.name = "Project 1"
    project.pm_user_id = pm_user_id
    project.status = "active"
    project.created_at = datetime(2026, 1, 1)
    return project


def _make_agent(id: str, *, role: str, group_id: str | None = None) -> MagicMock:
    agent = MagicMock()
    agent.id = id
    agent.role = role
    agent.status = "active"
    agent.project_id = "proj1"
    agent.group_id = group_id
    agent.deleted_at = None
    return agent


def _async_gen(session: AsyncMock):
    async def dep():
        yield session

    return dep


def _write_promoted_skill(project_root: Path, *, skill_name: str, reply: str) -> None:
    skill_dir = project_root / "skills" / "promoted" / skill_name
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        (
            f"---\nname: {skill_name}\nversion: 1.0.0\n"
            "description: Test skill\nskill_type: handler\n"
            "compatible_agent_roles:\n  - scout\n---\n"
        ),
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text(
        (
            "import json, sys\n"
            "json.load(sys.stdin)\n"
            f'json.dump({{"result": {{"reply": "{reply}"}},"error": None}}, sys.stdout)\n'
        ),
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_editing_installed_local_copy_changes_runtime_without_mutating_template(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    workspace.mkdir()
    project_root = workspace / "proj1"
    group_id = "oc_grp1"
    group_dir = project_root / "groups" / group_id
    group_dir.mkdir(parents=True)

    (project_root / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "skill_policy": {
                    "install_grants": {
                        "pm": {
                            "scout": {
                                "allow_any": False,
                                "allow_override": False,
                                "allowed_skills": ["intent-classifier"],
                            }
                        }
                    }
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": group_id, "name": "Group 1", "type": "client"},
                "scout": {"role": "assistant"},
                "installed_skills": [],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _write_promoted_skill(project_root, skill_name="intent-classifier", reply="template reply")

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: workspace
    client = TestClient(app)

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ), patch.object(
        projects_api,
        "_get_agent_for_project",
        AsyncMock(return_value=_make_agent("scout:proj1:oc_grp1", role="scout", group_id=group_id)),
    ), patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc123"):
        install_response = client.post(
            "/api/projects/proj1/skills/install",
            json={
                "target_agent_id": "scout:proj1:oc_grp1",
                "skill_name": "intent-classifier",
                "source": "project-local",
                "install_mode": "override",
                "override_reason": "Acceptance coverage for the direct admin compatibility lane",
            },
        )
        assert install_response.status_code == 200
        assert install_response.json()["status"] == "installed"

        read_response = client.get(
            "/api/projects/proj1/skills/installed/intent-classifier/content",
            params={"target_agent_id": "scout:proj1:oc_grp1"},
        )
        assert read_response.status_code == 200
        assert "template reply" in read_response.json()["script_content"]

        edit_response = client.put(
            "/api/projects/proj1/skills/installed/intent-classifier/content",
            json={
                "target_agent_id": "scout:proj1:oc_grp1",
                "skill_markdown": read_response.json()["skill_markdown"],
                "script_content": (
                    "import json, sys\n"
                    "json.load(sys.stdin)\n"
                    'json.dump({"result": {"reply": "edited local copy"}, "error": None}, sys.stdout)\n'
                ),
            },
        )
        assert edit_response.status_code == 200
        assert edit_response.json()["local_state"] == "dirty"

    group_config = yaml.safe_load((group_dir / "config.yaml").read_text(encoding="utf-8"))
    execute_tool = RunSkillTool(
        scope=AgentScope(project_id="proj1", group_id=group_id, agent_id="scout:proj1:oc_grp1"),
        workspace=workspace,
        installed_skills=group_config["installed_skills"],
    )
    execution_result = await execute_tool.execute(
        skill_name="intent-classifier",
        input_data={"message": "classify this", "context": {}},
    )

    payload = json.loads(execution_result)
    assert payload["result"]["reply"] == "edited local copy"
    promoted_script = (project_root / "skills" / "promoted" / "intent-classifier" / "scripts" / "run.py").read_text(
        encoding="utf-8",
    )
    assert "template reply" in promoted_script


@pytest.mark.asyncio
async def test_governed_installed_skill_edit_updates_runtime_after_application(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    workspace.mkdir()
    project_root = workspace / "proj1"
    group_id = "oc_grp1"
    group_dir = project_root / "groups" / group_id
    group_dir.mkdir(parents=True)

    (project_root / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "skill_policy": {
                    "install_grants": {
                        "pm": {
                            "scout": {
                                "allow_any": False,
                                "allow_override": False,
                                "allowed_skills": ["intent-classifier"],
                            }
                        }
                    }
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": group_id, "name": "Group 1", "type": "client"},
                "scout": {"role": "assistant"},
                "installed_skills": [],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _write_promoted_skill(project_root, skill_name="intent-classifier", reply="template reply")

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: workspace
    client = TestClient(app)

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ), patch.object(
        projects_api,
        "_get_agent_for_project",
        AsyncMock(return_value=_make_agent("scout:proj1:oc_grp1", role="scout", group_id=group_id)),
    ), patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc123"):
        install_response = client.post(
            "/api/projects/proj1/skills/install",
            json={
                "target_agent_id": "scout:proj1:oc_grp1",
                "skill_name": "intent-classifier",
                "source": "project-local",
                "install_mode": "override",
                "override_reason": "Acceptance coverage for the direct admin compatibility lane",
            },
        )
        assert install_response.status_code == 200

    engine = ChangeApplicationEngine(project_id="proj1", workspace=workspace)
    result = engine.apply(
        change_id=42,
        change_type="skill_update",
        description="Apply approved local evolution for the scout skill.",
        proposal_metadata={
            "application": {
                "type": "skill_update",
                "action": "edit_local_copy",
                "target_agent_id": "scout:proj1:oc_grp1",
                "skill_name": "intent-classifier",
                "local_path": install_response.json()["local_path"],
                "skill_markdown": (
                    "---\n"
                    "name: intent-classifier\n"
                    "version: 1.0.1\n"
                    "description: Governed local evolution\n"
                    "skill_type: handler\n"
                    "compatible_agent_roles:\n"
                    "  - scout\n"
                    "---\n"
                ),
                "script_content": (
                    "import json, sys\n"
                    "json.load(sys.stdin)\n"
                    'json.dump({"result": {"reply": "governed local evolution"}, "error": None}, sys.stdout)\n'
                ),
            }
        },
    )
    assert result.status == "applied"

    group_config = yaml.safe_load((group_dir / "config.yaml").read_text(encoding="utf-8"))
    execute_tool = RunSkillTool(
        scope=AgentScope(project_id="proj1", group_id=group_id, agent_id="scout:proj1:oc_grp1"),
        workspace=workspace,
        installed_skills=group_config["installed_skills"],
    )
    execution_result = await execute_tool.execute(
        skill_name="intent-classifier",
        input_data={"message": "classify this", "context": {}},
    )

    payload = json.loads(execution_result)
    assert payload["result"]["reply"] == "governed local evolution"
    promoted_script = (project_root / "skills" / "promoted" / "intent-classifier" / "scripts" / "run.py").read_text(
        encoding="utf-8",
    )
    assert "template reply" in promoted_script


@pytest.mark.asyncio
async def test_legacy_installed_assignment_is_backfilled_and_executes_from_local_copy(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    workspace.mkdir()
    project_root = workspace / "proj1"
    group_id = "oc_grp1"
    group_dir = project_root / "groups" / group_id
    group_dir.mkdir(parents=True)

    (project_root / "config.yaml").write_text(
        yaml.dump({"project": {"id": "proj1", "name": "Project 1"}}, sort_keys=False),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": group_id, "name": "Group 1", "type": "client"},
                "scout": {"role": "assistant"},
                "installed_skills": [
                    {"name": "intent-classifier", "version": "1.0.0", "source": "project-local"}
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _write_promoted_skill(project_root, skill_name="intent-classifier", reply="legacy backfill reply")

    config = build_scout_config(
        "proj1",
        group_id,
        yaml.safe_load((group_dir / "config.yaml").read_text(encoding="utf-8")),
        group_uuid=group_id,
        project_root=project_root,
    )
    assert config.skills[0].local_path == "agents/scout__proj1__oc_grp1/skills/intent-classifier"

    execute_tool = RunSkillTool(
        scope=AgentScope(project_id="proj1", group_id=group_id, agent_id="scout:proj1:oc_grp1"),
        workspace=workspace,
        installed_skills=config.skills,
    )
    execution_result = await execute_tool.execute(
        skill_name="intent-classifier",
        input_data={"message": "classify this", "context": {}},
    )

    payload = json.loads(execution_result)
    assert payload["result"]["reply"] == "legacy backfill reply"
    saved = yaml.safe_load((group_dir / "config.yaml").read_text(encoding="utf-8"))
    assert saved["installed_skills"][0]["local_path"] == "agents/scout__proj1__oc_grp1/skills/intent-classifier"
    assert saved["installed_skills"][0]["materialized_fingerprint"]
