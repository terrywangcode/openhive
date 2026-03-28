"""Tests for LLM provider config refactor — issue #38.

Verifies:
  #38-a  LLMConfig has a provider field (str | None, default None)
  #38-b  create_provider() uses explicit provider when set, ignoring MODEL_REGISTRY
  #38-c  base_url reads env-var override (e.g. DASHSCOPE_BASE_URL) when set
  #38-d  MODEL_REGISTRY entries no longer contain cost_in / cost_out
"""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest


# ---------------------------------------------------------------------------
# #38-a — LLMConfig.provider field
# ---------------------------------------------------------------------------


def test_llm_config_has_provider_field():
    """LLMConfig must have provider: str | None = None."""
    from hive.agent.config import LLMConfig
    import dataclasses

    fields = {f.name: f for f in dataclasses.fields(LLMConfig)}
    assert "provider" in fields, "LLMConfig is missing 'provider' field (issue #38-a)"
    assert fields["provider"].default is None, "LLMConfig.provider default must be None"


def test_llm_config_provider_default_none():
    """LLMConfig() constructed without provider → provider is None."""
    from hive.agent.config import LLMConfig

    cfg = LLMConfig(model="qwen3-max")
    assert cfg.provider is None


def test_llm_config_provider_can_be_set():
    """LLMConfig(provider='anthropic') stores correctly."""
    from hive.agent.config import LLMConfig

    cfg = LLMConfig(model="claude-sonnet-4-6", provider="anthropic")
    assert cfg.provider == "anthropic"


# ---------------------------------------------------------------------------
# #38-b — create_provider() uses explicit provider field
# ---------------------------------------------------------------------------


def test_create_provider_uses_explicit_provider_not_registry():
    """create_provider uses LLMConfig.provider when set, bypassing MODEL_REGISTRY."""
    from hive.agent.config import LLMConfig
    from hive.agent.providers import create_provider

    cfg = LLMConfig(model="my-custom-model", provider="qwen")

    with patch("hive.agent.providers.PROVIDER_REGISTRY") as mock_reg:
        from hive.agent.providers.openai_compat import OpenAICompatibleProvider
        mock_reg.get.return_value = OpenAICompatibleProvider
        # Call with explicit provider; MODEL_REGISTRY should NOT be consulted
        provider = create_provider(cfg, api_key="sk-test")

    # Should have used "qwen" from mock_reg, not looked up "my-custom-model" in MODEL_REGISTRY
    mock_reg.get.assert_called_with("qwen")
    assert provider is not None


def test_create_provider_falls_back_to_registry_when_no_provider():
    """create_provider falls back to MODEL_REGISTRY when LLMConfig.provider is None."""
    from hive.agent.config import LLMConfig
    from hive.agent.providers import create_provider

    cfg = LLMConfig(model="qwen3-max")  # no explicit provider
    provider = create_provider(cfg, api_key="sk-test")
    assert provider is not None


def test_create_provider_string_model_still_works():
    """Backward compat: create_provider(model_str, api_key) still accepted."""
    from hive.agent.providers import create_provider

    # Old callers pass a plain string — must still work
    provider = create_provider("qwen3-max", api_key="sk-test")
    assert provider is not None


# ---------------------------------------------------------------------------
# #38-c — base_url env-var override
# ---------------------------------------------------------------------------


def test_dashscope_base_url_env_override():
    """DASHSCOPE_BASE_URL env var overrides the hardcoded DashScope URL."""
    from hive.agent.config import LLMConfig
    from hive.agent.providers import create_provider
    from hive.agent.providers.openai_compat import OpenAICompatibleProvider

    custom_url = "https://proxy.example.com/v1"
    with patch.dict(os.environ, {"DASHSCOPE_BASE_URL": custom_url}):
        cfg = LLMConfig(model="qwen3-max")
        provider = create_provider(cfg, api_key="sk-test")

    assert isinstance(provider, OpenAICompatibleProvider)
    assert provider.client.base_url is not None
    assert custom_url in str(provider.client.base_url)


# ---------------------------------------------------------------------------
# #38-d — MODEL_REGISTRY must not contain cost_in / cost_out
# ---------------------------------------------------------------------------


def test_model_registry_has_no_cost_fields():
    """MODEL_REGISTRY entries must not contain cost_in or cost_out."""
    from hive.agent.providers import MODEL_REGISTRY

    stale_fields = []
    for model_id, info in MODEL_REGISTRY.items():
        for field in ("cost_in", "cost_out"):
            if field in info:
                stale_fields.append(f"{model_id}.{field}")

    assert not stale_fields, (
        f"MODEL_REGISTRY contains stale cost fields (issue #38-d): {stale_fields}. "
        "Remove cost_in / cost_out — they go stale immediately and are not used."
    )
