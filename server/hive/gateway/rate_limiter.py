"""Sliding-window rate limiter for Gateway bot messages and Dashboard API.

Two components:
- SlidingWindowLimiter: generic per-key limiter.
- GatewayRateLimiter: bot-message wrapper (per-user + per-group).
- ApiRateLimitMiddleware: ASGI middleware for Dashboard HTTP endpoints.
"""

from __future__ import annotations

import json
import time
from collections import defaultdict, deque

import structlog
from starlette.types import ASGIApp, Receive, Scope, Send

from hive.gateway.middleware import decode_session_token

logger = structlog.get_logger("hive.gateway.rate_limiter")


class SlidingWindowLimiter:
    """In-memory sliding-window rate limiter.

    Tracks request timestamps per key.  On each ``is_allowed`` call the window
    is cleaned of expired entries before the limit is checked.

    Args:
        limit: Maximum number of requests in ``window_seconds``.
        window_seconds: Length of the sliding window in seconds.
    """

    def __init__(self, limit: int, window_seconds: int) -> None:
        self._limit = limit
        self._window = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def is_allowed(self, key: str) -> bool:
        """Return True if the request is within the limit, False if rate-limited.

        Side-effect: appends the current timestamp to the bucket when allowed.
        """
        now = time.monotonic()
        bucket = self._buckets[key]
        cutoff = now - self._window

        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        if len(bucket) >= self._limit:
            return False

        bucket.append(now)
        return True

    def retry_after(self, key: str) -> int:
        """Seconds until the oldest entry in the window expires (≥ 0)."""
        bucket = self._buckets.get(key)
        if not bucket:
            return 0
        now = time.monotonic()
        return max(0, int(self._window - (now - bucket[0])) + 1)


class GatewayRateLimiter:
    """Rate limiter for Feishu bot messages.

    Keeps two separate ``SlidingWindowLimiter`` instances — one for
    private messages (per sender_id) and one for group messages (per
    chat_id) — both with a 60-second sliding window.
    """

    def __init__(self, user_limit: int, group_limit: int, window_seconds: int = 60) -> None:
        self._user = SlidingWindowLimiter(user_limit, window_seconds)
        self._group = SlidingWindowLimiter(group_limit, window_seconds)

    def check_user(self, user_id: str) -> bool:
        """True if the sender is within the per-user message limit."""
        return self._user.is_allowed(user_id)

    def check_group(self, group_id: str) -> bool:
        """True if the group is within the per-group message limit."""
        return self._group.is_allowed(group_id)

    def user_retry_after(self, user_id: str) -> int:
        return self._user.retry_after(user_id)

    def group_retry_after(self, group_id: str) -> int:
        return self._group.retry_after(group_id)


class ApiRateLimitMiddleware:
    """ASGI middleware that rate-limits Dashboard API requests per authenticated user.

    Reads the ``SlidingWindowLimiter`` and session secret from ``app.state``
    (set during lifespan) so constructor needs no runtime dependencies.

    - Decodes the ``session_token`` cookie to identify the caller.
    - Falls back to remote IP for unauthenticated or invalid sessions.
    - Returns ``429 Too Many Requests`` with a ``Retry-After`` header.
    - Only applies to paths starting with ``/api/``.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        if not path.startswith("/api/"):
            await self._app(scope, receive, send)
            return

        # Read limiter and secret from app.state (set in lifespan)
        starlette_app = scope.get("app")
        limiter: SlidingWindowLimiter | None = getattr(
            getattr(starlette_app, "state", None), "api_limiter", None
        )
        secret: str | None = getattr(
            getattr(starlette_app, "state", None), "session_secret", None
        )

        if limiter is None:
            await self._app(scope, receive, send)
            return

        key = self._resolve_key(scope, secret or "")
        if limiter.is_allowed(key):
            await self._app(scope, receive, send)
            return

        retry_after = limiter.retry_after(key)
        logger.warning("rate_limiter.api_exceeded", key=key, path=path)
        await self._send_429(send, retry_after)

    @staticmethod
    def _resolve_key(scope: Scope, secret: str) -> str:
        """Return user_id from session cookie, or client IP as fallback."""
        headers = dict(scope.get("headers", []))
        cookie_header = headers.get(b"cookie", b"").decode("latin-1")
        for part in cookie_header.split(";"):
            name, _, value = part.strip().partition("=")
            if name.strip() == "session_token":
                data = decode_session_token(value.strip(), secret)
                if data:
                    return f"user:{data['uid']}"
                break

        client = scope.get("client")
        return f"ip:{client[0]}" if client else "ip:unknown"

    @staticmethod
    async def _send_429(send: Send, retry_after: int) -> None:
        body = json.dumps({"detail": "Too many requests. Please wait before retrying."}).encode()
        await send({
            "type": "http.response.start",
            "status": 429,
            "headers": [
                (b"content-type", b"application/json"),
                (b"retry-after", str(retry_after).encode()),
            ],
        })
        await send({"type": "http.response.body", "body": body})
