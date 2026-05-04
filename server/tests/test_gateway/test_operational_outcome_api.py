"""Tests for manual operational outcome API."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.db.models import Project
from hive.governance.operational_outcomes import OperationalOutcomeError


def _make_app() -> FastAPI:
    from hive.gateway.api.projects import get_current_user, get_db_session, router

    app = FastAPI()
    app.include_router(router)

    async def _user():
        return {"user_id": "pm@example.com", "role": "pm"}

    async def _session():
        yield AsyncMock()

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_db_session] = _session
    return app


def _project(project_id: str = "proj1") -> MagicMock:
    project = MagicMock(spec=Project)
    project.id = project_id
    project.pm_user_id = "pm@example.com"
    project.status = "active"
    return project


def _outcome_row() -> dict[str, object]:
    return {
        "id": 40,
        "project_id": "proj1",
        "proposal_id": 20,
        "execution_id": 30,
        "connector_id": "fixture.external_action",
        "outcome_key": "execution:30:latest",
        "status": "resolved",
        "summary": "Owner confirmed follow-up completed.",
        "observed_by": "pm@example.com",
        "observed_at": datetime(2026, 5, 4, 9, 0, tzinfo=UTC),
        "source": "manual",
        "external_ref": {"system": "fixture.external_action", "id": "fixture-1"},
        "sync_status": "not_synced",
        "sync_error": None,
        "last_synced_at": None,
        "extra": {"note": "closed by owner"},
        "created_at": datetime(2026, 5, 4, 9, 1, tzinfo=UTC),
        "updated_at": datetime(2026, 5, 4, 9, 2, tzinfo=UTC),
    }


def test_record_operational_execution_outcome_returns_serialized_row() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.record_execution_outcome = AsyncMock(return_value=_outcome_row())

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_operational_outcome_store", return_value=fake_store),
    ):
        response = client.post(
            "/api/projects/proj1/operational-executions/30/outcome",
            json={
                "status": "resolved",
                "summary": "Owner confirmed follow-up completed.",
                "observed_at": "2026-05-04T09:00:00Z",
                "external_ref": {"system": "fixture.external_action", "id": "fixture-1"},
                "metadata": {"note": "closed by owner"},
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["outcome_id"] == "40"
    assert payload["execution_id"] == "30"
    assert payload["status"] == "resolved"
    assert payload["observed_by"] == "pm@example.com"
    assert payload["observed_at"] == "2026-05-04T09:00:00Z"
    assert payload["metadata"] == {"note": "closed by owner"}
    request = fake_store.record_execution_outcome.call_args.args[0]
    assert request.execution_id == 30
    assert request.observed_by == "pm@example.com"


def test_record_operational_execution_outcome_hides_cross_project_execution() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.record_execution_outcome = AsyncMock(side_effect=OperationalOutcomeError("Execution not found"))

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_operational_outcome_store", return_value=fake_store),
    ):
        response = client.post(
            "/api/projects/proj1/operational-executions/999/outcome",
            json={"status": "resolved"},
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Execution not found"
