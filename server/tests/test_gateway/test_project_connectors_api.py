"""Tests for project connector admin API aliases."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.connectors.composition import build_default_connector_registry
from hive.connectors.local_record import (
    LOCAL_RECORD_ALLOWED_ACTION,
    LOCAL_RECORD_CAPABILITY_ID,
    LOCAL_RECORD_CONNECTOR_ID,
)
from hive.connectors.models import ConnectorTargetBinding
from hive.db.models import Project


def _make_app() -> FastAPI:
    from hive.gateway.api.projects import get_current_user, get_db_session, router

    app = FastAPI()
    app.include_router(router)
    session = AsyncMock()
    session.add = MagicMock()
    app.state.session = session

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
    fake_source_store = MagicMock()
    fake_source_store.list_bindings = AsyncMock(
        return_value=[
            {
                "id": "source_binding_1",
                "project_id": "proj1",
                "connector_id": "fixture.source",
                "source_type": "market_signal",
                "external_ref": {"feed_id": "fixture-feed"},
                "display_name": "Fixture market feed",
                "pack_ids": ["market_intelligence"],
                "entity_hint_config": {"subject_kind": "product"},
                "enabled": True,
                "created_at": datetime(2026, 5, 4, 9, 3, tzinfo=UTC),
                "updated_at": datetime(2026, 5, 4, 9, 4, tzinfo=UTC),
            }
        ]
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_connector_installation_store", return_value=fake_store),
        patch("hive.gateway.api.projects._build_source_binding_store", return_value=fake_source_store),
    ):
        response = client.get("/api/projects/proj1/connectors")

    assert response.status_code == 200
    payload = response.json()
    assert [item["connector_id"] for item in payload["connectors"]] == [
        "feishu.base.record",
        "feishu.group_message.source",
        "feishu.message.publish",
        "fixture.external_action",
        "fixture.publish",
        "fixture.source",
        LOCAL_RECORD_CONNECTOR_ID,
        "openhive.schedule.trigger",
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
    assert payload["target_bindings"][0]["credential_ref"] is None
    assert payload["target_bindings"][0]["credential_attached"] is True
    assert payload["target_bindings"][0]["credential_handle_fingerprint"] == "f5e948d69dd3"
    assert payload["target_bindings"][0]["credential_label"] == "local-record"
    assert payload["source_bindings"] == [
        {
            "binding_id": "source_binding_1",
            "project_id": "proj1",
            "connector_id": "fixture.source",
            "source_type": "market_signal",
            "external_ref": {"feed_id": "fixture-feed"},
            "display_name": "Fixture market feed",
            "pack_ids": ["market_intelligence"],
            "entity_hint_config": {"subject_kind": "product"},
            "enabled": True,
            "created_at": "2026-05-04T09:03:00Z",
            "updated_at": "2026-05-04T09:04:00Z",
        }
    ]
    assert "raw secrets" in payload["boundary_notes"][0]
    assert "without invoking models" in payload["boundary_notes"][1]


def test_project_connectors_redacts_legacy_unsafe_credential_ref() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    sentinel = "sk-live-FAKE-SECRET-SENTINEL"
    fake_store = MagicMock()
    fake_store.registry = build_default_connector_registry()
    fake_store.list_installations = AsyncMock(return_value=[])
    fake_store.list_target_bindings = AsyncMock(
        return_value=[
            ConnectorTargetBinding(
                binding_id="legacy.unsafe",
                project_id="proj1",
                connector_id=LOCAL_RECORD_CONNECTOR_ID,
                capability_id=LOCAL_RECORD_CAPABILITY_ID,
                target_type="project_workspace",
                target_ref={"path": "actions/customer-signal-triage.md"},
                display_name="Legacy unsafe handle",
                allowed_actions=[LOCAL_RECORD_ALLOWED_ACTION],
                approval_policy_ref="default.business_action",
                credential_ref=sentinel,
                enabled=True,
            )
        ]
    )
    fake_source_store = MagicMock()
    fake_source_store.list_bindings = AsyncMock(return_value=[])

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_connector_installation_store", return_value=fake_store),
        patch("hive.gateway.api.projects._build_source_binding_store", return_value=fake_source_store),
    ):
        response = client.get("/api/projects/proj1/connectors")

    assert response.status_code == 200
    assert sentinel not in response.text
    binding = response.json()["target_bindings"][0]
    assert binding["credential_ref"] is None
    assert binding["credential_attached"] is False
    assert binding["credential_handle_fingerprint"] is None
    assert binding["credential_label"] is None


def test_install_project_connector_returns_record_and_audits() -> None:
    app = _make_app()
    client = TestClient(app, raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.install_connector = AsyncMock(
        return_value={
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
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_connector_installation_store", return_value=fake_store),
    ):
        response = client.post(
            "/api/projects/proj1/connectors/installations",
            json={"connector_id": LOCAL_RECORD_CONNECTOR_ID, "config": {"mode": "workspace"}},
        )

    assert response.status_code == 201
    assert response.json()["connector_id"] == LOCAL_RECORD_CONNECTOR_ID
    assert app.state.session.add.called
    assert app.state.session.commit.await_count == 1
    request = fake_store.install_connector.call_args.args[0]
    assert request.connector_id == LOCAL_RECORD_CONNECTOR_ID
    assert request.installed_by == "admin@example.com"


def test_create_project_connector_target_binding_returns_record() -> None:
    app = _make_app()
    client = TestClient(app, raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.create_target_binding = AsyncMock(
        return_value=ConnectorTargetBinding(
            binding_id="local_record.default",
            project_id="proj1",
            connector_id=LOCAL_RECORD_CONNECTOR_ID,
            capability_id=LOCAL_RECORD_CAPABILITY_ID,
            target_type="project_workspace",
            target_ref={"path": "actions/customer-signal-triage.md"},
            display_name="Project action log",
            allowed_actions=[LOCAL_RECORD_ALLOWED_ACTION],
            credential_ref="credential-handle://local-record",
            enabled=True,
        )
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_connector_installation_store", return_value=fake_store),
    ):
        response = client.post(
            "/api/projects/proj1/connectors/target-bindings",
            json={
                "binding_id": "local_record.default",
                "connector_id": LOCAL_RECORD_CONNECTOR_ID,
                "capability_id": LOCAL_RECORD_CAPABILITY_ID,
                "target_type": "project_workspace",
                "target_ref": {"path": "actions/customer-signal-triage.md"},
                "display_name": "Project action log",
                "allowed_actions": [LOCAL_RECORD_ALLOWED_ACTION],
                "credential_ref": "credential-handle://local-record",
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["binding_id"] == "local_record.default"
    assert payload["target_ref"] == {"path": "actions/customer-signal-triage.md"}
    assert payload["credential_ref"] is None
    assert payload["credential_attached"] is True
    assert payload["credential_handle_fingerprint"] == "f5e948d69dd3"
    assert app.state.session.add.called
    audit_row = app.state.session.add.call_args.args[0]
    assert "credential_ref" not in audit_row.diff_content
    assert "credential_attached" in audit_row.diff_content
    assert "f5e948d69dd3" in audit_row.diff_content
    request = fake_store.create_target_binding.call_args.args[0]
    assert request.connector_id == LOCAL_RECORD_CONNECTOR_ID
    assert request.credential_ref == "credential-handle://local-record"


def test_update_project_connector_target_binding_patches_record() -> None:
    app = _make_app()
    client = TestClient(app, raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.update_target_binding = AsyncMock(
        return_value=ConnectorTargetBinding(
            binding_id="local_record.default",
            project_id="proj1",
            connector_id=LOCAL_RECORD_CONNECTOR_ID,
            capability_id=LOCAL_RECORD_CAPABILITY_ID,
            target_type="project_workspace",
            target_ref={"path": "actions/updated.md"},
            display_name="Updated action log",
            allowed_actions=[LOCAL_RECORD_ALLOWED_ACTION],
            credential_ref=None,
            enabled=False,
        )
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_connector_installation_store", return_value=fake_store),
    ):
        response = client.patch(
            "/api/projects/proj1/connectors/target-bindings/local_record.default",
            json={"display_name": "Updated action log", "enabled": False},
        )

    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert app.state.session.add.called
    binding_id, request = fake_store.update_target_binding.call_args.args
    assert binding_id == "local_record.default"
    assert request.display_name == "Updated action log"
    assert request.enabled is False


def test_create_project_source_binding_returns_record_and_audits() -> None:
    app = _make_app()
    client = TestClient(app, raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.create_binding = AsyncMock(
        return_value={
            "id": "source_binding_1",
            "project_id": "proj1",
            "connector_id": "fixture.source",
            "source_type": "market_signal",
            "external_ref": {"feed_id": "fixture-feed"},
            "display_name": "Fixture market feed",
            "pack_ids": ["market_intelligence"],
            "entity_hint_config": {"subject_kind": "product"},
            "enabled": True,
            "created_at": datetime(2026, 5, 4, 9, 3, tzinfo=UTC),
            "updated_at": datetime(2026, 5, 4, 9, 4, tzinfo=UTC),
        }
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_source_binding_store", return_value=fake_store),
    ):
        response = client.post(
            "/api/projects/proj1/connectors/source-bindings",
            json={
                "binding_id": "source_binding_1",
                "connector_id": "fixture.source",
                "source_type": "market_signal",
                "external_ref": {"feed_id": "fixture-feed"},
                "display_name": "Fixture market feed",
                "pack_ids": ["market_intelligence"],
                "entity_hint_config": {"subject_kind": "product"},
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["binding_id"] == "source_binding_1"
    assert payload["pack_ids"] == ["market_intelligence"]
    assert app.state.session.add.called
    assert app.state.session.commit.await_count == 1
    request = fake_store.create_binding.call_args.args[0]
    assert request.connector_id == "fixture.source"
    assert request.external_ref == {"feed_id": "fixture-feed"}


def test_create_project_source_binding_rejects_unknown_pack_id() -> None:
    app = _make_app()
    client = TestClient(app, raise_server_exceptions=True)
    fake_store = MagicMock()

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_source_binding_store", return_value=fake_store),
    ):
        response = client.post(
            "/api/projects/proj1/connectors/source-bindings",
            json={
                "connector_id": "fixture.source",
                "source_type": "market_signal",
                "external_ref": {"feed_id": "fixture-feed"},
                "display_name": "Fixture market feed",
                "pack_ids": ["missing_pack"],
            },
        )

    assert response.status_code == 400
    assert "missing_pack" in response.json()["detail"]
    assert not fake_store.create_binding.called


def test_create_project_source_binding_rejects_unknown_or_action_connector() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.create_binding = AsyncMock()

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_source_binding_store", return_value=fake_store),
    ):
        unknown_response = client.post(
            "/api/projects/proj1/connectors/source-bindings",
            json={
                "connector_id": "missing.source",
                "source_type": "market_signal",
                "display_name": "Missing source",
                "pack_ids": ["market_intelligence"],
            },
        )
        action_response = client.post(
            "/api/projects/proj1/connectors/source-bindings",
            json={
                "connector_id": LOCAL_RECORD_CONNECTOR_ID,
                "source_type": "market_signal",
                "display_name": "Action connector source",
                "pack_ids": ["market_intelligence"],
            },
        )

    assert unknown_response.status_code == 400
    assert "Unknown connector" in unknown_response.json()["detail"]
    assert action_response.status_code == 400
    assert "not a source connector" in action_response.json()["detail"]
    assert not fake_store.create_binding.called


def test_update_project_source_binding_patches_record() -> None:
    app = _make_app()
    client = TestClient(app, raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.update_binding = AsyncMock(
        return_value={
            "id": "source_binding_1",
            "project_id": "proj1",
            "connector_id": "fixture.source",
            "source_type": "market_signal",
            "external_ref": {"feed_id": "fixture-feed"},
            "display_name": "Disabled market feed",
            "pack_ids": ["market_intelligence"],
            "entity_hint_config": {},
            "enabled": False,
        }
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_source_binding_store", return_value=fake_store),
    ):
        response = client.patch(
            "/api/projects/proj1/connectors/source-bindings/source_binding_1",
            json={"display_name": "Disabled market feed", "enabled": False},
        )

    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert app.state.session.add.called
    binding_id, request = fake_store.update_binding.call_args.args
    assert binding_id == "source_binding_1"
    assert request.display_name == "Disabled market feed"
    assert request.enabled is False
