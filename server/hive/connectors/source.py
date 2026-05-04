"""Source connector contracts and normalized signal ingestion."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Literal, Protocol, cast

from packages.shared.api_types import JsonMap
from pydantic import BaseModel, ConfigDict, Field

from hive.db.scoped import ScopedDB


class SourceIngestionError(Exception):
    """Raised when a normalized source event cannot be persisted safely."""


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


class NormalizedSignalIngestionService:
    """Persist normalized source events and pack-processable signal rows via ScopedDB."""

    def __init__(self, db: ScopedDB) -> None:
        self.db = db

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
        return NormalizedSignalIngestionResult(
            status="created",
            source_event_id=_required_int(event_row.get("id"), "source event id"),
            signal_id=signal_id,
        )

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

    connector_id = "fixture.source"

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
