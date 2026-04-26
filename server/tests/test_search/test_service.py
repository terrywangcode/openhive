"""Tests for live-search backend selection and service-level guarantees."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.search.config import LiveSearchConfig, LiveSearchProvider
from hive.search.errors import LiveSearchAuthMissingError
from hive.search.service import LiveSearchService
from hive.search.types import LiveSearchRequest, LiveSearchResponse, LiveSearchResult


@pytest.mark.asyncio
async def test_service_uses_injected_backend_and_reranks_results() -> None:
    backend = MagicMock()
    backend.search = AsyncMock(
        return_value=LiveSearchResponse(
            provider="fixture",
            query="stale",
            retrieved_at=datetime(2024, 1, 1, tzinfo=UTC),
            request_id="fixture-1",
            results=(
                LiveSearchResult(
                    rank=9,
                    title="First",
                    url="https://example.com/a",
                    canonical_id="https://example.com/a",
                    snippet="A",
                    domain="example.com",
                ),
                LiveSearchResult(
                    rank=10,
                    title="Second",
                    url="https://example.com/b",
                    canonical_id="https://example.com/b",
                    snippet="B",
                    domain="example.com",
                ),
            ),
        )
    )
    service = LiveSearchService(backend=backend)

    response = await service.search(LiveSearchRequest(query="openhive live search", max_results=1))

    assert response.query == "openhive live search"
    assert len(response.results) == 1
    assert response.results[0].rank == 1
    backend.search.assert_awaited_once()


@pytest.mark.asyncio
async def test_service_builds_fixture_backend_from_config() -> None:
    service = LiveSearchService(
        config=LiveSearchConfig(provider=LiveSearchProvider.FIXTURE, tavily_api_key="")
    )

    with pytest.raises(Exception) as exc_info:
        await service.search(LiveSearchRequest(query="missing query"))

    assert "no results" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_service_requires_tavily_key_for_default_provider() -> None:
    service = LiveSearchService(
        config=LiveSearchConfig(provider=LiveSearchProvider.TAVILY, tavily_api_key="")
    )

    with pytest.raises(LiveSearchAuthMissingError):
        await service.search(LiveSearchRequest(query="openhive"))
