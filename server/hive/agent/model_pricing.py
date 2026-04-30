"""Default model pricing metadata for usage cost estimates."""

from __future__ import annotations

from decimal import Decimal

from hive.agent.providers import MODEL_REGISTRY

ModelPricing = tuple[Decimal, Decimal, Decimal | None, Decimal | None]

DEFAULT_MODEL_PRICING_USD_PER_MILLION: dict[tuple[str, str], ModelPricing] = {
    ("anthropic", "claude-sonnet-4-6"): (Decimal("3.00"), Decimal("15.00"), None, None),
    ("anthropic", "claude-haiku-4-5-20251001"): (Decimal("1.00"), Decimal("5.00"), None, None),
    ("qwen", "qwen3-max"): (Decimal("1.60"), Decimal("6.40"), None, None),
}


def infer_provider_id_for_model(model_id: str) -> str | None:
    """Return the built-in provider id for a model when the registry knows it."""
    registry_info = MODEL_REGISTRY.get(model_id)
    if not registry_info:
        return None
    provider = registry_info.get("provider")
    return str(provider) if provider else None


def default_pricing_for_model(*, provider_id: str | None, model_id: str) -> ModelPricing | None:
    """Return built-in pricing for a provider/model binding, if known."""
    resolved_provider = provider_id or infer_provider_id_for_model(model_id)
    if resolved_provider is None:
        return None
    return DEFAULT_MODEL_PRICING_USD_PER_MILLION.get((resolved_provider, model_id))
