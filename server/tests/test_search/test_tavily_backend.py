"""Tests for the Tavily-backed live-search adapter."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from hive.search.backends.tavily import TavilySearchBackend
from hive.search.errors import LiveSearchAuthMissingError, LiveSearchQuotaExhaustedError, LiveSearchTimeoutError
from hive.search.types import LiveSearchRequest


class _FakeResponse:
    def __init__(self, *, status_code: int, payload: dict[str, object]) -> None:
        self.status_code = status_code
        self._payload = payload
        self.request = httpx.Request("POST", "https://api.tavily.com/search")

    def json(self) -> dict[str, object]:
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("boom", request=self.request, response=self)


class _FakeAsyncClient:
    def __init__(self, *, response: _FakeResponse | None = None, error: Exception | None = None, **kwargs) -> None:
        del kwargs
        self._response = response
        self._error = error

    async def __aenter__(self) -> _FakeAsyncClient:
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None

    async def post(self, url: str, json: dict[str, object]) -> _FakeResponse:
        assert url == "https://api.tavily.com/search"
        assert json["query"] == "openhive latest"
        if self._error is not None:
            raise self._error
        assert self._response is not None
        return self._response


@pytest.mark.asyncio
async def test_tavily_backend_maps_search_results(monkeypatch: pytest.MonkeyPatch) -> None:
    long_snippet = "A" * 5005
    fake_response = _FakeResponse(
        status_code=200,
        payload={
            "request_id": "req-1",
            "results": [
                {
                    "title": "OpenHive Search",
                    "url": "https://example.com/openhive-search/",
                    "content": long_snippet,
                    "published_date": datetime(2024, 4, 1, tzinfo=UTC).isoformat(),
                }
            ],
        },
    )
    monkeypatch.setattr(
        "hive.search.backends.tavily.httpx.AsyncClient",
        lambda **kwargs: _FakeAsyncClient(response=fake_response, **kwargs),
    )
    backend = TavilySearchBackend(api_key="test-key")

    response = await backend.search(LiveSearchRequest(query="openhive latest"))

    assert response.provider == "tavily"
    assert response.request_id == "req-1"
    assert response.results[0].canonical_id == "https://example.com/openhive-search"
    assert len(response.results[0].snippet) == 4000
    assert response.results[0].published_at is not None


@pytest.mark.asyncio
async def test_tavily_backend_raises_auth_missing_without_key() -> None:
    backend = TavilySearchBackend(api_key="")

    with pytest.raises(LiveSearchAuthMissingError):
        await backend.search(LiveSearchRequest(query="openhive latest"))


@pytest.mark.asyncio
async def test_tavily_backend_maps_quota_error(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_response = _FakeResponse(status_code=429, payload={})
    monkeypatch.setattr(
        "hive.search.backends.tavily.httpx.AsyncClient",
        lambda **kwargs: _FakeAsyncClient(response=fake_response, **kwargs),
    )
    backend = TavilySearchBackend(api_key="test-key")

    with pytest.raises(LiveSearchQuotaExhaustedError):
        await backend.search(LiveSearchRequest(query="openhive latest"))


@pytest.mark.asyncio
async def test_tavily_backend_maps_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "hive.search.backends.tavily.httpx.AsyncClient",
        lambda **kwargs: _FakeAsyncClient(error=httpx.ReadTimeout("slow"), **kwargs),
    )
    backend = TavilySearchBackend(api_key="test-key")

    with pytest.raises(LiveSearchTimeoutError):
        await backend.search(LiveSearchRequest(query="openhive latest"))
