"""Tests for the deterministic fixture-backed live-search backend."""

from __future__ import annotations

import json

import pytest

from hive.search.backends.fixture import LiveSearchFixtureBackend
from hive.search.errors import LiveSearchNoResultsError, LiveSearchQuotaExhaustedError
from hive.search.types import LiveSearchRequest


@pytest.mark.asyncio
async def test_fixture_backend_returns_normalized_results_from_inline_fixtures() -> None:
    backend = LiveSearchFixtureBackend(
        fixtures={
            "openhive latest": {
                "request_id": "fixture-1",
                "results": [
                    {
                        "title": "OpenHive ships search",
                        "url": "https://example.com/search",
                        "snippet": "Search shipped.",
                    }
                ],
            }
        }
    )

    response = await backend.search(LiveSearchRequest(query="openhive latest"))

    assert response.provider == "fixture"
    assert response.request_id == "fixture-1"
    assert response.results[0].canonical_id == "https://example.com/search"
    assert response.results[0].domain == "example.com"


@pytest.mark.asyncio
async def test_fixture_backend_reads_queries_map_from_json_file(tmp_path) -> None:
    fixture_path = tmp_path / "live-search.json"
    fixture_path.write_text(
        json.dumps(
            {
                "queries": {
                    "openhive docs": {
                        "results": [
                            {
                                "title": "Docs",
                                "url": "https://docs.example.com/openhive/",
                                "content": "Proof",
                            }
                        ]
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    backend = LiveSearchFixtureBackend(fixture_path=fixture_path)

    response = await backend.search(LiveSearchRequest(query="openhive docs"))

    assert response.results[0].canonical_id == "https://docs.example.com/openhive"
    assert response.results[0].snippet == "Proof"


@pytest.mark.asyncio
async def test_fixture_backend_maps_typed_error_records() -> None:
    backend = LiveSearchFixtureBackend(
        fixtures={
            "quota": {
                "error_code": "search_quota_exhausted",
                "message": "quota hit",
            }
        }
    )

    with pytest.raises(LiveSearchQuotaExhaustedError):
        await backend.search(LiveSearchRequest(query="quota"))


@pytest.mark.asyncio
async def test_fixture_backend_raises_no_results_for_unknown_query() -> None:
    backend = LiveSearchFixtureBackend(fixtures={})

    with pytest.raises(LiveSearchNoResultsError):
        await backend.search(LiveSearchRequest(query="missing"))
