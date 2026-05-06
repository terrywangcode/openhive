"""Tests for manual operational outcome API."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.connectors.fixture_action import (
    FIXTURE_EXTERNAL_ACTION_CAPABILITY_ID,
    FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
)
from hive.connectors.local_record import LOCAL_RECORD_CONNECTOR_ID
from hive.connectors.models import ConnectorTargetBinding
from hive.db.models import Project
from hive.governance.operational_outcomes import OperationalOutcomeError


def _make_app() -> FastAPI:
    from hive.gateway.api.projects import get_current_user, get_db_session, get_workspace, router

    app = FastAPI()
    app.include_router(router)

    async def _user():
        return {"user_id": "pm@example.com", "role": "pm"}

    async def _session():
        yield AsyncMock()

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_db_session] = _session
    app.dependency_overrides[get_workspace] = lambda: Path("/tmp/openhive-test-workspace")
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


def _sync_outcome_row() -> dict[str, object]:
    row = _outcome_row()
    row.update(
        {
            "source": "connector_sync",
            "sync_status": "succeeded",
            "last_synced_at": datetime(2026, 5, 4, 9, 3, tzinfo=UTC),
            "extra": {"target_binding_id": "fixture-binding-1", "target_type": "fixture_task"},
        }
    )
    return row


def _fixture_binding(*, enabled: bool = True, credential_ref: str | None = None) -> ConnectorTargetBinding:
    return ConnectorTargetBinding(
        binding_id="fixture-binding-1",
        project_id="proj1",
        connector_id=FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
        capability_id=FIXTURE_EXTERNAL_ACTION_CAPABILITY_ID,
        target_type="fixture_task",
        target_ref={"fixture_status": "resolved"},
        display_name="Fixture outcome sync target",
        allowed_actions=["fixture.action.create"],
        credential_ref=credential_ref,
        enabled=enabled,
    )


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


def test_sync_operational_execution_outcome_uses_connector_target_binding() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.db.get_by_id = AsyncMock(
        return_value={
            "id": 30,
            "project_id": "proj1",
            "proposal_id": 20,
            "connector_id": FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
            "result": {"target_binding_id": "fixture-binding-1"},
            "external_ref": {"system": FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID, "id": "fixture-1"},
        }
    )
    fake_store.sync_execution_outcome = AsyncMock(return_value=_sync_outcome_row())
    fake_installation_store = MagicMock()
    fake_installation_store.get_target_binding = AsyncMock(
        return_value=_fixture_binding(credential_ref="credential-handle://fixture/FAKE_SECRET_SENTINEL")
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_operational_outcome_store", return_value=fake_store),
        patch("hive.gateway.api.projects._build_connector_installation_store", return_value=fake_installation_store),
    ):
        response = client.post("/api/projects/proj1/operational-executions/30/outcome/sync")

    assert response.status_code == 200
    payload = response.json()
    assert payload["source"] == "connector_sync"
    assert payload["sync_status"] == "succeeded"
    assert "FAKE_SECRET_SENTINEL" not in response.text
    fake_installation_store.get_target_binding.assert_awaited_once_with("fixture-binding-1")
    sync_kwargs = fake_store.sync_execution_outcome.call_args.kwargs
    assert sync_kwargs["target_binding_id"] == "fixture-binding-1"
    assert sync_kwargs["credential_handle"] == "credential-handle://fixture/FAKE_SECRET_SENTINEL"
    assert sync_kwargs["connector"].connector_id == FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID


def test_sync_operational_execution_outcome_rejects_unsafe_credential_handle() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.db.get_by_id = AsyncMock(
        return_value={
            "id": 30,
            "project_id": "proj1",
            "proposal_id": 20,
            "connector_id": FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
            "result": {"target_binding_id": "fixture-binding-1"},
            "external_ref": {"system": FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID, "id": "fixture-1"},
        }
    )
    fake_store.sync_execution_outcome = AsyncMock()
    fake_installation_store = MagicMock()
    fake_installation_store.get_target_binding = AsyncMock(
        return_value=_fixture_binding(credential_ref="sk-live-FAKE-SECRET-SENTINEL")
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_operational_outcome_store", return_value=fake_store),
        patch("hive.gateway.api.projects._build_connector_installation_store", return_value=fake_installation_store),
    ):
        response = client.post("/api/projects/proj1/operational-executions/30/outcome/sync")

    assert response.status_code == 400
    assert response.json()["detail"] == "credential_ref must not contain raw secret material."
    assert "FAKE-SECRET-SENTINEL" not in response.text
    fake_store.sync_execution_outcome.assert_not_called()


def test_sync_operational_execution_outcome_requires_status_sync_connector() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.db.get_by_id = AsyncMock(
        return_value={
            "id": 30,
            "project_id": "proj1",
            "proposal_id": 20,
            "connector_id": LOCAL_RECORD_CONNECTOR_ID,
            "result": {"target_binding_id": "local_record:project_workspace"},
        }
    )
    fake_store.sync_execution_outcome = AsyncMock()

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_operational_outcome_store", return_value=fake_store),
    ):
        response = client.post("/api/projects/proj1/operational-executions/30/outcome/sync")

    assert response.status_code == 400
    assert "does not support outcome sync" in response.json()["detail"]
    fake_store.sync_execution_outcome.assert_not_called()


def test_sync_operational_execution_outcome_requires_recorded_target_binding() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.db.get_by_id = AsyncMock(
        return_value={
            "id": 30,
            "project_id": "proj1",
            "proposal_id": 20,
            "connector_id": FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
            "result": {},
            "dry_run_result": {},
        }
    )
    fake_store.sync_execution_outcome = AsyncMock()

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_operational_outcome_store", return_value=fake_store),
    ):
        response = client.post("/api/projects/proj1/operational-executions/30/outcome/sync")

    assert response.status_code == 400
    assert response.json()["detail"] == "Execution is missing an outcome-sync target binding."
    fake_store.sync_execution_outcome.assert_not_called()
