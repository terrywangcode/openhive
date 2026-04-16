"""Tests for hierarchical AI settings resolution."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from packages.shared.api_types import AIProfileDefinition, AIProfileReference, AIRoleProfileMap

from hive.agent.ai_settings import (
    build_default_platform_ai_settings,
    build_default_project_ai_settings,
    get_agent_ai_override_profile,
    get_group_scout_profile,
    get_platform_ai_settings,
    project_ai_settings_from_config,
    resolve_effective_agent_ai_settings,
    validate_platform_ai_settings,
)
from hive.agent.config import LLMConfig
from hive.agent.provider_catalog import build_default_provider_catalog
from hive.errors import ConfigError


@pytest.fixture
def platform_settings():
    return build_default_platform_ai_settings()


def test_project_ai_settings_defaults_when_llm_block_is_missing(platform_settings):
    settings = project_ai_settings_from_config({}, platform_settings=platform_settings)

    assert settings.default_profile == "balanced"
    assert settings.allowed_profiles == ["economy", "balanced", "premium"]
    assert settings.role_overrides.keeper is None


def test_project_role_override_wins_over_platform_role_default(platform_settings):
    platform_settings = platform_settings.model_copy(
        update={
            "role_defaults": AIRoleProfileMap(
                keeper=AIProfileReference(profile="economy")
            )
        }
    )
    project_settings = build_default_project_ai_settings(platform_settings).model_copy(
        update={
            "role_overrides": AIRoleProfileMap(
                keeper=AIProfileReference(profile="premium")
            )
        }
    )

    resolved = resolve_effective_agent_ai_settings(
        project_id="proj-1",
        agent_id="keeper:proj-1",
        role="keeper",
        platform_settings=platform_settings,
        project_settings=project_settings,
    )

    assert resolved.effective_profile == "premium"
    assert resolved.effective_source == "project_role_override"
    assert resolved.llm_config.model == "claude-sonnet-4-6"


def test_group_scout_override_wins_over_project_role_override(platform_settings):
    project_settings = build_default_project_ai_settings(platform_settings).model_copy(
        update={
            "role_overrides": AIRoleProfileMap(
                scout=AIProfileReference(profile="economy")
            )
        }
    )
    group_config = {"scout": {"llm": {"profile": "premium"}}}

    group_profile = get_group_scout_profile(
        group_config,
        platform_settings=platform_settings,
        project_settings=project_settings,
    )
    resolved = resolve_effective_agent_ai_settings(
        project_id="proj-1",
        agent_id="scout:proj-1:grp-1",
        role="scout",
        platform_settings=platform_settings,
        project_settings=project_settings,
        group_id="chat-1",
        group_profile=group_profile,
    )

    assert resolved.effective_profile == "premium"
    assert resolved.effective_source == "group_scout_override"


def test_empty_group_scout_llm_block_is_treated_as_no_override(platform_settings):
    project_settings = build_default_project_ai_settings(platform_settings)

    group_profile = get_group_scout_profile(
        {"scout": {"llm": {}}},
        platform_settings=platform_settings,
        project_settings=project_settings,
    )

    assert group_profile is None


def test_agent_override_wins_over_group_and_project(platform_settings):
    project_settings = build_default_project_ai_settings(platform_settings)
    resolved = resolve_effective_agent_ai_settings(
        project_id="proj-1",
        agent_id="scout:proj-1:grp-1",
        role="scout",
        platform_settings=platform_settings,
        project_settings=project_settings,
        group_id="chat-1",
        group_profile="economy",
        agent_override_profile="premium",
    )

    assert resolved.effective_profile == "premium"
    assert resolved.effective_source == "agent_override"


def test_explicit_llm_takes_highest_precedence(platform_settings):
    resolved = resolve_effective_agent_ai_settings(
        project_id="proj-1",
        agent_id="keeper:proj-1",
        role="keeper",
        platform_settings=platform_settings,
        explicit_llm=LLMConfig(model="ollama/qwen2.5:14b", provider="ollama", max_tokens=1024),
    )

    assert resolved.effective_profile == "ollama/qwen2.5:14b"
    assert resolved.effective_source == "task_explicit_model"
    assert resolved.llm_config.provider == "ollama"


def test_group_profile_must_be_allowed_by_project(platform_settings):
    project_settings = build_default_project_ai_settings(platform_settings)
    group_config = {"scout": {"llm": {"profile": "long_context"}}}

    with pytest.raises(ConfigError):
        get_group_scout_profile(
            group_config,
            platform_settings=platform_settings,
            project_settings=project_settings,
        )


def test_validate_platform_ai_settings_rejects_disabled_provider_binding(platform_settings):
    catalog = build_default_provider_catalog()
    disabled_qwen = next(entry for entry in catalog if entry.provider_id == "qwen")
    disabled_qwen.enabled = False

    with pytest.raises(ConfigError, match="disabled provider qwen"):
        validate_platform_ai_settings(platform_settings, catalog=catalog)


def test_validate_platform_ai_settings_rejects_disabled_fallback_model(platform_settings):
    catalog = build_default_provider_catalog()
    qwen_entry = next(entry for entry in catalog if entry.provider_id == "qwen")
    fallback_entry = next(model for model in qwen_entry.models if model.model_id == "qwen3.5-plus")
    fallback_entry.enabled = False
    settings = platform_settings.model_copy(
        update={
            "profiles": {
                **platform_settings.profiles,
                "balanced": AIProfileDefinition(
                    model="qwen3-max",
                    fallback_model="qwen3.5-plus",
                    max_tokens=4096,
                    temperature=0.3,
                ),
            }
        }
    )

    with pytest.raises(ConfigError, match="disabled model qwen3.5-plus"):
        validate_platform_ai_settings(settings, catalog=catalog)


@pytest.mark.asyncio
async def test_get_platform_ai_settings_uses_builtin_catalog_when_provider_rows_are_missing():
    session = AsyncMock()
    session.get.return_value = None
    empty_result = MagicMock()
    empty_scalars = MagicMock()
    empty_scalars.all.return_value = []
    empty_result.scalars.return_value = empty_scalars
    session.execute.return_value = empty_result

    settings = await get_platform_ai_settings(session)

    assert settings.default_profile == "balanced"
    assert settings.profiles["premium"].model == "claude-sonnet-4-6"


@pytest.mark.asyncio
async def test_get_agent_ai_override_profile_ignores_non_string_mock_profile():
    session = AsyncMock()
    row = MagicMock()
    row.profile = AsyncMock()
    session.get.return_value = row

    profile = await get_agent_ai_override_profile(session, "keeper:proj-1")

    assert profile is None
