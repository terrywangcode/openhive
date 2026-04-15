"""Tests for the Telegram provider proof of concept."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.channels import ConversationKind, InboundMessage, OutboundMessage
from hive.gateway.router import route_message
from hive.gateway.telegram import TelegramAPIError, TelegramIMAdapter, mount_telegram_webhook


def _write_group_workspace(workspace: Path) -> None:
    project_dir = workspace / "proj_1"
    group_dir = project_dir / "groups" / "-100200"
    group_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "config.yaml").write_text(yaml.dump({"project": {"id": "proj_1"}}), encoding="utf-8")
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": "-100200", "name": "Telegram Group", "type": "internal"},
                "scout": {"role": "Support scout"},
                "installed_skills": [],
            }
        ),
        encoding="utf-8",
    )


async def _flush_background_tasks() -> None:
    for _ in range(3):
        await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_route_message_runs_scout_for_telegram_group(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    _write_group_workspace(workspace)

    pool = MagicMock()
    scout = MagicMock()
    scout.run = AsyncMock(return_value="Telegram scout reply")
    scout.tools = None
    pool.get_or_create = AsyncMock(return_value=scout)

    gateway_bot = MagicMock()
    auth = MagicMock()
    adapter_client = AsyncMock()
    adapter_client.send_text.return_value = {"message_id": 11}
    telegram = TelegramIMAdapter(adapter_client)

    session = MagicMock()
    session.commit = AsyncMock()

    @asynccontextmanager
    async def session_factory():
        yield session

    group = MagicMock()
    group.id = "grp_telegram_1"
    group.project_id = "proj_1"
    group.chat_id = "-100200"
    group.name = "Telegram Group"
    group.im_platform = "telegram"
    group.feishu_app_id = None

    conversation = MagicMock()
    conversation.id = "sess_1"

    msg = InboundMessage(
        provider="telegram",
        conversation_kind=ConversationKind.GROUP,
        conversation_id="-100200",
        message_id="7",
        sender_id="99",
        sender_display_name="alice",
        text="Need help",
    )

    with (
        patch("hive.gateway.router.queries.get_group_by_chat_and_provider", new=AsyncMock(return_value=group)),
        patch("hive.gateway.router.queries.insert_inbox_message", new=AsyncMock(return_value=MagicMock(id=1))),
        patch("hive.gateway.router.queries.choose_conversation_session", new=AsyncMock(return_value=conversation)),
        patch("hive.gateway.router.queries.append_conversation_message", new=AsyncMock()),
        patch("hive.gateway.router.queries.get_conversation_session", new=AsyncMock(return_value=conversation)),
        patch("hive.gateway.router.queries.bind_trace_llm_usage_to_session", new=AsyncMock()),
        patch("hive.gateway.router.queries.mark_inbox_done", new=AsyncMock()),
        patch("hive.gateway.router.queries.mark_inbox_failed", new=AsyncMock()),
        patch("hive.gateway.router.build_scout_config", return_value=MagicMock(agent_id="scout:proj_1:grp_telegram_1")),
    ):
        await route_message(
            msg=msg,
            pool=pool,
            gateway_bot=gateway_bot,
            auth=auth,
            feishu=telegram,
            session_factory=session_factory,
            workspace=workspace,
        )
        await _flush_background_tasks()

    adapter_client.send_text.assert_awaited_once_with(
        "-100200",
        "Telegram scout reply",
        parse_mode=None,
        message_thread_id=None,
        reply_to_message_id="7",
    )


def test_mount_telegram_webhook_dispatches_parsed_message(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    workspace.mkdir(parents=True, exist_ok=True)

    app = FastAPI()
    pool = MagicMock()
    gateway_bot = MagicMock()
    auth = MagicMock()
    telegram = TelegramIMAdapter(AsyncMock())

    @asynccontextmanager
    async def session_factory():
        yield MagicMock()

    mount_telegram_webhook(
        app,
        pool=pool,
        gateway_bot=gateway_bot,
        auth=auth,
        telegram=telegram,
        session_factory=session_factory,
        workspace=workspace,
        secret_token="secret-123",
    )

    with patch("hive.gateway.router.route_message", new=AsyncMock()) as route_message_mock:
        client = TestClient(app)
        response = client.post(
            "/webhook/telegram",
            headers={"x-telegram-bot-api-secret-token": "secret-123"},
            json={
                "update_id": 1,
                "message": {
                    "message_id": 7,
                    "text": "hello",
                    "chat": {"id": -100200, "type": "group"},
                    "from": {"id": 99, "username": "alice"},
                },
            },
        )

    assert response.status_code == 200
    assert response.json() == {"ok": True}
    dispatched = route_message_mock.await_args.kwargs["msg"]
    assert dispatched.provider == "telegram"
    assert dispatched.conversation_id == "-100200"
    assert dispatched.sender_id == "99"


def test_mount_telegram_webhook_rejects_bad_secret(tmp_path: Path) -> None:
    app = FastAPI()
    telegram = TelegramIMAdapter(AsyncMock())

    @asynccontextmanager
    async def session_factory():
        yield MagicMock()

    mount_telegram_webhook(
        app,
        pool=MagicMock(),
        gateway_bot=MagicMock(),
        auth=MagicMock(),
        telegram=telegram,
        session_factory=session_factory,
        workspace=tmp_path / "projects",
        secret_token="expected-secret",
    )

    client = TestClient(app)
    response = client.post(
        "/webhook/telegram",
        headers={"x-telegram-bot-api-secret-token": "wrong-secret"},
        json={"message": {}},
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_parse_telegram_topic_message_preserves_thread_id() -> None:
    adapter = TelegramIMAdapter(AsyncMock())

    message = await adapter.parse_inbound(
        {
            "update_id": 1,
            "message": {
                "message_id": 7,
                "text": "topic hello",
                "message_thread_id": 321,
                "chat": {"id": -100200, "type": "supergroup", "title": "Ops"},
                "from": {"id": 99, "username": "alice"},
            },
        }
    )

    assert message.conversation_kind == ConversationKind.THREAD
    assert message.thread_id == "321"


@pytest.mark.asyncio
async def test_telegram_reply_preserves_reply_target_and_topic() -> None:
    client = AsyncMock()
    client.send_text.return_value = {"message_id": 42}
    adapter = TelegramIMAdapter(client)
    msg = InboundMessage(
        provider="telegram",
        conversation_kind=ConversationKind.THREAD,
        conversation_id="-100200",
        message_id="7",
        sender_id="99",
        sender_display_name="alice",
        text="hello",
        thread_id="321",
    )

    await adapter.reply(msg, "threaded reply")

    client.send_text.assert_awaited_once_with(
        "-100200",
        "threaded reply",
        parse_mode=None,
        message_thread_id="321",
        reply_to_message_id="7",
    )


@pytest.mark.asyncio
async def test_telegram_markdown_falls_back_to_plain_text_on_parse_error() -> None:
    client = AsyncMock()
    client.send_text.side_effect = [
        TelegramAPIError("sendMessage", "Bad Request: can't parse entities"),
        {"message_id": 77},
    ]
    adapter = TelegramIMAdapter(client)

    result = await adapter.send_message(
        OutboundMessage(
            provider="telegram",
            conversation_id="-100200",
            markdown="*broken markdown",
        )
    )

    assert result["message_id"] == "77"
    assert client.send_text.await_args_list[0].kwargs["parse_mode"] == "Markdown"
    assert client.send_text.await_args_list[1].kwargs["parse_mode"] is None


@pytest.mark.asyncio
async def test_telegram_send_message_chunks_long_text() -> None:
    client = AsyncMock()
    client.send_text.side_effect = [{"message_id": 1}, {"message_id": 2}]
    adapter = TelegramIMAdapter(client)

    result = await adapter.send_message(
        OutboundMessage(
            provider="telegram",
            conversation_id="-100200",
            text=("hello " * 700).strip(),
            thread_id="321",
        )
    )

    assert result["chunks"] == 2
    assert client.send_text.await_count == 2
    first_call = client.send_text.await_args_list[0]
    second_call = client.send_text.await_args_list[1]
    assert first_call.kwargs["message_thread_id"] == "321"
    assert second_call.kwargs["message_thread_id"] == "321"
