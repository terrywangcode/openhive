"""Gateway-owned provider secret helpers for admin visibility and relay usage."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol, cast

from sqlalchemy.ext.asyncio import AsyncSession

from hive.agent.provider_catalog import ProviderCatalogEntry
from hive.db.models import LLMProviderCatalog
from hive.errors import CredentialUnavailableError
from hive.gateway.crypto import decrypt_secret

MASKED_SECRET_VALUE = "********"

_PROVIDER_ENV_KEYS: dict[str, str] = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "qwen": "QWEN_API_KEY",
}


@dataclass(frozen=True)
class ProviderRuntimeConfig:
    """Resolved gateway-side runtime config for one provider-backed model call."""

    api_key: str | None
    base_url_override: str | None


class _ProviderRow(Protocol):
    base_url_override: str | None
    api_key_secret_enc: str | None


def provider_env_key(provider_id: str) -> str | None:
    """Return the env-var binding name for one provider, if it needs a secret."""
    return _PROVIDER_ENV_KEYS.get(provider_id)


def provider_requires_secret(provider_id: str) -> bool:
    """Return whether a provider needs a managed credential."""
    return provider_env_key(provider_id) is not None


def apply_live_provider_binding_state(
    catalog: Sequence[ProviderCatalogEntry],
    *,
    credential_proxy,
    encryption_key: str | None,
) -> list[ProviderCatalogEntry]:
    """Derive the current admin-facing binding state without exposing raw secrets."""
    now = datetime.now(UTC).replace(tzinfo=None)
    hydrated: list[ProviderCatalogEntry] = []
    for provider in catalog:
        if not provider_requires_secret(provider.provider_id):
            hydrated.append(
                provider.model_copy(
                    update={
                        "secret_binding_mode": "runtime",
                        "secret_binding_status": "configured",
                        "secret_binding_error": None,
                        "secret_masked_value": None,
                        "secret_last_checked_at": now,
                    }
                )
            )
            continue

        if provider.api_key_secret_enc:
            status = "configured"
            error: str | None = None
            if encryption_key:
                try:
                    decrypt_secret(provider.api_key_secret_enc, encryption_key)
                except Exception:
                    status = "error"
                    error = "Stored provider secret cannot be decrypted by the gateway."
            hydrated.append(
                provider.model_copy(
                    update={
                        "secret_binding_mode": "gateway_managed",
                        "secret_binding_status": status,
                        "secret_binding_error": error,
                        "secret_masked_value": MASKED_SECRET_VALUE,
                        "secret_last_checked_at": now,
                    }
                )
            )
            continue

        env_key = provider_env_key(provider.provider_id)
        env_status = "missing"
        env_error: str | None = None
        if env_key:
            try:
                credential_proxy.resolve_sync(env_key)
                env_status = "bound"
            except Exception:
                env_status = "missing"
                env_error = None
        hydrated.append(
            provider.model_copy(
                update={
                    "secret_binding_mode": "env",
                    "secret_binding_status": env_status,
                    "secret_binding_error": env_error,
                    "secret_masked_value": None,
                    "secret_last_checked_at": now,
                }
            )
        )
    return hydrated


async def resolve_provider_runtime_config(
    *,
    session_factory,
    credential_proxy,
    provider_id: str,
    encryption_key: str | None,
) -> ProviderRuntimeConfig:
    """Resolve the runtime credential/base-url config for one provider."""
    base_url_override: str | None = None
    stored_secret: str | None = None
    if session_factory is not None:
        async with session_factory() as session:
            row = await _get_provider_row(session, provider_id)
            if row is not None:
                provider_row = cast(_ProviderRow, row)
                base_url_override = provider_row.base_url_override
                if provider_row.api_key_secret_enc:
                    if not encryption_key:
                        raise CredentialUnavailableError(
                            "Cannot resolve stored provider secret for "
                            f"{provider_id!r}: missing gateway encryption key."
                        )
                    try:
                        stored_secret = decrypt_secret(provider_row.api_key_secret_enc, encryption_key)
                    except Exception as exc:
                        raise CredentialUnavailableError(
                            f"Cannot resolve stored provider secret for {provider_id!r}."
                        ) from exc

    if stored_secret is not None:
        return ProviderRuntimeConfig(api_key=stored_secret, base_url_override=base_url_override)

    env_key = provider_env_key(provider_id)
    if env_key is None:
        return ProviderRuntimeConfig(api_key=None, base_url_override=base_url_override)

    try:
        return ProviderRuntimeConfig(
            api_key=credential_proxy.resolve_sync(env_key),
            base_url_override=base_url_override,
        )
    except Exception as exc:
        raise CredentialUnavailableError(
            f"Cannot resolve relay model credential {env_key!r} for provider {provider_id!r}: {exc}"
        ) from exc


async def _get_provider_row(session: AsyncSession, provider_id: str) -> LLMProviderCatalog | None:
    row = await session.get(LLMProviderCatalog, provider_id)
    return row if isinstance(row, LLMProviderCatalog) or row is not None else None
