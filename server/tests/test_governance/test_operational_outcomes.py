"""Tests for operational action outcome tracking."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from hive.connectors.models import ConnectorOutcomeSyncRequest, ConnectorOutcomeSyncResult
from hive.governance.operational_outcomes import (
    OperationalOutcomeError,
    OperationalOutcomeRecordRequest,
    OperationalOutcomeStore,
)


class FakeScopedDB:
    def __init__(self, project_id: str = "proj1") -> None:
        self.scope = SimpleNamespace(project_id=project_id)
        self.rows: dict[str, list[dict[str, Any]]] = {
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
