"""Tests for the connector registry and local_record target binding substrate."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from hive.connectors.composition import build_default_connector_registry
from hive.connectors.feishu_base import (
    FEISHU_BASE_RECORD_ALLOWED_ACTION,
    FEISHU_BASE_RECORD_CAPABILITY_ID,
    FEISHU_BASE_RECORD_CONNECTOR_ID,
    FEISHU_BASE_RECORD_CREDENTIAL_HANDLE,
    FeishuBaseRecordConnector,
    FeishuBaseRecordCreateResult,
    FeishuBaseRecordState,
)
from hive.connectors.feishu_message import (
    FEISHU_MESSAGE_ALLOWED_ACTION,
    FEISHU_MESSAGE_CAPABILITY_ID,
    FEISHU_MESSAGE_CONNECTOR_ID,
    FEISHU_MESSAGE_CREDENTIAL_HANDLE,
    FeishuMessageConnector,
)
from hive.connectors.feishu_source import FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID
from hive.connectors.fixture_action import (
    FIXTURE_EXTERNAL_ACTION_CAPABILITY_ID,
    FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
    FIXTURE_EXTERNAL_ALLOWED_ACTION,
)
from hive.connectors.fixture_publish import (
    FIXTURE_PUBLISH_ALLOWED_ACTION,
    FIXTURE_PUBLISH_CAPABILITY_ID,
    FIXTURE_PUBLISH_CONNECTOR_ID,
)
from hive.connectors.local_record import (
    LOCAL_RECORD_ALLOWED_ACTION,
    LOCAL_RECORD_CAPABILITY_ID,
    LOCAL_RECORD_CONNECTOR_ID,
    default_local_record_target_binding,
)
from hive.connectors.models import ConnectorFactoryContext, ConnectorOutcomeSyncRequest, ConnectorTargetBinding
from hive.connectors.registry import ConnectorRegistry, ConnectorRegistryError
from hive.connectors.source import FIXTURE_SOURCE_CONNECTOR_ID, SCHEDULE_TRIGGER_SOURCE_CONNECTOR_ID
from hive.governance.operational_execution import OperationalActionExecutionService, OperationalExecutionError
from hive.governance.operational_store import OperationalActionStore
from tests.test_governance.test_operational_execution import FakeScopedDB, _metadata


def _connector_context(*, project_id: str, connector_id: str) -> ConnectorFactoryContext:
    return ConnectorFactoryContext(
        project_id=project_id,
        workspace=Path("/tmp/openhive-registry-test"),
        target_binding=ConnectorTargetBinding(
            binding_id="fixture.binding",
            project_id=project_id,
            connector_id=connector_id,
            capability_id="fixture.read",
            target_type="fixture",
            target_ref={},
            display_name="Fixture binding",
            allowed_actions=[],
            enabled=True,
        ),
    )


def test_registry_lists_local_record_descriptor() -> None:
    registry = build_default_connector_registry()

    descriptors = registry.list_descriptors()

    assert [descriptor.connector_id for descriptor in descriptors] == [
        FEISHU_BASE_RECORD_CONNECTOR_ID,
        FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
        FEISHU_MESSAGE_CONNECTOR_ID,
        FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
        FIXTURE_PUBLISH_CONNECTOR_ID,
        FIXTURE_SOURCE_CONNECTOR_ID,
        LOCAL_RECORD_CONNECTOR_ID,
        SCHEDULE_TRIGGER_SOURCE_CONNECTOR_ID,
    ]
    descriptor = registry.get_descriptor(LOCAL_RECORD_CONNECTOR_ID)
    assert descriptor.capabilities == [LOCAL_RECORD_CAPABILITY_ID]
    assert descriptor.external_write is False
    assert descriptor.supports_dry_run is True
    assert descriptor.supports_idempotency is True
    assert descriptor.credential_classes == []
    fixture_descriptor = registry.get_descriptor(FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID)
    assert fixture_descriptor.external_write is True
    assert fixture_descriptor.supports_dry_run is True
    assert fixture_descriptor.supports_status_sync is True
    publish_descriptor = registry.get_descriptor(FIXTURE_PUBLISH_CONNECTOR_ID)
    assert publish_descriptor.connector_type == "publish"
    assert publish_descriptor.external_write is True
    assert publish_descriptor.capabilities == [FIXTURE_PUBLISH_CAPABILITY_ID]
    feishu_descriptor = registry.get_descriptor(FEISHU_MESSAGE_CONNECTOR_ID)
    assert feishu_descriptor.connector_type == "publish"
    assert feishu_descriptor.external_write is True
    assert feishu_descriptor.capabilities == [FEISHU_MESSAGE_CAPABILITY_ID]
    assert feishu_descriptor.supports_status_sync is True
    assert feishu_descriptor.credential_classes == ["feishu.channel"]
    feishu_base_descriptor = registry.get_descriptor(FEISHU_BASE_RECORD_CONNECTOR_ID)
    assert feishu_base_descriptor.connector_type == "action"
    assert feishu_base_descriptor.external_write is True
    assert feishu_base_descriptor.capabilities == [FEISHU_BASE_RECORD_CAPABILITY_ID]
    assert feishu_base_descriptor.supports_status_sync is True
    assert feishu_base_descriptor.credential_classes == ["feishu.base"]
    source_descriptor = registry.get_descriptor(FIXTURE_SOURCE_CONNECTOR_ID)
    assert source_descriptor.connector_type == "source"
    assert source_descriptor.external_write is False
    assert "market_signal.read" in source_descriptor.capabilities
    schedule_descriptor = registry.get_descriptor(SCHEDULE_TRIGGER_SOURCE_CONNECTOR_ID)
    assert schedule_descriptor.connector_type == "source"
    assert schedule_descriptor.external_write is False
    assert schedule_descriptor.supports_idempotency is True
    assert "schedule.trigger" in schedule_descriptor.capabilities


def test_registry_resolves_source_connectors_and_keeps_them_action_fail_closed() -> None:
    registry = build_default_connector_registry()

    connector = registry.create_source_connector(FIXTURE_SOURCE_CONNECTOR_ID)

    assert connector.connector_id == FIXTURE_SOURCE_CONNECTOR_ID
    with pytest.raises(ConnectorRegistryError, match="cannot execute business actions"):
        registry.create_action_connector(
            FIXTURE_SOURCE_CONNECTOR_ID,
            _connector_context(project_id="proj1", connector_id=FIXTURE_SOURCE_CONNECTOR_ID),
        )


def test_registry_unknown_connector_fails_closed() -> None:
    registry = ConnectorRegistry()

    with pytest.raises(ConnectorRegistryError, match="Unknown connector"):
        registry.get_descriptor("missing.connector")


@pytest.mark.asyncio
async def test_execution_service_resolves_local_record_through_registry(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]

    result = await OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
        connector_registry=build_default_connector_registry(),
    ).execute_approved_change(
        change_id=101,
        description="Renewal risk",
        metadata=_metadata(),
        approved_by="pm@example.com",
    )

    execution = db.rows["operational_action_executions"][0]
    assert result.status == "applied"
    assert result.details["connector_id"] == LOCAL_RECORD_CONNECTOR_ID
    assert result.details["target_binding_id"] == "local_record.default"
    assert execution["connector_id"] == LOCAL_RECORD_CONNECTOR_ID
    assert execution["dry_run_result"]["redacted_payload_preview"]["target_binding_id"] == "local_record.default"
    assert execution["result"]["target_binding_id"] == "local_record.default"


@pytest.mark.asyncio
async def test_execution_service_unknown_connector_records_failed_execution(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]

    with pytest.raises(OperationalExecutionError, match="Unknown connector"):
        await OperationalActionExecutionService(
            project_id="proj1",
            workspace=tmp_path,
            store=store,
            connector_registry=build_default_connector_registry(),
            connector_id="missing.connector",
        ).execute_approved_change(
            change_id=101,
            description="Renewal risk",
            metadata=_metadata(),
            approved_by="pm@example.com",
        )

    execution = db.rows["operational_action_executions"][0]
    assert execution["connector_id"] == "missing.connector"
    assert execution["status"] == "failed"
    assert "Unknown connector" in execution["error_detail"]
    assert not (tmp_path / "proj1" / "actions" / "customer-signal-triage.md").exists()


@pytest.mark.asyncio
async def test_local_record_target_binding_project_isolation_fails_closed(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    binding = default_local_record_target_binding("other-project")

    with pytest.raises(OperationalExecutionError, match="project does not match"):
        await OperationalActionExecutionService(
            project_id="proj1",
            workspace=tmp_path,
            store=store,
            target_binding=binding,
        ).execute_approved_change(
            change_id=101,
            description="Renewal risk",
            metadata=_metadata(),
            approved_by="pm@example.com",
        )

    execution = db.rows["operational_action_executions"][0]
    assert execution["status"] == "failed"
    assert not (tmp_path / "proj1" / "actions" / "customer-signal-triage.md").exists()


@pytest.mark.asyncio
async def test_local_record_binding_redacts_target_ref_sentinel(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    sentinel = "sk_live_DO_NOT_PERSIST_CONNECTOR_SECRET"
    binding = ConnectorTargetBinding(
        binding_id="local_record.fixture",
        project_id="proj1",
        connector_id=LOCAL_RECORD_CONNECTOR_ID,
        capability_id=LOCAL_RECORD_CAPABILITY_ID,
        target_type="project_workspace",
        target_ref={"unsafe_secret_fixture": sentinel},
        display_name="Fixture local target",
        allowed_actions=[LOCAL_RECORD_ALLOWED_ACTION],
        credential_ref="credential-handle://fixture",
        enabled=True,
    )

    await OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
        target_binding=binding,
    ).execute_approved_change(
        change_id=101,
        description="Renewal risk",
        metadata=_metadata(),
        approved_by="pm@example.com",
    )

    execution = db.rows["operational_action_executions"][0]
    audit_rows = db.rows["operational_action_audit_events"]
    persisted = f"{execution!r}\n{audit_rows!r}"
    assert sentinel not in persisted
    assert execution["dry_run_result"]["redacted_payload_preview"] == {
        "path": "actions/customer-signal-triage.md",
        "mode": "append",
        "target_binding_id": "local_record.fixture",
    }
    assert execution["result"] == {
        "path": "actions/customer-signal-triage.md",
        "mode": "append",
        "target_binding_id": "local_record.fixture",
    }


@pytest.mark.asyncio
async def test_fixture_external_connector_requires_explicit_target_binding(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]

    with pytest.raises(OperationalExecutionError, match="requires an enabled project target binding"):
        await OperationalActionExecutionService(
            project_id="proj1",
            workspace=tmp_path,
            store=store,
            connector_id=FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
        ).execute_approved_change(
            change_id=101,
            description="Renewal risk",
            metadata=_metadata(),
            approved_by="pm@example.com",
        )

    execution = db.rows["operational_action_executions"][0]
    assert execution["connector_id"] == FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID
    assert execution["status"] == "failed"


@pytest.mark.asyncio
async def test_publish_proposal_requires_explicit_target_binding_without_local_fallback(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    metadata = _metadata()
    metadata["proposed_action"]["type"] = "propose_publish_report"
    metadata["proposed_action"]["payload"] = {
        "artifact_kind": "report",
        "requires_review_before_publish": True,
        "requires_target_binding": True,
    }

    with pytest.raises(OperationalExecutionError, match="requires an explicit connector target binding"):
        await OperationalActionExecutionService(
            project_id="proj1",
            workspace=tmp_path,
            store=store,
        ).execute_approved_change(
            change_id=101,
            description="Publish reviewed artifact",
            metadata=metadata,
            approved_by="pm@example.com",
        )

    execution = db.rows["operational_action_executions"][0]
    assert execution["connector_id"] == "unresolved"
    assert execution["status"] == "failed"
    assert not (tmp_path / "proj1" / "actions" / "customer-signal-triage.md").exists()


@pytest.mark.asyncio
async def test_fixture_external_connector_executes_with_redacted_result_and_idempotency(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    sentinel = "fixture-secret-DO-NOT-PERSIST"
    binding = ConnectorTargetBinding(
        binding_id="fixture_binding",
        project_id="proj1",
        connector_id=FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
        capability_id=FIXTURE_EXTERNAL_ACTION_CAPABILITY_ID,
        target_type="fixture_task_space",
        target_ref={"external_ref": "fixture-space", "sentinel": sentinel},
        display_name="Fixture task target",
        allowed_actions=[FIXTURE_EXTERNAL_ALLOWED_ACTION],
        credential_ref="credential-handle://fixture",
        enabled=True,
    )
    service = OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
        connector_id=FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
        target_binding=binding,
    )

    first = await service.execute_approved_change(
        change_id=101,
        description="Renewal risk",
        metadata=_metadata(),
        approved_by="pm@example.com",
    )
    second = await service.execute_approved_change(
        change_id=101,
        description="Renewal risk",
        metadata=_metadata(),
        approved_by="pm@example.com",
    )

    execution = db.rows["operational_action_executions"][0]
    persisted = f"{execution!r}\n{db.rows['operational_action_audit_events']!r}"
    assert first.status == "applied"
    assert second.details["idempotent_replay"] is True
    assert len(db.rows["operational_action_executions"]) == 1
    assert execution["status"] == "succeeded"
    assert execution["affected_paths"] == []
    assert execution["external_ref"]["system"] == FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID
    assert execution["dry_run_result"]["redacted_payload_preview"] == {
        "target_binding_id": "fixture_binding",
        "target_type": "fixture_task_space",
        "action_type": "notify_owner",
    }
    assert execution["result"]["target_binding_id"] == "fixture_binding"
    assert sentinel not in persisted


@pytest.mark.asyncio
async def test_fixture_external_connector_retryable_failure_remains_visible(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    sentinel = "fixture-retry-secret-DO-NOT-PERSIST"
    binding = ConnectorTargetBinding(
        binding_id="fixture_retry_binding",
        project_id="proj1",
        connector_id=FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
        capability_id=FIXTURE_EXTERNAL_ACTION_CAPABILITY_ID,
        target_type="fixture_task_space",
        target_ref={"fixture_execute_status": "retryable", "sentinel": sentinel},
        display_name="Fixture retry target",
        allowed_actions=[FIXTURE_EXTERNAL_ALLOWED_ACTION],
        credential_ref="credential-handle://fixture",
        enabled=True,
    )

    with pytest.raises(OperationalExecutionError, match="simulated retryable"):
        await OperationalActionExecutionService(
            project_id="proj1",
            workspace=tmp_path,
            store=store,
            connector_id=FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
            target_binding=binding,
        ).execute_approved_change(
            change_id=101,
            description="Renewal risk",
            metadata=_metadata(),
            approved_by="pm@example.com",
        )

    execution = db.rows["operational_action_executions"][0]
    proposal = db.rows["operational_action_proposals"][0]
    persisted = f"{execution!r}\n{proposal!r}\n{db.rows['operational_action_audit_events']!r}"
    assert execution["status"] == "retryable"
    assert execution["dry_run_result"]["redacted_payload_preview"]["target_binding_id"] == "fixture_retry_binding"
    assert execution["result"]["simulated_status"] == "retryable"
    assert proposal["status"] == "retryable"
    assert sentinel not in persisted


@pytest.mark.asyncio
async def test_fixture_publish_connector_executes_with_redacted_result(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    sentinel = "fixture-publish-secret-DO-NOT-PERSIST"
    metadata = _metadata()
    metadata["proposed_action"]["type"] = FIXTURE_PUBLISH_ALLOWED_ACTION
    metadata["proposed_action"]["payload"] = {
        "connector_id": FIXTURE_PUBLISH_CONNECTOR_ID,
        "artifact_kind": "briefing",
        "requires_review_before_publish": True,
        "requires_target_binding": True,
    }
    binding = ConnectorTargetBinding(
        binding_id="fixture_publish_binding",
        project_id="proj1",
        connector_id=FIXTURE_PUBLISH_CONNECTOR_ID,
        capability_id=FIXTURE_PUBLISH_CAPABILITY_ID,
        target_type="fixture_publish_space",
        target_ref={"external_ref": "fixture-publish-space", "sentinel": sentinel},
        display_name="Fixture publish target",
        allowed_actions=[FIXTURE_PUBLISH_ALLOWED_ACTION],
        credential_ref="credential-handle://fixture-publish",
        enabled=True,
    )

    result = await OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
        target_binding=binding,
    ).execute_approved_change(
        change_id=101,
        description="Publish reviewed artifact",
        metadata=metadata,
        approved_by="pm@example.com",
    )

    execution = db.rows["operational_action_executions"][0]
    persisted = f"{execution!r}\n{db.rows['operational_action_audit_events']!r}"
    assert result.status == "applied"
    assert execution["connector_id"] == FIXTURE_PUBLISH_CONNECTOR_ID
    assert execution["status"] == "succeeded"
    assert execution["affected_paths"] == []
    assert execution["external_ref"]["system"] == FIXTURE_PUBLISH_CONNECTOR_ID
    assert execution["dry_run_result"]["redacted_payload_preview"] == {
        "target_binding_id": "fixture_publish_binding",
        "target_type": "fixture_publish_space",
        "action_type": FIXTURE_PUBLISH_ALLOWED_ACTION,
        "artifact_kind": "briefing",
    }
    assert execution["result"]["target_binding_id"] == "fixture_publish_binding"
    assert execution["result"]["artifact_kind"] == "briefing"
    assert sentinel not in persisted


class _FakeFeishuSendResult:
    def __init__(self, *, message_id: str = "om_live_proof_message", request_id: str | None = "req_1") -> None:
        self.message_id = message_id
        self.request_id = request_id


class _FakeFeishuMessageStateResult:
    def __init__(
        self,
        *,
        message_id: str = "om_live_proof_message",
        chat_id: str | None = "oc_safe_test_chat",
        status: str = "message_exists",
        deleted: bool = False,
    ) -> None:
        self.message_id = message_id
        self.chat_id = chat_id
        self.status = status
        self.summary = "Feishu message exists in the bound chat."
        self.observed_at = datetime(2026, 5, 7, 9, 30, tzinfo=UTC)
        self.deleted = deleted
        self.updated = False
        self.msg_type = "text"


class _FakeFeishuSender:
    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []
        self.sync_calls: list[str] = []

    def send_text_message(self, *, chat_id: str, text: str, idempotency_key: str) -> _FakeFeishuSendResult:
        self.calls.append({"chat_id": chat_id, "text": text, "idempotency_key": idempotency_key})
        return _FakeFeishuSendResult()

    def get_message_state(self, *, message_id: str) -> _FakeFeishuMessageStateResult:
        self.sync_calls.append(message_id)
        return _FakeFeishuMessageStateResult(message_id=message_id)


@pytest.mark.asyncio
async def test_feishu_message_connector_executes_with_opaque_credential_and_redacted_result(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    sender = _FakeFeishuSender()
    sentinel = "feishu-secret-DO-NOT-PERSIST"
    metadata = _metadata()
    metadata["proposed_action"]["type"] = FEISHU_MESSAGE_ALLOWED_ACTION
    metadata["proposed_action"]["payload"] = {
        "artifact_kind": "briefing",
        "requires_review_before_publish": True,
        "requires_target_binding": True,
    }
    binding = ConnectorTargetBinding(
        binding_id="feishu_publish_binding",
        project_id="proj1",
        connector_id=FEISHU_MESSAGE_CONNECTOR_ID,
        capability_id=FEISHU_MESSAGE_CAPABILITY_ID,
        target_type="feishu_chat",
        target_ref={"chat_id": "oc_safe_test_chat", "label": "proof-target"},
        display_name="Feishu proof chat",
        allowed_actions=[FEISHU_MESSAGE_ALLOWED_ACTION],
        credential_ref=FEISHU_MESSAGE_CREDENTIAL_HANDLE,
        enabled=True,
    )

    result = await OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
        connector=FeishuMessageConnector(project_id="proj1", target_binding=binding, sender=sender),
        target_binding=binding,
    ).execute_approved_change(
        change_id=101,
        description=f"Publish reviewed artifact {sentinel}",
        metadata=metadata,
        approved_by="pm@example.com",
    )

    execution = db.rows["operational_action_executions"][0]
    persisted = f"{execution!r}\n{db.rows['operational_action_audit_events']!r}"
    assert result.status == "applied"
    assert sender.calls and sender.calls[0]["chat_id"] == "oc_safe_test_chat"
    assert sender.calls[0]["idempotency_key"]
    assert execution["connector_id"] == FEISHU_MESSAGE_CONNECTOR_ID
    assert execution["status"] == "succeeded"
    assert execution["external_ref"] == {
        "system": FEISHU_MESSAGE_CONNECTOR_ID,
        "message_id": "om_live_proof_message",
        "chat_id": "oc_safe_test_chat",
    }
    assert execution["dry_run_result"]["redacted_payload_preview"] == {
        "target_binding_id": "feishu_publish_binding",
        "target_type": "feishu_chat",
        "action_type": FEISHU_MESSAGE_ALLOWED_ACTION,
        "chat_id": "oc_safe_test_chat",
        "message_chars": len(sender.calls[0]["text"]),
        "artifact_kind": "briefing",
    }
    assert execution["result"]["message_id"] == "om_live_proof_message"
    assert sentinel not in persisted


@pytest.mark.asyncio
async def test_feishu_message_connector_rejects_missing_credential_handle(tmp_path: Path) -> None:
    db = FakeScopedDB()
    metadata = _metadata()
    metadata["proposed_action"]["type"] = FEISHU_MESSAGE_ALLOWED_ACTION
    metadata["proposed_action"]["payload"] = {"requires_target_binding": True}
    binding = ConnectorTargetBinding(
        binding_id="feishu_publish_binding",
        project_id="proj1",
        connector_id=FEISHU_MESSAGE_CONNECTOR_ID,
        capability_id=FEISHU_MESSAGE_CAPABILITY_ID,
        target_type="feishu_chat",
        target_ref={"chat_id": "oc_safe_test_chat"},
        display_name="Feishu proof chat",
        allowed_actions=[FEISHU_MESSAGE_ALLOWED_ACTION],
        credential_ref=None,
        enabled=True,
    )

    with pytest.raises(OperationalExecutionError, match="opaque credential handle"):
        await OperationalActionExecutionService(
            project_id="proj1",
            workspace=tmp_path,
            store=OperationalActionStore(db),  # type: ignore[arg-type]
            connector_registry=build_default_connector_registry(),
            target_binding=binding,
        ).execute_approved_change(
            change_id=101,
            description="Publish reviewed artifact",
            metadata=metadata,
            approved_by="pm@example.com",
        )


def test_feishu_message_connector_syncs_message_existence_outcome() -> None:
    sender = _FakeFeishuSender()
    binding = ConnectorTargetBinding(
        binding_id="feishu_publish_binding",
        project_id="proj1",
        connector_id=FEISHU_MESSAGE_CONNECTOR_ID,
        capability_id=FEISHU_MESSAGE_CAPABILITY_ID,
        target_type="feishu_chat",
        target_ref={"chat_id": "oc_safe_test_chat"},
        display_name="Feishu proof chat",
        allowed_actions=[FEISHU_MESSAGE_ALLOWED_ACTION],
        credential_ref=FEISHU_MESSAGE_CREDENTIAL_HANDLE,
        enabled=True,
    )

    result = FeishuMessageConnector(project_id="proj1", target_binding=binding, sender=sender).sync_outcome(
        ConnectorOutcomeSyncRequest(
            project_id="proj1",
            execution_id="42",
            proposal_id="24",
            connector_id=FEISHU_MESSAGE_CONNECTOR_ID,
            external_ref={
                "system": FEISHU_MESSAGE_CONNECTOR_ID,
                "message_id": "om_live_proof_message",
                "chat_id": "oc_safe_test_chat",
            },
            target_binding_id="feishu_publish_binding",
            credential_handle=FEISHU_MESSAGE_CREDENTIAL_HANDLE,
        )
    )

    assert sender.sync_calls == ["om_live_proof_message"]
    assert result.status == "message_exists"
    assert result.summary == "Feishu message exists in the bound chat."
    assert result.external_ref == {
        "system": FEISHU_MESSAGE_CONNECTOR_ID,
        "message_id": "om_live_proof_message",
        "chat_id": "oc_safe_test_chat",
    }
    assert result.metadata == {
        "target_binding_id": "feishu_publish_binding",
        "target_type": "feishu_chat",
        "message_id": "om_live_proof_message",
        "message_exists": True,
        "deleted": False,
        "updated": False,
        "msg_type": "text",
        "outcome_claim": "message_existence",
    }


class _FakeFeishuBaseClient:
    def __init__(self) -> None:
        self.created_fields: dict[str, object] | None = None
        self.create_calls: list[dict[str, str]] = []
        self.record_status = "open"

    def create_record(
        self,
        *,
        app_token: str,
        table_id: str,
        fields: dict[str, object],
        idempotency_key: str,
    ) -> FeishuBaseRecordCreateResult:
        self.created_fields = dict(fields)
        self.create_calls.append(
            {"base_app_id": app_token, "table_id": table_id, "idempotency_key": idempotency_key}
        )
        return FeishuBaseRecordCreateResult(record_id="rec_safe_lifecycle", request_id="req_base_1")

    def get_record(self, *, app_token: str, table_id: str, record_id: str) -> FeishuBaseRecordState:
        return FeishuBaseRecordState(
            record_id=record_id,
            fields={"Status": self.record_status, "Title": "Lifecycle proof"},
            observed_at=datetime(2026, 5, 7, 10, 30, tzinfo=UTC),
        )

    def update_record(
        self,
        *,
        app_token: str,
        table_id: str,
        record_id: str,
        fields: dict[str, object],
    ) -> FeishuBaseRecordState:
        self.record_status = str(fields.get("Status") or self.record_status)
        return self.get_record(app_token=app_token, table_id=table_id, record_id=record_id)


@pytest.mark.asyncio
async def test_feishu_base_record_connector_executes_and_syncs_lifecycle_status(tmp_path: Path) -> None:
    (tmp_path / "proj1").mkdir()
    db = FakeScopedDB()
    store = OperationalActionStore(db)  # type: ignore[arg-type]
    client = _FakeFeishuBaseClient()
    sentinel = "feishu-base-secret-DO-NOT-PERSIST"
    metadata = _metadata()
    metadata["proposed_action"]["type"] = FEISHU_BASE_RECORD_ALLOWED_ACTION
    metadata["proposed_action"]["payload"] = {
        "connector_id": FEISHU_BASE_RECORD_CONNECTOR_ID,
        "requires_target_binding": True,
    }
    binding = ConnectorTargetBinding(
        binding_id="feishu_base_binding",
        project_id="proj1",
        connector_id=FEISHU_BASE_RECORD_CONNECTOR_ID,
        capability_id=FEISHU_BASE_RECORD_CAPABILITY_ID,
        target_type="feishu_base_table",
        target_ref={
            "base_app_id": "app_safe_base",
            "table_id": "tbl_safe",
            "title_field": "Title",
            "status_field": "Status",
            "proof_id_field": "Proof ID",
            "summary_field": "Summary",
            "open_status": "open",
            "resolved_status": "resolved",
        },
        display_name="Feishu Base proof table",
        allowed_actions=[FEISHU_BASE_RECORD_ALLOWED_ACTION],
        credential_ref=FEISHU_BASE_RECORD_CREDENTIAL_HANDLE,
        enabled=True,
    )

    result = await OperationalActionExecutionService(
        project_id="proj1",
        workspace=tmp_path,
        store=store,
        connector=FeishuBaseRecordConnector(project_id="proj1", target_binding=binding, client=client),
        target_binding=binding,
    ).execute_approved_change(
        change_id=101,
        description=f"Create lifecycle record {sentinel}",
        metadata=metadata,
        approved_by="pm@example.com",
    )
    execution = db.rows["operational_action_executions"][0]
    sync_result = FeishuBaseRecordConnector(project_id="proj1", target_binding=binding, client=client).sync_outcome(
        ConnectorOutcomeSyncRequest(
            project_id="proj1",
            execution_id=str(execution["id"]),
            proposal_id=str(execution["proposal_id"]),
            connector_id=FEISHU_BASE_RECORD_CONNECTOR_ID,
            external_ref=execution["external_ref"],
            target_binding_id="feishu_base_binding",
            credential_handle=FEISHU_BASE_RECORD_CREDENTIAL_HANDLE,
        )
    )
    client.update_record(
        app_token="app_safe_base",
        table_id="tbl_safe",
        record_id="rec_safe_lifecycle",
        fields={"Status": "resolved"},
    )
    resolved_result = FeishuBaseRecordConnector(
        project_id="proj1",
        target_binding=binding,
        client=client,
    ).sync_outcome(
        ConnectorOutcomeSyncRequest(
            project_id="proj1",
            execution_id=str(execution["id"]),
            proposal_id=str(execution["proposal_id"]),
            connector_id=FEISHU_BASE_RECORD_CONNECTOR_ID,
            external_ref=execution["external_ref"],
            target_binding_id="feishu_base_binding",
            credential_handle=FEISHU_BASE_RECORD_CREDENTIAL_HANDLE,
        )
    )

    persisted = f"{execution!r}\n{db.rows['operational_action_audit_events']!r}"
    assert result.status == "applied"
    assert client.create_calls[0]["base_app_id"] == "app_safe_base"
    assert client.created_fields is not None
    assert client.created_fields["Status"] == "open"
    assert client.created_fields["Proof ID"].startswith("openhive-")
    assert execution["connector_id"] == FEISHU_BASE_RECORD_CONNECTOR_ID
    assert execution["status"] == "succeeded"
    assert execution["external_ref"] == {
        "system": FEISHU_BASE_RECORD_CONNECTOR_ID,
        "base_app_id": "app_safe_base",
        "table_id": "tbl_safe",
        "record_id": "rec_safe_lifecycle",
    }
    assert execution["dry_run_result"]["redacted_payload_preview"] == {
        "target_binding_id": "feishu_base_binding",
        "target_type": "feishu_base_table",
        "action_type": FEISHU_BASE_RECORD_ALLOWED_ACTION,
        "base_app_id": "app_safe_base",
        "table_id": "tbl_safe",
        "status_field": "Status",
        "initial_status": "open",
        "field_count": 4,
    }
    assert sync_result.status == "open"
    assert resolved_result.status == "resolved"
    assert resolved_result.metadata["outcome_claim"] == "feishu_base_record_status"
    assert sentinel not in persisted
