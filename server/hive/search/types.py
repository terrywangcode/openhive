"""Typed request and response models for governed live-search tools."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class LiveSearchSourceType(StrEnum):
    """Normalized source categories returned by live-search backends."""

    WEB_PAGE = "web_page"
    NEWS = "news"
    DOCUMENT = "document"
    OTHER = "other"


class LiveSearchToolErrorPayload(BaseModel):
    """Serializable tool-visible live-search error payload."""

    model_config = ConfigDict(frozen=True)

    error_code: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1, max_length=500)


class LiveSearchRequest(BaseModel):
    """Search for fresh results from a governed live provider."""

    model_config = ConfigDict(frozen=True)

    query: str = Field(min_length=1, max_length=500)
    max_results: int = Field(default=5, ge=1, le=10)
    allowed_domains: tuple[str, ...] = Field(default_factory=tuple)


class LiveSearchResult(BaseModel):
    """One normalized live-search result."""

    model_config = ConfigDict(frozen=True)

    rank: int = Field(ge=1, le=100)
    title: str = Field(min_length=1, max_length=500)
    url: str = Field(min_length=1, max_length=2000)
    canonical_id: str = Field(min_length=1, max_length=2000)
    snippet: str = Field(default="", max_length=4000)
    source_type: LiveSearchSourceType = LiveSearchSourceType.WEB_PAGE
    published_at: datetime | None = None
    domain: str = Field(default="", max_length=255)


class LiveSearchResponse(BaseModel):
    """Normalized live-search response returned to the tool layer."""

    model_config = ConfigDict(frozen=True)

    provider: str = Field(min_length=1, max_length=80)
    query: str = Field(min_length=1, max_length=500)
    retrieved_at: datetime
    request_id: str = Field(default="", max_length=200)
    results: tuple[LiveSearchResult, ...] = Field(default_factory=tuple)
