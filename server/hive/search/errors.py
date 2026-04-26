"""Typed live-search errors with stable failure codes."""

from __future__ import annotations

from enum import StrEnum

from hive.errors import HiveError


class LiveSearchErrorCode(StrEnum):
    """Stable live-search failure codes surfaced to tools and tests."""

    POLICY_BLOCKED = "search_policy_blocked"
    AUTH_MISSING = "search_auth_missing"
    PROVIDER_UNAVAILABLE = "search_provider_unavailable"
    QUOTA_EXHAUSTED = "search_quota_exhausted"
    TIMEOUT = "search_timeout"
    NO_RESULTS = "search_no_results"


class LiveSearchError(HiveError):
    """Base class for governed live-search runtime failures."""

    def __init__(self, code: LiveSearchErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class LiveSearchPolicyBlockedError(LiveSearchError):
    def __init__(self, message: str) -> None:
        super().__init__(LiveSearchErrorCode.POLICY_BLOCKED, message)


class LiveSearchAuthMissingError(LiveSearchError):
    def __init__(self, provider: str) -> None:
        super().__init__(
            LiveSearchErrorCode.AUTH_MISSING,
            f"Live-search credentials are not configured for {provider}.",
        )


class LiveSearchProviderUnavailableError(LiveSearchError):
    def __init__(self, provider: str, message: str) -> None:
        super().__init__(
            LiveSearchErrorCode.PROVIDER_UNAVAILABLE,
            f"{provider} live-search provider unavailable: {message}",
        )


class LiveSearchQuotaExhaustedError(LiveSearchError):
    def __init__(self, provider: str) -> None:
        super().__init__(LiveSearchErrorCode.QUOTA_EXHAUSTED, f"{provider} live-search quota exhausted.")


class LiveSearchTimeoutError(LiveSearchError):
    def __init__(self, provider: str) -> None:
        super().__init__(LiveSearchErrorCode.TIMEOUT, f"{provider} live-search request timed out.")


class LiveSearchNoResultsError(LiveSearchError):
    def __init__(self, query: str) -> None:
        super().__init__(LiveSearchErrorCode.NO_RESULTS, f"Live search returned no results for query: {query}")
