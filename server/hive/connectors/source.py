"""Source connector contracts and normalized signal ingestion."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Literal, Protocol, cast
from uuid import uuid4

from packages.shared.api_types import JsonMap
from pydantic import BaseModel, ConfigDict, Field, field_validator

from hive.channels import ConversationKind, InboundMessage
from hive.connectors.models import ConnectorDescriptor
from hive.db.scoped import ScopedDB


class SourceIngestionError(Exception):
    """Raised when a normalized source event cannot be persisted safely."""


class SourceBindingStoreError(Exception):
    """Raised when source connector binding data cannot be recorded safely."""


_SENSITIVE_KEY_FRAGMENTS = ("secret", "token", "password", "api_key", "apikey", "credential")
FIXTURE_SOURCE_CONNECTOR_ID = "fixture.source"
SCHEDULE_TRIGGER_SOURCE_CONNECTOR_ID = "openhive.schedule.trigger"
FIXTURE_SOURCE_DESCRIPTOR = ConnectorDescriptor(
    connector_id=FIXTURE_SOURCE_CONNECTOR_ID,
    connector_type="source",
    display_name="Fixture source",
    capabilities=["fixture.read", "market_signal.read"],
    supports_dry_run=False,
    supports_idempotency=True,
    supports_status_sync=False,
    external_write=False,
    credential_classes=[],
)
SCHEDULE_TRIGGER_SOURCE_DESCRIPTOR = ConnectorDescriptor(
    connector_id=SCHEDULE_TRIGGER_SOURCE_CONNECTOR_ID,
    connector_type="source",
    display_name="OpenHive schedule trigger",
    capabilities=["schedule.trigger"],
    supports_dry_run=False,
    supports_idempotency=True,
    supports_status_sync=False,
    external_write=False,
    credential_classes=[],
)


class SignalActor(BaseModel):
    """Actor hint for a normalized source signal."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    actor_id: str
    display_name: str | None = None
    actor_type: str | None = None


class SignalConversation(BaseModel):
    """Conversation or thread hint for a normalized source signal."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    conversation_id: str
    display_name: str | None = None
    conversation_type: str | None = None
    provider: str | None = None


class EntityHint(BaseModel):
    """Pack-interpreted entity hint without business-specific core schema."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    entity_ref: str | None = None
    kind: str | None = None
    label: str
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    metadata: JsonMap = Field(default_factory=dict)


class NormalizedSignal(BaseModel):
    """Provider-neutral source signal persisted before any LLM processing."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["normalized_signal.v1"] = "normalized_signal.v1"
    project_id: str
    source_connector_id: str
    source_binding_id: str | None = None
    provider: str
    source_event_id: str
    source_thread_id: str | None = None
    source_url: str | None = None
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    actor: SignalActor | None = None
    conversation: SignalConversation | None = None
    raw_text: str
    normalized_text: str
    language: str | None = None
    source_type: str
    entity_hints: list[EntityHint] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=list)
    metadata: JsonMap = Field(default_factory=dict)


class NormalizedSignalIngestionResult(BaseModel):
    """Result for idempotent normalized source ingestion."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["created", "duplicate", "rejected"]
    source_event_id: int | None = None
    signal_id: int | None = None
    reason: str | None = None


class SignalSourceConnector(Protocol):
    """Interface for source connectors that normalize external events."""

    connector_id: str

    def normalize(self, payload: Mapping[str, object]) -> list[NormalizedSignal]: ...


class ScheduleTriggerSourceConnector:
    """Normalize configured scheduler ticks into provider-neutral source signals."""

    connector_id = SCHEDULE_TRIGGER_SOURCE_CONNECTOR_ID

    def normalize(self, payload: Mapping[str, object]) -> list[NormalizedSignal]:
        project_id = _required_text(payload.get("project_id"), "project_id")
        schedule_id = _required_text(payload.get("schedule_id"), "schedule_id")
        raw_text = _optional_text(payload.get("raw_text")) or f"Scheduled source trigger {schedule_id} is ready."
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), Mapping) else {}
        labels = payload.get("labels")
        return [
            NormalizedSignal(
                project_id=project_id,
                source_connector_id=self.connector_id,
                source_binding_id=_optional_text(payload.get("source_binding_id")),
                provider="openhive",
                source_event_id=_required_text(payload.get("source_event_id"), "source_event_id"),
                source_thread_id=schedule_id,
                occurred_at=_optional_datetime(payload.get("occurred_at")) or datetime.now(UTC),
                actor=SignalActor(actor_id="scheduler", display_name="OpenHive Scheduler", actor_type="system"),
                conversation=SignalConversation(
                    conversation_id=schedule_id,
                    display_name=_optional_text(payload.get("display_name")) or schedule_id,
                    conversation_type="schedule",
                    provider="openhive",
                ),
                raw_text=raw_text,
                normalized_text=_optional_text(payload.get("normalized_text")) or " ".join(raw_text.split()),
                source_type=_optional_text(payload.get("source_type")) or "schedule_trigger",
                labels=[item for item in labels if isinstance(item, str)] if isinstance(labels, list) else [],
                metadata=dict(metadata),
            )
        ]


class InboundMessageSourceConnector(Protocol):
    """Optional source connector interface for provider-neutral gateway messages."""

    connector_id: str

    def normalize_inbound(
        self,
        *,
        project_id: str,
        message: InboundMessage,
        source_binding_id: str | None = None,
        group_display_name: str | None = None,
        occurred_at: datetime | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> NormalizedSignal | None: ...


class SourceSignalLoopService(Protocol):
    """Minimal loop hook used after a source signal is durably persisted."""

    async def process_signal(self, signal_id: int) -> object: ...


class SourceBindingCreate(BaseModel):
    """Typed request for binding a deterministic source connector to one project."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    binding_id: str | None = Field(default=None, min_length=1, max_length=64)
    connector_id: str = Field(min_length=1, max_length=128)
    source_type: str = Field(min_length=1, max_length=64)
    external_ref: JsonMap = Field(default_factory=dict)
    display_name: str = Field(min_length=1, max_length=128)
    pack_ids: list[str] = Field(default_factory=list)
    entity_hint_config: JsonMap = Field(default_factory=dict)
    enabled: bool = True

    @field_validator("pack_ids")
    @classmethod
    def _validate_pack_ids(cls, value: list[str]) -> list[str]:
        return _clean_text_list(value, "pack_ids")


class SourceBindingUpdate(BaseModel):
    """Typed partial update for one deterministic source connector binding."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_type: str | None = Field(default=None, min_length=1, max_length=64)
    external_ref: JsonMap | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=128)
    pack_ids: list[str] | None = None
    entity_hint_config: JsonMap | None = None
    enabled: bool | None = None

    @field_validator("pack_ids")
    @classmethod
    def _validate_pack_ids(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _clean_text_list(value, "pack_ids")


class SourceBindingStore:
    """Persist deterministic source bindings through ScopedDB."""

    def __init__(self, db: ScopedDB) -> None:
        self.db = db

    async def create_binding(self, request: SourceBindingCreate) -> dict[str, object]:
        _assert_no_secret_keys(request.external_ref, path="external_ref")
        _assert_no_secret_keys(request.entity_hint_config, path="entity_hint_config")
        binding_id = request.binding_id or f"src_bind_{uuid4().hex[:24]}"
        existing = await self.db.get_by_id("source_bindings", binding_id)
        if existing is not None:
            raise SourceBindingStoreError(f"Source binding {binding_id!r} already exists.")
        return await self.db.insert(
            "source_bindings",
            id=binding_id,
            connector_id=request.connector_id,
            source_type=request.source_type,
            external_ref=request.external_ref,
            display_name=request.display_name,
            pack_ids=list(request.pack_ids),
            entity_hint_config=request.entity_hint_config,
            enabled=request.enabled,
        )

    async def list_bindings(
        self,
        *,
        connector_id: str | None = None,
        enabled: bool | None = None,
    ) -> list[dict[str, object]]:
        filters: dict[str, object] = {}
        if connector_id is not None:
            filters["connector_id"] = connector_id
        if enabled is not None:
            filters["enabled"] = enabled
        rows = await self.db.query("source_bindings", **filters)
        return sorted(rows, key=_created_sort_key)

    async def get_binding(self, binding_id: str) -> dict[str, object] | None:
        return await self.db.get_by_id("source_bindings", binding_id)

    async def find_enabled_binding_for_external_ref(
        self,
        *,
        connector_id: str,
        external_ref: Mapping[str, object],
    ) -> dict[str, object] | None:
        """Return the first enabled binding whose external ref contains the requested values."""
        bindings = await self.list_bindings(connector_id=connector_id, enabled=True)
        for binding in bindings:
            stored_ref = binding.get("external_ref")
            if not isinstance(stored_ref, Mapping):
                continue
            if all(stored_ref.get(key) == value for key, value in external_ref.items()):
                return binding
        return None

    async def find_enabled_bindings_for_external_ref(
        self,
        *,
        external_ref: Mapping[str, object],
    ) -> list[dict[str, object]]:
        """Return enabled bindings whose external ref contains the requested values."""
        bindings = await self.list_bindings(enabled=True)
        matched: list[dict[str, object]] = []
        for binding in bindings:
            stored_ref = binding.get("external_ref")
            if not isinstance(stored_ref, Mapping):
                continue
            if all(stored_ref.get(key) == value for key, value in external_ref.items()):
                matched.append(binding)
        return matched

    async def update_binding(self, binding_id: str, request: SourceBindingUpdate) -> dict[str, object] | None:
        existing = await self.db.get_by_id("source_bindings", binding_id)
        if existing is None:
            return None
        data: dict[str, object] = {"updated_at": _now_naive()}
        if request.source_type is not None:
            data["source_type"] = request.source_type
        if request.external_ref is not None:
            _assert_no_secret_keys(request.external_ref, path="external_ref")
            data["external_ref"] = request.external_ref
        if request.display_name is not None:
            data["display_name"] = request.display_name
        if request.pack_ids is not None:
            data["pack_ids"] = list(request.pack_ids)
        if request.entity_hint_config is not None:
            _assert_no_secret_keys(request.entity_hint_config, path="entity_hint_config")
            data["entity_hint_config"] = request.entity_hint_config
        if request.enabled is not None:
            data["enabled"] = request.enabled
        await self.db.update_one("source_bindings", binding_id, **data)
        updated = await self.db.get_by_id("source_bindings", binding_id)
        if updated is None:
            raise SourceBindingStoreError("Source binding update lost scoped row.")
        return updated


class NormalizedSignalIngestionService:
    """Persist normalized source events and pack-processable signal rows via ScopedDB."""

    def __init__(
        self,
        db: ScopedDB,
        *,
        loop_service: SourceSignalLoopService | None = None,
        trigger_loop: bool = True,
    ) -> None:
        self.db = db
        self.loop_service = loop_service
        self.trigger_loop = trigger_loop

    async def ingest(self, signal: NormalizedSignal) -> NormalizedSignalIngestionResult:
        self._validate_scope(signal)
        binding = await self._load_binding(signal)
        if signal.source_binding_id is not None and binding is None:
            return NormalizedSignalIngestionResult(
                status="rejected",
                reason="source_binding_not_found_or_out_of_scope",
            )
        if binding is not None:
            binding_connector = binding.get("connector_id")
            if binding_connector != signal.source_connector_id:
                return NormalizedSignalIngestionResult(status="rejected", reason="source_binding_connector_mismatch")
            if binding.get("enabled") is False:
                return NormalizedSignalIngestionResult(status="rejected", reason="source_binding_disabled")

        existing = await self.db.query(
            "normalized_source_events",
            connector_id=signal.source_connector_id,
            source_event_id=signal.source_event_id,
        )
        if existing:
            return NormalizedSignalIngestionResult(
                status="duplicate",
                source_event_id=_optional_int(existing[0].get("id")),
                signal_id=_optional_int(existing[0].get("signal_id")),
            )

        signal_row = await self.db.insert(
            "signal_queue",
            group_id=_signal_group_id(signal),
            agent_id=None,
            sender_id=signal.actor.actor_id if signal.actor else None,
            sender_name=signal.actor.display_name if signal.actor else None,
            raw_content=signal.raw_text,
            signal_type=signal.source_type,
            severity=None,
            extra=_signal_extra(signal, binding=binding),
            processed=False,
            created_at=_naive_datetime(signal.occurred_at),
        )
        signal_id = _required_int(signal_row.get("id"), "signal id")
        event_row = await self.db.insert(
            "normalized_source_events",
            source_binding_id=signal.source_binding_id,
            connector_id=signal.source_connector_id,
            provider=signal.provider,
            source_event_id=signal.source_event_id,
            source_thread_id=signal.source_thread_id,
            source_url=signal.source_url,
            source_type=signal.source_type,
            occurred_at=_naive_datetime(signal.occurred_at),
            actor=signal.actor.model_dump(mode="json") if signal.actor else None,
            conversation=signal.conversation.model_dump(mode="json") if signal.conversation else None,
            raw_text=signal.raw_text,
            normalized_text=signal.normalized_text,
            language=signal.language,
            entity_hints=[hint.model_dump(mode="json") for hint in signal.entity_hints],
            labels=list(signal.labels),
            extra=dict(signal.metadata),
            signal_id=signal_id,
        )
        result = NormalizedSignalIngestionResult(
            status="created",
            source_event_id=_required_int(event_row.get("id"), "source event id"),
            signal_id=signal_id,
        )
        await self._trigger_loop(signal.project_id, signal_id)
        return result

    async def _trigger_loop(self, project_id: str, signal_id: int) -> None:
        if not self.trigger_loop:
            return
        loop_service = self.loop_service
        if loop_service is None:
            from hive.governance.operational_loop import OperationalActionLoopService

            loop_service = OperationalActionLoopService(project_id=project_id, db=self.db)
        await loop_service.process_signal(signal_id)

    def _validate_scope(self, signal: NormalizedSignal) -> None:
        scope = getattr(self.db, "scope", None)
        project_id = getattr(scope, "project_id", None)
        if isinstance(project_id, str) and signal.project_id != project_id:
            raise SourceIngestionError("Normalized signal project does not match ScopedDB project.")

    async def _load_binding(self, signal: NormalizedSignal) -> dict[str, object] | None:
        if signal.source_binding_id is None:
            return None
        rows = await self.db.query("source_bindings", id=signal.source_binding_id)
        return rows[0] if rows else None


class FixtureSourceConnector:
    """Deterministic source connector for fixture-backed tests and demos."""

    connector_id = FIXTURE_SOURCE_CONNECTOR_ID

    def normalize_inbound(
        self,
        *,
        project_id: str,
        message: InboundMessage,
        source_binding_id: str | None = None,
        group_display_name: str | None = None,
        occurred_at: datetime | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> NormalizedSignal | None:
        if message.provider != "fixture" or message.conversation_kind != ConversationKind.GROUP:
            return None
        if not message.message_id or not message.text.strip():
            return None
        return NormalizedSignal(
            project_id=project_id,
            source_connector_id=self.connector_id,
            source_binding_id=source_binding_id,
            provider="fixture",
            source_event_id=message.message_id,
            source_thread_id=message.chat_id,
            occurred_at=occurred_at or datetime.now(UTC),
            actor=SignalActor(actor_id=message.sender_id, display_name=message.sender_name, actor_type="user"),
            conversation=SignalConversation(
                conversation_id=message.chat_id,
                display_name=group_display_name,
                conversation_type="group",
                provider="fixture",
            ),
            raw_text=message.text,
            normalized_text=_normalize_text(message.text),
            source_type="group_message",
            metadata={"group_binding_id": source_binding_id, **dict(metadata or {})},
        )

    def normalize(self, payload: Mapping[str, object]) -> list[NormalizedSignal]:
        return [
            NormalizedSignal(
                project_id=_required_str(payload, "project_id"),
                source_connector_id=str(payload.get("source_connector_id") or self.connector_id),
                source_binding_id=_optional_str(payload.get("source_binding_id")),
                provider=str(payload.get("provider") or "fixture"),
                source_event_id=_required_str(payload, "source_event_id"),
                source_thread_id=_optional_str(payload.get("source_thread_id")),
                source_url=_optional_str(payload.get("source_url")),
                occurred_at=_payload_datetime(payload.get("occurred_at")),
                actor=_actor_from_payload(payload.get("actor")),
                conversation=_conversation_from_payload(payload.get("conversation")),
                raw_text=_required_str(payload, "raw_text"),
                normalized_text=_normalize_text(_required_str(payload, "normalized_text", fallback_key="raw_text")),
                language=_optional_str(payload.get("language")),
                source_type=str(payload.get("source_type") or "fixture"),
                labels=_string_list(payload.get("labels")),
                metadata=_metadata_map(payload.get("metadata")),
            )
        ]


def _signal_group_id(signal: NormalizedSignal) -> str:
    if signal.conversation is not None and signal.conversation.conversation_id:
        return signal.conversation.conversation_id
    if signal.source_thread_id:
        return signal.source_thread_id
    if signal.source_binding_id:
        return signal.source_binding_id
    return f"{signal.provider}:{signal.source_type}"


def _signal_extra(signal: NormalizedSignal, *, binding: Mapping[str, object] | None) -> JsonMap:
    pack_ids = binding.get("pack_ids") if binding is not None else []
    return {
        **_binding_signal_extra_defaults(binding),
        "schema_version": signal.schema_version,
        "source_connector_id": signal.source_connector_id,
        "source_binding_id": signal.source_binding_id,
        "provider": signal.provider,
        "source_event_id": signal.source_event_id,
        "source_thread_id": signal.source_thread_id,
        "source_url": signal.source_url,
        "normalized_text": signal.normalized_text,
        "source_type": signal.source_type,
        "entity_hints": [hint.model_dump(mode="json") for hint in signal.entity_hints],
        "labels": list(signal.labels),
        "pack_ids": pack_ids if isinstance(pack_ids, list) else [],
        "metadata": dict(signal.metadata),
    }


def _binding_signal_extra_defaults(binding: Mapping[str, object] | None) -> JsonMap:
    if binding is None:
        return {}
    config = binding.get("entity_hint_config")
    if not isinstance(config, Mapping):
        return {}
    defaults = config.get("signal_extra_defaults")
    if not isinstance(defaults, Mapping):
        return {}
    return cast(JsonMap, dict(defaults))


def _clean_text_list(value: list[str], field_name: str) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in value:
        normalized = item.strip()
        if not normalized:
            raise ValueError(f"{field_name} entries must be non-empty strings")
        if normalized in seen:
            continue
        seen.add(normalized)
        cleaned.append(normalized)
    return cleaned


def _assert_no_secret_keys(value: object, *, path: str) -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            key_text = str(key).lower()
            if any(fragment in key_text for fragment in _SENSITIVE_KEY_FRAGMENTS):
                raise SourceBindingStoreError(
                    f"{path}.{key} must use gateway-held credential handles instead of raw secret fields."
                )
            _assert_no_secret_keys(nested, path=f"{path}.{key}")
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _assert_no_secret_keys(nested, path=f"{path}[{index}]")


def _now_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _created_sort_key(row: Mapping[str, object]) -> object:
    return row.get("created_at") or ""


def _actor_from_payload(value: object) -> SignalActor | None:
    if not isinstance(value, Mapping):
        return None
    actor_id = _optional_str(value.get("actor_id"))
    if actor_id is None:
        return None
    return SignalActor(
        actor_id=actor_id,
        display_name=_optional_str(value.get("display_name")),
        actor_type=_optional_str(value.get("actor_type")),
    )


def _conversation_from_payload(value: object) -> SignalConversation | None:
    if not isinstance(value, Mapping):
        return None
    conversation_id = _optional_str(value.get("conversation_id"))
    if conversation_id is None:
        return None
    return SignalConversation(
        conversation_id=conversation_id,
        display_name=_optional_str(value.get("display_name")),
        conversation_type=_optional_str(value.get("conversation_type")),
        provider=_optional_str(value.get("provider")),
    )


def _metadata_map(value: object) -> JsonMap:
    if not isinstance(value, Mapping):
        return {}
    return cast(JsonMap, dict(value))


def _payload_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value.strip():
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return datetime.now(UTC)


def _normalize_text(value: str) -> str:
    return " ".join(value.split())


def _required_str(payload: Mapping[str, object], key: str, *, fallback_key: str | None = None) -> str:
    value = payload.get(key)
    if not isinstance(value, str) and fallback_key is not None:
        value = payload.get(fallback_key)
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise SourceIngestionError(f"Fixture source payload missing {key!r}.")


def _optional_str(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _required_text(value: object, label: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise SourceIngestionError(f"Schedule source payload missing {label!r}.")


def _optional_text(value: object) -> str | None:
    return _optional_str(value)


def _optional_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value.strip():
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return None


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _required_int(value: object, label: str) -> int:
    if isinstance(value, bool):
        raise SourceIngestionError(f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    raise SourceIngestionError(f"{label} must be an integer")


def _optional_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _naive_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)
