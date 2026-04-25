"""Tests for the governed browser service session lifecycle and policy checks."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from hive.browser.errors import BrowserOriginNotAllowedError, BrowserSessionNotFoundError
from hive.browser.service import BrowserService
from hive.browser.types import (
    BrowserCloseSessionRequest,
    BrowserCloseSessionResult,
    BrowserInteractRequest,
    BrowserInteractResult,
    BrowserNavigateRequest,
    BrowserNavigateResult,
    BrowserOpenSessionRequest,
    BrowserOpenSessionResult,
    BrowserSnapshotPayload,
    BrowserSnapshotRequest,
    BrowserSnapshotResult,
    BrowserWaitForRequest,
    BrowserWaitForResult,
)


@dataclass
class _FakeBrowserBackend:
    closed_session_ids: list[str]

    async def open_session(self, *, session_id: str, start_url: str) -> BrowserOpenSessionResult:
        return BrowserOpenSessionResult(
            session_id=session_id,
            current_url=start_url,
            page_title="Fixture start",
            origin="http://127.0.0.1:8765",
        )

    async def navigate(self, request: BrowserNavigateRequest) -> BrowserNavigateResult:
        return BrowserNavigateResult(
            session_id=request.session_id,
            current_url=request.url,
            page_title="Next page",
            navigation_status="completed",
        )

    async def wait_for(self, request: BrowserWaitForRequest) -> BrowserWaitForResult:
        return BrowserWaitForResult(
            session_id=request.session_id,
            current_url="http://127.0.0.1:8765/review.html",
            page_title="Review",
            wait_status="completed",
        )

    async def snapshot(self, request: BrowserSnapshotRequest) -> BrowserSnapshotResult:
        return BrowserSnapshotResult(
            session_id=request.session_id,
            current_url="http://127.0.0.1:8765/index.html",
            page_title="Fixture start",
            snapshot=BrowserSnapshotPayload(snapshot_id="snap-1", visible_text="Review token", elements=()),
        )

    async def interact(self, request: BrowserInteractRequest) -> BrowserInteractResult:
        return BrowserInteractResult(
            session_id=request.session_id,
            current_url="http://127.0.0.1:8765/review.html",
            page_title="Review",
            interaction_status="completed",
            result_summary="click completed",
        )

    async def close_session(self, request: BrowserCloseSessionRequest) -> BrowserCloseSessionResult:
        self.closed_session_ids.append(request.session_id)
        return BrowserCloseSessionResult(session_id=request.session_id, closed=True)


@pytest.mark.asyncio
async def test_browser_service_tracks_session_and_fixture_origin() -> None:
    backend = _FakeBrowserBackend(closed_session_ids=[])
    service = BrowserService(backend=backend, session_ttl_sec=60.0)

    opened = await service.open_session(BrowserOpenSessionRequest(fixture_id="benchmark-browser-review"))
    snapshot = await service.snapshot(BrowserSnapshotRequest(session_id=opened.session_id))

    assert opened.origin == "http://127.0.0.1:8765"
    assert snapshot.snapshot.snapshot_id == "snap-1"
    assert opened.session_id in service._sessions  # noqa: SLF001


@pytest.mark.asyncio
async def test_browser_service_blocks_navigation_to_disallowed_origin() -> None:
    backend = _FakeBrowserBackend(closed_session_ids=[])
    service = BrowserService(backend=backend, session_ttl_sec=60.0)
    opened = await service.open_session(BrowserOpenSessionRequest(start_url="http://127.0.0.1:8765/index.html"))

    with pytest.raises(BrowserOriginNotAllowedError):
        await service.navigate(BrowserNavigateRequest(session_id=opened.session_id, url="https://example.com"))


@pytest.mark.asyncio
async def test_browser_service_expires_idle_sessions() -> None:
    backend = _FakeBrowserBackend(closed_session_ids=[])
    now = 100.0

    def _clock() -> float:
        return now

    service = BrowserService(backend=backend, session_ttl_sec=5.0, monotonic_clock=_clock)
    opened = await service.open_session(BrowserOpenSessionRequest(start_url="http://127.0.0.1:8765/index.html"))

    now = 106.0
    expired = await service.sweep_expired_sessions()

    assert expired == (opened.session_id,)
    assert backend.closed_session_ids == [opened.session_id]
    with pytest.raises(BrowserSessionNotFoundError):
        await service.snapshot(BrowserSnapshotRequest(session_id=opened.session_id))


@pytest.mark.asyncio
async def test_browser_service_closes_known_session() -> None:
    backend = _FakeBrowserBackend(closed_session_ids=[])
    service = BrowserService(backend=backend, session_ttl_sec=60.0)
    opened = await service.open_session(BrowserOpenSessionRequest(start_url="http://127.0.0.1:8765/index.html"))

    result = await service.close_session(BrowserCloseSessionRequest(session_id=opened.session_id))

    assert result.closed is True
    assert backend.closed_session_ids == [opened.session_id]
