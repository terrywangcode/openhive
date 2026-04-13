"""Tests for hierarchical AI settings resolution."""

import pytest
from packages.shared.api_types import AIProfileReference, AIRoleProfileMap

from hive.agent.ai_settings import (
    build_default_platform_ai_settings,
    build_default_project_ai_settings,
    get_group_scout_profile,
    project_ai_settings_from_config,
    resolve_effective_agent_ai_settings,
)
from hive.agent.config import LLMConfig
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
