"""Tests for deterministic normalized source ingestion."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from hive.channels import ConversationKind, InboundMessage
from hive.connectors.feishu_source import (
    FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
    FeishuGroupMessageSourceConnector,
)
from hive.connectors.source import (
    NormalizedSignalIngestionService,
    ScheduleTriggerSourceConnector,
    SourceBindingCreate,
    SourceBindingStore,
    SourceBindingStoreError,
    SourceBindingUpdate,
    SourceIngestionError,
)


class FakeScopedDB:
    def __init__(self, project_id: str = "proj1") -> None:
        self.scope = SimpleNamespace(project_id=project_id)
        self.rows: dict[str, list[dict[str, Any]]] = {
            "source_bindings": [],
            "normalized_source_events": [],
            "signal_queue": [],
            "operational_pack_installations": [],
        }
        self.next_ids = {"normalized_source_events": 100, "signal_queue": 200}

    async def query(self, table: str, **filters: object) -> list[dict[str, Any]]:
        scoped_filters = {**filters, "project_id": self.scope.project_id}
        return [
            row
            for row in self.rows[table]
            if all(row.get(key) == value for key, value in scoped_filters.items())
        ]

    async def get_by_id(self, table: str, row_id: object) -> dict[str, Any] | None:
        for row in self.rows[table]:
            if row.get("id") == row_id and row.get("project_id") == self.scope.project_id:
                return row
        return None

    async def insert(self, table: str, **data: object) -> dict[str, Any]:
        row = {"project_id": self.scope.project_id, **data}
        if table in self.next_ids:
            row["id"] = self.next_ids[table]
            self.next_ids[table] += 1
        self.rows[table].append(row)
        return row

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        row = await self.get_by_id(table, row_id)
        if row is None:
            raise AssertionError(f"missing {table} row {row_id}")
        row.update(data)


class FakeLoopService:
    def __init__(self) -> None:
        self.processed_signal_ids: list[int] = []

    async def process_signal(self, signal_id: int) -> None:
        self.processed_signal_ids.append(signal_id)


def _feishu_message(message_id: str = "om_123", text: str = " Need help before renewal. ") -> InboundMessage:
    return InboundMessage(
        provider="feishu",
        conversation_kind=ConversationKind.GROUP,
        conversation_id="oc_group_1",
        message_id=message_id,
        sender_id="ou_user_1",
        sender_display_name="Morgan Lee",
        text=text,
    )


def _source_binding(project_id: str = "proj1", *, enabled: bool = True) -> dict[str, Any]:
    return {
        "id": "binding_1",
        "project_id": project_id,
        "connector_id": FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
        "source_type": "group_message",
        "external_ref": {"chat_id": "oc_group_1"},
        "display_name": "Customer group",
        "pack_ids": ["customer_signal_triage"],
        "entity_hint_config": {},
        "enabled": enabled,
    }


@pytest.mark.asyncio
async def test_feishu_group_message_fixture_creates_normalized_signal() -> None:
    db = FakeScopedDB()
    db.rows["source_bindings"].append(_source_binding())
    signal = FeishuGroupMessageSourceConnector().normalize_inbound(
        project_id="proj1",
        message=_feishu_message(),
        source_binding_id="binding_1",
        group_display_name="Customer Alpha",
        occurred_at=datetime(2026, 5, 4, 8, 0, tzinfo=UTC),
    )
    assert signal is not None

    loop_service = FakeLoopService()
    result = await NormalizedSignalIngestionService(db, loop_service=loop_service).ingest(signal)

    assert result.status == "created"
    assert result.signal_id == 200
    assert len(db.rows["normalized_source_events"]) == 1
    assert len(db.rows["signal_queue"]) == 1
    source_event = db.rows["normalized_source_events"][0]
    signal_row = db.rows["signal_queue"][0]
    assert source_event["connector_id"] == FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID
    assert source_event["source_event_id"] == "om_123"
    assert source_event["signal_id"] == 200
    assert signal_row["raw_content"] == "Need help before renewal."
    assert signal_row["signal_type"] == "group_message"
    assert signal_row["group_id"] == "oc_group_1"
    assert signal_row["sender_id"] == "ou_user_1"
    assert signal_row["extra"]["source_binding_id"] == "binding_1"
    assert signal_row["extra"]["pack_ids"] == ["customer_signal_triage"]
    assert loop_service.processed_signal_ids == [200]


@pytest.mark.asyncio
async def test_source_binding_signal_extra_defaults_enrich_pack_matching_fields() -> None:
    db = FakeScopedDB()
    binding = _source_binding()
    binding["entity_hint_config"] = {
        "signal_extra_defaults": {
            "signal_label": "reviewed_report_ready",
            "subject_label": "Reviewed Market Brief",
            "subject_kind": "report",
        }
    }
    db.rows["source_bindings"].append(binding)
    signal = FeishuGroupMessageSourceConnector().normalize_inbound(
        project_id="proj1",
        message=_feishu_message(text="Reviewed report is ready for publication."),
        source_binding_id="binding_1",
    )
    assert signal is not None

    result = await NormalizedSignalIngestionService(db).ingest(signal)

    assert result.status == "created"
    signal_row = db.rows["signal_queue"][0]
    assert signal_row["extra"]["signal_label"] == "reviewed_report_ready"
    assert signal_row["extra"]["subject_label"] == "Reviewed Market Brief"
    assert signal_row["extra"]["subject_kind"] == "report"
    assert signal_row["extra"]["schema_version"] == "normalized_signal.v1"
    assert signal_row["extra"]["source_binding_id"] == "binding_1"


def test_schedule_trigger_source_connector_normalizes_scheduler_ticks() -> None:
    signal = ScheduleTriggerSourceConnector().normalize(
        {
            "project_id": "proj1",
            "schedule_id": "daily_briefing",
            "source_binding_id": "schedule_binding",
            "source_event_id": "daily_briefing:20260507T090000",
            "raw_text": "Daily briefing window is ready.",
            "metadata": {"signal_label": "briefing_window_ready"},
            "labels": ["briefing", 123],
            "occurred_at": "2026-05-07T09:00:00Z",
        }
    )[0]

    assert signal.project_id == "proj1"
    assert signal.source_connector_id == "openhive.schedule.trigger"
    assert signal.source_binding_id == "schedule_binding"
    assert signal.source_event_id == "daily_briefing:20260507T090000"
    assert signal.source_thread_id == "daily_briefing"
    assert signal.actor.actor_type == "system"
    assert signal.conversation.conversation_type == "schedule"
    assert signal.normalized_text == "Daily briefing window is ready."
    assert signal.source_type == "schedule_trigger"
    assert signal.labels == ["briefing"]
    assert signal.metadata == {"signal_label": "briefing_window_ready"}
    assert signal.occurred_at == datetime(2026, 5, 7, 9, 0, tzinfo=UTC)


@pytest.mark.asyncio
async def test_duplicate_provider_message_id_is_idempotent() -> None:
    db = FakeScopedDB()
    db.rows["source_bindings"].append(_source_binding())
    connector = FeishuGroupMessageSourceConnector()
    loop_service = FakeLoopService()
    service = NormalizedSignalIngestionService(db, loop_service=loop_service)
    first_signal = connector.normalize_inbound(
        project_id="proj1",
        message=_feishu_message(),
        source_binding_id="binding_1",
    )
    duplicate_signal = connector.normalize_inbound(
        project_id="proj1",
        message=_feishu_message(text="Changed duplicate text"),
        source_binding_id="binding_1",
    )
    assert first_signal is not None and duplicate_signal is not None

    first = await service.ingest(first_signal)
    duplicate = await service.ingest(duplicate_signal)

    assert first.status == "created"
    assert duplicate.status == "duplicate"
    assert duplicate.signal_id == first.signal_id
    assert len(db.rows["normalized_source_events"]) == 1
    assert len(db.rows["signal_queue"]) == 1
    assert loop_service.processed_signal_ids == [200]


@pytest.mark.asyncio
async def test_unregistered_binding_is_rejected_without_signal() -> None:
    db = FakeScopedDB()
    signal = FeishuGroupMessageSourceConnector().normalize_inbound(
        project_id="proj1",
        message=_feishu_message(),
        source_binding_id="missing_binding",
    )
    assert signal is not None

    result = await NormalizedSignalIngestionService(db).ingest(signal)

    assert result.status == "rejected"
    assert result.reason == "source_binding_not_found_or_out_of_scope"
    assert db.rows["normalized_source_events"] == []
    assert db.rows["signal_queue"] == []


@pytest.mark.asyncio
async def test_cross_project_binding_is_rejected_by_scoped_query() -> None:
    db = FakeScopedDB(project_id="proj1")
    db.rows["source_bindings"].append(_source_binding(project_id="proj2"))
    signal = FeishuGroupMessageSourceConnector().normalize_inbound(
        project_id="proj1",
        message=_feishu_message(),
        source_binding_id="binding_1",
    )
    assert signal is not None

    result = await NormalizedSignalIngestionService(db).ingest(signal)

    assert result.status == "rejected"
    assert result.reason == "source_binding_not_found_or_out_of_scope"
    assert db.rows["normalized_source_events"] == []
    assert db.rows["signal_queue"] == []


@pytest.mark.asyncio
async def test_signal_project_must_match_scoped_db_project() -> None:
    db = FakeScopedDB(project_id="proj1")
    signal = FeishuGroupMessageSourceConnector().normalize_inbound(
        project_id="proj2",
        message=_feishu_message(),
        source_binding_id=None,
    )
    assert signal is not None

    with pytest.raises(SourceIngestionError, match="project does not match"):
        await NormalizedSignalIngestionService(db).ingest(signal)


@pytest.mark.asyncio
async def test_source_binding_store_creates_lists_and_updates_binding() -> None:
    db = FakeScopedDB()
    store = SourceBindingStore(db)  # type: ignore[arg-type]

    created = await store.create_binding(
        SourceBindingCreate(
            binding_id="binding_1",
            connector_id=FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
            source_type="group_message",
            external_ref={"chat_id": "oc_group_1"},
            display_name="Customer group",
            pack_ids=["customer_signal_triage", "customer_signal_triage"],
            entity_hint_config={"subject_kind": "customer"},
        )
    )
    created_pack_ids = list(created["pack_ids"])
    updated = await store.update_binding(
        "binding_1",
        SourceBindingUpdate(
            display_name="Renamed customer group",
            pack_ids=["customer_signal_triage", "policy_monitor"],
            enabled=False,
        ),
    )

    assert created["id"] == "binding_1"
    assert created_pack_ids == ["customer_signal_triage"]
    assert updated is not None
    assert updated["display_name"] == "Renamed customer group"
    assert updated["pack_ids"] == ["customer_signal_triage", "policy_monitor"]
    assert updated["enabled"] is False
    assert [row["id"] for row in await store.list_bindings()] == ["binding_1"]
    assert await store.list_bindings(enabled=True) == []


@pytest.mark.asyncio
async def test_source_binding_store_finds_enabled_binding_by_external_ref() -> None:
    db = FakeScopedDB()
    store = SourceBindingStore(db)  # type: ignore[arg-type]
    await store.create_binding(
        SourceBindingCreate(
            binding_id="binding_enabled",
            connector_id=FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
            source_type="group_message",
            external_ref={"chat_id": "oc_group_1", "tenant": "fixture"},
            display_name="Enabled customer group",
            pack_ids=["customer_signal_triage"],
        )
    )
    await store.create_binding(
        SourceBindingCreate(
            binding_id="binding_disabled",
            connector_id=FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
            source_type="group_message",
            external_ref={"chat_id": "oc_group_2"},
            display_name="Disabled customer group",
            enabled=False,
        )
    )

    found = await store.find_enabled_binding_for_external_ref(
        connector_id=FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
        external_ref={"chat_id": "oc_group_1"},
    )
    disabled = await store.find_enabled_binding_for_external_ref(
        connector_id=FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
        external_ref={"chat_id": "oc_group_2"},
    )

    assert found is not None
    assert found["id"] == "binding_enabled"
    assert disabled is None


@pytest.mark.asyncio
async def test_source_binding_store_finds_enabled_bindings_provider_neutrally() -> None:
    db = FakeScopedDB()
    store = SourceBindingStore(db)  # type: ignore[arg-type]
    await store.create_binding(
        SourceBindingCreate(
            binding_id="binding_a",
            connector_id=FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
            source_type="group_message",
            external_ref={"chat_id": "oc_group_1"},
            display_name="Feishu group",
        )
    )
    await store.create_binding(
        SourceBindingCreate(
            binding_id="binding_b",
            connector_id="fixture.source",
            source_type="group_message",
            external_ref={"conversation_id": "oc_group_1"},
            display_name="Fixture group",
        )
    )

    chat_matches = await store.find_enabled_bindings_for_external_ref(external_ref={"chat_id": "oc_group_1"})
    conversation_matches = await store.find_enabled_bindings_for_external_ref(
        external_ref={"conversation_id": "oc_group_1"}
    )

    assert [row["id"] for row in chat_matches] == ["binding_a"]
    assert [row["id"] for row in conversation_matches] == ["binding_b"]


@pytest.mark.asyncio
async def test_source_binding_store_rejects_secret_like_external_ref() -> None:
    db = FakeScopedDB()

    with pytest.raises(SourceBindingStoreError, match="credential handles"):
        await SourceBindingStore(db).create_binding(  # type: ignore[arg-type]
            SourceBindingCreate(
                connector_id="fixture.source",
                source_type="fixture",
                external_ref={"api_token": "do-not-store"},
                display_name="Unsafe source",
            )
        )
