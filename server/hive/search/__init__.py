"""Scenario-agnostic governed live-search service contracts."""

from hive.search.backends import LiveSearchBackend, LiveSearchFixtureBackend, TavilySearchBackend
from hive.search.config import LiveSearchConfig, LiveSearchProvider, load_live_search_config
from hive.search.errors import (
    LiveSearchAuthMissingError,
    LiveSearchError,
    LiveSearchErrorCode,
    LiveSearchNoResultsError,
    LiveSearchPolicyBlockedError,
    LiveSearchProviderUnavailableError,
    LiveSearchQuotaExhaustedError,
    LiveSearchTimeoutError,
)
from hive.search.service import LiveSearchService, get_live_search_service, reset_live_search_service_for_tests
from hive.search.types import (
    LiveSearchRequest,
    LiveSearchResponse,
    LiveSearchResult,
    LiveSearchSourceType,
    LiveSearchToolErrorPayload,
)

__all__ = [
    "LiveSearchAuthMissingError",
    "LiveSearchBackend",
    "LiveSearchFixtureBackend",
    "LiveSearchConfig",
    "LiveSearchError",
    "LiveSearchErrorCode",
    "LiveSearchNoResultsError",
    "LiveSearchPolicyBlockedError",
    "LiveSearchProvider",
    "LiveSearchProviderUnavailableError",
    "LiveSearchQuotaExhaustedError",
    "LiveSearchRequest",
    "LiveSearchResponse",
    "LiveSearchResult",
    "LiveSearchSourceType",
    "LiveSearchTimeoutError",
    "LiveSearchToolErrorPayload",
    "LiveSearchService",
    "TavilySearchBackend",
    "get_live_search_service",
    "load_live_search_config",
    "reset_live_search_service_for_tests",
]
