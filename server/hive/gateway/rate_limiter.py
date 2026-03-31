"""Sliding-window rate limiter for Gateway bot messages and Dashboard API.

Components:
- SlidingWindowLimiter: generic per-key limiter (unchanged).
- RateLimitPolicy / RateLimitConfig: per-project rate limit settings.
- RateLimitBackend (ABC): pluggable backend for request + token budgets.
- InMemoryRateLimitBackend: default implementation wrapping SlidingWindowLimiter.
- GatewayRateLimiter: bot-message wrapper (per-user + per-group).
- ApiRateLimitMiddleware: ASGI middleware for Dashboard HTTP endpoints.
"""

from __future__ import annotations

import abc
import json
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field

import structlog
from starlette.types import ASGIApp, Receive, Scope, Send

from hive.gateway.middleware import decode_session_token

logger = structlog.get_logger("hive.gateway.rate_limiter")


# ---------------------------------------------------------------------------
# Low-level limiter (unchanged from original)
# ---------------------------------------------------------------------------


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
        """Seconds until the oldest entry in the window expires (>= 0)."""
        bucket = self._buckets.get(key)
        if not bucket:
            return 0
        now = time.monotonic()
        return max(0, int(self._window - (now - bucket[0])) + 1)


# ---------------------------------------------------------------------------
# Policy + Config dataclasses
# ---------------------------------------------------------------------------


@dataclass
class RateLimitPolicy:
    """Rate limit policy for a single scope (default or per-model)."""

    requests_per_minute: int = 60
    tokens_per_hour: int | None = None


@dataclass
class RateLimitConfig:
    """Per-project rate limit configuration."""

    default: RateLimitPolicy = field(default_factory=RateLimitPolicy)
    per_model: dict[str, RateLimitPolicy] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> RateLimitConfig:
        """Create from a plain dict (e.g. loaded from config.yaml)."""
        default_data = data.get("default", {})
        default_policy = RateLimitPolicy(
            requests_per_minute=default_data.get("requests_per_minute", 60),
            tokens_per_hour=default_data.get("tokens_per_hour"),
        )
        per_model: dict[str, RateLimitPolicy] = {}
        for model_name, model_data in data.get("per_model", {}).items():
            per_model[model_name] = RateLimitPolicy(
                requests_per_minute=model_data.get("requests_per_minute", default_policy.requests_per_minute),
                tokens_per_hour=model_data.get("tokens_per_hour", default_policy.tokens_per_hour),
            )
        return cls(default=default_policy, per_model=per_model)

    def policy_for(self, model: str) -> RateLimitPolicy:
        """Return the policy for *model*, falling back to the default."""
        return self.per_model.get(model, self.default)


# ---------------------------------------------------------------------------
# Pluggable backend ABC
# ---------------------------------------------------------------------------


class RateLimitBackend(abc.ABC):
    """Abstract backend for rate limiting.

    Implementations must be safe for concurrent use within the same process.
    """

    @abc.abstractmethod
    def check_request(self, key: str, policy: RateLimitPolicy) -> bool:
        """Return True if a new request is within the RPM limit."""

    @abc.abstractmethod
    def check_tokens(self, key: str, policy: RateLimitPolicy) -> bool:
        """Return True if the token budget has capacity (or is unlimited)."""

    @abc.abstractmethod
    def record_tokens(self, key: str, tokens: int) -> None:
        """Record *tokens* consumed against the hourly budget for *key*."""

    @abc.abstractmethod
    def retry_after(self, key: str) -> int:
        """Seconds to wait before the earliest window slot opens."""

    @abc.abstractmethod
    def reset(self, key: str) -> None:
        """Clear all tracked state for *key*."""


# ---------------------------------------------------------------------------
# In-memory implementation
# ---------------------------------------------------------------------------


class InMemoryRateLimitBackend(RateLimitBackend):
    """In-memory backend using SlidingWindowLimiter for both RPM and token budgets."""

    def __init__(self) -> None:
        # Keyed by (key, "rpm") → SlidingWindowLimiter
        self._rpm_limiters: dict[str, SlidingWindowLimiter] = {}
        # Token tracking: key → deque of (monotonic_time, token_count) within 1h window
        self._token_buckets: dict[str, deque[tuple[float, int]]] = defaultdict(deque)

    def _get_rpm_limiter(self, key: str, policy: RateLimitPolicy) -> SlidingWindowLimiter:
        rpm_key = f"{key}:rpm"
        limiter = self._rpm_limiters.get(rpm_key)
        if limiter is None or limiter._limit != policy.requests_per_minute:
            limiter = SlidingWindowLimiter(policy.requests_per_minute, 60)
            self._rpm_limiters[rpm_key] = limiter
        return limiter

    def check_request(self, key: str, policy: RateLimitPolicy) -> bool:
        limiter = self._get_rpm_limiter(key, policy)
        return limiter.is_allowed(key)

    def check_tokens(self, key: str, policy: RateLimitPolicy) -> bool:
        if policy.tokens_per_hour is None:
            return True
        now = time.monotonic()
        bucket = self._token_buckets[key]
        cutoff = now - 3600
        while bucket and bucket[0][0] < cutoff:
            bucket.popleft()
        total = sum(t for _, t in bucket)
        return total < policy.tokens_per_hour

    def record_tokens(self, key: str, tokens: int) -> None:
        now = time.monotonic()
        self._token_buckets[key].append((now, tokens))

    def retry_after(self, key: str) -> int:
        rpm_key = f"{key}:rpm"
        limiter = self._rpm_limiters.get(rpm_key)
        if limiter is None:
            return 0
        return limiter.retry_after(key)

    def reset(self, key: str) -> None:
        rpm_key = f"{key}:rpm"
        self._rpm_limiters.pop(rpm_key, None)
        self._token_buckets.pop(key, None)


# ---------------------------------------------------------------------------
# GatewayRateLimiter (backward-compatible wrapper for bot messages)
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# ASGI middleware (backward-compatible)
# ---------------------------------------------------------------------------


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
