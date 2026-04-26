"""Scenario-agnostic governed live-search service and backend selection."""

from __future__ import annotations

from hive.search.backends.base import LiveSearchBackend
from hive.search.backends.fixture import LiveSearchFixtureBackend
from hive.search.backends.tavily import TavilySearchBackend
from hive.search.config import LiveSearchConfig, LiveSearchProvider, load_live_search_config
from hive.search.errors import LiveSearchNoResultsError
from hive.search.types import LiveSearchRequest, LiveSearchResponse


class LiveSearchService:
    """Own backend selection and provider-neutral result enforcement."""

    def __init__(
        self,
        *,
        backend: LiveSearchBackend | None = None,
        config: LiveSearchConfig | None = None,
    ) -> None:
        self._backend = backend
        self._config = config

    async def search(self, request: LiveSearchRequest) -> LiveSearchResponse:
        backend = self._backend or self._build_backend()
        response = await backend.search(request)
        results = tuple(
            result.model_copy(update={"rank": index})
            for index, result in enumerate(response.results[: request.max_results], start=1)
        )
        if not results:
            raise LiveSearchNoResultsError(request.query)
        return response.model_copy(
            update={
                "query": request.query,
                "results": results,
            }
        )

    def _build_backend(self) -> LiveSearchBackend:
        config = self._config or load_live_search_config()
        if config.provider == LiveSearchProvider.FIXTURE:
            self._backend = LiveSearchFixtureBackend(fixture_path=config.fixture_path)
            return self._backend
        self._backend = TavilySearchBackend(api_key=config.tavily_api_key)
        return self._backend


_DEFAULT_LIVE_SEARCH_SERVICE: LiveSearchService | None = None


def get_live_search_service() -> LiveSearchService:
    """Return the process-local live-search service singleton."""

    global _DEFAULT_LIVE_SEARCH_SERVICE
    if _DEFAULT_LIVE_SEARCH_SERVICE is None:
        _DEFAULT_LIVE_SEARCH_SERVICE = LiveSearchService()
    return _DEFAULT_LIVE_SEARCH_SERVICE


def reset_live_search_service_for_tests() -> None:
    """Reset the cached search service between tests that patch the backend."""

    global _DEFAULT_LIVE_SEARCH_SERVICE
    _DEFAULT_LIVE_SEARCH_SERVICE = None
