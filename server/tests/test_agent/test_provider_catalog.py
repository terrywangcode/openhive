"""Tests for provider catalog fallback and row conversion."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.provider_catalog import (
    build_default_provider_catalog,
    get_platform_provider_catalog,
    is_provider_model_enabled,
    provider_catalog_from_rows,
)


def test_build_default_provider_catalog_includes_builtin_adapters() -> None:
    catalog = build_default_provider_catalog()

    provider_ids = [entry.provider_id for entry in catalog]
    assert provider_ids == ["anthropic", "openai", "deepseek", "qwen", "ollama"]
    openai_entry = next(entry for entry in catalog if entry.provider_id == "openai")
    assert openai_entry.adapter_type == "openai_compatible"
    assert openai_entry.models == []
    qwen_entry = next(entry for entry in catalog if entry.provider_id == "qwen")
    assert {model.model_id for model in qwen_entry.models} >= {"qwen-plus", "qwen3-max"}
    qwen_max = next(model for model in qwen_entry.models if model.model_id == "qwen3-max")
    assert qwen_max.input_price_usd_per_million == 1.6
    assert qwen_max.output_price_usd_per_million == 6.4
    assert qwen_max.pricing_source == "default"


@pytest.mark.asyncio
async def test_get_platform_provider_catalog_falls_back_when_db_rows_are_missing() -> None:
    session = AsyncMock()
    empty_result = MagicMock()
    empty_scalars = MagicMock()
    empty_scalars.all.return_value = []
    empty_result.scalars.return_value = empty_scalars
    session.execute.return_value = empty_result

    catalog = await get_platform_provider_catalog(session)

    assert any(entry.provider_id == "anthropic" for entry in catalog)
    session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_platform_provider_catalog_falls_back_when_query_rows_are_unrelated() -> None:
    session = MagicMock()
    unrelated_row = SimpleNamespace(id="keeper:proj-1", role="keeper")
    unrelated_result = MagicMock()
    unrelated_scalars = MagicMock()
    unrelated_scalars.all.return_value = [unrelated_row]
    unrelated_result.scalars.return_value = unrelated_scalars
    session.execute.return_value = unrelated_result

    catalog = await get_platform_provider_catalog(session)

    assert any(entry.provider_id == "qwen" for entry in catalog)


def test_provider_catalog_from_rows_preserves_db_values() -> None:
    provider_rows = [
        SimpleNamespace(
            provider_id="qwen",
            adapter_type="openai_compatible",
            enabled=False,
            display_name="Alibaba Qwen",
            base_url_override="https://proxy.example/v1",
            secret_binding_mode="env",
            secret_binding_status="configured",
            secret_binding_error=None,
            secret_last_checked_at=datetime(2026, 4, 15, 12, 0, 0),
            secret_last_rotated_at=datetime(2026, 4, 15, 11, 30, 0),
            secret_last_rotated_by="ou_admin",
            api_key_secret_enc="encrypted-secret-token",
            updated_at=datetime(2026, 4, 15, 12, 1, 0),
            updated_by="ou_admin",
        )
    ]
    model_rows = [
        SimpleNamespace(
            provider_id="qwen",
            model_id="qwen3-max",
            enabled=True,
            display_name="Qwen 3 Max",
            input_price_usd_per_million=2.0,
            output_price_usd_per_million=8.0,
            cache_read_price_usd_per_million=None,
            cache_write_price_usd_per_million=None,
            pricing_source="admin",
            pricing_updated_at=datetime(2026, 4, 15, 12, 2, 30),
            pricing_updated_by="ou_admin",
            updated_at=datetime(2026, 4, 15, 12, 2, 0),
            updated_by="ou_admin",
        )
    ]

    catalog = provider_catalog_from_rows(provider_rows, model_rows)

    assert len(catalog) == 1
    entry = catalog[0]
    assert entry.display_name == "Alibaba Qwen"
    assert entry.base_url_override == "https://proxy.example/v1"
    assert entry.secret_binding_status == "configured"
    assert entry.secret_masked_value == "********"
    assert entry.secret_last_rotated_at == datetime(2026, 4, 15, 11, 30, 0)
    assert entry.secret_last_rotated_by == "ou_admin"
    assert entry.models[0].display_name == "Qwen 3 Max"
    assert entry.models[0].context_window == 131072
    assert entry.models[0].input_price_usd_per_million == 2.0
    assert entry.models[0].output_price_usd_per_million == 8.0
    assert entry.models[0].pricing_source == "admin"


def test_is_provider_model_enabled_requires_provider_and_model_to_be_enabled() -> None:
    catalog = build_default_provider_catalog()

    assert is_provider_model_enabled(catalog, provider_id="qwen", model_id="qwen3-max") is True
    assert is_provider_model_enabled(catalog, provider_id="openai", model_id="gpt-4.1-mini") is False
