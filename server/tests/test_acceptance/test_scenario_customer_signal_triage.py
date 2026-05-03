"""Customer signal triage benchmark scenarios.

These tests keep the demo scenario benchmarkable without relying on mutable
local runtime state from `.runtime/projects/customer_signal_triage_demo`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from hive.governance.operational_actions import (
    OperationalActionRuleProcessor,
    load_demo_pack,
    seed_pack_sample_signals,
)
from hive.governance.operational_execution import OperationalActionExecutionService
from hive.governance.operational_policy import ApprovalPolicy
from hive.governance.operational_store import OperationalActionStore


class FakeScopedDB:
    """Small scoped-DB stand-in for deterministic operational-action scenarios."""

    def __init__(self) -> None:
        self.rows: dict[str, list[dict[str, Any]]] = {
            "signal_queue": [],
            "agent_changes": [],
            "operational_findings": [],
            "operational_action_proposals": [],
            "operational_action_executions": [],
            "operational_action_audit_events": [],
        }
        self.next_ids = {
            "signal_queue": 1,
            "agent_changes": 100,
            "operational_findings": 200,
            "operational_action_proposals": 300,
            "operational_action_executions": 400,
            "operational_action_audit_events": 500,
        }

    async def query(self, table: str, **filters: object) -> list[dict[str, Any]]:
        if table not in self.rows:
            raise AssertionError(f"unexpected table {table}")
        return [
            row
            for row in self.rows[table]
            if all(row.get(key) == value for key, value in filters.items())
        ]

    async def insert(self, table: str, **data: object) -> dict[str, Any]:
        if table not in self.rows:
            raise AssertionError(f"unexpected insert table {table}")
        row = {
            "id": self.next_ids[table],
            "project_id": data.get("project_id", "customer_signal_triage_demo"),
            "created_at": datetime(2026, 5, 3, tzinfo=UTC),
            **data,
        }
        self.next_ids[table] += 1
        self.rows[table].append(row)
        return row

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        if table not in self.rows:
            raise AssertionError(f"unexpected update table {table}")
        for row in self.rows[table]:
            if row["id"] == row_id:
                row.update(data)
                return
        raise AssertionError(f"missing {table} row {row_id}")

    async def get_by_id(self, table: str, row_id: object) -> dict[str, Any] | None:
        if table not in self.rows:
            raise AssertionError(f"unexpected get table {table}")
        for row in self.rows[table]:
            if row["id"] == row_id:
                return row
        return None


def _pack():
    return load_demo_pack("customer_signal_triage")


def _processor(db: FakeScopedDB) -> OperationalActionRuleProcessor:
    return OperationalActionRuleProcessor(
        project_id="customer_signal_triage_demo",
        db=db,  # type: ignore[arg-type]
        approval_policy=ApprovalPolicy(approval_required=True, required_role="pm"),
    )


async def _seed_and_process(db: FakeScopedDB) -> None:
    await seed_pack_sample_signals(
        project_id="customer_signal_triage_demo",
        pack=_pack(),
        db=db,  # type: ignore[arg-type]
    )
    await _processor(db).process_pack(_pack())


def _approved_metadata(db: FakeScopedDB) -> dict[str, Any]:
    metadata = dict(db.rows["agent_changes"][0]["proposal_metadata"])
    metadata["review"] = {
        "decision": "approved",
        "approved_by": "demo-operator",
        "comment": "Benchmark approval",
        "reviewed_at": "2026-05-03T00:00:00+00:00",
    }
    return metadata


@pytest.mark.asyncio
async def test_customer_signal_triage_generates_pm_gated_proposal() -> None:
    db = FakeScopedDB()

    await _seed_and_process(db)

    assert len(db.rows["signal_queue"]) == 1
    assert db.rows["signal_queue"][0]["processed"] is True
    assert len(db.rows["agent_changes"]) == 1
    assert len(db.rows["operational_findings"]) == 1
    assert len(db.rows["operational_action_proposals"]) == 1
    proposal = db.rows["operational_action_proposals"][0]
    assert proposal["status"] == "pending"
    assert proposal["approval_policy"]["required_role"] == "pm"
    assert proposal["approval_policy"]["approval_required"] is True
    assert proposal["payload"]["application"]["path"] == "actions/customer-signal-triage.md"


@pytest.mark.asyncio
async def test_customer_signal_triage_deduplicates_reprocessed_signal() -> None:
    db = FakeScopedDB()
    await _seed_and_process(db)
    first_change_ids = [row["id"] for row in db.rows["agent_changes"]]
    db.rows["signal_queue"][0]["processed"] = False

    result = await _processor(db).process_pack(_pack())

    assert result.generated_change_ids == ()
    assert result.skipped_duplicate_signal_ids == (1,)
    assert [row["id"] for row in db.rows["agent_changes"]] == first_change_ids
    assert len(db.rows["operational_action_proposals"]) == 1
    assert db.rows["signal_queue"][0]["processed"] is True


@pytest.mark.asyncio
async def test_customer_signal_triage_approved_action_writes_local_record(tmp_path: Path) -> None:
    db = FakeScopedDB()
    (tmp_path / "customer_signal_triage_demo").mkdir()
    await _seed_and_process(db)
    metadata = _approved_metadata(db)

    result = await OperationalActionExecutionService(
        project_id="customer_signal_triage_demo",
        workspace=tmp_path,
        store=OperationalActionStore(db),  # type: ignore[arg-type]
    ).execute_approved_change(
        change_id=int(db.rows["agent_changes"][0]["id"]),
        description=str(db.rows["agent_changes"][0]["description"]),
        metadata=metadata,
        approved_by="demo-operator",
    )

    action_path = tmp_path / "customer_signal_triage_demo" / "actions" / "customer-signal-triage.md"
    content = action_path.read_text(encoding="utf-8")
    assert result.status == "applied"
    assert result.affected_paths == ("actions/customer-signal-triage.md",)
    assert "Approved business action #100" in content
    assert "Acme Retail" in content
    assert "Benchmark approval" in content
    assert db.rows["operational_action_executions"][0]["status"] == "succeeded"
    assert db.rows["operational_action_proposals"][0]["status"] == "applied"
    assert any(
        row["event_type"] == "execution_succeeded"
        for row in db.rows["operational_action_audit_events"]
    )


@pytest.mark.asyncio
async def test_customer_signal_triage_execution_is_idempotent(tmp_path: Path) -> None:
    db = FakeScopedDB()
    (tmp_path / "customer_signal_triage_demo").mkdir()
    await _seed_and_process(db)
    metadata = _approved_metadata(db)
    service = OperationalActionExecutionService(
        project_id="customer_signal_triage_demo",
        workspace=tmp_path,
        store=OperationalActionStore(db),  # type: ignore[arg-type]
    )

    first = await service.execute_approved_change(
        change_id=int(db.rows["agent_changes"][0]["id"]),
        description=str(db.rows["agent_changes"][0]["description"]),
        metadata=metadata,
        approved_by="demo-operator",
    )
    second = await service.execute_approved_change(
        change_id=int(db.rows["agent_changes"][0]["id"]),
        description=str(db.rows["agent_changes"][0]["description"]),
        metadata=metadata,
        approved_by="demo-operator",
    )

    action_path = tmp_path / "customer_signal_triage_demo" / "actions" / "customer-signal-triage.md"
    content = action_path.read_text(encoding="utf-8")
    assert first.status == "applied"
    assert second.status == "applied"
    assert second.details["idempotent_replay"] is True
    assert content.count("Approved business action #100") == 1
    assert len(db.rows["operational_action_executions"]) == 1
    assert any(
        row["event_type"] == "execution_retry_skipped"
        for row in db.rows["operational_action_audit_events"]
    )
