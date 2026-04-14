"""Tests for the DingTalk provider adapter."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from hive.channels import ConversationKind, OutboundMessage
from hive.gateway.dingtalk import DingTalkIMAdapter, DingTalkWebhookCache


@pytest.mark.asyncio
async def test_parse_dingtalk_private_message_caches_session_webhook(tmp_path: Path) -> None:
    client = AsyncMock()
    cache_path = tmp_path / "dingtalk-session-webhooks.json"
    adapter = DingTalkIMAdapter(
        client,
        provider_app_id="ding_app_123",
        webhook_cache=DingTalkWebhookCache(storage_path=cache_path),
    )

    message = await adapter.parse_inbound(
        {
            "msgId": "dt_1",
            "conversationType": "1",
            "conversationId": "cid_private_1",
            "senderStaffId": "staff_alice",
            "senderNick": "Alice",
            "sessionWebhook": "https://example.com/private-webhook",
            "content": {"text": "hello from dingtalk"},
        }
    )

    assert message.provider == "dingtalk"
    assert message.conversation_kind == ConversationKind.DIRECT
    assert message.conversation_id == "cid_private_1"
    assert message.sender_id == "staff_alice"
    assert message.sender_display_name == "Alice"
    assert message.provider_app_id == "ding_app_123"
    assert message.raw_payload["session_webhook"] == "https://example.com/private-webhook"

    await adapter.send_text("cid_private_1", "reply text")
    client.send_text.assert_awaited_once_with("https://example.com/private-webhook", "reply text")


@pytest.mark.asyncio
async def test_parse_dingtalk_group_rich_text_flattens_text_content() -> None:
    adapter = DingTalkIMAdapter(AsyncMock(), provider_app_id="ding_app_123")

    message = await adapter.parse_inbound(
        {
            "msgId": "dt_2",
            "conversationType": "2",
            "conversationId": "cid_group_1",
            "senderId": "union_42",
            "senderNick": "Bob",
            "isInAtList": True,
            "content": {
                "richText": [
                    {"text": "first line"},
                    {"content": "second line"},
                ]
            },
        }
    )

    assert message.conversation_kind == ConversationKind.GROUP
    assert message.text == "first line\nsecond line"
    assert message.raw_payload["mentions_bot"] is True


@pytest.mark.asyncio
async def test_dingtalk_reply_uses_inbound_session_webhook_without_cached_lookup() -> None:
    client = AsyncMock()
    adapter = DingTalkIMAdapter(client, provider_app_id="ding_app_123")
    message = await adapter.parse_inbound(
        {
            "msgId": "dt_3",
            "conversationType": "1",
            "conversationId": "cid_private_2",
            "senderStaffId": "staff_bob",
            "senderNick": "Bob",
            "sessionWebhook": "https://example.com/reply-webhook",
            "text": {"content": "hello"},
        }
    )

    await adapter.reply(message, "direct reply")

    client.send_text.assert_awaited_once_with("https://example.com/reply-webhook", "direct reply")


@pytest.mark.asyncio
async def test_dingtalk_webhook_cache_persists_across_adapter_restarts(tmp_path: Path) -> None:
    client = AsyncMock()
    cache_path = tmp_path / "dingtalk-session-webhooks.json"
    first_adapter = DingTalkIMAdapter(
        client,
        provider_app_id="ding_app_123",
        webhook_cache=DingTalkWebhookCache(storage_path=cache_path),
    )

    await first_adapter.parse_inbound(
        {
            "msgId": "dt_4",
            "conversationType": "2",
            "conversationId": "cid_group_2",
            "senderStaffId": "staff_ops",
            "senderNick": "Ops",
            "sessionWebhook": "https://example.com/group-webhook",
            "text": {"content": "hello ops"},
        }
    )

    second_client = AsyncMock()
    second_adapter = DingTalkIMAdapter(
        second_client,
        provider_app_id="ding_app_123",
        webhook_cache=DingTalkWebhookCache(storage_path=cache_path),
    )

    await second_adapter.send_message(
        OutboundMessage(
            provider="dingtalk",
            conversation_id="cid_group_2",
            text="recovered reply",
        )
    )

    second_client.send_text.assert_awaited_once_with("https://example.com/group-webhook", "recovered reply")


@pytest.mark.asyncio
async def test_dingtalk_send_text_requires_cached_webhook() -> None:
    adapter = DingTalkIMAdapter(AsyncMock(), provider_app_id="ding_app_123")

    with pytest.raises(RuntimeError, match="No DingTalk session webhook"):
        await adapter.send_text("missing-conversation", "hello")
