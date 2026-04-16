"""Telegram provider adapter and webhook mounting helpers."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

import httpx
import structlog
from fastapi import FastAPI, HTTPException, Request

from hive.channels import ChannelProvider, ConversationKind, EndpointBinding, InboundMessage, OutboundMessage

logger = structlog.get_logger("hive.gateway.telegram")

_TELEGRAM_TEXT_LIMIT = 4096
_PARSE_MODE_FALLBACK_HINTS = (
    "can't parse entities",
    "parse entities",
    "message entities",
    "entity beginning",
)


def _coerce_mapping(value: object) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError("Expected a mapping payload.")
    return value


def _normalize_required_id(value: object, field_name: str) -> str:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"Telegram payload is missing {field_name}.")
    if isinstance(value, int | str):
        normalized = str(value).strip()
        if normalized:
            return normalized
    raise ValueError(f"Telegram payload is missing {field_name}.")


def _optional_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None


def _telegram_id(value: str) -> int | str:
    stripped = value.strip()
    if stripped.lstrip("-").isdigit():
        return int(stripped)
    return stripped


def _chunk_text(text: str, *, limit: int = _TELEGRAM_TEXT_LIMIT) -> list[str]:
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining)
            break

        split_at = max(
            remaining.rfind("\n\n", 0, limit),
            remaining.rfind("\n", 0, limit),
            remaining.rfind(" ", 0, limit),
        )
        if split_at <= 0:
            split_at = limit

        chunk = remaining[:split_at].rstrip()
        if not chunk:
            chunk = remaining[:limit]
            split_at = limit
        chunks.append(chunk)
        remaining = remaining[split_at:].lstrip()

    return chunks


class TelegramAPIError(RuntimeError):
    """Structured Telegram Bot API error for transport-level fallback logic."""

    def __init__(self, method: str, description: str, *, status_code: int | None = None) -> None:
        super().__init__(f"Telegram API returned an error for {method}: {description}")
        self.method = method
        self.description = description
        self.status_code = status_code


def _is_parse_mode_error(exc: TelegramAPIError) -> bool:
    description = exc.description.lower()
    return any(hint in description for hint in _PARSE_MODE_FALLBACK_HINTS)


def _build_sender_display_name(
    sender_payload: Mapping[str, object],
    chat_payload: Mapping[str, object],
) -> str | None:
    username = _optional_str(sender_payload.get("username"))
    if username is not None:
        return username

    name_parts = [
        part
        for part in (
            _optional_str(sender_payload.get("first_name")),
            _optional_str(sender_payload.get("last_name")),
        )
        if part is not None
    ]
    if name_parts:
        return " ".join(name_parts)

    return _optional_str(chat_payload.get("title"))


def parse_telegram_inbound_payload(raw_payload: Mapping[str, object]) -> InboundMessage:
    """Parse one Telegram webhook payload into the normalized channel shape."""
    payload = _coerce_mapping(raw_payload)
    message_payload = payload.get("message")
    if not isinstance(message_payload, Mapping):
        raise ValueError("Telegram update does not contain a supported message event.")

    chat_payload = _coerce_mapping(message_payload.get("chat"))
    sender_payload = _coerce_mapping(message_payload.get("from"))

    text = _optional_str(message_payload.get("text")) or _optional_str(message_payload.get("caption"))
    if text is None:
        raise ValueError("Telegram message payload does not contain usable text.")

    thread_id_raw = message_payload.get("message_thread_id")
    thread_id = None
    if thread_id_raw is not None:
        thread_id = _normalize_required_id(thread_id_raw, "message.message_thread_id")

    chat_type = _optional_str(chat_payload.get("type")) or "private"
    if thread_id is not None and chat_type != "private":
        conversation_kind = ConversationKind.THREAD
    elif chat_type == "private":
        conversation_kind = ConversationKind.DIRECT
    elif chat_type in {"group", "supergroup"}:
        conversation_kind = ConversationKind.GROUP
    else:
        conversation_kind = ConversationKind.CHANNEL

    sender_id = _normalize_required_id(sender_payload.get("id"), "message.from.id")
    return InboundMessage(
        provider="telegram",
        conversation_kind=conversation_kind,
        conversation_id=_normalize_required_id(chat_payload.get("id"), "message.chat.id"),
        message_id=_normalize_required_id(message_payload.get("message_id"), "message.message_id"),
        sender_id=sender_id,
        sender_display_name=_build_sender_display_name(sender_payload, chat_payload) or sender_id,
        text=text,
        thread_id=thread_id,
        raw_payload=dict(payload),
    )


class TelegramClient:
    """Minimal Telegram Bot API client for the provider proof of concept."""

    def __init__(self, bot_token: str, *, api_base_url: str = "https://api.telegram.org") -> None:
        normalized_token = bot_token.strip()
        if not normalized_token:
            raise ValueError("Telegram bot token must not be empty.")
        self._bot_token = normalized_token
        self._api_base_url = api_base_url.rstrip("/")

    async def _post(self, method: str, payload: Mapping[str, object]) -> Mapping[str, object]:
        url = f"{self._api_base_url}/bot{self._bot_token}/{method}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(url, json=dict(payload))
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Telegram API request failed for {method}.") from exc

        try:
            raw_data = response.json()
        except ValueError:
            raw_data = {}
        data = raw_data if isinstance(raw_data, Mapping) else {}
        if response.is_error or data.get("ok") is not True:
            description = _optional_str(data.get("description")) or f"HTTP {response.status_code}"
            raise TelegramAPIError(method, description, status_code=response.status_code)

        result = data.get("result")
        if isinstance(result, Mapping):
            return result
        return {}

    async def send_text(
        self,
        chat_id: str,
        text: str,
        *,
        parse_mode: str | None = None,
        message_thread_id: str | None = None,
        reply_to_message_id: str | None = None,
    ) -> Mapping[str, object]:
        payload: dict[str, object] = {"chat_id": _telegram_id(chat_id), "text": text}
        if parse_mode is not None:
            payload["parse_mode"] = parse_mode
        if message_thread_id is not None:
            payload["message_thread_id"] = _telegram_id(message_thread_id)
        if reply_to_message_id is not None:
            payload["reply_to_message_id"] = _telegram_id(reply_to_message_id)
        return await self._post("sendMessage", payload)


class TelegramIMAdapter:
    """Telegram-backed implementation of the gateway IM adapter boundary."""

    def __init__(self, client: TelegramClient):
        self._client = client

    @classmethod
    def from_credentials(
        cls,
        *,
        bot_token: str,
        api_base_url: str = "https://api.telegram.org",
    ) -> TelegramIMAdapter:
        return cls(TelegramClient(bot_token=bot_token, api_base_url=api_base_url))

    async def parse_inbound(self, raw_payload: Mapping[str, object]) -> InboundMessage:
        return parse_telegram_inbound_payload(raw_payload)

    async def send_message(self, outbound: OutboundMessage) -> Mapping[str, object]:
        if outbound.provider != "telegram":
            raise ValueError(f"Telegram provider cannot send outbound provider={outbound.provider!r}")
        text = outbound.text or outbound.markdown
        if text is None:
            raise ValueError("Telegram provider currently supports text or markdown outbound content only.")
        parse_mode = "Markdown" if outbound.markdown else None
        reply_to_message_id = _optional_str(outbound.action_payload.get("reply_to_message_id"))
        last_result: Mapping[str, object] = {}
        for index, chunk in enumerate(_chunk_text(text)):
            chunk_reply_to = reply_to_message_id if index == 0 else None
            try:
                last_result = await self._client.send_text(
                    outbound.conversation_id,
                    chunk,
                    parse_mode=parse_mode,
                    message_thread_id=outbound.thread_id,
                    reply_to_message_id=chunk_reply_to,
                )
            except TelegramAPIError as exc:
                if parse_mode is None or not _is_parse_mode_error(exc):
                    raise
                last_result = await self._client.send_text(
                    outbound.conversation_id,
                    chunk,
                    parse_mode=None,
                    message_thread_id=outbound.thread_id,
                    reply_to_message_id=chunk_reply_to,
                )

        message_id = last_result.get("message_id")
        normalized_message_id = str(message_id).strip() if message_id is not None else None
        return {
            "provider": "telegram",
            "conversation_id": outbound.conversation_id,
            "message_id": normalized_message_id,
            "chunks": len(_chunk_text(text)),
        }

    async def bind_endpoint(self, binding: EndpointBinding) -> None:
        if binding.provider != "telegram":
            raise ValueError(f"Telegram provider cannot bind provider={binding.provider!r}")

    async def reply(self, msg: InboundMessage, text: str) -> None:
        action_payload: dict[str, object] = {"reply_to_message_id": msg.message_id} if msg.message_id else {}
        await self.send_message(
            OutboundMessage(
                provider="telegram",
                conversation_id=msg.chat_id,
                thread_id=msg.thread_id,
                text=text,
                action_payload=action_payload,
            )
        )

    async def send_text(self, chat_id: str, text: str, *, thread_id: str | None = None) -> None:
        await self.send_message(
            OutboundMessage(
                provider="telegram",
                conversation_id=chat_id,
                thread_id=thread_id,
                text=text,
            )
        )

    async def send_card_message(self, chat_id: str, card: Mapping[str, object]) -> None:
        card_text = json.dumps(dict(card), sort_keys=True)
        await self.send_text(chat_id, f"Interactive payload:\n{card_text}")

    async def add_reaction(self, message_id: str, emoji_type: str = "Typing") -> str | None:
        return None

    async def remove_reaction(self, message_id: str, reaction_id: str) -> None:
        return None


def mount_telegram_webhook(
    app: FastAPI,
    *,
    pool,
    gateway_bot,
    auth,
    telegram: TelegramIMAdapter | None,
    session_factory,
    workspace: Path,
    rate_limiter=None,
    secret_token: str = "",
) -> None:
    """Mount the Telegram webhook endpoint onto the shared gateway app."""
    @app.post("/webhook/telegram")
    async def telegram_webhook(request: Request) -> dict[str, bool]:
        if telegram is None:
            raise HTTPException(status_code=503, detail="Telegram provider is not configured.")

        expected_secret = secret_token.strip()
        if expected_secret:
            actual_secret = request.headers.get("x-telegram-bot-api-secret-token", "").strip()
            if actual_secret != expected_secret:
                raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret.")

        try:
            payload = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON") from exc

        try:
            msg = await telegram.parse_inbound(payload)
        except ValueError as exc:
            logger.info("telegram.webhook_ignored", error=str(exc))
            return {"ok": True}

        from hive.gateway.router import route_message

        await route_message(
            msg=msg,
            pool=pool,
            gateway_bot=gateway_bot,
            auth=auth,
            feishu=telegram,
            session_factory=session_factory,
            workspace=workspace,
            rate_limiter=rate_limiter,
        )
        return {"ok": True}


assert issubclass(TelegramIMAdapter, ChannelProvider)
