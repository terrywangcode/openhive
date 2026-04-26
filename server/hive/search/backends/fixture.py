"""Deterministic no-network backend for live-search contract tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from hive.search.errors import (
    LiveSearchAuthMissingError,
    LiveSearchError,
    LiveSearchErrorCode,
    LiveSearchNoResultsError,
    LiveSearchProviderUnavailableError,
    LiveSearchQuotaExhaustedError,
    LiveSearchTimeoutError,
)
from hive.search.types import LiveSearchRequest, LiveSearchResponse, LiveSearchResult, LiveSearchSourceType

_DEFAULT_RETRIEVED_AT = datetime(2024, 1, 1, tzinfo=UTC)


class LiveSearchFixtureBackend:
    """Serve deterministic normalized responses from an in-memory or JSON fixture map."""

    def __init__(
        self,
        *,
        fixtures: dict[str, dict[str, object]] | None = None,
        fixture_path: Path | None = None,
        provider_name: str = "fixture",
    ) -> None:
        if fixtures is not None and fixture_path is not None:
            raise ValueError("Provide fixtures or fixture_path, not both.")
        self._fixtures = fixtures or _load_fixture_map(fixture_path)
        self._provider_name = provider_name

    async def search(self, request: LiveSearchRequest) -> LiveSearchResponse:
        record = self._fixtures.get(request.query)
        if record is None:
            raise LiveSearchNoResultsError(request.query)
        if "error_code" in record:
            raise _fixture_error_from_record(record)

        raw_results = record.get("results")
        if not isinstance(raw_results, list) or not raw_results:
            raise LiveSearchNoResultsError(request.query)

        results = tuple(
            LiveSearchResult.model_validate(
                {
                    "rank": index,
                    "title": item.get("title", ""),
                    "url": item.get("url", ""),
                    "canonical_id": item.get("canonical_id", _canonicalize_url(str(item.get("url", "")))),
                    "snippet": item.get("snippet", item.get("content", "")),
                    "source_type": item.get("source_type", LiveSearchSourceType.WEB_PAGE.value),
                    "published_at": item.get("published_at"),
                    "domain": item.get("domain", _domain_from_url(str(item.get("url", "")))),
                }
            )
            for index, item in enumerate(raw_results[: request.max_results], start=1)
            if isinstance(item, dict)
        )
        if not results:
            raise LiveSearchNoResultsError(request.query)

        return LiveSearchResponse(
            provider=str(record.get("provider", self._provider_name)),
            query=request.query,
            retrieved_at=_coerce_datetime(record.get("retrieved_at")) or _DEFAULT_RETRIEVED_AT,
            request_id=str(record.get("request_id", "")),
            results=results,
        )


def _load_fixture_map(fixture_path: Path | None) -> dict[str, dict[str, object]]:
    if fixture_path is None:
        return {}
    payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    raw_queries = payload.get("queries") if isinstance(payload, dict) else None
    if isinstance(raw_queries, dict):
        return {
            str(query): record
            for query, record in raw_queries.items()
            if isinstance(record, dict)
        }
    if isinstance(payload, dict):
        return {
            str(query): record
            for query, record in payload.items()
            if isinstance(record, dict)
        }
    raise ValueError(f"Live-search fixture file must contain a JSON object: {fixture_path}")


def _fixture_error_from_record(record: dict[str, object]) -> LiveSearchError:
    code = str(record.get("error_code", ""))
    provider = str(record.get("provider", "fixture"))
    message = str(record.get("message", "fixture failure"))
    if code == LiveSearchErrorCode.AUTH_MISSING.value:
        return LiveSearchAuthMissingError(provider)
    if code == LiveSearchErrorCode.QUOTA_EXHAUSTED.value:
        return LiveSearchQuotaExhaustedError(provider)
    if code == LiveSearchErrorCode.TIMEOUT.value:
        return LiveSearchTimeoutError(provider)
    if code == LiveSearchErrorCode.PROVIDER_UNAVAILABLE.value:
        return LiveSearchProviderUnavailableError(provider, message)
    if code == LiveSearchErrorCode.NO_RESULTS.value:
        return LiveSearchNoResultsError(str(record.get("query", "")))
    return LiveSearchProviderUnavailableError(provider, message)


def _coerce_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return None


def _canonicalize_url(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return url
    path = parsed.path.rstrip("/") or "/"
    return parsed._replace(
        scheme=parsed.scheme.lower(),
        netloc=parsed.netloc.lower(),
        path=path,
        params="",
        fragment="",
    ).geturl()


def _domain_from_url(url: str) -> str:
    parsed = urlparse(url)
    return parsed.netloc.lower()
