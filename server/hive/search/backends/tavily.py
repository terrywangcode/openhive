"""Tavily-backed governed live-search backend."""

from __future__ import annotations

from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx

from hive.search.errors import (
    LiveSearchAuthMissingError,
    LiveSearchNoResultsError,
    LiveSearchProviderUnavailableError,
    LiveSearchQuotaExhaustedError,
    LiveSearchTimeoutError,
)
from hive.search.types import LiveSearchRequest, LiveSearchResponse, LiveSearchResult, LiveSearchSourceType


class TavilySearchBackend:
    """Direct Tavily Search API adapter with normalized OpenHive output."""

    def __init__(
        self,
        *,
        api_key: str,
        api_url: str = "https://api.tavily.com/search",
        topic: str = "general",
        timeout_sec: float = 30.0,
    ) -> None:
        self._api_key = api_key.strip()
        self._api_url = api_url
        self._topic = topic
        self._timeout_sec = max(timeout_sec, 1.0)

    async def search(self, request: LiveSearchRequest) -> LiveSearchResponse:
        if not self._api_key:
            raise LiveSearchAuthMissingError("tavily")

        payload: dict[str, object] = {
            "api_key": self._api_key,
            "query": request.query,
            "topic": self._topic,
            "search_depth": "basic",
            "max_results": request.max_results,
            "include_answer": False,
            "include_images": False,
            "include_image_descriptions": False,
            "include_raw_content": False,
        }
        if request.allowed_domains:
            payload["include_domains"] = list(request.allowed_domains)

        try:
            async with httpx.AsyncClient(timeout=self._timeout_sec, trust_env=False) as client:
                response = await client.post(self._api_url, json=payload)
        except httpx.TimeoutException as exc:
            raise LiveSearchTimeoutError("tavily") from exc
        except httpx.HTTPError as exc:
            raise LiveSearchProviderUnavailableError("tavily", str(exc)) from exc

        if response.status_code in {401, 403}:
            raise LiveSearchAuthMissingError("tavily")
        if response.status_code == 429:
            raise LiveSearchQuotaExhaustedError("tavily")
        if response.status_code >= 500:
            raise LiveSearchProviderUnavailableError("tavily", f"HTTP {response.status_code}")
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise LiveSearchProviderUnavailableError("tavily", f"HTTP {response.status_code}") from exc

        payload_json = response.json()
        raw_results = payload_json.get("results")
        if not isinstance(raw_results, list) or not raw_results:
            raise LiveSearchNoResultsError(request.query)

        results = tuple(
            _map_tavily_result(item=item, rank=index, topic=self._topic)
            for index, item in enumerate(raw_results[: request.max_results], start=1)
            if isinstance(item, dict)
        )
        if not results:
            raise LiveSearchNoResultsError(request.query)

        return LiveSearchResponse(
            provider="tavily",
            query=request.query,
            retrieved_at=datetime.now(tz=UTC),
            request_id=str(payload_json.get("request_id", "")),
            results=results,
        )


def _map_tavily_result(*, item: dict[str, object], rank: int, topic: str) -> LiveSearchResult:
    url = str(item.get("url", ""))
    raw_published_at = item.get("published_at", item.get("published_date"))
    canonical_id = _canonicalize_url(url)
    return LiveSearchResult(
        rank=rank,
        title=_bounded_text(item.get("title", ""), max_chars=500),
        url=_bounded_text(url, max_chars=2000),
        canonical_id=_bounded_text(canonical_id, max_chars=2000),
        snippet=_bounded_text(item.get("content", ""), max_chars=4000),
        source_type=_source_type(item=item, topic=topic),
        published_at=_coerce_datetime(raw_published_at),
        domain=_bounded_text(_domain_from_url(url), max_chars=255),
    )


def _source_type(*, item: dict[str, object], topic: str) -> LiveSearchSourceType:
    raw_type = str(item.get("source_type", item.get("type", ""))).strip().lower()
    if raw_type == LiveSearchSourceType.NEWS.value or topic.lower() == "news":
        return LiveSearchSourceType.NEWS
    if raw_type == LiveSearchSourceType.DOCUMENT.value:
        return LiveSearchSourceType.DOCUMENT
    if raw_type == LiveSearchSourceType.OTHER.value:
        return LiveSearchSourceType.OTHER
    return LiveSearchSourceType.WEB_PAGE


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


def _bounded_text(value: object, *, max_chars: int) -> str:
    text = str(value or "")
    return text[:max_chars]
