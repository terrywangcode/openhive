"""Feishu (Lark) API client using the official lark-oapi SDK.

Provides message sending and card messaging.
Event receiving is handled by feishu_ws.py via WebSocket long connection.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from dataclasses import dataclass

import lark_oapi as lark
import structlog
from lark_oapi.api.im.v1 import (
    CreateMessageReactionRequest,
    CreateMessageReactionRequestBody,
    CreateMessageRequest,
    CreateMessageRequestBody,
    DeleteMessageReactionRequest,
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

    async def add_reaction(self, message_id: str, emoji_type: str = "Typing") -> str | None:
        """Add an emoji reaction to a message. Returns the reaction_id or None on failure."""
        request = (
            CreateMessageReactionRequest.builder()
            .message_id(message_id)
            .request_body(
                CreateMessageReactionRequestBody.builder()
                .reaction_type({"emoji_type": emoji_type})
                .build()
            )
            .build()
        )
        resp = await asyncio.to_thread(
            self._client.im.v1.message_reaction.create, request
        )
        if not resp.success():
            logger.debug("feishu.add_reaction_failed", code=resp.code, msg=resp.msg)
            return None
        return resp.data.reaction_id if resp.data else None

    async def remove_reaction(self, message_id: str, reaction_id: str) -> None:
        """Remove a reaction from a message."""
        request = (
            DeleteMessageReactionRequest.builder()
            .message_id(message_id)
            .reaction_id(reaction_id)
            .build()
        )
        resp = await asyncio.to_thread(
            self._client.im.v1.message_reaction.delete, request
        )
        if not resp.success():
            logger.debug("feishu.remove_reaction_failed", code=resp.code, msg=resp.msg)


class FeishuIMAdapter:
    """Feishu-backed implementation of the gateway IM adapter boundary."""

    def __init__(self, client: FeishuClient):
        self._client = client

    @classmethod
    def from_credentials(cls, *, app_id: str, app_secret: str) -> FeishuIMAdapter:
        """Build one adapter from raw Feishu credentials."""
        return cls(FeishuClient(app_id=app_id, app_secret=app_secret))

    async def reply(self, msg: FeishuMessage, text: str) -> None:
        await self._client.reply(msg, text)

    async def send_text(self, chat_id: str, text: str) -> None:
        await self._client.send_text(chat_id, text)

    async def send_card_message(self, chat_id: str, card: Mapping[str, object]) -> None:
        await self._client.send_card_message(chat_id, dict(card))

    async def add_reaction(self, message_id: str, emoji_type: str = "Typing") -> str | None:
        return await self._client.add_reaction(message_id, emoji_type)

    async def remove_reaction(self, message_id: str, reaction_id: str) -> None:
        await self._client.remove_reaction(message_id, reaction_id)
