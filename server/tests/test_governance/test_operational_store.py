"""Tests for first-class operational action store compatibility bridge."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from hive.governance.operational_actions import (
    build_operational_action_metadata,
    build_operational_action_metadata_from_operational_rule,
    load_demo_pack,
    load_operational_pack,
)
from hive.governance.operational_policy import ApprovalPolicy
from hive.governance.operational_store import OperationalActionStore


class FakeScopedDB:
    def __init__(self) -> None:
        self.rows: dict[str, list[dict[str, Any]]] = {
            "operational_findings": [],
            "operational_action_proposals": [],
            "operational_action_executions": [],
            "operational_action_audit_events": [],
            "agent_changes": [],
        }
        self.next_ids = {
            "operational_findings": 10,
            "operational_action_proposals": 20,
            "operational_action_executions": 30,
            "operational_action_audit_events": 40,
            "agent_changes": 50,
        }

    async def query(self, table: str, **filters: object) -> list[dict[str, Any]]:
        return [
            row
            for row in self.rows[table]
            if all(row.get(key) == value for key, value in filters.items())
        ]

    async def insert(self, table: str, **data: object) -> dict[str, Any]:
        row = {
            "id": self.next_ids[table],
            "project_id": "project_alpha",
            "created_at": datetime(2026, 5, 3, tzinfo=UTC),
            **data,
        }
        self.next_ids[table] += 1
        self.rows[table].append(row)
        return row

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        for row in self.rows[table]:
            if row["id"] == row_id:
                row.update(data)
                return
        raise AssertionError(f"missing {table} row {row_id}")

    async def get_by_id(self, table: str, row_id: object) -> dict[str, Any] | None:
        for row in self.rows[table]:
            if row["id"] == row_id:
                return row
        return None


def _metadata() -> dict[str, Any]:
    pack = load_demo_pack("customer_signal_triage")
    return build_operational_action_metadata(
        pack=pack,
        rule=pack.exception_rules[0],
        signal={
            "id": 7,
            "raw_content": "We may cancel before renewal next week.",
            "signal_type": "local_chat",
            "sender_name": "Morgan Lee",
            "created_at": datetime(2026, 5, 3, tzinfo=UTC),
            "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
        },
    ).to_json_map()


@pytest.mark.asyncio
async def test_store_materializes_finding_proposal_and_audit_from_metadata() -> None:
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]

    result = await store.materialize_from_change(change_id=123, metadata=_metadata(), status="pending")

    assert result.created_finding is True
    assert result.created_proposal is True
    assert db.rows["operational_findings"][0]["subject_label"] == "Acme Retail"
    assert db.rows["operational_action_proposals"][0]["change_id"] == 123
    assert db.rows["operational_action_proposals"][0]["status"] == "pending"
    assert db.rows["operational_action_audit_events"][0]["event_type"] == "proposal_materialized"


@pytest.mark.asyncio
async def test_store_preserves_operational_pack_id_for_first_class_records() -> None:
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    pack = load_operational_pack("market_intelligence")
    metadata = build_operational_action_metadata_from_operational_rule(
        pack=pack,
        rule=pack.rules[0],
        signals=[
            {
                "id": 42,
                "raw_content": "Three negative feedback posts mention the new drink launch.",
                "signal_type": "market_signal",
                "sender_name": "Market feed",
                "created_at": datetime(2026, 5, 3, tzinfo=UTC),
                "extra": {"signal_label": "negative_feedback", "subject_label": "Summer Tea"},
            }
        ],
    ).to_json_map()

    await store.materialize_from_change(change_id=321, metadata=metadata, status="pending")

    finding = db.rows["operational_findings"][0]
    proposal = db.rows["operational_action_proposals"][0]
    assert finding["source_pack_id"] == "market_intelligence"
    assert "market_intelligence" in finding["finding_key"]
    assert "market_intelligence" in proposal["proposal_key"]


@pytest.mark.asyncio
async def test_store_materializes_project_approval_policy() -> None:
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]

    await store.materialize_from_change(
        change_id=123,
        metadata=_metadata(),
        status="pending",
        approval_policy=ApprovalPolicy(approval_required=True, required_role="admin"),
    )

    policy = db.rows["operational_action_proposals"][0]["approval_policy"]
    assert policy["approval_required"] is True
    assert policy["required_role"] == "admin"
    assert policy["policy"]["required_role"] == "admin"


@pytest.mark.asyncio
async def test_store_materialization_is_idempotent_by_proposal_key() -> None:
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]

    first = await store.materialize_from_change(change_id=123, metadata=_metadata(), status="pending")
    second = await store.materialize_from_change(change_id=124, metadata=_metadata(), status="approved")

    assert first.proposal_id == second.proposal_id
    assert second.created_proposal is False
    assert len(db.rows["operational_findings"]) == 1
    assert len(db.rows["operational_action_proposals"]) == 1
    assert db.rows["operational_action_proposals"][0]["change_id"] == 124
    assert db.rows["operational_action_proposals"][0]["status"] == "approved"


@pytest.mark.asyncio
async def test_store_create_execution_deduplicates_idempotency_key() -> None:
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    materialized = await store.materialize_from_change(change_id=123, metadata=_metadata(), status="pending")

    first = await store.create_execution(
        proposal_id=materialized.proposal_id,
        change_id=123,
        connector_id="local_record",
        idempotency_key="project_alpha:123:local_record",
    )
    second = await store.create_execution(
        proposal_id=materialized.proposal_id,
        change_id=123,
        connector_id="local_record",
        idempotency_key="project_alpha:123:local_record",
    )

    assert first["id"] == second["id"]
    assert len(db.rows["operational_action_executions"]) == 1


@pytest.mark.asyncio
async def test_store_create_execution_redacts_initial_error_detail() -> None:
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    materialized = await store.materialize_from_change(change_id=123, metadata=_metadata(), status="pending")
    sentinel = "sk_live_DO_NOT_PERSIST_CONNECTOR_SECRET"

    execution = await store.create_execution(
        proposal_id=materialized.proposal_id,
        change_id=123,
        connector_id="fixture.external_action",
        idempotency_key="project_alpha:123:fixture.external_action",
        status="failed",
        error_detail=f"connector failed secret={sentinel}",
    )

    assert sentinel not in execution["error_detail"]
    assert "[REDACTED]" in execution["error_detail"]
    assert sentinel not in f"{db.rows['operational_action_executions']!r}"


@pytest.mark.asyncio
async def test_store_execution_audit_links_connector_binding_and_redacted_external_ref() -> None:
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    materialized = await store.materialize_from_change(change_id=123, metadata=_metadata(), status="pending")

    execution = await store.create_execution(
        proposal_id=materialized.proposal_id,
        change_id=123,
        connector_id="fixture.external_action",
        idempotency_key="project_alpha:123:fixture.external_action",
        dry_run_result={
            "redacted_payload_preview": {
                "target_binding_id": "fixture.binding",
                "unsafe_secret_fixture": "sk_live_DO_NOT_PERSIST",
            }
        },
    )
    await store.update_execution(
        execution_id=execution["id"],
        status="succeeded",
        result={"target_binding_id": "fixture.binding", "unsafe_secret_fixture": "sk_live_DO_NOT_PERSIST"},
        external_ref={
            "system": "fixture.external_action",
            "id": "fixture-123",
            "label": "Fixture task",
            "secret_token": "sk_live_DO_NOT_PERSIST",
        },
        attempt_count=1,
    )

    audit_event = db.rows["operational_action_audit_events"][-1]
    assert audit_event["event_type"] == "execution_succeeded"
    assert audit_event["extra"] == {
        "status": "succeeded",
        "connector_id": "fixture.external_action",
        "attempt_count": 1,
        "target_binding_id": "fixture.binding",
        "external_ref": {
            "system": "fixture.external_action",
            "id": "fixture-123",
            "label": "Fixture task",
        },
    }
    assert "sk_live_DO_NOT_PERSIST" not in f"{audit_event!r}"
