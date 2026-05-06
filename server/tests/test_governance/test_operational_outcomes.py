"""Tests for operational action outcome tracking."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hive.connectors.composition import build_default_connector_registry
from hive.connectors.fixture_publish import (
    FIXTURE_PUBLISH_ALLOWED_ACTION,
    FIXTURE_PUBLISH_CAPABILITY_ID,
    FIXTURE_PUBLISH_CONNECTOR_ID,
)
from hive.connectors.installations import ConnectorInstallationStore, ConnectorTargetBindingCreate
from hive.connectors.models import ConnectorOutcomeSyncRequest, ConnectorOutcomeSyncResult
from hive.governance.operational_outcomes import (
    OperationalOutcomeError,
    OperationalOutcomeRecordRequest,
    OperationalOutcomeStore,
    OperationalOutcomeSyncService,
)


class FakeScopedDB:
    def __init__(self, project_id: str = "proj1") -> None:
        self.scope = SimpleNamespace(project_id=project_id)
        self.rows: dict[str, list[dict[str, Any]]] = {
            "connector_target_bindings": [],
            "operational_action_executions": [],
            "operational_action_outcomes": [],
            "operational_action_audit_events": [],
        }
        self._next_outcome_id = 1

    async def get_by_id(self, table: str, row_id: object) -> dict[str, Any] | None:
        for row in self.rows[table]:
            if row.get("id") == row_id and row.get("project_id") == self.scope.project_id:
                return row
        return None

    async def query(self, table: str, **filters: object) -> list[dict[str, Any]]:
        scoped_filters = {**filters, "project_id": self.scope.project_id}
        return [row for row in self.rows[table] if all(row.get(key) == value for key, value in scoped_filters.items())]

    async def insert(self, table: str, **data: object) -> dict[str, Any]:
        row = {"id": self._next_outcome_id, "project_id": self.scope.project_id, **data}
        self._next_outcome_id += 1
        self.rows[table].append(row)
        return row

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        for row in self.rows[table]:
            if row.get("id") == row_id and row.get("project_id") == self.scope.project_id:
                row.update(data)
                return
        raise AssertionError(f"missing {table} row {row_id}")


def _execution(project_id: str = "proj1") -> dict[str, Any]:
    return {
        "id": 30,
        "project_id": project_id,
        "proposal_id": 20,
        "change_id": 10,
        "connector_id": "fixture.external_action",
        "status": "succeeded",
    }


class FakeOutcomeSyncConnector:
    connector_id = "fixture.external_action"

    def __init__(self, *, should_fail: bool = False) -> None:
        self.should_fail = should_fail

    def sync_outcome(self, request: ConnectorOutcomeSyncRequest) -> ConnectorOutcomeSyncResult:
        if self.should_fail:
            raise RuntimeError("fixture sync unavailable")
        return ConnectorOutcomeSyncResult(
            status="resolved",
            summary=f"Synced {request.execution_id}.",
            external_ref=request.external_ref,
            metadata={"sync_fixture": True},
        )


@pytest.mark.asyncio
async def test_record_execution_outcome_creates_latest_outcome() -> None:
    db = FakeScopedDB()
    db.rows["operational_action_executions"].append(_execution())

    row = await OperationalOutcomeStore(db).record_execution_outcome(  # type: ignore[arg-type]
        OperationalOutcomeRecordRequest(
            execution_id=30,
            status="resolved",
            summary="Owner confirmed follow-up completed.",
            observed_by="pm@example.com",
            observed_at=datetime(2026, 5, 4, 9, 0, tzinfo=UTC),
            external_ref={"system": "fixture.external_action", "id": "fixture-1"},
        )
    )

    assert row["outcome_key"] == "execution:30:latest"
    assert row["proposal_id"] == 20
    assert row["status"] == "resolved"
    assert row["connector_id"] == "fixture.external_action"
    assert row["observed_at"] == datetime(2026, 5, 4, 9, 0)
    assert row["external_ref"] == {"system": "fixture.external_action", "id": "fixture-1"}
    assert row["sync_status"] == "not_synced"
    assert db.rows["operational_action_audit_events"] == [
        {
            "id": 2,
            "project_id": "proj1",
            "proposal_id": 20,
            "execution_id": 30,
            "change_id": 10,
            "event_type": "outcome_recorded",
            "actor_id": "pm@example.com",
            "message": "Operational action outcome recorded as resolved.",
            "extra": {
                "outcome_id": 1,
                "outcome_key": "execution:30:latest",
                "status": "resolved",
                "source": "manual",
                "sync_status": "not_synced",
            },
        }
    ]


@pytest.mark.asyncio
async def test_record_execution_outcome_updates_latest_outcome_idempotently() -> None:
    db = FakeScopedDB()
    db.rows["operational_action_executions"].append(_execution())
    store = OperationalOutcomeStore(db)  # type: ignore[arg-type]

    first = await store.record_execution_outcome(OperationalOutcomeRecordRequest(execution_id=30, status="ignored"))
    second = await store.record_execution_outcome(
        OperationalOutcomeRecordRequest(execution_id=30, status="false_positive", summary="Not a real issue.")
    )

    assert first["id"] == second["id"]
    assert len(db.rows["operational_action_outcomes"]) == 1
    assert len(db.rows["operational_action_audit_events"]) == 2
    assert second["status"] == "false_positive"
    assert second["summary"] == "Not a real issue."


@pytest.mark.asyncio
async def test_record_execution_outcome_blocks_cross_project_execution() -> None:
    db = FakeScopedDB(project_id="proj1")
    db.rows["operational_action_executions"].append(_execution(project_id="proj2"))

    with pytest.raises(OperationalOutcomeError, match="not found"):
        await OperationalOutcomeStore(db).record_execution_outcome(  # type: ignore[arg-type]
            OperationalOutcomeRecordRequest(execution_id=30, status="resolved")
        )

    assert db.rows["operational_action_outcomes"] == []
    assert db.rows["operational_action_audit_events"] == []


@pytest.mark.asyncio
async def test_sync_execution_outcome_records_connector_observed_status() -> None:
    db = FakeScopedDB()
    db.rows["operational_action_executions"].append(
        {
            **_execution(),
            "external_ref": {"system": "fixture.external_action", "id": "fixture-1"},
        }
    )

    row = await OperationalOutcomeStore(db).sync_execution_outcome(  # type: ignore[arg-type]
        execution_id=30,
        connector=FakeOutcomeSyncConnector(),
        target_binding_id="fixture_binding",
        credential_handle="credential-handle://fixture",
    )

    assert row["status"] == "resolved"
    assert row["summary"] == "Synced 30."
    assert row["source"] == "connector_sync"
    assert row["sync_status"] == "succeeded"
    assert row["external_ref"] == {"system": "fixture.external_action", "id": "fixture-1"}
    assert row["extra"] == {"sync_fixture": True}


@pytest.mark.asyncio
async def test_sync_execution_outcome_failure_preserves_previous_status() -> None:
    db = FakeScopedDB()
    db.rows["operational_action_executions"].append(
        {
            **_execution(),
            "external_ref": {"system": "fixture.external_action", "id": "fixture-1"},
        }
    )
    store = OperationalOutcomeStore(db)  # type: ignore[arg-type]
    await store.record_execution_outcome(
        OperationalOutcomeRecordRequest(
            execution_id=30,
            status="escalated",
            summary="Owner is still working it.",
            metadata={"keep": "this"},
        )
    )

    row = await store.sync_execution_outcome(execution_id=30, connector=FakeOutcomeSyncConnector(should_fail=True))

    assert row["status"] == "escalated"
    assert row["summary"] == "Owner is still working it."
    assert row["sync_status"] == "failed"
    assert row["sync_error"] == "fixture sync unavailable"
    assert row["extra"]["keep"] == "this"
    assert row["extra"]["last_sync_failure"]["connector_id"] == "fixture.external_action"


@pytest.mark.asyncio
async def test_sync_execution_outcome_failure_preserves_previous_successful_sync() -> None:
    db = FakeScopedDB()
    db.rows["operational_action_executions"].append(
        {
            **_execution(),
            "external_ref": {"system": "fixture.external_action", "id": "fixture-1"},
        }
    )
    store = OperationalOutcomeStore(db)  # type: ignore[arg-type]
    first = await store.record_execution_outcome(
        OperationalOutcomeRecordRequest(
            execution_id=30,
            status="resolved",
            summary="Already resolved.",
            source="connector_sync",
            sync_status="succeeded",
        )
    )

    row = await store.sync_execution_outcome(execution_id=30, connector=FakeOutcomeSyncConnector(should_fail=True))

    assert row["id"] == first["id"]
    assert row["status"] == "resolved"
    assert row["sync_status"] == "succeeded"
    assert row["sync_error"] is None
    assert db.rows["operational_action_audit_events"][-1]["event_type"] == "outcome_sync_failed"
    assert db.rows["operational_action_audit_events"][-1]["extra"]["error_detail"] == "fixture sync unavailable"


@pytest.mark.asyncio
async def test_sync_execution_outcome_sanitizes_connector_failure() -> None:
    db = FakeScopedDB()
    db.rows["operational_action_executions"].append(
        {
            **_execution(),
            "external_ref": {"system": "fixture.external_action", "id": "fixture-1"},
        }
    )

    class SecretLeakingConnector(FakeOutcomeSyncConnector):
        def sync_outcome(self, request: ConnectorOutcomeSyncRequest) -> ConnectorOutcomeSyncResult:
            raise RuntimeError("upstream rejected token=super-secret-value")

    row = await OperationalOutcomeStore(db).sync_execution_outcome(  # type: ignore[arg-type]
        execution_id=30,
        connector=SecretLeakingConnector(),
    )

    assert row["sync_status"] == "failed"
    assert row["sync_error"] == "upstream rejected [REDACTED]"
    assert "super-secret-value" not in str(db.rows["operational_action_outcomes"])


@pytest.mark.asyncio
async def test_outcome_sync_service_syncs_eligible_fixture_execution(tmp_path: Path) -> None:
    db = FakeScopedDB()
    registry = build_default_connector_registry()
    binding = await ConnectorInstallationStore(db, registry).create_target_binding(  # type: ignore[arg-type]
        ConnectorTargetBindingCreate(
            binding_id="fixture-publish-binding",
            connector_id=FIXTURE_PUBLISH_CONNECTOR_ID,
            capability_id=FIXTURE_PUBLISH_CAPABILITY_ID,
            target_type="fixture_publish_target",
            target_ref={"channel": "proof"},
            display_name="Fixture publish proof",
            allowed_actions=[FIXTURE_PUBLISH_ALLOWED_ACTION],
            credential_ref="credential-handle://fixture/proof",
            enabled=True,
        )
    )
    db.rows["operational_action_executions"].append(
        {
            "id": 31,
            "project_id": "proj1",
            "proposal_id": 21,
            "change_id": 11,
            "connector_id": FIXTURE_PUBLISH_CONNECTOR_ID,
            "status": "succeeded",
            "dry_run_result": {"redacted_payload_preview": {"target_binding_id": binding.binding_id}},
            "result": {"target_binding_id": binding.binding_id, "external_id": "fixture-publish-1"},
            "external_ref": {"system": FIXTURE_PUBLISH_CONNECTOR_ID, "id": "fixture-publish-1"},
        }
    )
    service = OperationalOutcomeSyncService(
        project_id="proj1",
        workspace=tmp_path,
        outcome_store=OperationalOutcomeStore(db),  # type: ignore[arg-type]
        installation_store=ConnectorInstallationStore(db, registry),  # type: ignore[arg-type]
        connector_registry=registry,
    )

    result = await service.sync_eligible_executions()

    assert result.scanned_count == 1
    assert result.synced_count == 1
    assert result.failed_count == 0
    assert result.items[0].execution_id == 31
    outcome = db.rows["operational_action_outcomes"][0]
    assert outcome["status"] == "delivered"
    assert outcome["sync_status"] == "succeeded"
    assert outcome["external_ref"] == {"system": FIXTURE_PUBLISH_CONNECTOR_ID, "id": "fixture-publish-1"}
    assert outcome["extra"] == {
        "target_binding_id": "fixture-publish-binding",
        "target_type": "fixture_publish_target",
    }


@pytest.mark.asyncio
async def test_outcome_sync_service_skips_ineligible_executions(tmp_path: Path) -> None:
    db = FakeScopedDB()
    registry = build_default_connector_registry()
    db.rows["operational_action_executions"].extend(
        [
            {
                "id": 31,
                "project_id": "proj1",
                "proposal_id": 21,
                "change_id": 11,
                "connector_id": "local_record",
                "status": "succeeded",
                "result": {"target_binding_id": "local_record:project_workspace"},
            },
            {
                "id": 32,
                "project_id": "proj1",
                "proposal_id": 22,
                "change_id": 12,
                "connector_id": FIXTURE_PUBLISH_CONNECTOR_ID,
                "status": "succeeded",
                "result": {},
            },
        ]
    )
    service = OperationalOutcomeSyncService(
        project_id="proj1",
        workspace=tmp_path,
        outcome_store=OperationalOutcomeStore(db),  # type: ignore[arg-type]
        installation_store=ConnectorInstallationStore(db, registry),  # type: ignore[arg-type]
        connector_registry=registry,
    )

    result = await service.sync_eligible_executions()

    assert result.scanned_count == 2
    assert result.synced_count == 0
    assert result.skipped_count == 2
    assert [item.reason for item in result.items] == [
        "connector_does_not_support_status_sync",
        "missing_target_binding_id",
    ]
    assert db.rows["operational_action_outcomes"] == []


@pytest.mark.asyncio
async def test_outcome_sync_service_fails_closed_on_unsafe_credential_handle(tmp_path: Path) -> None:
    db = FakeScopedDB()
    registry = build_default_connector_registry()
    db.rows["connector_target_bindings"].append(
        {
            "id": "fixture-publish-binding",
            "project_id": "proj1",
            "connector_id": FIXTURE_PUBLISH_CONNECTOR_ID,
            "capability_id": FIXTURE_PUBLISH_CAPABILITY_ID,
            "target_type": "fixture_publish_target",
            "target_ref": {"channel": "proof"},
            "display_name": "Legacy unsafe fixture binding",
            "allowed_actions": [FIXTURE_PUBLISH_ALLOWED_ACTION],
            "approval_policy": {},
            "credential_ref": "sk-live-FAKE-SECRET-SENTINEL",
            "enabled": True,
        }
    )
    db.rows["operational_action_executions"].append(
        {
            "id": 31,
            "project_id": "proj1",
            "proposal_id": 21,
            "change_id": 11,
            "connector_id": FIXTURE_PUBLISH_CONNECTOR_ID,
            "status": "succeeded",
            "result": {"target_binding_id": "fixture-publish-binding", "external_id": "fixture-publish-1"},
            "external_ref": {"system": FIXTURE_PUBLISH_CONNECTOR_ID, "id": "fixture-publish-1"},
        }
    )
    service = OperationalOutcomeSyncService(
        project_id="proj1",
        workspace=tmp_path,
        outcome_store=OperationalOutcomeStore(db),  # type: ignore[arg-type]
        installation_store=ConnectorInstallationStore(db, registry),  # type: ignore[arg-type]
        connector_registry=registry,
    )

    result = await service.sync_eligible_executions()

    assert result.scanned_count == 1
    assert result.failed_count == 1
    assert result.items[0].status == "failed"
    assert result.items[0].error_detail == "credential_ref must not contain raw secret material."
    assert "FAKE-SECRET-SENTINEL" not in f"{result!r}"
    assert db.rows["operational_action_outcomes"] == []
