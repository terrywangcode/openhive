"""Provider catalog models and persistence helpers for admin-managed LLM availability."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from inspect import isawaitable

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hive.agent.providers import MODEL_REGISTRY
from hive.db.models import LLMProviderCatalog, LLMProviderModel

_PROVIDER_DISPLAY_NAMES: dict[str, str] = {
    "anthropic": "Anthropic",
    "openai": "OpenAI",
    "deepseek": "DeepSeek",
    "qwen": "Qwen",
    "ollama": "Ollama",
}

_PROVIDER_ADAPTER_TYPES: dict[str, str] = {
    "anthropic": "anthropic",
    "openai": "openai_compatible",
    "deepseek": "openai_compatible",
    "qwen": "openai_compatible",
    "ollama": "openai_compatible",
}

_SUPPORTED_PROVIDER_IDS = ("anthropic", "openai", "deepseek", "qwen", "ollama")


class ProviderModelAvailability(BaseModel):
    """One model entry exposed through the admin-managed provider catalog."""

    provider_id: str
    model_id: str
    enabled: bool = True
    display_name: str | None = None
    context_window: int | None = None
    max_output: int | None = None
    base_url: str | None = None
    updated_at: datetime | None = None
    updated_by: str | None = None


class ProviderCatalogEntry(BaseModel):
    """One provider row plus its approved model availability."""

    provider_id: str
    adapter_type: str
    enabled: bool = True
    display_name: str
    base_url_override: str | None = None
    secret_binding_mode: str = "env"
    secret_binding_status: str = "unknown"
    secret_binding_error: str | None = None
    secret_last_checked_at: datetime | None = None
    updated_at: datetime | None = None
    updated_by: str | None = None
    models: list[ProviderModelAvailability] = Field(default_factory=list)


@dataclass(frozen=True)
class _ProviderSeed:
    provider_id: str
    adapter_type: str
    display_name: str


def build_default_provider_catalog() -> list[ProviderCatalogEntry]:
    """Return the built-in provider catalog derived from MODEL_REGISTRY."""
    models_by_provider: dict[str, list[ProviderModelAvailability]] = defaultdict(list)
    for model_id, info in sorted(MODEL_REGISTRY.items()):
        provider_id = str(info["provider"])
        models_by_provider[provider_id].append(
            ProviderModelAvailability(
                provider_id=provider_id,
                model_id=model_id,
                enabled=True,
                display_name=model_id,
                context_window=int(info["context_window"]),
                max_output=int(info["max_output"]),
                base_url=info.get("base_url"),
            )
        )

    providers = [
        _ProviderSeed(
            provider_id=provider_id,
            adapter_type=_PROVIDER_ADAPTER_TYPES.get(provider_id, provider_id),
            display_name=_PROVIDER_DISPLAY_NAMES.get(provider_id, provider_id.replace("_", " ").title()),
        )
        for provider_id in _SUPPORTED_PROVIDER_IDS
    ]
    return [
        ProviderCatalogEntry(
            provider_id=provider.provider_id,
            adapter_type=provider.adapter_type,
            enabled=True,
            display_name=provider.display_name,
            secret_binding_mode="env",
            secret_binding_status="unknown",
            models=models_by_provider.get(provider.provider_id, []),
        )
        for provider in providers
    ]


def provider_catalog_from_rows(
    provider_rows: Sequence[LLMProviderCatalog],
    model_rows: Sequence[LLMProviderModel],
) -> list[ProviderCatalogEntry]:
    """Convert ORM rows into typed provider catalog entries."""
    models_by_provider: dict[str, list[ProviderModelAvailability]] = defaultdict(list)
    for row in model_rows:
        registry_info = MODEL_REGISTRY.get(row.model_id, {})
        models_by_provider[row.provider_id].append(
            ProviderModelAvailability(
                provider_id=row.provider_id,
                model_id=row.model_id,
                enabled=row.enabled,
                display_name=row.display_name or row.model_id,
                context_window=int(registry_info["context_window"]) if "context_window" in registry_info else None,
                max_output=int(registry_info["max_output"]) if "max_output" in registry_info else None,
                base_url=registry_info.get("base_url"),
                updated_at=row.updated_at,
                updated_by=row.updated_by,
            )
        )

    return [
        ProviderCatalogEntry(
            provider_id=row.provider_id,
            adapter_type=row.adapter_type,
            enabled=row.enabled,
            display_name=row.display_name,
            base_url_override=row.base_url_override,
            secret_binding_mode=row.secret_binding_mode,
            secret_binding_status=row.secret_binding_status,
            secret_binding_error=row.secret_binding_error,
            secret_last_checked_at=row.secret_last_checked_at,
            updated_at=row.updated_at,
            updated_by=row.updated_by,
            models=sorted(models_by_provider.get(row.provider_id, []), key=lambda item: item.model_id),
        )
        for row in sorted(provider_rows, key=lambda item: item.provider_id)
    ]


async def get_platform_provider_catalog(session: AsyncSession) -> list[ProviderCatalogEntry]:
    """Load the persisted provider catalog or fall back to the built-in defaults."""
    provider_rows = await _load_scalar_rows(session, select(LLMProviderCatalog))
    provider_rows = [row for row in provider_rows if _is_provider_row(row)]
    if not provider_rows:
        return build_default_provider_catalog()

    model_rows = await _load_scalar_rows(session, select(LLMProviderModel))
    if model_rows and not any(_is_provider_model_row(row) for row in model_rows):
        return build_default_provider_catalog()
    model_rows = [row for row in model_rows if _is_provider_model_row(row)]
    return provider_catalog_from_rows(provider_rows, model_rows)


def is_provider_model_enabled(
    catalog: Sequence[ProviderCatalogEntry],
    *,
    provider_id: str,
    model_id: str,
) -> bool:
    """Return whether the catalog enables one provider/model binding."""
    for provider in catalog:
        if provider.provider_id != provider_id or not provider.enabled:
            continue
        return any(model.model_id == model_id and model.enabled for model in provider.models)
    return False


async def _load_scalar_rows(session: AsyncSession, statement: object) -> list[object]:
    result = session.execute(statement)
    if isawaitable(result):
        result = await result
    scalars = result.scalars()
    if isawaitable(scalars):
        scalars = await scalars
    rows = scalars.all()
    if isawaitable(rows):
        rows = await rows
    if isinstance(rows, list):
        return rows
    if isinstance(rows, tuple):
        return list(rows)
    return []


def _is_provider_row(row: object) -> bool:
    return (
        isinstance(getattr(row, "provider_id", None), str)
        and isinstance(getattr(row, "adapter_type", None), str)
        and isinstance(getattr(row, "display_name", None), str)
    )


def _is_provider_model_row(row: object) -> bool:
    return (
        isinstance(getattr(row, "provider_id", None), str)
        and isinstance(getattr(row, "model_id", None), str)
    )
