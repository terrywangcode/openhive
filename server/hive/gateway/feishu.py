"""Feishu (Lark) API client using the official lark-oapi SDK.

Provides message sending and card messaging.
Event receiving is handled by feishu_ws.py via WebSocket long connection.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass

import lark_oapi as lark
import structlog
from lark_oapi.api.im.v1 import (
    CreateMessageRequest,
    CreateMessageRequestBody,
)

logger = structlog.get_logger("hive.gateway.feishu")


@dataclass
class FeishuMessage:
    """Parsed, verified Feishu event message."""

    message_id: str
    chat_id: str
    sender_id: str
    sender_name: str
    text: str
    is_private: bool    # True = private DM; False = group message
    raw: dict           # Original event payload (for debugging)


class FeishuClient:
    """Async Feishu messaging client backed by the official lark-oapi SDK.

    Used by Gateway Bot, Scout tools, and notification plugins to send
    replies and interactive cards.  All public methods are async to stay
    compatible with the rest of the codebase — SDK sync calls are wrapped
    in ``asyncio.to_thread``.
    """

    def __init__(self, app_id: str, app_secret: str):
        self._client: lark.Client = (
            lark.Client.builder()
            .app_id(app_id)
            .app_secret(app_secret)
            .domain(lark.FEISHU_DOMAIN)
            .log_level(lark.LogLevel.WARNING)
            .build()
        )

    async def reply(self, msg: FeishuMessage, text: str) -> None:
        """Send a text reply to the same chat as *msg*."""
        await self.send_text(msg.chat_id, text)

    async def send_text(self, chat_id: str, text: str) -> None:
        """Send a plain-text message to *chat_id*."""
        request = (
            CreateMessageRequest.builder()
            .receive_id_type("chat_id")
            .request_body(
                CreateMessageRequestBody.builder()
                .receive_id(chat_id)
                .msg_type("text")
                .content(json.dumps({"text": text}))
                .build()
            )
            .build()
        )
        resp = await asyncio.to_thread(self._client.im.v1.message.create, request)
        if not resp.success():
            logger.error(
                "feishu.send_failed",
                chat_id=chat_id,
                code=resp.code,
                msg=resp.msg,
            )

    async def send_card_message(self, chat_id: str, card: dict) -> None:
        """Send an interactive card message to *chat_id*.

        *card* is a Feishu card dict built by feishu_cards.py helpers.
        """
        request = (
            CreateMessageRequest.builder()
            .receive_id_type("chat_id")
            .request_body(
                CreateMessageRequestBody.builder()
                .receive_id(chat_id)
                .msg_type("interactive")
                .content(json.dumps(card))
                .build()
            )
            .build()
        )
        resp = await asyncio.to_thread(self._client.im.v1.message.create, request)
        if not resp.success():
            logger.error(
                "feishu.send_card_failed",
                chat_id=chat_id,
                code=resp.code,
                msg=resp.msg,
            )
