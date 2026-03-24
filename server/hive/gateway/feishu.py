"""Feishu (Lark) webhook verification and message parsing.

Security: all incoming webhook requests MUST pass HMAC-SHA256 signature verification
before any further processing.  Unverified requests raise ``AuthorizationError``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass

import httpx
import structlog

from hive.errors import AuthorizationError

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


class FeishuWebhook:
    """Webhook verifier and message parser for the Feishu Event Subscription API."""

    def __init__(self, verification_token: str, app_id: str, app_secret: str):
        self._token = verification_token
        self._app_id = app_id
        self._app_secret = app_secret

    def verify_signature(
        self, timestamp: str, nonce: str, body: bytes, signature: str
    ) -> None:
        """Verify the ``X-Lark-Signature`` header on an incoming webhook request.

        Raises:
            AuthorizationError: if the signature is invalid or the timestamp is stale.
        """
        # Reject requests older than 5 minutes
        try:
            ts = int(timestamp)
        except ValueError as exc:
            raise AuthorizationError("Invalid Feishu timestamp") from exc

        if abs(time.time() - ts) > 300:
            raise AuthorizationError("Feishu webhook timestamp expired")

        expected = hmac.new(
            key=self._app_secret.encode(),
            msg=f"{timestamp}{nonce}".encode() + body,
            digestmod=hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(expected, signature):
            raise AuthorizationError("Feishu webhook signature mismatch")

    def handle_challenge(self, payload: dict) -> dict | None:
        """If this is a URL-verification challenge, return the echo response; otherwise None."""
        if payload.get("type") == "url_verification":
            return {"challenge": payload["challenge"]}
        return None

    def parse_message(self, payload: dict) -> FeishuMessage | None:
        """Extract a ``FeishuMessage`` from a Feishu event callback payload.

        Returns None for event types that don't carry a user message.
        """
        event = payload.get("event", {})
        if event.get("type") != "message":
            return None

        message = event.get("message", {})
        sender = event.get("sender", {})

        # Parse message content (Feishu sends content as JSON string)
        try:
            content = json.loads(message.get("content", "{}"))
            text = content.get("text", "").strip()
        except (json.JSONDecodeError, AttributeError):
            text = ""

        if not text:
            return None

        chat_type = message.get("chat_type", "")
        is_private = chat_type == "p2p"

        return FeishuMessage(
            message_id=message.get("message_id", ""),
            chat_id=message.get("chat_id", ""),
            sender_id=sender.get("sender_id", {}).get("user_id", ""),
            sender_name=sender.get("sender_id", {}).get("user_id", ""),
            text=text,
            is_private=is_private,
            raw=payload,
        )


class FeishuClient:
    """Async Feishu messaging client.

    Used by Gateway Bot and Scout tools to send replies and notifications.
    """

    BASE_URL = "https://open.feishu.cn/open-apis"

    def __init__(self, app_id: str, app_secret: str):
        self._app_id = app_id
        self._app_secret = app_secret
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0

    async def _get_access_token(self) -> str:
        """Obtain (or refresh) the tenant access token."""
        if self._access_token and time.time() < self._token_expires_at - 60:
            return self._access_token

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.BASE_URL}/auth/v3/tenant_access_token/internal",
                json={"app_id": self._app_id, "app_secret": self._app_secret},
            )
            resp.raise_for_status()
            data = resp.json()
            self._access_token = data["tenant_access_token"]
            self._token_expires_at = time.time() + data.get("expire", 7200)

        return self._access_token  # type: ignore[return-value]

    async def reply(self, msg: FeishuMessage, text: str) -> None:
        """Send a text reply to the same chat as *msg*."""
        await self.send_text(msg.chat_id, text)

    async def send_text(self, chat_id: str, text: str) -> None:
        """Send a plain-text message to *chat_id*."""
        token = await self._get_access_token()
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.BASE_URL}/im/v1/messages",
                params={"receive_id_type": "chat_id"},
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "receive_id": chat_id,
                    "msg_type": "text",
                    "content": json.dumps({"text": text}),
                },
            )
            if resp.status_code != 200 or resp.json().get("code", 0) != 0:
                logger.error(
                    "feishu.send_failed",
                    chat_id=chat_id,
                    status=resp.status_code,
                    body=resp.text[:200],
                )

    async def send_card_message(self, chat_id: str, card: dict) -> None:
        """Send an interactive card message to *chat_id*.

        *card* is a Feishu card dict built by feishu_cards.py helpers.
        """
        token = await self._get_access_token()
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.BASE_URL}/im/v1/messages",
                params={"receive_id_type": "chat_id"},
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "receive_id": chat_id,
                    "msg_type": "interactive",
                    "content": json.dumps(card),
                },
            )
            if resp.status_code != 200 or resp.json().get("code", 0) != 0:
                logger.error(
                    "feishu.send_card_failed",
                    chat_id=chat_id,
                    status=resp.status_code,
                    body=resp.text[:200],
                )
