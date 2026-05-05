"""Deterministic gateway signal ingestion helpers."""

from __future__ import annotations

from typing import Protocol

import structlog

from hive.channels import InboundMessage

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
    """Persist an authorized Feishu group message as a signal before Scout LLM routing."""
    from hive.agent.scope import AgentScope
    from hive.connectors.feishu_source import (
        FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
        FeishuGroupMessageSourceConnector,
    )
    from hive.connectors.source import NormalizedSignalIngestionService, SourceBindingStore
    from hive.db.scoped import ScopedDB

    db = ScopedDB(AgentScope(project_id=group_row.project_id), session_factory=session_factory)
    source_binding = await SourceBindingStore(db).find_enabled_binding_for_external_ref(
        connector_id=FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
        external_ref={"chat_id": msg.conversation_id},
    )
    source_binding_id = str(source_binding["id"]) if source_binding is not None else None
    connector = FeishuGroupMessageSourceConnector()
    signal = connector.normalize_inbound(
        project_id=group_row.project_id,
        message=msg,
        source_binding_id=source_binding_id,
        group_display_name=group_row.name if isinstance(group_row.name, str) else None,
        metadata={"group_binding_id": group_row.id},
    )
    if signal is None:
        return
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
