"""Provider catalog models and persistence helpers for admin-managed LLM availability."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from inspect import isawaitable
from typing import Any, Protocol, TypeGuard, cast

from packages.shared.api_types import (
    AIModelCatalogEntry,
    AIProviderCatalogResponse,
    AIProviderCatalogUpdateRequest,
    AIProviderEntry,
    AIProviderModelEntry,
)
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hive.agent.model_pricing import default_pricing_for_model
from hive.agent.providers import MODEL_REGISTRY
from hive.db.models import LLMProviderCatalog, LLMProviderModel
from hive.errors import ConfigError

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


class _ProviderCatalogRow(Protocol):
    provider_id: str
    adapter_type: str
    enabled: bool
    display_name: str
    base_url_override: str | None
    secret_binding_mode: str
    secret_binding_status: str
    secret_binding_error: str | None
    secret_last_checked_at: datetime | None
    secret_last_rotated_at: datetime | None
    secret_last_rotated_by: str | None
    updated_at: datetime | None
    updated_by: str | None
    api_key_secret_enc: str | None


class _ProviderModelRow(Protocol):
    provider_id: str
    model_id: str
    enabled: bool
    display_name: str | None
    input_price_usd_per_million: Decimal | None
    output_price_usd_per_million: Decimal | None
    cache_read_price_usd_per_million: Decimal | None
    cache_write_price_usd_per_million: Decimal | None
    pricing_source: str
    pricing_updated_at: datetime | None
    pricing_updated_by: str | None
    updated_at: datetime | None
    updated_by: str | None


class ProviderModelAvailability(BaseModel):
    """One model entry exposed through the admin-managed provider catalog."""

    provider_id: str
    model_id: str
    enabled: bool = True
    display_name: str | None = None
    context_window: int | None = None
    max_output: int | None = None
    base_url: str | None = None
    input_price_usd_per_million: float | None = None
    output_price_usd_per_million: float | None = None
    cache_read_price_usd_per_million: float | None = None
    cache_write_price_usd_per_million: float | None = None
    pricing_source: str = "unconfigured"
    pricing_updated_at: datetime | None = None
    pricing_updated_by: str | None = None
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
    secret_masked_value: str | None = None
    secret_last_checked_at: datetime | None = None
    secret_last_rotated_at: datetime | None = None
    secret_last_rotated_by: str | None = None
    updated_at: datetime | None = None
    updated_by: str | None = None
    api_key_secret_enc: str | None = Field(default=None, exclude=True)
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
        pricing = default_pricing_for_model(provider_id=provider_id, model_id=model_id)
        models_by_provider[provider_id].append(
            ProviderModelAvailability(
                provider_id=provider_id,
                model_id=model_id,
                enabled=True,
                display_name=model_id,
                context_window=int(info["context_window"]),
                max_output=int(info["max_output"]),
                base_url=info.get("base_url"),
                input_price_usd_per_million=_optional_decimal_to_float(pricing[0] if pricing else None),
                output_price_usd_per_million=_optional_decimal_to_float(pricing[1] if pricing else None),
                cache_read_price_usd_per_million=_optional_decimal_to_float(pricing[2] if pricing else None),
                cache_write_price_usd_per_million=_optional_decimal_to_float(pricing[3] if pricing else None),
                pricing_source="default" if pricing else "unconfigured",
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
            secret_masked_value=None,
            models=models_by_provider.get(provider.provider_id, []),
        )
        for provider in providers
    ]


def provider_catalog_from_rows(
    provider_rows: Sequence[_ProviderCatalogRow],
    model_rows: Sequence[_ProviderModelRow],
) -> list[ProviderCatalogEntry]:
    """Convert ORM rows into typed provider catalog entries."""
    models_by_provider: dict[str, list[ProviderModelAvailability]] = defaultdict(list)
    for row in model_rows:
        registry_info = MODEL_REGISTRY.get(row.model_id, {})
        pricing = _pricing_fields_from_row(row)
        models_by_provider[row.provider_id].append(
            ProviderModelAvailability(
                provider_id=row.provider_id,
                model_id=row.model_id,
                enabled=row.enabled,
                display_name=row.display_name or row.model_id,
                context_window=int(registry_info["context_window"]) if "context_window" in registry_info else None,
                max_output=int(registry_info["max_output"]) if "max_output" in registry_info else None,
                base_url=registry_info.get("base_url"),
                input_price_usd_per_million=pricing["input_price_usd_per_million"],
                output_price_usd_per_million=pricing["output_price_usd_per_million"],
                cache_read_price_usd_per_million=pricing["cache_read_price_usd_per_million"],
                cache_write_price_usd_per_million=pricing["cache_write_price_usd_per_million"],
                pricing_source=pricing["pricing_source"],
                pricing_updated_at=_optional_datetime(getattr(row, "pricing_updated_at", None)),
                pricing_updated_by=_optional_str(getattr(row, "pricing_updated_by", None)),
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
            secret_masked_value=_masked_secret_value(getattr(row, "api_key_secret_enc", None)),
            secret_last_checked_at=row.secret_last_checked_at,
            secret_last_rotated_at=_optional_datetime(getattr(row, "secret_last_rotated_at", None)),
            secret_last_rotated_by=_optional_str(getattr(row, "secret_last_rotated_by", None)),
            updated_at=row.updated_at,
            updated_by=row.updated_by,
            api_key_secret_enc=_optional_str(getattr(row, "api_key_secret_enc", None)),
            models=sorted(models_by_provider.get(row.provider_id, []), key=lambda item: item.model_id),
        )
        for row in sorted(provider_rows, key=lambda item: item.provider_id)
    ]


async def get_platform_provider_catalog(session: AsyncSession) -> list[ProviderCatalogEntry]:
    """Load the persisted provider catalog or fall back to the built-in defaults."""
    provider_rows_raw = await _load_scalar_rows(session, select(LLMProviderCatalog))
    provider_rows = [row for row in provider_rows_raw if _is_provider_row(row)]
    if not provider_rows:
        return build_default_provider_catalog()

    model_rows_raw = await _load_scalar_rows(session, select(LLMProviderModel))
    if model_rows_raw and not any(_is_provider_model_row(row) for row in model_rows_raw):
        return build_default_provider_catalog()
    model_rows = [row for row in model_rows_raw if _is_provider_model_row(row)]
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


def provider_catalog_to_response(catalog: Sequence[ProviderCatalogEntry]) -> AIProviderCatalogResponse:
    """Convert internal provider catalog entries into shared API response models."""
    return AIProviderCatalogResponse(
        providers=[
            AIProviderEntry(
                provider_id=provider.provider_id,
                adapter_type=provider.adapter_type,
                enabled=provider.enabled,
                display_name=provider.display_name,
                base_url_override=provider.base_url_override,
                secret_binding_mode=provider.secret_binding_mode,
                secret_binding_status=provider.secret_binding_status,
                secret_masked_value=provider.secret_masked_value,
                secret_last_checked_at=provider.secret_last_checked_at,
                secret_last_rotated_at=provider.secret_last_rotated_at,
                secret_last_rotated_by=provider.secret_last_rotated_by,
                updated_at=provider.updated_at,
                updated_by=provider.updated_by,
                models=[
                    AIProviderModelEntry(
                        model_id=model.model_id,
                        enabled=model.enabled,
                        display_name=model.display_name,
                        context_window=model.context_window,
                        max_output=model.max_output,
                        base_url=model.base_url,
                        input_price_usd_per_million=model.input_price_usd_per_million,
                        output_price_usd_per_million=model.output_price_usd_per_million,
                        cache_read_price_usd_per_million=model.cache_read_price_usd_per_million,
                        cache_write_price_usd_per_million=model.cache_write_price_usd_per_million,
                        pricing_source=model.pricing_source,
                        pricing_updated_at=model.pricing_updated_at,
                        pricing_updated_by=model.pricing_updated_by,
                        updated_at=model.updated_at,
                        updated_by=model.updated_by,
                    )
                    for model in provider.models
                ],
            )
            for provider in catalog
        ]
    )


def provider_catalog_to_model_catalog(
    catalog: Sequence[ProviderCatalogEntry],
) -> list[AIModelCatalogEntry]:
    """Flatten the provider catalog into provider-backed admin model rows."""
    items: list[AIModelCatalogEntry] = []
    for provider in catalog:
        for model in provider.models:
            items.append(
                AIModelCatalogEntry(
                    model_id=model.model_id,
                    provider=provider.provider_id,
                    context_window=model.context_window or 0,
                    max_output=model.max_output or 0,
                    display_name=model.display_name,
                    base_url=provider.base_url_override or model.base_url,
                    enabled=model.enabled,
                    provider_enabled=provider.enabled,
                )
            )
    return sorted(items, key=lambda item: (item.provider, item.model_id))


async def upsert_platform_provider_catalog(
    session: AsyncSession,
    request: AIProviderCatalogUpdateRequest,
    *,
    updated_by: str,
) -> list[ProviderCatalogEntry]:
    """Persist one full provider catalog snapshot and return the updated catalog."""
    default_catalog = build_default_provider_catalog()
    default_by_provider = {entry.provider_id: entry for entry in default_catalog}
    expected_provider_ids = set(default_by_provider)
    request_provider_ids = {provider.provider_id for provider in request.providers}

    if request_provider_ids != expected_provider_ids:
        missing_provider_ids = sorted(expected_provider_ids - request_provider_ids)
        extra_provider_ids = sorted(request_provider_ids - expected_provider_ids)
        details: list[str] = []
        if missing_provider_ids:
            details.append("missing providers: " + ", ".join(missing_provider_ids))
        if extra_provider_ids:
            details.append("unknown providers: " + ", ".join(extra_provider_ids))
        raise ConfigError(
            "Provider catalog update must include exactly the built-in providers "
            f"({'; '.join(details)})"
        )

    provider_rows = await _load_scalar_rows(session, select(LLMProviderCatalog))
    current_providers = {
        row.provider_id: row
        for row in provider_rows
        if _is_provider_row(row)
    }
    model_rows = await _load_scalar_rows(session, select(LLMProviderModel))
    current_models = {
        (row.provider_id, row.model_id): row
        for row in model_rows
        if _is_provider_model_row(row)
    }
    updated_provider_rows: list[_ProviderCatalogRow] = []
    updated_model_rows: list[_ProviderModelRow] = []

    for provider_update in request.providers:
        default_entry = default_by_provider[provider_update.provider_id]
        allowed_model_ids = {model.model_id for model in default_entry.models}
        requested_models = {model.model_id: model for model in provider_update.models}
        if set(requested_models) != allowed_model_ids:
            missing_model_ids = sorted(allowed_model_ids - set(requested_models))
            extra_model_ids = sorted(set(requested_models) - allowed_model_ids)
            details = []
            if missing_model_ids:
                details.append("missing models: " + ", ".join(missing_model_ids))
            if extra_model_ids:
                details.append("unknown models: " + ", ".join(extra_model_ids))
            raise ConfigError(
                "Provider update must include exactly the built-in models for "
                f"{provider_update.provider_id} (" + "; ".join(details) + ")"
            )

        provider_row = current_providers.get(provider_update.provider_id)
        provider_model: LLMProviderCatalog | None = None
        if provider_row is None:
            provider_model = LLMProviderCatalog(
                provider_id=provider_update.provider_id,
                adapter_type=default_entry.adapter_type,
                secret_binding_mode=default_entry.secret_binding_mode,
                secret_binding_status=default_entry.secret_binding_status,
            )
            session.add(provider_model)
            provider_row = _as_provider_row(provider_model)

        provider_row.adapter_type = default_entry.adapter_type
        provider_row.enabled = provider_update.enabled
        provider_row.display_name = provider_update.display_name
        provider_row.base_url_override = _normalize_base_url(provider_update.base_url_override)
        provider_row.updated_by = updated_by
        updated_provider_rows.append(provider_row)

        for default_model in default_entry.models:
            model_update = requested_models[default_model.model_id]
            model_row = current_models.get((provider_update.provider_id, default_model.model_id))
            model_model: LLMProviderModel | None = None
            if model_row is None:
                model_model = LLMProviderModel(
                    provider_id=provider_update.provider_id,
                    model_id=default_model.model_id,
                )
                session.add(model_model)
                model_row = _as_provider_model_row(model_model)

            model_row.enabled = model_update.enabled
            model_row.display_name = model_update.display_name or default_model.display_name or default_model.model_id
            previous_pricing = _pricing_tuple_from_model_row(model_row)
            previous_pricing_source = getattr(model_row, "pricing_source", None)
            if _model_update_includes_pricing(model_update):
                model_row.input_price_usd_per_million = _optional_float_to_decimal(
                    model_update.input_price_usd_per_million
                )
                model_row.output_price_usd_per_million = _optional_float_to_decimal(
                    model_update.output_price_usd_per_million
                )
                model_row.cache_read_price_usd_per_million = _optional_float_to_decimal(
                    model_update.cache_read_price_usd_per_million
                )
                model_row.cache_write_price_usd_per_million = _optional_float_to_decimal(
                    model_update.cache_write_price_usd_per_million
                )
            elif not isinstance(getattr(model_row, "pricing_source", None), str):
                model_row.input_price_usd_per_million = _optional_float_to_decimal(
                    default_model.input_price_usd_per_million
                )
                model_row.output_price_usd_per_million = _optional_float_to_decimal(
                    default_model.output_price_usd_per_million
                )
                model_row.cache_read_price_usd_per_million = _optional_float_to_decimal(
                    default_model.cache_read_price_usd_per_million
                )
                model_row.cache_write_price_usd_per_million = _optional_float_to_decimal(
                    default_model.cache_write_price_usd_per_million
                )
            model_row.pricing_source = _derive_pricing_source(
                provider_id=provider_update.provider_id,
                model_id=default_model.model_id,
                input_price=model_row.input_price_usd_per_million,
                output_price=model_row.output_price_usd_per_million,
                cache_read_price=model_row.cache_read_price_usd_per_million,
                cache_write_price=model_row.cache_write_price_usd_per_million,
            )
            if (
                _pricing_tuple_from_model_row(model_row) != previous_pricing
                or model_row.pricing_source != previous_pricing_source
            ):
                model_row.pricing_updated_at = datetime.now(UTC).replace(tzinfo=None)
                model_row.pricing_updated_by = updated_by
            model_row.updated_by = updated_by
            updated_model_rows.append(model_row)

    await session.flush()
    return provider_catalog_from_rows(updated_provider_rows, updated_model_rows)


async def _load_scalar_rows(session: AsyncSession, statement: Any) -> list[object]:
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


def _is_provider_row(row: object) -> TypeGuard[_ProviderCatalogRow]:
    return (
        isinstance(getattr(row, "provider_id", None), str)
        and isinstance(getattr(row, "adapter_type", None), str)
        and isinstance(getattr(row, "display_name", None), str)
    )


def _is_provider_model_row(row: object) -> TypeGuard[_ProviderModelRow]:
    return (
        isinstance(getattr(row, "provider_id", None), str)
        and isinstance(getattr(row, "model_id", None), str)
    )


def _normalize_base_url(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _masked_secret_value(value: str | None) -> str | None:
    if not value:
        return None
    return "********"


def _optional_str(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _optional_datetime(value: object) -> datetime | None:
    return value if isinstance(value, datetime) else None


def _optional_decimal_to_float(value: object) -> float | None:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, int | float):
        return float(value)
    return None


def _optional_float_to_decimal(value: float | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _pricing_fields_from_row(row: _ProviderModelRow) -> dict[str, float | str | None]:
    source = getattr(row, "pricing_source", None)
    if not isinstance(source, str):
        default_pricing = default_pricing_for_model(provider_id=row.provider_id, model_id=row.model_id)
        if default_pricing is None:
            return {
                "input_price_usd_per_million": None,
                "output_price_usd_per_million": None,
                "cache_read_price_usd_per_million": None,
                "cache_write_price_usd_per_million": None,
                "pricing_source": "unconfigured",
            }
        return {
            "input_price_usd_per_million": _optional_decimal_to_float(default_pricing[0]),
            "output_price_usd_per_million": _optional_decimal_to_float(default_pricing[1]),
            "cache_read_price_usd_per_million": _optional_decimal_to_float(default_pricing[2]),
            "cache_write_price_usd_per_million": _optional_decimal_to_float(default_pricing[3]),
            "pricing_source": "default",
        }
    return {
        "input_price_usd_per_million": _optional_decimal_to_float(getattr(row, "input_price_usd_per_million", None)),
        "output_price_usd_per_million": _optional_decimal_to_float(getattr(row, "output_price_usd_per_million", None)),
        "cache_read_price_usd_per_million": _optional_decimal_to_float(
            getattr(row, "cache_read_price_usd_per_million", None)
        ),
        "cache_write_price_usd_per_million": _optional_decimal_to_float(
            getattr(row, "cache_write_price_usd_per_million", None)
        ),
        "pricing_source": source if source in {"default", "admin", "unconfigured"} else "unconfigured",
    }


def _derive_pricing_source(
    *,
    provider_id: str,
    model_id: str,
    input_price: Decimal | None,
    output_price: Decimal | None,
    cache_read_price: Decimal | None,
    cache_write_price: Decimal | None,
) -> str:
    if input_price is None and output_price is None and cache_read_price is None and cache_write_price is None:
        return "unconfigured"
    default_pricing = default_pricing_for_model(provider_id=provider_id, model_id=model_id)
    if default_pricing == (input_price, output_price, cache_read_price, cache_write_price):
        return "default"
    return "admin"


def _pricing_tuple_from_model_row(
    row: _ProviderModelRow,
) -> tuple[Decimal | None, Decimal | None, Decimal | None, Decimal | None]:
    return (
        _optional_decimal(getattr(row, "input_price_usd_per_million", None)),
        _optional_decimal(getattr(row, "output_price_usd_per_million", None)),
        _optional_decimal(getattr(row, "cache_read_price_usd_per_million", None)),
        _optional_decimal(getattr(row, "cache_write_price_usd_per_million", None)),
    )


def _optional_decimal(value: object) -> Decimal | None:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int | float | str):
        return Decimal(str(value))
    return None


def _model_update_includes_pricing(model_update: object) -> bool:
    fields_set = getattr(model_update, "model_fields_set", set())
    return bool(
        {
            "input_price_usd_per_million",
            "output_price_usd_per_million",
            "cache_read_price_usd_per_million",
            "cache_write_price_usd_per_million",
        }
        & set(fields_set)
    )


def _as_provider_row(row: LLMProviderCatalog) -> _ProviderCatalogRow:
    return cast(_ProviderCatalogRow, row)


def _as_provider_model_row(row: LLMProviderModel) -> _ProviderModelRow:
    return cast(_ProviderModelRow, row)
