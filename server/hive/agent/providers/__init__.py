"""LLM Provider registry + model capability table."""

# Lazy imports to avoid circular deps at module load
from typing import TYPE_CHECKING

from hive.agent.providers.base import LLMProvider

if TYPE_CHECKING:
    from hive.agent.providers.anthropic import AnthropicProvider
    from hive.agent.providers.openai_compat import OpenAICompatibleProvider


# Provider name → Provider class (populated at first use)
PROVIDER_REGISTRY: dict[str, type[LLMProvider]] = {}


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


# Model capability table: model_id → {provider, context_window, max_output, cost_in, cost_out, base_url?}
# cost_in / cost_out units: USD per 1M tokens
MODEL_REGISTRY: dict[str, dict] = {
    # Anthropic
    "claude-sonnet-4-6": {
        "provider": "anthropic",
        "context_window": 200_000,
        "max_output": 16_384,
        "cost_in": 3.0,
        "cost_out": 15.0,
    },
    "claude-haiku-4-5-20251001": {
        "provider": "anthropic",
        "context_window": 200_000,
        "max_output": 8_192,
        "cost_in": 0.8,
        "cost_out": 4.0,
    },
    # DeepSeek
    "deepseek-chat": {
        "provider": "deepseek",
        "context_window": 64_000,
        "max_output": 8_192,
        "cost_in": 0.14,
        "cost_out": 0.28,
        "base_url": "https://api.deepseek.com/v1",
    },
    # Qwen (Alibaba DashScope, OpenAI-compatible)
    "qwen-plus": {
        "provider": "qwen",
        "context_window": 131_072,
        "max_output": 8_192,
        "cost_in": 0.8,
        "cost_out": 2.0,
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    "qwen3-max": {
        "provider": "qwen",
        "context_window": 131_072,
        "max_output": 8_192,
        "cost_in": 1.0,
        "cost_out": 4.0,
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    "qwen3.5-plus": {
        "provider": "qwen",
        "context_window": 131_072,
        "max_output": 8_192,
        "cost_in": 0.8,
        "cost_out": 2.0,
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    "MiniMax-M2.5": {
        "provider": "qwen",
        "context_window": 131_072,
        "max_output": 8_192,
        "cost_in": 0.5,
        "cost_out": 1.5,
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    # Ollama (local)
    "ollama/qwen2.5:14b": {
        "provider": "ollama",
        "context_window": 32_000,
        "max_output": 4_096,
        "cost_in": 0,
        "cost_out": 0,
        "base_url": "http://localhost:11434/v1",
    },
}


def create_provider(model: str, api_key: str | None = None) -> LLMProvider:
    """Factory: instantiate the correct Provider for a given model name."""
    info = MODEL_REGISTRY.get(model)
    if not info:
        raise ValueError(f"Unknown model: {model!r}. Available: {list(MODEL_REGISTRY)}")

    _ensure_registry()
    provider_name = info["provider"]
    provider_cls = PROVIDER_REGISTRY.get(provider_name)
    if provider_cls is None:
        raise ValueError(f"Unknown provider: {provider_name!r}")

    return provider_cls(
        model=model,
        api_key=api_key,
        base_url=info.get("base_url"),
    )


__all__ = [
    "AnthropicProvider",
    "LLMProvider",
    "MODEL_REGISTRY",
    "OpenAICompatibleProvider",
    "PROVIDER_REGISTRY",
    "create_provider",
]
