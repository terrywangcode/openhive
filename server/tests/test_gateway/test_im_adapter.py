"""Tests for the gateway IM adapter boundary."""

from __future__ import annotations

from unittest.mock import AsyncMock, call

import pytest

from hive.channels import ChannelProvider, EndpointBinding, OutboundMessage, TrustModel
from hive.gateway.feishu import FeishuIMAdapter, FeishuMessage
from hive.gateway.telegram import TelegramIMAdapter


@pytest.mark.asyncio
async def test_feishu_im_adapter_delegates_message_operations() -> None:
    client = AsyncMock()
    client.add_reaction.return_value = "reaction_1"
    adapter = FeishuIMAdapter(client)
    message = FeishuMessage(
        message_id="om_1",
        chat_id="oc_1",
        sender_id="ou_1",
        sender_name="Alice",
        text="hello",
        is_private=True,
        raw={},
    )

    await adapter.reply(message, "hi")
    await adapter.send_text("oc_1", "reply")
    await adapter.send_card_message("oc_1", {"type": "card"})
    reaction_id = await adapter.add_reaction("om_1")
    await adapter.remove_reaction("om_1", "reaction_1")

    client.reply.assert_not_called()
    client.send_text.assert_has_awaits([call(message.chat_id, "hi"), call("oc_1", "reply")])
    client.send_card_message.assert_awaited_once_with("oc_1", {"type": "card"})
    client.add_reaction.assert_awaited_once_with("om_1", "Typing")
    client.remove_reaction.assert_awaited_once_with("om_1", "reaction_1")
    assert reaction_id == "reaction_1"


@pytest.mark.asyncio
async def test_feishu_im_adapter_implements_channel_provider_contract() -> None:
    client = AsyncMock()
    adapter = FeishuIMAdapter(client)

    message = await adapter.parse_inbound(
        {
            "header": {"app_id": "cli_test"},
            "event": {
                "message": {
                    "message_id": "om_1",
                    "chat_id": "p2p_1",
                    "chat_type": "p2p",
                    "content": '{"text":"hello"}',
                    "message_type": "text",
                },
                "sender": {
                    "sender_id": {"user_id": "ou_1"},
                    "sender": {"name": "Alice"},
                },
            },
        }
    )
    result = await adapter.send_message(
        OutboundMessage(
            provider="feishu",
            conversation_id="oc_1",
            text="reply",
        )
    )
    await adapter.bind_endpoint(
        EndpointBinding(
            agent_id="keeper:proj_1",
            provider="feishu",
            trust_model=TrustModel.PERSON_BOUND,
            actor_id="ou_1",
        )
    )

    assert isinstance(adapter, ChannelProvider)
    assert message.provider == "feishu"
    assert message.is_private is True
    assert message.provider_app_id == "cli_test"
    client.send_text.assert_awaited_once_with("oc_1", "reply")
    assert result == {"provider": "feishu", "conversation_id": "oc_1"}


@pytest.mark.asyncio
async def test_telegram_im_adapter_implements_channel_provider_contract() -> None:
    client = AsyncMock()
    client.send_text.return_value = {"message_id": 42}
    adapter = TelegramIMAdapter(client)

    message = await adapter.parse_inbound(
        {
            "update_id": 1,
            "message": {
                "message_id": 7,
                "text": "hello from telegram",
                "chat": {"id": -100123, "type": "group", "title": "Ops"},
                "from": {
                    "id": 99,
                    "username": "alice",
                    "first_name": "Alice",
                },
            },
        }
    )
    result = await adapter.send_message(
        OutboundMessage(
            provider="telegram",
            conversation_id="-100123",
            markdown="*reply*",
        )
    )
    await adapter.bind_endpoint(
        EndpointBinding(
            agent_id="scout:proj_1:grp_1",
            provider="telegram",
            trust_model=TrustModel.GROUP_BOUND,
            conversation_id="-100123",
        )
    )

    assert isinstance(adapter, ChannelProvider)
    assert message.provider == "telegram"
    assert message.conversation_id == "-100123"
    assert message.sender_id == "99"
    client.send_text.assert_awaited_once_with(
        "-100123",
        "*reply*",
        parse_mode="Markdown",
        message_thread_id=None,
        reply_to_message_id=None,
    )
    assert result == {
        "provider": "telegram",
        "conversation_id": "-100123",
        "message_id": "42",
        "chunks": 1,
    }
