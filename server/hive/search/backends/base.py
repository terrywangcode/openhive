"""Provider-neutral protocol for governed live-search backends."""

from __future__ import annotations

from typing import Protocol

from hive.search.types import LiveSearchRequest, LiveSearchResponse


class LiveSearchBackend(Protocol):
    """Backend interface implemented by fixture and provider-backed search adapters."""

    async def search(self, request: LiveSearchRequest) -> LiveSearchResponse:
        """Execute one governed live-search request."""
        ...
