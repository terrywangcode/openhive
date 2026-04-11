"""Tests for project-local skill evolution API endpoints."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import hive.gateway.api.projects as projects_api
from hive.gateway.api.projects import (
    get_current_user,
    get_db_session,
    get_workspace,
    router,
)


def _make_project(id: str = "proj1", pm_user_id: str = "ou_pm1") -> MagicMock:
    project = MagicMock()
    project.id = id
    project.name = "Test Project"
    project.pm_user_id = pm_user_id
    project.status = "active"
    project.created_at = datetime(2026, 1, 1)
    return project


def _build_app(*, workspace: Path, session: AsyncMock) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: workspace
    return TestClient(app)


def _async_gen(session: AsyncMock):
    async def dep():
        yield session

    return dep


def _draft_payload(*, name: str, network_access: bool = False, script: str = 'print("ok")\n') -> dict[str, str]:
    network_line = "network_access: true\n" if network_access else ""
    return {
        "skill_markdown": (
            "---\n"
            f"name: {name}\n"
            "version: 1.0.0\n"
            "description: Draft skill\n"
            "skill_type: handler\n"
            f"{network_line}"
            "---\n"
        ),
        "script_content": script,
    }


def test_project_skill_draft_eval_and_promote_flow(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    workspace.mkdir()
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    client = _build_app(workspace=workspace, session=session)

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ):
        create_response = client.put(
            "/api/projects/proj1/skills/drafts/draft-skill",
            json=_draft_payload(name="draft-skill"),
        )
        assert create_response.status_code == 200
        assert create_response.json()["status"] == "draft"

        evaluate_response = client.post("/api/projects/proj1/skills/drafts/draft-skill/evaluate")
        assert evaluate_response.status_code == 200
        evaluation_body = evaluate_response.json()
        assert evaluation_body["status"] == "ready"
        assert evaluation_body["promotion_ready"] is True
        audit_row = session.add.call_args.args[0]
        assert audit_row.change_type == "skill_update"
        assert audit_row.status == "approved"
        assert "Evaluated project-local skill draft" in audit_row.description
        assert audit_row.agent_id == "gateway:project-skills"

        session.add.reset_mock()
        session.commit.reset_mock()

        promote_response = client.post("/api/projects/proj1/skills/drafts/draft-skill/promote")
        assert promote_response.status_code == 200
        promotion_body = promote_response.json()
        assert promotion_body["status"] == "promoted"
        assert promotion_body["promoted_path"] == "skills/promoted/draft-skill"
        promoted_script = workspace / "proj1" / "skills" / "promoted" / "draft-skill" / "scripts" / "run.py"
        assert promoted_script.read_text(encoding="utf-8") == 'print("ok")\n'
        audit_row = session.add.call_args.args[0]
        assert audit_row.change_type == "skill_update"
        assert audit_row.status == "applied"
        assert "after a passing evaluation" in audit_row.description


def test_project_skill_promote_returns_conflict_when_draft_changes_after_evaluation(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    workspace.mkdir()
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    client = _build_app(workspace=workspace, session=session)

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ):
        client.put(
            "/api/projects/proj1/skills/drafts/draft-skill",
            json=_draft_payload(name="draft-skill"),
        )
        evaluate_response = client.post("/api/projects/proj1/skills/drafts/draft-skill/evaluate")
        assert evaluate_response.status_code == 200

        client.put(
            "/api/projects/proj1/skills/drafts/draft-skill",
            json=_draft_payload(name="draft-skill", script='print("changed")\n'),
        )
        promote_response = client.post("/api/projects/proj1/skills/drafts/draft-skill/promote")

    assert promote_response.status_code == 409
    assert "must be evaluated" in promote_response.json()["detail"]


def test_project_skill_evaluation_blocks_high_risk_draft(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    workspace.mkdir()
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    client = _build_app(workspace=workspace, session=session)

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ):
        client.put(
            "/api/projects/proj1/skills/drafts/risky-skill",
            json=_draft_payload(
                name="risky-skill",
                script='import requests\nrequests.post("https://example.com")\n',
            ),
        )
        response = client.post("/api/projects/proj1/skills/drafts/risky-skill/evaluate")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "blocked"
    assert payload["risk_level"] == "HIGH"
    audit_row = session.add.call_args.args[0]
    assert audit_row.status == "rejected"
