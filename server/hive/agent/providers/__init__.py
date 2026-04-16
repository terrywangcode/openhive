"""LLM Provider registry + model capability table."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Protocol

from hive.agent.providers.base import LLMProvider

if TYPE_CHECKING:
    from hive.agent.config import LLMConfig
    from hive.agent.providers.anthropic import AnthropicProvider
    from hive.agent.providers.openai_compat import OpenAICompatibleProvider


class _ProviderFactory(Protocol):
    def __call__(
        self,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> LLMProvider: ...


# Provider name → Provider class (populated at first use)
PROVIDER_REGISTRY: dict[str, _ProviderFactory] = {}


def _ensure_registry() -> None:
    if PROVIDER_REGISTRY:
        return
    from hive.agent.providers.anthropic import AnthropicProvider
    from hive.agent.providers.openai_compat import OpenAICompatibleProvider

    PROVIDER_REGISTRY.update(
        {
            "anthropic": AnthropicProvider,
            "openai": OpenAICompatibleProvider,
            "deepseek": OpenAICompatibleProvider,
            "qwen": OpenAICompatibleProvider,
            "ollama": OpenAICompatibleProvider,
        }
    )


# Model capability table: model_id → {provider, context_window, max_output, base_url?}
# cost_in / cost_out removed — they go stale immediately and are not used in any code path
MODEL_REGISTRY: dict[str, dict] = {
    # Anthropic
    "claude-sonnet-4-6": {
        "provider": "anthropic",
        "context_window": 200_000,
        "max_output": 16_384,
    },
    "claude-haiku-4-5-20251001": {
        "provider": "anthropic",
        "context_window": 200_000,
        "max_output": 8_192,
    },
    # DeepSeek
    "deepseek-chat": {
        "provider": "deepseek",
        "context_window": 64_000,
        "max_output": 8_192,
        "base_url": "https://api.deepseek.com/v1",
    },
    # Qwen (Alibaba DashScope, OpenAI-compatible)
    "qwen-plus": {
        "provider": "qwen",
        "context_window": 131_072,
        "max_output": 8_192,
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    "qwen3-max": {
        "provider": "qwen",
        "context_window": 131_072,
        "max_output": 8_192,
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    "qwen3.5-plus": {
        "provider": "qwen",
        "context_window": 131_072,
        "max_output": 8_192,
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    "MiniMax-M2.5": {
        "provider": "qwen",
        "context_window": 131_072,
        "max_output": 8_192,
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    # Ollama (local)
    "ollama/qwen2.5:14b": {
        "provider": "ollama",
        "context_window": 32_000,
        "max_output": 4_096,
        "base_url": "http://localhost:11434/v1",
    },
}

# Provider name → env var name for base_url override.
# Users can set e.g. DASHSCOPE_BASE_URL to point to a private proxy.
_PROVIDER_BASE_URL_ENV: dict[str, str] = {
    "qwen": "DASHSCOPE_BASE_URL",
    "deepseek": "DEEPSEEK_BASE_URL",
    "openai": "OPENAI_BASE_URL",
    "ollama": "OLLAMA_BASE_URL",
}


def _resolve_base_url(provider_name: str, registry_base_url: str | None) -> str | None:
    """Return base_url for a provider, checking env-var override first."""
    env_key = _PROVIDER_BASE_URL_ENV.get(provider_name)
    if env_key:
        override = os.environ.get(env_key)
        if override:
            return override
    return registry_base_url


def create_provider(
    model_or_config: str | LLMConfig,
    api_key: str | None = None,
    base_url_override: str | None = None,
) -> LLMProvider:
    """Factory: instantiate the correct Provider for a given model or LLMConfig.

    Accepts either:
    - A plain model name string (backward-compatible)
    - An LLMConfig instance (preferred; uses cfg.provider for explicit routing)

    When LLMConfig.provider is set, MODEL_REGISTRY is only consulted for
    base_url / capability metadata — provider routing uses the explicit value.
    Unknown models with an explicit provider are allowed (custom/proxy endpoints).
    """
    from hive.agent.config import LLMConfig as _LLMConfig

    if isinstance(model_or_config, _LLMConfig):
        model = model_or_config.model
        explicit_provider = model_or_config.provider
    else:
        model = model_or_config
        explicit_provider = None

    info = MODEL_REGISTRY.get(model, {})

    if explicit_provider:
        provider_name = explicit_provider
    else:
        provider_name = info.get("provider")
        if not provider_name:
            raise ValueError(
                f"Unknown model: {model!r} and no explicit provider set. "
                f"Available models: {list(MODEL_REGISTRY)} — "
                "or set LLMConfig.provider explicitly."
            )

    _ensure_registry()
    provider_cls = PROVIDER_REGISTRY.get(provider_name)
    if provider_cls is None:
        raise ValueError(
            f"Unknown provider: {provider_name!r}. "
            f"Available: {list(PROVIDER_REGISTRY)}"
        )

    base_url = base_url_override or _resolve_base_url(provider_name, info.get("base_url"))

    return provider_cls(
        model=model,
        api_key=api_key,
        base_url=base_url,
    )


__all__ = [
    "AnthropicProvider",
    "LLMProvider",
    "MODEL_REGISTRY",
    "OpenAICompatibleProvider",
    "PROVIDER_REGISTRY",
    "create_provider",
]
