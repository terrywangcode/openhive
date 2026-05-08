"""Tests for Work Run semantic API aliases over sandbox dev tasks."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.db.models import Project


class _JsonResponse:
    def __init__(self, payload: object) -> None:
        self._payload = payload

    def json(self) -> object:
        return self._payload


def _make_app() -> FastAPI:
    from hive.gateway.api.projects import get_current_user, get_db_session, router

    app = FastAPI()
    app.include_router(router)
    session = AsyncMock()
    session.add = MagicMock()

    async def _user():
        return {"user_id": "admin@example.com", "role": "admin"}

    async def _session():
        yield session

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_db_session] = _session
    return app


def _project(project_id: str = "proj1") -> MagicMock:
    project = MagicMock(spec=Project)
    project.id = project_id
    project.name = "Project One"
    project.pm_user_id = "admin@example.com"
    project.status = "active"
    return project


def _dev_task_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "id": "task_1",
        "project_id": "proj1",
        "requested_by": "admin@example.com",
        "requested_via_agent_id": "keeper:proj1",
        "backend": "codex",
        "task_type": "market_report",
        "status": "awaiting_approval",
        "network_mode": "disabled",
        "recipe_id": "recipe.report",
        "execution_profile_id": None,
        "workspace_path": "/sandbox/tasks/task_1/repo",
        "target_paths": ["reports/market.md"],
        "prompt": "Generate the market report.",
        "acceptance_criteria": ["Report cites source refs."],
        "result_summary": "Draft report generated.",
        "patch_manifest": {"files": ["reports/market.md"]},
        "test_summary": {"status": "not_applicable"},
        "created_at": "2026-05-04T09:00:00Z",
        "started_at": "2026-05-04T09:01:00Z",
        "finished_at": None,
        "latest_event": None,
        "runtime": None,
    }
    payload.update(overrides)
    return payload


def test_list_project_work_runs_maps_dev_tasks_to_semantic_contract() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    sandbox_request = AsyncMock(return_value=_JsonResponse([_dev_task_payload()]))

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._sandbox_request", sandbox_request),
    ):
        response = client.get("/api/projects/proj1/work-runs?limit=10&status=awaiting_approval")

    assert response.status_code == 200
    payload = response.json()
    assert payload[0]["work_run_id"] == "task_1"
    assert payload[0]["run_kind"] == "market_report"
    assert payload[0]["review_status"] == "awaiting_review"
    assert payload[0]["artifact_manifest"]["patch"]["files"] == ["reports/market.md"]
    sandbox_request.assert_awaited_once_with(
        "GET",
        "/dev-tasks",
        project_id="proj1",
        params={"limit": 10, "status": "awaiting_approval"},
    )


def test_create_project_work_run_proxies_to_sandbox_dev_task_create() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    sandbox_request = AsyncMock(return_value=_JsonResponse(_dev_task_payload(status="running")))

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._sandbox_request", sandbox_request),
    ):
        response = client.post(
            "/api/projects/proj1/work-runs",
            json={
                "project_id": "proj1",
                "requested_by": "admin@example.com",
                "requested_via_agent_id": "keeper:proj1",
                "backend": "codex",
                "run_kind": "market_report",
                "recipe_id": "recipe.report",
                "target_paths": ["reports/market.md"],
                "prompt": "Generate the market report.",
                "acceptance_criteria": ["Report cites source refs."],
                "execution_intent": {"requires_research": True},
            },
        )

    assert response.status_code == 201
    assert response.json()["work_run_id"] == "task_1"
    call = sandbox_request.await_args
    assert call.args == ("POST", "/dev-tasks")
    assert call.kwargs["json_body"]["task_type"] == "market_report"
    assert call.kwargs["json_body"]["execution_intent"] == {"requires_research": True}
    assert "run_kind" not in call.kwargs["json_body"]


def test_review_project_work_run_maps_accept_to_dev_task_approval() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    sandbox_request = AsyncMock(return_value=_JsonResponse(_dev_task_payload(status="applied")))

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._sandbox_request", sandbox_request),
    ):
        response = client.post(
            "/api/projects/proj1/work-runs/task_1/review",
            json={"action": "accept", "reviewed_by": "ignored@example.com", "comment": "Looks good."},
        )

    assert response.status_code == 200
    assert response.json()["review_status"] == "accepted"
    call = sandbox_request.await_args
    assert call.args == ("POST", "/dev-tasks/task_1/approval")
    assert call.kwargs["json_body"] == {
        "approved": True,
        "approved_by": "admin@example.com",
        "comment": "Looks good.",
    }


def test_requeue_project_work_run_proxies_to_sandbox_requeue() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    sandbox_request = AsyncMock(return_value=_JsonResponse(_dev_task_payload(id="task_2", status="running")))

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._sandbox_request", sandbox_request),
    ):
        response = client.post("/api/projects/proj1/work-runs/task_1/requeue")

    assert response.status_code == 201
    assert response.json()["work_run_id"] == "task_2"
    assert response.json()["review_status"] == "not_ready"
    sandbox_request.assert_awaited_once_with(
        "POST",
        "/dev-tasks/task_1/requeue",
        project_id="proj1",
    )


def test_resume_project_work_run_proxies_to_sandbox_resume() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    sandbox_request = AsyncMock(return_value=_JsonResponse(_dev_task_payload(id="task_1", status="running")))

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._sandbox_request", sandbox_request),
    ):
        response = client.post("/api/projects/proj1/work-runs/task_1/resume")

    assert response.status_code == 200
    assert response.json()["work_run_id"] == "task_1"
    assert response.json()["review_status"] == "not_ready"
    sandbox_request.assert_awaited_once_with(
        "POST",
        "/dev-tasks/task_1/resume",
        project_id="proj1",
    )


def test_project_work_run_artifact_aliases_are_semantic() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    sandbox_request = AsyncMock(
        return_value=_JsonResponse(
            [
                {
                    "artifact_id": "artifact_report",
                    "kind": "report",
                    "path": "reports/market.md",
                    "size_bytes": 512,
                    "summary": "Market report",
                    "metadata": {"citation_count": 3},
                }
            ]
        )
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._sandbox_request", sandbox_request),
    ):
        response = client.get("/api/projects/proj1/work-runs/task_1/artifacts")

    assert response.status_code == 200
    assert response.json()[0] == {
        "artifact_id": "artifact_report",
        "artifact_kind": "report",
        "path": "reports/market.md",
        "size_bytes": 512,
        "summary": "Market report",
        "metadata": {"citation_count": 3},
    }
