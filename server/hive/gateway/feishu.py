"""Feishu (Lark) API client using the official lark-oapi SDK.

Provides message sending and card messaging.
Event receiving is handled by feishu_ws.py via WebSocket long connection.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import cast

import lark_oapi as lark
import structlog
from lark_oapi.api.im.v1 import (
    CreateMessageReactionRequest,
    CreateMessageReactionRequestBody,
    CreateMessageRequest,
    CreateMessageRequestBody,
    DeleteMessageReactionRequest,
)

from hive.channels import ChannelProvider, ConversationKind, EndpointBinding, InboundMessage, OutboundMessage

logger = structlog.get_logger("hive.gateway.feishu")


@dataclass
class FeishuMessage:
    """Parsed, verified Feishu event message."""

    message_id: str
    chat_id: str
    sender_id: str
    sender_name: str
    text: str
    is_private: bool  # True = private DM; False = group message
    raw: dict  # Original event payload (for debugging)


def _coerce_mapping(value: object) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError("Expected a mapping payload.")
    return value


def _optional_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None


def _extract_text_from_post(content: Mapping[str, object]) -> str:
    """Extract plain text from Feishu rich-text paragraphs."""
    paragraphs: object = content.get("content")
    if not isinstance(paragraphs, list):
        for value in content.values():
            if isinstance(value, Mapping) and isinstance(value.get("content"), list):
                paragraphs = value["content"]
                break
        else:
            paragraphs = []
    if not isinstance(paragraphs, list):
        paragraphs = []

    parts: list[str] = []
    for paragraph in paragraphs:
        if not isinstance(paragraph, list):
            continue
        line_parts: list[str] = []
        for element in paragraph:
            if isinstance(element, Mapping):
                text = element.get("text")
                if isinstance(text, str) and text:
                    line_parts.append(text)
        if line_parts:
            parts.append("".join(line_parts))
    return "\n".join(parts)


def _extract_sender_id(sender_payload: Mapping[str, object]) -> str | None:
    sender_id = sender_payload.get("sender_id")
    if isinstance(sender_id, Mapping):
        for key in ("user_id", "open_id", "union_id"):
            candidate = _optional_str(sender_id.get(key))
            if candidate:
                return candidate
    return None


def _extract_sender_name(sender_payload: Mapping[str, object], sender_id: str) -> str:
    sender = sender_payload.get("sender")
    if isinstance(sender, Mapping):
        for key in ("name", "display_name", "en_name"):
            candidate = _optional_str(sender.get(key))
            if candidate:
                return candidate
    return sender_id


def parse_feishu_inbound_payload(raw_payload: Mapping[str, object]) -> InboundMessage:
    """Parse one Feishu event payload into the provider-neutral inbound shape."""
    payload = _coerce_mapping(raw_payload)
    event_payload = _coerce_mapping(payload.get("event"))
    message_payload = _coerce_mapping(event_payload.get("message"))
    sender_payload = _coerce_mapping(event_payload.get("sender"))

    raw_content = message_payload.get("content")
    if not isinstance(raw_content, str):
        raise ValueError("Feishu message payload is missing string content.")

    try:
        content = _coerce_mapping(json.loads(raw_content))
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise ValueError("Feishu message content is not valid JSON.") from exc

    message_type = _optional_str(message_payload.get("message_type")) or "text"
    if message_type == "text":
        text = _optional_str(content.get("text"))
    elif message_type == "post":
        text = _optional_str(_extract_text_from_post(content))
    else:
        raise ValueError(f"Unsupported Feishu message type: {message_type}")
    if text is None:
        raise ValueError("Feishu message payload does not contain usable text.")

    chat_id = _optional_str(message_payload.get("chat_id"))
    if chat_id is None:
        raise ValueError("Feishu message payload is missing chat_id.")

    sender_id = _extract_sender_id(sender_payload)
    if sender_id is None:
        raise ValueError("Feishu message payload is missing sender_id.")

    header_payload = payload.get("header")
    provider_app_id = None
    if isinstance(header_payload, Mapping):
        provider_app_id = _optional_str(header_payload.get("app_id"))

    message_id = _optional_str(message_payload.get("message_id"))
    if message_id is None:
        raise ValueError("Feishu message payload is missing message_id.")

    chat_type = _optional_str(message_payload.get("chat_type")) or ""
    conversation_kind = ConversationKind.DIRECT if chat_type == "p2p" else ConversationKind.GROUP
    return InboundMessage(
        provider="feishu",
        conversation_kind=conversation_kind,
        conversation_id=chat_id,
        message_id=message_id,
        sender_id=sender_id,
        sender_display_name=_extract_sender_name(sender_payload, sender_id),
        provider_app_id=provider_app_id,
        text=text,
        raw_payload=dict(payload),
    )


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

    def _im_v1(self):
        client_im = getattr(self._client, "im", None)
        message_api = getattr(client_im, "v1", None)
        if message_api is None:
            raise RuntimeError("Feishu SDK client is missing im.v1 bindings.")
        return message_api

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
        resp = await asyncio.to_thread(self._im_v1().message.create, request)
        if not resp.success():
            logger.error(
                "feishu.send_failed",
                chat_id=chat_id,
                code=resp.code,
                msg=resp.msg,
            )

    async def send_card_message(self, chat_id: str, card: dict) -> None:
        """Send an interactive card message to *chat_id*.

        *card* is a Feishu card dict built by gateway or plugin-owned helpers.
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
        resp = await asyncio.to_thread(self._im_v1().message.create, request)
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
                .reaction_type(cast(object, {"emoji_type": emoji_type}))  # pyright: ignore[reportArgumentType]
                .build()
            )
            .build()
        )
        resp = await asyncio.to_thread(self._im_v1().message_reaction.create, request)
        if not resp.success():
            logger.debug("feishu.add_reaction_failed", code=resp.code, msg=resp.msg)
            return None
        return resp.data.reaction_id if resp.data else None

    async def remove_reaction(self, message_id: str, reaction_id: str) -> None:
        """Remove a reaction from a message."""
        request = DeleteMessageReactionRequest.builder().message_id(message_id).reaction_id(reaction_id).build()
        resp = await asyncio.to_thread(self._im_v1().message_reaction.delete, request)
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

    async def parse_inbound(self, raw_payload: Mapping[str, object]) -> InboundMessage:
        return parse_feishu_inbound_payload(raw_payload)

    async def send_message(self, outbound: OutboundMessage) -> Mapping[str, object]:
        if outbound.provider != "feishu":
            raise ValueError(f"Feishu provider cannot send outbound provider={outbound.provider!r}")
        text = outbound.text or outbound.markdown
        if text is None:
            raise ValueError("Feishu provider currently supports text or markdown outbound content only.")
        await self._client.send_text(outbound.conversation_id, text)
        return {
            "provider": "feishu",
            "conversation_id": outbound.conversation_id,
        }

    async def bind_endpoint(self, binding: EndpointBinding) -> None:
        if binding.provider != "feishu":
            raise ValueError(f"Feishu provider cannot bind provider={binding.provider!r}")

    async def reply(self, msg: InboundMessage | FeishuMessage, text: str) -> None:
        await self.send_text(getattr(msg, "chat_id"), text)

    async def send_text(self, chat_id: str, text: str, *, thread_id: str | None = None) -> None:
        del thread_id
        await self.send_message(
            OutboundMessage(
                provider="feishu",
                conversation_id=chat_id,
                text=text,
            )
        )

    async def send_card_message(self, chat_id: str, card: Mapping[str, object]) -> None:
        await self._client.send_card_message(chat_id, dict(card))

    async def add_reaction(self, message_id: str, emoji_type: str = "Typing") -> str | None:
        return await self._client.add_reaction(message_id, emoji_type)

    async def remove_reaction(self, message_id: str, reaction_id: str) -> None:
        await self._client.remove_reaction(message_id, reaction_id)


assert issubclass(FeishuIMAdapter, ChannelProvider)
