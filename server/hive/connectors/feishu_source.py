"""Feishu source connector normalization for group messages."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime

from hive.channels import ConversationKind, InboundMessage
from hive.connectors.models import ConnectorDescriptor
from hive.connectors.source import NormalizedSignal, SignalActor, SignalConversation

FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID = "feishu.group_message.source"
FEISHU_GROUP_MESSAGE_SOURCE_DESCRIPTOR = ConnectorDescriptor(
    connector_id=FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
    connector_type="source",
    display_name="Feishu group message source",
    capabilities=["group_message.read"],
    supports_dry_run=False,
    supports_idempotency=True,
    supports_status_sync=False,
    external_write=False,
    credential_classes=["feishu.channel"],
)


class FeishuGroupMessageSourceConnector:
    """Normalize authorized Feishu group messages into provider-neutral signals."""

    connector_id = FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID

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
        if message.provider != "feishu" or message.conversation_kind != ConversationKind.GROUP:
            return None
        if not message.message_id or not message.text.strip():
            return None
        return NormalizedSignal(
            project_id=project_id,
            source_connector_id=self.connector_id,
            source_binding_id=source_binding_id,
            provider="feishu",
            source_event_id=message.message_id,
            source_thread_id=message.chat_id,
            occurred_at=occurred_at or datetime.now(UTC),
            actor=SignalActor(actor_id=message.sender_id, display_name=message.sender_name, actor_type="user"),
            conversation=SignalConversation(
                conversation_id=message.chat_id,
                display_name=group_display_name,
                conversation_type="group",
                provider="feishu",
            ),
            raw_text=message.text,
            normalized_text=_normalize_text(message.text),
            source_type="group_message",
            metadata={"group_binding_id": source_binding_id, **dict(metadata or {})},
        )


def _normalize_text(value: str) -> str:
    return " ".join(value.split())
