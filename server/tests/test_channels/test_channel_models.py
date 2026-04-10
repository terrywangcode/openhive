"""Tests for provider-neutral channel contracts."""

from __future__ import annotations

from collections.abc import Mapping

import pytest
from pydantic import ValidationError

from hive.channels import (
    ChannelProvider,
    ConversationKind,
    EndpointBinding,
    InboundMessage,
    OutboundMessage,
    TrustModel,
)
from hive.gateway import im_adapter


def test_inbound_message_exposes_provider_neutral_and_gateway_compat_fields() -> None:
    message = InboundMessage(
        provider="feishu",
        conversation_kind=ConversationKind.DIRECT,
        provider_app_id="cli_123",
        conversation_id="p2p_123",
        message_id="om_123",
        sender_id="ou_123",
        sender_display_name="Alice",
        text="hello",
        raw_payload={"event_id": "evt_1"},
    )

    assert message.is_private is True
    assert message.chat_id == "p2p_123"
    assert message.sender_name == "Alice"
    assert message.raw == {"event_id": "evt_1"}


def test_outbound_message_requires_renderable_content() -> None:
    with pytest.raises(ValidationError, match="content"):
        OutboundMessage(
            provider="feishu",
            conversation_id="oc_123",
        )


def test_endpoint_binding_validates_provider_neutral_scope() -> None:
    binding = EndpointBinding(
        agent_id="scout:proj:grp",
        provider="feishu",
        trust_model=TrustModel.GROUP_BOUND,
        provider_app_id="cli_123",
        conversation_id="oc_123",
    )

    assert binding.trust_model == TrustModel.GROUP_BOUND
    assert binding.conversation_id == "oc_123"


def test_channel_provider_protocol_is_runtime_checkable() -> None:
    class FakeProvider:
        async def parse_inbound(self, raw_payload: Mapping[str, object]) -> InboundMessage:
            return InboundMessage(
                provider="fake",
                conversation_kind=ConversationKind.DIRECT,
                conversation_id="direct_1",
                message_id="msg_1",
                sender_id="user_1",
                text=str(raw_payload.get("text", "")),
            )

        async def send_message(self, outbound: OutboundMessage) -> Mapping[str, object]:
            return {"provider": outbound.provider, "conversation_id": outbound.conversation_id}

        async def bind_endpoint(self, binding: EndpointBinding) -> None:
            return None

    assert isinstance(FakeProvider(), ChannelProvider)


def test_gateway_im_adapter_reexports_provider_neutral_inbound_message() -> None:
    assert im_adapter.InboundMessage is InboundMessage
