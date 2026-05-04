"""Tests for project connector admin API aliases."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.connectors.local_record import (
    LOCAL_RECORD_ALLOWED_ACTION,
    LOCAL_RECORD_CAPABILITY_ID,
    LOCAL_RECORD_CONNECTOR_ID,
    build_default_connector_registry,
)
from hive.connectors.models import ConnectorTargetBinding
from hive.db.models import Project


def _make_app() -> FastAPI:
    from hive.gateway.api.projects import get_current_user, get_db_session, router

    app = FastAPI()
    app.include_router(router)

    async def _user():
        return {"user_id": "admin@example.com", "role": "admin"}

    async def _session():
        yield AsyncMock()

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_db_session] = _session
    return app


def _project(project_id: str = "proj1") -> MagicMock:
    project = MagicMock(spec=Project)
    project.id = project_id
    project.pm_user_id = "admin@example.com"
    project.status = "active"
    return project


def test_project_connectors_lists_registry_and_scoped_bindings() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.registry = build_default_connector_registry()
    fake_store.list_installations = AsyncMock(
        return_value=[
            {
                "id": "conn_inst_1",
                "project_id": "proj1",
                "connector_id": LOCAL_RECORD_CONNECTOR_ID,
                "version": "builtin",
                "status": "enabled",
                "installed_by": "admin@example.com",
                "installed_at": datetime(2026, 5, 4, 9, 0, tzinfo=UTC),
                "config": {"mode": "workspace"},
                "created_at": datetime(2026, 5, 4, 9, 1, tzinfo=UTC),
                "updated_at": datetime(2026, 5, 4, 9, 2, tzinfo=UTC),
            }
        ]
    )
    fake_store.list_target_bindings = AsyncMock(
        return_value=[
            ConnectorTargetBinding(
                binding_id="local_record.default",
                project_id="proj1",
                connector_id=LOCAL_RECORD_CONNECTOR_ID,
                capability_id=LOCAL_RECORD_CAPABILITY_ID,
                target_type="project_workspace",
                target_ref={"path": "actions/customer-signal-triage.md"},
                display_name="Project action log",
                allowed_actions=[LOCAL_RECORD_ALLOWED_ACTION],
                approval_policy_ref="default.business_action",
                credential_ref="credential-handle://local-record",
                enabled=True,
            )
        ]
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_connector_installation_store", return_value=fake_store),
    ):
        response = client.get("/api/projects/proj1/connectors")

    assert response.status_code == 200
    payload = response.json()
    assert [item["connector_id"] for item in payload["connectors"]] == [
        "fixture.external_action",
        LOCAL_RECORD_CONNECTOR_ID,
    ]
    assert payload["installations"] == [
        {
            "installation_id": "conn_inst_1",
            "project_id": "proj1",
            "connector_id": LOCAL_RECORD_CONNECTOR_ID,
            "version": "builtin",
            "status": "enabled",
            "installed_by": "admin@example.com",
            "installed_at": "2026-05-04T09:00:00Z",
            "config": {"mode": "workspace"},
            "created_at": "2026-05-04T09:01:00Z",
            "updated_at": "2026-05-04T09:02:00Z",
        }
    ]
    assert payload["target_bindings"][0]["binding_id"] == "local_record.default"
    assert payload["target_bindings"][0]["credential_ref"] == "credential-handle://local-record"
    assert "raw secrets" in payload["boundary_notes"][0]
