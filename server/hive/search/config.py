"""Environment-backed config helpers for the live-search MVP."""

from __future__ import annotations

import os
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class LiveSearchProvider(StrEnum):
    """Supported live-search backends for the MVP."""

    FIXTURE = "fixture"
    TAVILY = "tavily"


class LiveSearchConfig(BaseModel):
    """Minimal runtime configuration for selecting a live-search backend."""

    model_config = ConfigDict(frozen=True)

    provider: LiveSearchProvider = LiveSearchProvider.TAVILY
    tavily_api_key: str = Field(default="", max_length=500)
    fixture_path: Path | None = None


def load_live_search_config() -> LiveSearchConfig:
    """Load the live-search MVP config from environment variables."""

    raw_provider = os.getenv("HIVE_LIVE_SEARCH_PROVIDER", LiveSearchProvider.TAVILY.value).strip().lower()
    provider = LiveSearchProvider(raw_provider or LiveSearchProvider.TAVILY.value)
    return LiveSearchConfig(
        provider=provider,
        tavily_api_key=os.getenv("TAVILY_API_KEY", "").strip(),
        fixture_path=(
            Path(raw_fixture_path)
            if (raw_fixture_path := os.getenv("HIVE_LIVE_SEARCH_FIXTURE_PATH", "").strip())
            else None
        ),
    )
