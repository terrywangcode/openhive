"""Deterministic gateway signal ingestion helpers."""

from __future__ import annotations

from typing import Protocol, cast

import structlog

from hive.channels import InboundMessage
from hive.connectors.composition import build_default_connector_registry
from hive.connectors.registry import ConnectorRegistry, ConnectorRegistryError
from hive.connectors.source import (
    InboundMessageSourceConnector,
    NormalizedSignal,
    NormalizedSignalIngestionService,
    SourceBindingStore,
)

logger = structlog.get_logger("hive.gateway.deterministic_signals")


class GroupSignalBinding(Protocol):
    """Minimal group binding fields needed to persist a deterministic source signal."""

    id: str
    project_id: str
    name: str | None


async def record_deterministic_group_signal(
    *,
    msg: InboundMessage,
    group_row: GroupSignalBinding,
    session_factory,
) -> None:
    """Persist an authorized group message as a signal before Scout LLM routing."""
    await DeterministicSourceIngestionService(
        session_factory=session_factory,
    ).ingest_inbound_group_message(msg=msg, group_row=group_row)


class DeterministicSourceIngestionService:
    """Provider-neutral deterministic source ingestion for gateway messages."""

    def __init__(
        self,
        *,
        session_factory,
        connector_registry: ConnectorRegistry | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.connector_registry = connector_registry or build_default_connector_registry()

    async def ingest_inbound_group_message(
        self,
        *,
        msg: InboundMessage,
        group_row: GroupSignalBinding,
    ) -> None:
        """Resolve enabled source bindings and persist normalized signals."""
        if not msg.message_id:
            return
        from hive.agent.scope import AgentScope
        from hive.db.scoped import ScopedDB

        db = ScopedDB(AgentScope(project_id=group_row.project_id), self.session_factory)
        source_store = SourceBindingStore(db)
        source_bindings = await source_store.find_enabled_bindings_for_external_ref(
            external_ref={"chat_id": msg.conversation_id},
        )
        source_bindings.extend(
            await source_store.find_enabled_bindings_for_external_ref(
                external_ref={"conversation_id": msg.conversation_id},
            )
        )
        for source_binding in _dedupe_bindings(source_bindings):
            signal = self._normalize_binding_signal(msg=msg, group_row=group_row, source_binding=source_binding)
            if signal is None:
                continue
            await self._persist_signal(db=db, msg=msg, group_row=group_row, signal=signal)

    def _normalize_binding_signal(
        self,
        *,
        msg: InboundMessage,
        group_row: GroupSignalBinding,
        source_binding: dict[str, object],
    ) -> NormalizedSignal | None:
        connector_id = str(source_binding.get("connector_id") or "")
        if not connector_id:
            return None
        try:
            descriptor = self.connector_registry.get_descriptor(connector_id)
            if descriptor.connector_type != "source":
                return None
            connector = self.connector_registry.create_source_connector(connector_id)
        except ConnectorRegistryError as exc:
            logger.warning(
                "deterministic_signal.source_connector_unavailable",
                project_id=group_row.project_id,
                connector_id=connector_id,
                error=str(exc),
            )
            return None
        normalize_inbound = getattr(connector, "normalize_inbound", None)
        if not callable(normalize_inbound):
            logger.warning(
                "deterministic_signal.source_connector_not_inbound_capable",
                project_id=group_row.project_id,
                connector_id=connector_id,
            )
            return None
        inbound_connector = cast(InboundMessageSourceConnector, connector)
        source_binding_id = str(source_binding.get("id"))
        return inbound_connector.normalize_inbound(
            project_id=group_row.project_id,
            message=msg,
            source_binding_id=source_binding_id,
            group_display_name=group_row.name if isinstance(group_row.name, str) else None,
            metadata={"group_binding_id": group_row.id},
        )

    async def _persist_signal(
        self,
        *,
        db,
        msg: InboundMessage,
        group_row: GroupSignalBinding,
        signal: NormalizedSignal,
    ) -> None:
        try:
            result = await NormalizedSignalIngestionService(db).ingest(signal)
        except Exception as exc:
            logger.error(
                "deterministic_signal.ingest_failed",
                project_id=group_row.project_id,
                group_id=group_row.id,
                message_id=msg.message_id,
                error=str(exc),
                exc_info=True,
            )
            return
        logger.debug(
            "deterministic_signal.ingested",
            project_id=group_row.project_id,
            group_id=group_row.id,
            message_id=msg.message_id,
            status=result.status,
            signal_id=result.signal_id,
        )


def _dedupe_bindings(bindings: list[dict[str, object]]) -> list[dict[str, object]]:
    seen: set[str] = set()
    deduped: list[dict[str, object]] = []
    for binding in bindings:
        binding_id = str(binding.get("id") or "")
        if not binding_id or binding_id in seen:
            continue
        seen.add(binding_id)
        deduped.append(binding)
    return deduped
