"""Scenario-agnostic governed browser service and session lifecycle."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlparse

from hive.browser.errors import (
    BrowserOriginNotAllowedError,
    BrowserRuntimeUnavailableError,
    BrowserSessionNotFoundError,
)
from hive.browser.playwright_backend import PlaywrightBrowserBackend
from hive.browser.types import (
    BrowserCloseSessionRequest,
    BrowserCloseSessionResult,
    BrowserInteractRequest,
    BrowserInteractResult,
    BrowserNavigateRequest,
    BrowserNavigateResult,
    BrowserOpenSessionRequest,
    BrowserOpenSessionResult,
    BrowserSnapshotRequest,
    BrowserSnapshotResult,
    BrowserWaitForRequest,
    BrowserWaitForResult,
)

_BROWSER_FIXTURE_ROUTES: dict[str, str] = {
    "benchmark-browser-review": "/index.html",
}
_DEFAULT_FIXTURE_BASE_URL = "http://127.0.0.1:8765"
_DEFAULT_SESSION_TTL_SEC = 300.0


class BrowserBackend(Protocol):
    """Backend protocol implemented by the Playwright subprocess adapter."""

    async def open_session(self, *, session_id: str, start_url: str) -> BrowserOpenSessionResult: ...

    async def navigate(self, request: BrowserNavigateRequest) -> BrowserNavigateResult: ...

    async def wait_for(self, request: BrowserWaitForRequest) -> BrowserWaitForResult: ...

    async def snapshot(self, request: BrowserSnapshotRequest) -> BrowserSnapshotResult: ...

    async def interact(self, request: BrowserInteractRequest) -> BrowserInteractResult: ...

    async def close_session(self, request: BrowserCloseSessionRequest) -> BrowserCloseSessionResult: ...


@dataclass(slots=True)
class _BrowserSessionState:
    allowed_origins: frozenset[str]
    last_touched_monotonic: float


class BrowserService:
    """Own browser policy checks, TTL cleanup, and backend routing."""

    def __init__(
        self,
        *,
        backend: BrowserBackend | None = None,
        fixture_base_url: str = _DEFAULT_FIXTURE_BASE_URL,
        session_ttl_sec: float = _DEFAULT_SESSION_TTL_SEC,
        monotonic_clock=time.monotonic,
    ) -> None:
        self._backend = backend or PlaywrightBrowserBackend()
        self._fixture_base_url = fixture_base_url.rstrip("/")
        self._session_ttl_sec = max(session_ttl_sec, 1.0)
        self._monotonic_clock = monotonic_clock
        self._sessions: dict[str, _BrowserSessionState] = {}

    async def open_session(self, request: BrowserOpenSessionRequest) -> BrowserOpenSessionResult:
        await self.sweep_expired_sessions()
        start_url = self._resolve_start_url(request)
        start_origin = _origin_from_url(start_url)
        allowed_origins = frozenset(request.allowed_origins or (start_origin,))
        if start_origin not in allowed_origins:
            raise BrowserOriginNotAllowedError(start_origin)

        session_id = uuid.uuid4().hex
        result = await self._backend.open_session(session_id=session_id, start_url=start_url)
        self._ensure_origin_allowed(allowed_origins=allowed_origins, url=result.current_url)
        self._sessions[session_id] = _BrowserSessionState(
            allowed_origins=allowed_origins,
            last_touched_monotonic=self._monotonic_clock(),
        )
        return result

    async def navigate(self, request: BrowserNavigateRequest) -> BrowserNavigateResult:
        session = await self._require_session(request.session_id)
        self._ensure_origin_allowed(allowed_origins=session.allowed_origins, url=request.url)
        result = await self._backend.navigate(request)
        self._ensure_origin_allowed(allowed_origins=session.allowed_origins, url=result.current_url)
        self._touch(request.session_id, session.allowed_origins)
        return result

    async def wait_for(self, request: BrowserWaitForRequest) -> BrowserWaitForResult:
        session = await self._require_session(request.session_id)
        result = await self._backend.wait_for(request)
        self._ensure_origin_allowed(allowed_origins=session.allowed_origins, url=result.current_url)
        self._touch(request.session_id, session.allowed_origins)
        return result

    async def snapshot(self, request: BrowserSnapshotRequest) -> BrowserSnapshotResult:
        session = await self._require_session(request.session_id)
        result = await self._backend.snapshot(request)
        self._ensure_origin_allowed(allowed_origins=session.allowed_origins, url=result.current_url)
        self._touch(request.session_id, session.allowed_origins)
        return result

    async def interact(self, request: BrowserInteractRequest) -> BrowserInteractResult:
        session = await self._require_session(request.session_id)
        result = await self._backend.interact(request)
        self._ensure_origin_allowed(allowed_origins=session.allowed_origins, url=result.current_url)
        self._touch(request.session_id, session.allowed_origins)
        return result

    async def close_session(self, request: BrowserCloseSessionRequest) -> BrowserCloseSessionResult:
        await self._require_session(request.session_id)
        result = await self._backend.close_session(request)
        self._sessions.pop(request.session_id, None)
        return result

    async def sweep_expired_sessions(self) -> tuple[str, ...]:
        now = self._monotonic_clock()
        expired_ids = [
            session_id
            for session_id, state in self._sessions.items()
            if now - state.last_touched_monotonic > self._session_ttl_sec
        ]
        for session_id in expired_ids:
            try:
                await self._backend.close_session(BrowserCloseSessionRequest(session_id=session_id))
            except Exception:
                pass
            self._sessions.pop(session_id, None)
        return tuple(expired_ids)

    async def _require_session(self, session_id: str) -> _BrowserSessionState:
        await self.sweep_expired_sessions()
        session = self._sessions.get(session_id)
        if session is None:
            raise BrowserSessionNotFoundError(session_id)
        return session

    def _resolve_start_url(self, request: BrowserOpenSessionRequest) -> str:
        if request.start_url:
            return request.start_url
        fixture_id = request.fixture_id or ""
        route = _BROWSER_FIXTURE_ROUTES.get(fixture_id)
        if route is None:
            raise BrowserRuntimeUnavailableError(f"Unknown browser fixture_id: {fixture_id}")
        return f"{self._fixture_base_url}{route}"

    def _touch(self, session_id: str, allowed_origins: frozenset[str]) -> None:
        self._sessions[session_id] = _BrowserSessionState(
            allowed_origins=allowed_origins,
            last_touched_monotonic=self._monotonic_clock(),
        )

    @staticmethod
    def _ensure_origin_allowed(*, allowed_origins: frozenset[str], url: str) -> None:
        origin = _origin_from_url(url)
        if origin not in allowed_origins:
            raise BrowserOriginNotAllowedError(origin)


_DEFAULT_BROWSER_SERVICE: BrowserService | None = None


def get_browser_service() -> BrowserService:
    """Return the process-local governed browser service singleton."""
    global _DEFAULT_BROWSER_SERVICE
    if _DEFAULT_BROWSER_SERVICE is None:
        _DEFAULT_BROWSER_SERVICE = BrowserService()
    return _DEFAULT_BROWSER_SERVICE


def reset_browser_service_for_tests() -> None:
    """Reset the cached browser service between tests that patch the backend."""
    global _DEFAULT_BROWSER_SERVICE
    _DEFAULT_BROWSER_SERVICE = None


def _origin_from_url(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        raise BrowserRuntimeUnavailableError(f"Browser URL must include scheme and host: {url}")
    return f"{parsed.scheme}://{parsed.netloc}"
