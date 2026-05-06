"""Tests for connector-backed operational action execution."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from hive.connectors.fixture_publish import (
    FIXTURE_PUBLISH_ALLOWED_ACTION,
    FIXTURE_PUBLISH_CAPABILITY_ID,
    FIXTURE_PUBLISH_CONNECTOR_ID,
)
from hive.connectors.models import ConnectorTargetBinding
from hive.governance.operational_actions import build_operational_action_metadata, load_demo_pack
from hive.governance.operational_execution import (
    BusinessActionDryRunResult,
    BusinessActionExecutionRequest,
    BusinessActionExecutionResult,
    LocalRecordConnector,
    OperationalActionExecutionService,
    OperationalExecutionError,
    compute_business_action_idempotency_key,
)
from hive.governance.operational_store import OperationalActionStore


class FakeScopedDB:
    def __init__(self) -> None:
        self.rows: dict[str, list[dict[str, Any]]] = {
            "operational_findings": [],
            "operational_action_proposals": [],
            "operational_action_executions": [],
            "operational_action_audit_events": [],
        }
        self.next_ids = {
            "operational_findings": 10,
            "operational_action_proposals": 20,
            "operational_action_executions": 30,
            "operational_action_audit_events": 40,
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
            "project_id": "proj1",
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
    metadata = build_operational_action_metadata(
        pack=pack,
        rule=pack.exception_rules[0],
        signal={
            "id": 31,
            "raw_content": "We may cancel before renewal next week.",
            "signal_type": "local_chat",
            "sender_name": "Morgan Lee",
            "created_at": datetime(2026, 5, 3, tzinfo=UTC),
            "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
        },
    ).to_json_map()
    metadata["review"] = {
        "decision": "approved",
        "approved_by": "pm@example.com",
        "comment": None,
        "reviewed_at": "2026-05-03T00:00:00+00:00",
    }
    return metadata


class RaisingConnector:
    connector_id = "raising_connector"
    supports_external_write = False

    def dry_run(self, request: BusinessActionExecutionRequest) -> BusinessActionDryRunResult:
        return BusinessActionDryRunResult(
            connector_id=self.connector_id,
            would_execute=True,
            summary=f"would handle {request.action_type}",
            redacted_payload_preview={"safe": True},
        )

    def execute(self, request: BusinessActionExecutionRequest) -> BusinessActionExecutionResult:
        raise OperationalExecutionError("connector failed after running state")


class SecretRaisingConnector:
    connector_id = "secret_raising_connector"
    supports_external_write = False

    def dry_run(self, request: BusinessActionExecutionRequest) -> BusinessActionDryRunResult:
        return BusinessActionDryRunResult(
            connector_id=self.connector_id,
            would_execute=True,
            summary=f"would handle {request.action_type}",
            redacted_payload_preview={"safe": True},
        )

    def execute(self, request: BusinessActionExecutionRequest) -> BusinessActionExecutionResult:
        raise OperationalExecutionError(
            "connector failed with secret=sk_live_DO_NOT_PERSIST_CONNECTOR_SECRET"
        )


class SecretFailedResultConnector:
    connector_id = "secret_failed_result_connector"
    supports_external_write = False

    def dry_run(self, request: BusinessActionExecutionRequest) -> BusinessActionDryRunResult:
        return BusinessActionDryRunResult(
            connector_id=self.connector_id,
            would_execute=True,
            summary=f"would handle {request.action_type}",
            redacted_payload_preview={"safe": True},
        )

    def execute(self, request: BusinessActionExecutionRequest) -> BusinessActionExecutionResult:
        return BusinessActionExecutionResult(
            status="failed",
            summary="failed after connector returned a terminal result",
            redacted_result={"safe": True},
            error_detail="terminal connector failure secret=sk_live_DO_NOT_PERSIST_CONNECTOR_SECRET",
        )


@pytest.mark.asyncio
async def test_execution_service_records_local_artifact_execution_and_audit(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    metadata = _metadata()

    result = await OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
    ).execute_approved_change(
        change_id=101,
        description="Renewal risk",
        metadata=metadata,
        approved_by="pm@example.com",
    )

    assert result.status == "applied"
    assert result.affected_paths == ("actions/customer-signal-triage.md",)
    assert (project_root / "actions" / "customer-signal-triage.md").exists()
    assert db.rows["operational_action_executions"][0]["status"] == "succeeded"
    assert db.rows["operational_action_proposals"][0]["status"] == "applied"
    assert any(row["event_type"] == "execution_succeeded" for row in db.rows["operational_action_audit_events"])
    assert any(
        row["event_type"] == "execution_succeeded" and row["proposal_id"] == 20
        for row in db.rows["operational_action_audit_events"]
    )


@pytest.mark.asyncio
async def test_execution_service_skips_duplicate_success_by_idempotency_key(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    metadata = _metadata()
    service = OperationalActionExecutionService(project_id="proj1", workspace=tmp_path, store=store)

    first = await service.execute_approved_change(
        change_id=101,
        description="Renewal risk",
        metadata=metadata,
        approved_by="pm@example.com",
    )
    second = await service.execute_approved_change(
        change_id=101,
        description="Renewal risk",
        metadata=metadata,
        approved_by="pm@example.com",
    )

    content = (tmp_path / "proj1" / "actions" / "customer-signal-triage.md").read_text(encoding="utf-8")
    assert first.status == "applied"
    assert second.details["idempotent_replay"] is True
    assert content.count("Approved business action #101") == 1
    assert len(db.rows["operational_action_executions"]) == 1


@pytest.mark.asyncio
async def test_execution_service_records_terminal_failure_when_connector_raises(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]

    service = OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
        connector=RaisingConnector(),
    )

    with pytest.raises(OperationalExecutionError, match="connector failed"):
        await service.execute_approved_change(
            change_id=101,
            description="Renewal risk",
            metadata=_metadata(),
            approved_by="pm@example.com",
        )

    assert db.rows["operational_action_executions"][0]["status"] == "failed"
    assert db.rows["operational_action_executions"][0]["error_detail"] == "connector failed after running state"
    assert db.rows["operational_action_proposals"][0]["status"] == "failed"
    assert any(row["event_type"] == "execution_failed" for row in db.rows["operational_action_audit_events"])
    assert any(row["event_type"] == "proposal_failed" for row in db.rows["operational_action_audit_events"])


@pytest.mark.asyncio
async def test_execution_service_redacts_secret_from_connector_exception_error_detail(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    sentinel = "sk_live_DO_NOT_PERSIST_CONNECTOR_SECRET"

    service = OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
        connector=SecretRaisingConnector(),
    )

    with pytest.raises(OperationalExecutionError) as exc_info:
        await service.execute_approved_change(
            change_id=101,
            description="Renewal risk",
            metadata=_metadata(),
            approved_by="pm@example.com",
        )

    assert sentinel not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)
    assert sentinel not in f"{db.rows['operational_action_executions']!r}"
    assert sentinel not in f"{db.rows['operational_action_audit_events']!r}"
    assert "[REDACTED]" in db.rows["operational_action_executions"][0]["error_detail"]


@pytest.mark.asyncio
async def test_execution_service_redacts_secret_from_failed_result_error_detail(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    sentinel = "sk_live_DO_NOT_PERSIST_CONNECTOR_SECRET"

    service = OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
        connector=SecretFailedResultConnector(),
    )

    with pytest.raises(OperationalExecutionError) as exc_info:
        await service.execute_approved_change(
            change_id=101,
            description="Renewal risk",
            metadata=_metadata(),
            approved_by="pm@example.com",
        )

    assert sentinel not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)
    assert sentinel not in f"{db.rows['operational_action_executions']!r}"
    assert sentinel not in f"{db.rows['operational_action_audit_events']!r}"
    assert "[REDACTED]" in db.rows["operational_action_executions"][0]["error_detail"]


@pytest.mark.asyncio
async def test_injected_connector_target_binding_still_enforces_project_scope(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    binding = ConnectorTargetBinding(
        binding_id="cross-project",
        project_id="other-project",
        connector_id=RaisingConnector.connector_id,
        capability_id="fixture.execute",
        target_type="fixture",
        target_ref={},
        display_name="Cross-project target",
        allowed_actions=[],
        enabled=True,
    )

    service = OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
        connector=RaisingConnector(),
        target_binding=binding,
    )

    with pytest.raises(OperationalExecutionError, match="project does not match"):
        await service.execute_approved_change(
            change_id=101,
            description="Renewal risk",
            metadata=_metadata(),
            approved_by="pm@example.com",
        )

    assert db.rows["operational_action_executions"][0]["status"] == "failed"
    assert db.rows["operational_action_executions"][0]["connector_id"] == RaisingConnector.connector_id


@pytest.mark.asyncio
async def test_execution_service_rejects_unsafe_target_binding_credential_ref(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    binding = ConnectorTargetBinding(
        binding_id="fixture-publish-unsafe",
        project_id="proj1",
        connector_id=FIXTURE_PUBLISH_CONNECTOR_ID,
        capability_id=FIXTURE_PUBLISH_CAPABILITY_ID,
        target_type="fixture_publish_space",
        target_ref={"channel": "fixture.default"},
        display_name="Unsafe fixture publish target",
        allowed_actions=[FIXTURE_PUBLISH_ALLOWED_ACTION],
        credential_ref="sk-live-FAKE-SECRET-SENTINEL",
        enabled=True,
    )

    service = OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
        target_binding=binding,
    )

    with pytest.raises(OperationalExecutionError, match="raw secret material"):
        await service.execute_approved_change(
            change_id=101,
            description="Publish reviewed artifact.",
            metadata=_metadata(),
            approved_by="pm@example.com",
        )

    assert db.rows["operational_action_executions"][0]["status"] == "failed"
    assert "FAKE-SECRET-SENTINEL" not in f"{db.rows['operational_action_executions']!r}"
    assert "FAKE-SECRET-SENTINEL" not in f"{db.rows['operational_action_audit_events']!r}"


def test_local_record_connector_dry_run_redacts_to_safe_preview(tmp_path: Path) -> None:
    connector = LocalRecordConnector(project_id="proj1", workspace=tmp_path)
    metadata = _metadata()
    operational = build_operational_action_metadata(
        pack=load_demo_pack("customer_signal_triage"),
        rule=load_demo_pack("customer_signal_triage").exception_rules[0],
        signal={
            "id": 32,
            "raw_content": "We may cancel before renewal next week.",
            "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
        },
    )
    idempotency_key = compute_business_action_idempotency_key(
        project_id="proj1",
        change_id=102,
        connector_id=connector.connector_id,
        metadata=operational,
    )

    from hive.governance.operational_execution import BusinessActionExecutionRequest

    preview = connector.dry_run(
        BusinessActionExecutionRequest(
            project_id="proj1",
            proposal_id="20",
            change_id="102",
            connector_id=connector.connector_id,
            action_type=operational.proposed_action.type,
            target=operational.proposed_action.target.model_dump(mode="json"),
            payload=operational.proposed_action.payload,
            idempotency_key=idempotency_key,
            approved_by="pm@example.com",
            approved_at=datetime.now(UTC),
            metadata=metadata,
            description="Renewal risk",
        )
    )

    assert preview.would_execute is True
    assert preview.redacted_payload_preview["path"] == "actions/customer-signal-triage.md"


def test_business_action_idempotency_key_includes_target_binding() -> None:
    pack = load_demo_pack("customer_signal_triage")
    operational = build_operational_action_metadata(
        pack=pack,
        rule=pack.exception_rules[0],
        signal={
            "id": 32,
            "raw_content": "We may cancel before renewal next week.",
            "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
        },
    )

    first_binding = compute_business_action_idempotency_key(
        project_id="proj1",
        change_id=102,
        connector_id="fixture.external_action",
        metadata=operational,
        target_binding_id="fixture.target.a",
    )
    second_binding = compute_business_action_idempotency_key(
        project_id="proj1",
        change_id=102,
        connector_id="fixture.external_action",
        metadata=operational,
        target_binding_id="fixture.target.b",
    )
    missing_binding = compute_business_action_idempotency_key(
        project_id="proj1",
        change_id=102,
        connector_id="fixture.external_action",
        metadata=operational,
        target_binding_id=None,
    )

    assert first_binding != second_binding
    assert first_binding != missing_binding
