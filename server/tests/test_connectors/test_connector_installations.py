"""Tests for project-scoped connector installation and target binding storage."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from hive.connectors.composition import build_default_connector_registry
from hive.connectors.installations import (
    ConnectorInstallationCreate,
    ConnectorInstallationStore,
    ConnectorInstallationStoreError,
    ConnectorTargetBindingCreate,
    ConnectorTargetBindingUpdate,
)
from hive.connectors.local_record import (
    LOCAL_RECORD_ALLOWED_ACTION,
    LOCAL_RECORD_CAPABILITY_ID,
    LOCAL_RECORD_CONNECTOR_ID,
)
from hive.connectors.source import FIXTURE_SOURCE_CONNECTOR_ID


class FakeScopedDB:
    def __init__(self, project_id: str = "proj1") -> None:
        self.scope = SimpleNamespace(project_id=project_id)
        self.rows: dict[str, list[dict[str, Any]]] = {
            "connector_installations": [],
            "connector_target_bindings": [],
        }
        self._next_installation_id = 1

    async def query(self, table: str, **filters: object) -> list[dict[str, Any]]:
        scoped_filters = {**filters, "project_id": self.scope.project_id}
        return [
            row
            for row in self.rows[table]
            if row.get("deleted_at") is None and all(row.get(key) == value for key, value in scoped_filters.items())
        ]

    async def insert(self, table: str, **data: object) -> dict[str, Any]:
        row = {"project_id": self.scope.project_id, "deleted_at": None, **data}
        if "id" not in row:
            row["id"] = f"conn_inst_{self._next_installation_id}"
            self._next_installation_id += 1
        self.rows[table].append(row)
        return row

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        for row in self.rows[table]:
            if row.get("id") == row_id and row.get("project_id") == self.scope.project_id:
                row.update(data)
                return
        raise AssertionError(f"missing {table} row {row_id}")

    async def get_by_id(self, table: str, row_id: object) -> dict[str, Any] | None:
        for row in self.rows[table]:
            if (
                row.get("id") == row_id
                and row.get("project_id") == self.scope.project_id
                and row.get("deleted_at") is None
            ):
                return row
        return None


@pytest.mark.asyncio
async def test_install_connector_is_project_scoped_and_idempotent() -> None:
    db = FakeScopedDB()
    store = ConnectorInstallationStore(db, build_default_connector_registry())  # type: ignore[arg-type]
    request = ConnectorInstallationCreate(
        connector_id=LOCAL_RECORD_CONNECTOR_ID,
        version="builtin",
        installed_by="admin@example.com",
        installed_at=datetime(2026, 5, 4, 9, 0, tzinfo=UTC),
        config={"mode": "workspace"},
    )

    first = await store.install_connector(request)
    second = await store.install_connector(request.model_copy(update={"status": "disabled"}))
    disabled = await store.list_installations(status="disabled")

    assert first["id"] == second["id"]
    assert len(db.rows["connector_installations"]) == 1
    assert disabled == [second]
    assert second["project_id"] == "proj1"
    assert second["connector_id"] == LOCAL_RECORD_CONNECTOR_ID
    assert second["installed_at"] == datetime(2026, 5, 4, 9, 0)
    assert second["status"] == "disabled"


@pytest.mark.asyncio
async def test_create_target_binding_returns_execution_contract_and_lists_in_scope() -> None:
    db = FakeScopedDB()
    store = ConnectorInstallationStore(db, build_default_connector_registry())  # type: ignore[arg-type]

    binding = await store.create_target_binding(
        ConnectorTargetBindingCreate(
            binding_id="local_record.ops",
            connector_id=LOCAL_RECORD_CONNECTOR_ID,
            capability_id=LOCAL_RECORD_CAPABILITY_ID,
            target_type="project_workspace",
            target_ref={"path": "actions/customer-signal-triage.md"},
            display_name="Project action log",
            allowed_actions=[LOCAL_RECORD_ALLOWED_ACTION],
            credential_ref="credential-handle://local-record",
            approval_policy={"policy_ref": "default.business_action"},
        )
    )
    rows = await store.list_target_bindings(connector_id=LOCAL_RECORD_CONNECTOR_ID, enabled=True)

    assert binding.binding_id == "local_record.ops"
    assert binding.project_id == "proj1"
    assert binding.connector_id == LOCAL_RECORD_CONNECTOR_ID
    assert binding.capability_id == LOCAL_RECORD_CAPABILITY_ID
    assert binding.target_ref == {"path": "actions/customer-signal-triage.md"}
    assert binding.allowed_actions == [LOCAL_RECORD_ALLOWED_ACTION]
    assert binding.approval_policy_ref == "default.business_action"
    assert rows == [binding]


@pytest.mark.asyncio
async def test_create_target_binding_rejects_raw_secret_credential_ref() -> None:
    db = FakeScopedDB()
    store = ConnectorInstallationStore(db, build_default_connector_registry())  # type: ignore[arg-type]

    with pytest.raises(ConnectorInstallationStoreError, match="raw secret"):
        await store.create_target_binding(
            ConnectorTargetBindingCreate(
                binding_id="local_record.secret",
                connector_id=LOCAL_RECORD_CONNECTOR_ID,
                capability_id=LOCAL_RECORD_CAPABILITY_ID,
                target_type="project_workspace",
                target_ref={"path": "actions/customer-signal-triage.md"},
                display_name="Unsafe credential",
                allowed_actions=[LOCAL_RECORD_ALLOWED_ACTION],
                credential_ref="sk-live-do-not-store",
                approval_policy={"policy_ref": "default.business_action"},
            )
        )


@pytest.mark.asyncio
async def test_target_binding_cross_project_lookup_is_blocked() -> None:
    db = FakeScopedDB(project_id="proj1")
    db.rows["connector_target_bindings"].append(
        {
            "id": "binding-other",
            "project_id": "proj2",
            "deleted_at": None,
            "connector_id": LOCAL_RECORD_CONNECTOR_ID,
            "capability_id": LOCAL_RECORD_CAPABILITY_ID,
            "target_type": "project_workspace",
            "target_ref": {},
            "display_name": "Other project",
            "allowed_actions": [LOCAL_RECORD_ALLOWED_ACTION],
            "credential_ref": None,
            "approval_policy": {},
            "enabled": True,
        }
    )
    store = ConnectorInstallationStore(db, build_default_connector_registry())  # type: ignore[arg-type]

    assert await store.get_target_binding("binding-other") is None
    assert await store.list_target_bindings() == []


@pytest.mark.asyncio
async def test_target_binding_rejects_raw_secret_fields() -> None:
    db = FakeScopedDB()
    store = ConnectorInstallationStore(db, build_default_connector_registry())  # type: ignore[arg-type]
    sentinel = "sk_live_DO_NOT_PERSIST"

    with pytest.raises(ConnectorInstallationStoreError, match="credential_ref handles"):
        await store.create_target_binding(
            ConnectorTargetBindingCreate(
                connector_id=LOCAL_RECORD_CONNECTOR_ID,
                capability_id=LOCAL_RECORD_CAPABILITY_ID,
                target_type="project_workspace",
                target_ref={"api_key": sentinel},
                display_name="Unsafe target",
            )
        )

    assert db.rows["connector_target_bindings"] == []
    assert sentinel not in f"{db.rows!r}"


@pytest.mark.asyncio
async def test_target_binding_rejects_unknown_capability() -> None:
    db = FakeScopedDB()
    store = ConnectorInstallationStore(db, build_default_connector_registry())  # type: ignore[arg-type]

    with pytest.raises(ConnectorInstallationStoreError, match="does not declare capability"):
        await store.create_target_binding(
            ConnectorTargetBindingCreate(
                connector_id=LOCAL_RECORD_CONNECTOR_ID,
                capability_id="missing.capability",
                target_type="project_workspace",
                target_ref={},
                display_name="Wrong capability",
            )
        )


@pytest.mark.asyncio
async def test_target_binding_rejects_source_connector() -> None:
    db = FakeScopedDB()
    store = ConnectorInstallationStore(db, build_default_connector_registry())  # type: ignore[arg-type]

    with pytest.raises(ConnectorInstallationStoreError, match="does not support target bindings"):
        await store.create_target_binding(
            ConnectorTargetBindingCreate(
                connector_id=FIXTURE_SOURCE_CONNECTOR_ID,
                capability_id="fixture.read",
                target_type="source",
                target_ref={},
                display_name="Invalid source target",
            )
        )

    assert db.rows["connector_target_bindings"] == []


@pytest.mark.asyncio
async def test_update_target_binding_patches_allowed_fields() -> None:
    db = FakeScopedDB()
    store = ConnectorInstallationStore(db, build_default_connector_registry())  # type: ignore[arg-type]
    await store.create_target_binding(
        ConnectorTargetBindingCreate(
            binding_id="local_record.ops",
            connector_id=LOCAL_RECORD_CONNECTOR_ID,
            capability_id=LOCAL_RECORD_CAPABILITY_ID,
            target_type="project_workspace",
            target_ref={"path": "actions/original.md"},
            display_name="Original target",
            allowed_actions=[LOCAL_RECORD_ALLOWED_ACTION],
            enabled=True,
        )
    )

    binding = await store.update_target_binding(
        "local_record.ops",
        ConnectorTargetBindingUpdate(
            target_ref={"path": "actions/updated.md"},
            display_name="Updated target",
            enabled=False,
        ),
    )

    assert binding is not None
    assert binding.binding_id == "local_record.ops"
    assert binding.target_ref == {"path": "actions/updated.md"}
    assert binding.display_name == "Updated target"
    assert binding.allowed_actions == [LOCAL_RECORD_ALLOWED_ACTION]
    assert binding.enabled is False


@pytest.mark.asyncio
async def test_update_target_binding_rejects_secret_fields_without_mutation() -> None:
    db = FakeScopedDB()
    store = ConnectorInstallationStore(db, build_default_connector_registry())  # type: ignore[arg-type]
    await store.create_target_binding(
        ConnectorTargetBindingCreate(
            binding_id="local_record.ops",
            connector_id=LOCAL_RECORD_CONNECTOR_ID,
            capability_id=LOCAL_RECORD_CAPABILITY_ID,
            target_type="project_workspace",
            target_ref={"path": "actions/original.md"},
            display_name="Original target",
        )
    )

    with pytest.raises(ConnectorInstallationStoreError, match="credential_ref handles"):
        await store.update_target_binding(
            "local_record.ops",
            ConnectorTargetBindingUpdate(target_ref={"token": "do-not-persist"}),
        )

    assert db.rows["connector_target_bindings"][0]["target_ref"] == {"path": "actions/original.md"}
