"""Tests for DingTalk Stream Mode callback handling."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from hive.gateway import dingtalk_ws
from hive.gateway.dingtalk import DingTalkIMAdapter


async def _flush_background_tasks() -> None:
    for _ in range(3):
        await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_dingtalk_stream_handler_schedules_message_on_main_loop() -> None:
    adapter = DingTalkIMAdapter(AsyncMock(), provider_app_id="ding_app_123")
    received: list[object] = []

    async def on_message(message) -> None:
        received.append(message)

    handler = dingtalk_ws.build_event_handler(
        adapter=adapter,
        on_message=on_message,
        loop=asyncio.get_running_loop(),
    )

    status, body = await handler.process(
        SimpleNamespace(
            data={
                "msgId": "dt_ws_1",
                "conversationType": "1",
                "conversationId": "cid_private_ws_1",
                "senderStaffId": "staff_alice",
                "senderNick": "Alice",
                "sessionWebhook": "https://example.com/private-webhook",
                "text": {"content": "hello"},
            }
        )
    )
    await _flush_background_tasks()

    assert status == dingtalk_ws._ACK_OK
    assert body == "ok"
    assert len(received) == 1
    assert received[0].provider == "dingtalk"
    assert received[0].conversation_id == "cid_private_ws_1"


@pytest.mark.asyncio
async def test_dingtalk_stream_handler_deduplicates_by_message_id() -> None:
    adapter = DingTalkIMAdapter(AsyncMock(), provider_app_id="ding_app_123")
    on_message = AsyncMock()
    handler = dingtalk_ws.build_event_handler(
        adapter=adapter,
        on_message=on_message,
        loop=asyncio.get_running_loop(),
    )
    callback = SimpleNamespace(
        data={
            "msgId": "dt_ws_2",
            "conversationType": "2",
            "conversationId": "cid_group_ws_1",
            "senderStaffId": "staff_ops",
            "senderNick": "Ops",
            "sessionWebhook": "https://example.com/group-webhook",
            "text": {"content": "hello group"},
        }
    )

    first = await handler.process(callback)
    second = await handler.process(callback)
    await _flush_background_tasks()

    assert first == (dingtalk_ws._ACK_OK, "ok")
    assert second == (dingtalk_ws._ACK_OK, "ok")
    on_message.assert_awaited_once()


@pytest.mark.asyncio
async def test_dingtalk_stream_handler_can_require_mentions_for_groups() -> None:
    adapter = DingTalkIMAdapter(AsyncMock(), provider_app_id="ding_app_123")
    on_message = AsyncMock()
    handler = dingtalk_ws.build_event_handler(
        adapter=adapter,
        on_message=on_message,
        loop=asyncio.get_running_loop(),
        require_mention=True,
    )

    status, body = await handler.process(
        SimpleNamespace(
            data={
                "msgId": "dt_ws_3",
                "conversationType": "2",
                "conversationId": "cid_group_ws_2",
                "senderStaffId": "staff_ops",
                "senderNick": "Ops",
                "sessionWebhook": "https://example.com/group-webhook",
                "isInAtList": False,
                "text": {"content": "hello group"},
            }
        )
    )
    await _flush_background_tasks()

    assert status == dingtalk_ws._ACK_OK
    assert body == "ok"
    on_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_start_and_stop_dingtalk_stream_client_lifecycle(monkeypatch) -> None:
    started = asyncio.Event()
    stopped = asyncio.Event()

    class FakeWebSocket:
        async def close(self) -> None:
            stopped.set()

    class FakeStreamClient:
        def __init__(self, credential) -> None:
            self.credential = credential
            self.websocket = FakeWebSocket()
            self.registered: tuple[object, object] | None = None

        def register_callback_handler(self, topic, handler) -> None:
            self.registered = (topic, handler)

        async def start(self) -> None:
            started.set()
            await stopped.wait()

    class FakeChatbotMessage:
        TOPIC = "chatbot"

    fake_module = SimpleNamespace(
        Credential=lambda client_id, client_secret: (client_id, client_secret),
        DingTalkStreamClient=FakeStreamClient,
        ChatbotMessage=FakeChatbotMessage,
    )

    monkeypatch.setattr(dingtalk_ws, "dingtalk_stream", fake_module)

    handler = dingtalk_ws.build_event_handler(
        adapter=DingTalkIMAdapter(AsyncMock(), provider_app_id="ding_app_123"),
        on_message=AsyncMock(),
        loop=asyncio.get_running_loop(),
    )

    handle = dingtalk_ws.start_ws_client(
        client_id="ding_app_123",
        client_secret="secret",
        handler=handler,
    )

    await asyncio.wait_for(started.wait(), timeout=2.0)
    assert handle.client.registered == ("chatbot", handler)

    dingtalk_ws.stop_ws_client(handle)
    await asyncio.wait_for(stopped.wait(), timeout=2.0)
