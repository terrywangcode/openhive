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
    ProviderIdentity,
    TrustModel,
)
from hive.gateway import im_adapter
from hive.gateway.feishu import FeishuMessage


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
    assert message.conversation_source == "feishu_private"
    assert message.raw == {"event_id": "evt_1"}


def test_inbound_message_builds_provider_specific_group_source() -> None:
    message = InboundMessage(
        provider="telegram",
        conversation_kind=ConversationKind.GROUP,
        conversation_id="-100123",
        message_id="7",
        sender_id="99",
        text="hello",
    )

    assert message.conversation_source == "telegram_group"


def test_inbound_message_uses_explicit_web_local_source_values() -> None:
    direct_message = InboundMessage(
        provider="web_local",
        conversation_kind=ConversationKind.DIRECT,
        conversation_id="webdm:1",
        message_id="msg_direct",
        sender_id="pm_1",
        text="hello",
    )
    group_message = InboundMessage(
        provider="web_local",
        conversation_kind=ConversationKind.GROUP,
        conversation_id="webgrp:1",
        message_id="msg_group",
        sender_id="user_1",
        text="hello room",
    )

    assert direct_message.conversation_source == "web_direct"
    assert group_message.conversation_source == "web_group"


def test_inbound_message_coerces_legacy_gateway_message() -> None:
    legacy_message = FeishuMessage(
        message_id="om_legacy",
        chat_id="p2p_legacy",
        sender_id="ou_legacy",
        sender_name="Legacy User",
        text="hello",
        is_private=True,
        raw={"source": "legacy"},
    )

    message = InboundMessage.from_gateway_message(legacy_message)

    assert message.provider == "feishu"
    assert message.conversation_kind == ConversationKind.DIRECT
    assert message.conversation_id == "p2p_legacy"
    assert message.sender_display_name == "Legacy User"
    assert message.raw_payload == {"source": "legacy"}


def test_outbound_message_requires_renderable_content() -> None:
    with pytest.raises(ValidationError, match="content"):
        OutboundMessage(
            provider="feishu",
            conversation_id="oc_123",
        )


def test_endpoint_binding_validates_provider_neutral_scope() -> None:
    binding = EndpointBinding.for_scout_group(
        project_id="proj",
        group_binding_id="grp",
        provider="feishu",
        provider_app_id="cli_123",
        conversation_id="oc_123",
    )

    assert binding.trust_model == TrustModel.GROUP_BOUND
    assert binding.conversation_id == "oc_123"


def test_person_bound_binding_requires_actor_id() -> None:
    with pytest.raises(ValidationError, match="actor_id"):
        EndpointBinding(
            agent_id="keeper:proj",
            provider="feishu",
            trust_model=TrustModel.PERSON_BOUND,
        )


def test_person_bound_binding_matches_private_inbound_identity() -> None:
    message = InboundMessage(
        provider="feishu",
        conversation_kind=ConversationKind.DIRECT,
        conversation_id="p2p_123",
        message_id="om_123",
        sender_id="ou_pm_123",
        text="hello",
    )
    binding = EndpointBinding.for_keeper(
        project_id="proj_123",
        actor_id="ou_pm_123",
        provider="feishu",
    )

    assert binding.matches_inbound(message) is True


def test_group_bound_binding_rejects_wrong_provider_app() -> None:
    message = InboundMessage(
        provider="feishu",
        conversation_kind=ConversationKind.GROUP,
        conversation_id="oc_123",
        message_id="om_123",
        sender_id="ou_123",
        provider_app_id="cli_wrong",
        text="hello",
    )
    binding = EndpointBinding.for_scout_group(
        project_id="proj",
        group_binding_id="grp",
        provider="feishu",
        provider_app_id="cli_expected",
        conversation_id="oc_123",
    )

    assert binding.matches_inbound(message) is False


def test_provider_identity_can_be_built_from_legacy_feishu_message() -> None:
    legacy_message = FeishuMessage(
        message_id="om_123",
        chat_id="p2p_123",
        sender_id="ou_legacy",
        sender_name="Alice",
        text="hello",
        is_private=True,
        raw={},
    )

    identity = ProviderIdentity.from_inbound(legacy_message)

    assert identity.provider == "feishu"
    assert identity.actor_id == "ou_legacy"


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
