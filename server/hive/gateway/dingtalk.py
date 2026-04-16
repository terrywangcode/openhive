"""DingTalk provider adapter and Stream Mode message parsing helpers."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Mapping
from pathlib import Path

import httpx
import structlog

from hive.channels import ChannelProvider, ConversationKind, EndpointBinding, InboundMessage, OutboundMessage

logger = structlog.get_logger("hive.gateway.dingtalk")


def _optional_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None


def _normalize_required_id(value: object, field_name: str) -> str:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"DingTalk payload is missing {field_name}.")
    if isinstance(value, int | str):
        normalized = str(value).strip()
        if normalized:
            return normalized
    raise ValueError(f"DingTalk payload is missing {field_name}.")


def _coerce_mapping(value: object) -> Mapping[str, object]:
    if isinstance(value, Mapping):
        return value
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        as_dict = to_dict()
        if isinstance(as_dict, Mapping):
            return as_dict
    raise ValueError("Expected a mapping payload.")


def _coerce_nested_mapping(value: object) -> Mapping[str, object] | None:
    if isinstance(value, Mapping):
        return value
    return None


def _coerce_text_payload(value: object) -> Mapping[str, object] | None:
    if isinstance(value, Mapping):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            decoded = json.loads(stripped)
        except json.JSONDecodeError:
            return {"content": stripped}
        if isinstance(decoded, Mapping):
            return decoded
    return None


def _extract_text_from_rich_items(value: object) -> str | None:
    if not isinstance(value, list):
        return None

    text_parts: list[str] = []
    for item in value:
        if not isinstance(item, Mapping):
            continue
        item_text = _optional_str(item.get("text")) or _optional_str(item.get("content"))
        if item_text is not None:
            text_parts.append(item_text)

    if not text_parts:
        return None
    return "\n".join(text_parts)


def _extract_dingtalk_text(payload: Mapping[str, object]) -> str | None:
    top_level_text = _coerce_text_payload(payload.get("text"))
    content_payload = _coerce_text_payload(payload.get("content"))

    text = None
    if top_level_text is not None:
        text = _optional_str(top_level_text.get("content")) or _optional_str(top_level_text.get("text"))
    if text is not None:
        return text

    if content_payload is not None:
        text = _optional_str(content_payload.get("text")) or _optional_str(content_payload.get("content"))
        if text is not None:
            return text

        rich_text = _extract_text_from_rich_items(
            content_payload.get("richText") or content_payload.get("rich_text")
        )
        if rich_text is not None:
            return rich_text

    rich_text = _extract_text_from_rich_items(payload.get("richText") or payload.get("rich_text"))
    if rich_text is not None:
        return rich_text

    return _optional_str(payload.get("text")) or _optional_str(payload.get("content"))


def _normalize_expiry_timestamp(value: object) -> float | None:
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        if stripped.isdigit():
            value = int(stripped)
        else:
            return None

    if isinstance(value, int | float):
        numeric = float(value)
        # DingTalk typically returns millisecond unix timestamps here.
        if numeric > 10_000_000_000:
            numeric /= 1000.0
        if numeric > 0:
            return numeric
    return None


def _conversation_kind(raw_value: object) -> ConversationKind:
    normalized = str(raw_value).strip().lower()
    if normalized in {"1", "single", "singlechat", "private", "direct"}:
        return ConversationKind.DIRECT
    if normalized in {"2", "group", "groupchat"}:
        return ConversationKind.GROUP
    return ConversationKind.GROUP


def _raw_sender_payload(payload: Mapping[str, object]) -> Mapping[str, object] | None:
    return _coerce_nested_mapping(payload.get("sender")) or _coerce_nested_mapping(payload.get("senderInfo"))


def parse_dingtalk_inbound_payload(
    raw_payload: Mapping[str, object],
    *,
    provider_app_id: str | None = None,
) -> InboundMessage:
    """Parse one DingTalk callback payload into the normalized channel shape."""
    payload = _coerce_mapping(raw_payload)
    sender_payload = _raw_sender_payload(payload)

    message_id = _normalize_required_id(payload.get("msgId") or payload.get("message_id"), "msgId")
    conversation_id = _normalize_required_id(
        payload.get("conversationId") or payload.get("conversation_id"),
        "conversationId",
    )
    conversation_kind = _conversation_kind(payload.get("conversationType") or payload.get("conversation_type") or "2")

    sender_id_value = (
        payload.get("senderStaffId")
        or payload.get("sender_staff_id")
        or payload.get("senderId")
        or payload.get("sender_id")
    )
    if sender_id_value is None and sender_payload is not None:
        sender_id_value = (
            sender_payload.get("staffId")
            or sender_payload.get("staff_id")
            or sender_payload.get("senderId")
            or sender_payload.get("sender_id")
            or sender_payload.get("id")
        )
    sender_id = _normalize_required_id(sender_id_value, "senderId")

    sender_display_name = (
        _optional_str(payload.get("senderNick"))
        or _optional_str(payload.get("sender_nick"))
        or (_optional_str(sender_payload.get("nick")) if sender_payload is not None else None)
        or (_optional_str(sender_payload.get("name")) if sender_payload is not None else None)
        or sender_id
    )

    text = _extract_dingtalk_text(payload)
    if text is None:
        raise ValueError("DingTalk payload does not contain usable text.")

    session_webhook = _optional_str(payload.get("sessionWebhook") or payload.get("session_webhook"))
    session_webhook_expired_time = _normalize_expiry_timestamp(
        payload.get("sessionWebhookExpiredTime") or payload.get("session_webhook_expired_time")
    )
    mentions_bot = bool(payload.get("isInAtList") or payload.get("is_in_at_list"))
    raw_copy = dict(payload)
    if session_webhook is not None:
        raw_copy["session_webhook"] = session_webhook
    if session_webhook_expired_time is not None:
        raw_copy["session_webhook_expired_time"] = session_webhook_expired_time
    raw_copy["mentions_bot"] = mentions_bot

    resolved_provider_app_id = provider_app_id or _optional_str(payload.get("robotCode") or payload.get("robot_code"))
    return InboundMessage(
        provider="dingtalk",
        conversation_kind=conversation_kind,
        conversation_id=conversation_id,
        message_id=message_id,
        sender_id=sender_id,
        sender_display_name=sender_display_name,
        text=text,
        provider_app_id=resolved_provider_app_id,
        raw_payload=raw_copy,
    )


class DingTalkWebhookCache:
    """Short-lived conversation -> sessionWebhook cache with optional disk persistence."""

    def __init__(
        self,
        *,
        ttl_seconds: int = 900,
        storage_path: Path | None = None,
    ) -> None:
        self._ttl_seconds = ttl_seconds
        self._storage_path = storage_path
        self._entries: dict[str, dict[str, object]] = {}
        self._lock = threading.Lock()
        self._loaded = False

    def remember(
        self,
        conversation_id: str,
        session_webhook: str,
        *,
        expires_at: float | None = None,
    ) -> None:
        normalized_conversation = conversation_id.strip()
        normalized_webhook = session_webhook.strip()
        if not normalized_conversation or not normalized_webhook:
            return

        effective_expiry = expires_at or (time.time() + self._ttl_seconds)
        with self._lock:
            self._load_if_needed()
            self._entries[normalized_conversation] = {
                "session_webhook": normalized_webhook,
                "expires_at": effective_expiry,
            }
            self._prune_locked()
            self._save_locked()

    def get(self, conversation_id: str) -> str | None:
        normalized_conversation = conversation_id.strip()
        if not normalized_conversation:
            return None

        with self._lock:
            self._load_if_needed()
            self._prune_locked()
            entry = self._entries.get(normalized_conversation)
            if not isinstance(entry, dict):
                return None
            webhook = _optional_str(entry.get("session_webhook"))
            return webhook

    def _load_if_needed(self) -> None:
        if self._loaded or self._storage_path is None:
            self._loaded = True
            return

        self._loaded = True
        if not self._storage_path.exists():
            return
        try:
            raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            logger.warning("dingtalk.cache_load_failed", path=str(self._storage_path))
            return

        if not isinstance(raw, dict):
            return

        for conversation_id, entry in raw.items():
            if not isinstance(entry, dict):
                continue
            webhook = _optional_str(entry.get("session_webhook"))
            expires_at = _normalize_expiry_timestamp(entry.get("expires_at"))
            if webhook is None or expires_at is None:
                continue
            self._entries[str(conversation_id).strip()] = {
                "session_webhook": webhook,
                "expires_at": expires_at,
            }

    def _prune_locked(self) -> None:
        now = time.time()
        expired = [
            conversation_id
            for conversation_id, entry in self._entries.items()
            if (
                (expires_at := _normalize_expiry_timestamp(entry.get("expires_at"))) is None
                or expires_at <= now
            )
        ]
        for conversation_id in expired:
            self._entries.pop(conversation_id, None)

    def _save_locked(self) -> None:
        if self._storage_path is None:
            return
        serializable = {
            conversation_id: entry
            for conversation_id, entry in self._entries.items()
            if _optional_str(entry.get("session_webhook")) is not None
        }
        try:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            self._storage_path.write_text(
                json.dumps(serializable, indent=2, sort_keys=True),
                encoding="utf-8",
            )
        except OSError:
            logger.warning("dingtalk.cache_save_failed", path=str(self._storage_path))


class DingTalkClient:
    """Minimal outbound DingTalk client for posting replies to sessionWebhook URLs."""

    async def post_session_webhook(
        self,
        session_webhook: str,
        payload: Mapping[str, object],
    ) -> Mapping[str, object]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                session_webhook,
                json=dict(payload),
                headers={"Content-Type": "application/json; charset=utf-8"},
            )

        try:
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise RuntimeError("DingTalk sessionWebhook request failed.") from exc

        data = response.json()
        if not isinstance(data, Mapping):
            raise RuntimeError("DingTalk sessionWebhook returned a non-JSON payload.")
        errcode = data.get("errcode", 0)
        if errcode not in (0, "0", None):
            errmsg = _optional_str(data.get("errmsg")) or "Unknown DingTalk error."
            raise RuntimeError(f"DingTalk sessionWebhook returned errcode={errcode}: {errmsg}")
        return data

    async def send_text(
        self,
        session_webhook: str,
        text: str,
    ) -> Mapping[str, object]:
        return await self.post_session_webhook(
            session_webhook,
            {
                "msgtype": "text",
                "text": {"content": text},
            },
        )


class DingTalkIMAdapter:
    """DingTalk-backed implementation of the gateway IM adapter boundary."""

    def __init__(
        self,
        client: DingTalkClient,
        *,
        provider_app_id: str | None = None,
        webhook_cache: DingTalkWebhookCache | None = None,
    ) -> None:
        self._client = client
        self._provider_app_id = provider_app_id
        self._webhook_cache = webhook_cache or DingTalkWebhookCache()

    @classmethod
    def from_credentials(
        cls,
        *,
        client_id: str,
        client_secret: str,
        webhook_cache_ttl_seconds: int = 900,
        webhook_cache_path: Path | None = None,
    ) -> DingTalkIMAdapter:
        normalized_client_id = client_id.strip()
        normalized_client_secret = client_secret.strip()
        if not normalized_client_id or not normalized_client_secret:
            raise ValueError("DingTalk client credentials must not be empty.")

        # The stream client owns inbound auth; outbound replies use sessionWebhook.
        return cls(
            DingTalkClient(),
            provider_app_id=normalized_client_id,
            webhook_cache=DingTalkWebhookCache(
                ttl_seconds=webhook_cache_ttl_seconds,
                storage_path=webhook_cache_path,
            ),
        )

    async def parse_inbound(self, raw_payload: Mapping[str, object] | object) -> InboundMessage:
        payload = _coerce_mapping(raw_payload)
        message = parse_dingtalk_inbound_payload(payload, provider_app_id=self._provider_app_id)
        self.remember_session_webhook(message)
        return message

    def remember_session_webhook(self, msg: InboundMessage) -> None:
        raw_payload = msg.raw_payload
        if not isinstance(raw_payload, Mapping):
            return
        session_webhook = _optional_str(raw_payload.get("session_webhook"))
        if session_webhook is None:
            return
        expires_at = _normalize_expiry_timestamp(raw_payload.get("session_webhook_expired_time"))
        self._webhook_cache.remember(
            msg.conversation_id,
            session_webhook,
            expires_at=expires_at,
        )

    def _session_webhook_from_message(self, msg: InboundMessage) -> str | None:
        raw_payload = msg.raw_payload
        if isinstance(raw_payload, Mapping):
            session_webhook = _optional_str(raw_payload.get("session_webhook"))
            if session_webhook is not None:
                return session_webhook
        return self._webhook_cache.get(msg.conversation_id)

    async def send_message(self, outbound: OutboundMessage) -> Mapping[str, object]:
        if outbound.provider != "dingtalk":
            raise ValueError(f"DingTalk provider cannot send outbound provider={outbound.provider!r}")
        text = outbound.text or outbound.markdown
        if text is None:
            raise ValueError("DingTalk provider currently supports text or markdown outbound content only.")

        action_payload: Mapping[str, object] = outbound.action_payload
        session_webhook = _optional_str(action_payload.get("session_webhook"))
        if session_webhook is None:
            session_webhook = self._webhook_cache.get(outbound.conversation_id)
        if session_webhook is None:
            raise RuntimeError(
                f"No DingTalk session webhook is cached for conversation {outbound.conversation_id!r}."
            )

        await self._client.send_text(session_webhook, text)
        return {
            "provider": "dingtalk",
            "conversation_id": outbound.conversation_id,
        }

    async def bind_endpoint(self, binding: EndpointBinding) -> None:
        if binding.provider != "dingtalk":
            raise ValueError(f"DingTalk provider cannot bind provider={binding.provider!r}")

    async def reply(self, msg: InboundMessage, text: str) -> None:
        self.remember_session_webhook(msg)
        session_webhook = self._session_webhook_from_message(msg)
        if session_webhook is None:
            raise RuntimeError(f"No DingTalk session webhook is available for conversation {msg.conversation_id!r}.")
        await self._client.send_text(session_webhook, text)

    async def send_text(self, chat_id: str, text: str, *, thread_id: str | None = None) -> None:
        del thread_id
        await self.send_message(
            OutboundMessage(
                provider="dingtalk",
                conversation_id=chat_id,
                text=text,
            )
        )

    async def send_card_message(self, chat_id: str, card: Mapping[str, object]) -> None:
        raise NotImplementedError("DingTalk card messages are not implemented in the text-first provider.")

    async def add_reaction(self, message_id: str, emoji_type: str = "Typing") -> str | None:
        return None

    async def remove_reaction(self, message_id: str, reaction_id: str) -> None:
        return None


assert issubclass(DingTalkIMAdapter, ChannelProvider)
