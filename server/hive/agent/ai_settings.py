"""Shared AI settings models, persistence helpers, and resolution logic."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from inspect import isawaitable
from typing import Any, Literal, Protocol, cast

from packages.shared.api_types import (
    AIProfileDefinition,
    AIProfileReference,
    AIRoleProfileMap,
    AISettingsSourceEntry,
    EffectiveAgentAISettings,
    PlatformAISettings,
    ProjectAISettings,
    ProjectAISettingsResponse,
    ResolvedLLMConfig,
)
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from hive.agent.config import LLMConfig, RetryConfig
from hive.agent.provider_catalog import (
    ProviderCatalogEntry,
    build_default_provider_catalog,
    get_platform_provider_catalog,
    is_provider_model_enabled,
)
from hive.agent.providers import MODEL_REGISTRY
from hive.db.models import AgentAIOverride, PlatformAIConfig
from hive.errors import ConfigError

PLATFORM_AI_CONFIG_ID = "default"
_DEFAULT_PROJECT_ALLOWED_PROFILES = ("economy", "balanced", "premium")
_ROLE_NAMES: tuple[Literal["queen", "keeper", "scout", "worker", "forager"], ...] = (
    "queen",
    "keeper",
    "scout",
    "worker",
    "forager",
)
_KNOWN_PROVIDER_NAMES = {info.get("provider") for info in MODEL_REGISTRY.values()} | {"openai"}
_KNOWN_PROVIDER_NAMES.discard(None)

RoleName = Literal["queen", "keeper", "scout", "worker", "forager"]


class _PlatformAIConfigRow(Protocol):
    default_profile: str
    role_defaults: Mapping[str, Any] | None
    profiles: Mapping[str, Any]
    updated_by: str | None
    updated_at: object


class _MutablePlatformAIConfigRow(Protocol):
    default_profile: str
    role_defaults: dict[str, Any]
    profiles: dict[str, dict[str, Any]]
    updated_by: str | None


class _AgentAIOverrideRow(Protocol):
    profile: str


_DEFAULT_PLATFORM_AI_SETTINGS = PlatformAISettings(
    default_profile="balanced",
    role_defaults=AIRoleProfileMap(),
    profiles={
        "economy": AIProfileDefinition(
            model="qwen-plus",
            max_tokens=4096,
            temperature=0.2,
        ),
        "balanced": AIProfileDefinition(
            model="qwen3-max",
            max_tokens=4096,
            temperature=0.3,
        ),
        "premium": AIProfileDefinition(
            model="claude-sonnet-4-6",
            max_tokens=8192,
            temperature=0.2,
        ),
        "long_context": AIProfileDefinition(
            model="qwen3.5-plus",
            max_tokens=8192,
            temperature=0.2,
        ),
    },
)


def build_default_platform_ai_settings() -> PlatformAISettings:
    """Return the built-in platform AI settings fallback."""
    return _DEFAULT_PLATFORM_AI_SETTINGS.model_copy(deep=True)


def build_default_project_ai_settings(
    platform_settings: PlatformAISettings | None = None,
) -> ProjectAISettings:
    """Return the canonical project AI settings block written into config.yaml."""
    platform = platform_settings or build_default_platform_ai_settings()
    allowed_profiles = [
        profile_name
        for profile_name in _DEFAULT_PROJECT_ALLOWED_PROFILES
        if profile_name in platform.profiles
    ]
    if not allowed_profiles:
        allowed_profiles = list(platform.profiles)

    default_profile = "balanced" if "balanced" in allowed_profiles else allowed_profiles[0]
    return ProjectAISettings(
        default_profile=default_profile,
        allowed_profiles=allowed_profiles,
        role_overrides=AIRoleProfileMap(),
    )


def validate_platform_ai_settings(
    settings: PlatformAISettings,
    *,
    catalog: Sequence[ProviderCatalogEntry] | None = None,
) -> PlatformAISettings:
    """Validate platform settings against the supported provider and model catalog."""
    effective_catalog = list(catalog) if catalog is not None else build_default_provider_catalog()
    for profile_name, profile in settings.profiles.items():
        _validate_profile_definition(profile_name, profile, catalog=effective_catalog)
    return settings


def validate_project_ai_settings(
    settings: ProjectAISettings,
    platform_settings: PlatformAISettings,
) -> ProjectAISettings:
    """Validate project settings against the admin-managed platform profile catalog."""
    platform_profile_names = set(platform_settings.profiles)

    missing_allowed = [name for name in settings.allowed_profiles if name not in platform_profile_names]
    if missing_allowed:
        raise ConfigError(
            "Project allowed_profiles reference unknown platform profiles: "
            + ", ".join(sorted(missing_allowed))
        )

    for role_name in _ROLE_NAMES:
        ref = settings.role_overrides.get_for_role(role_name)
        if ref is not None and ref.profile not in platform_profile_names:
            raise ConfigError(
                f"Project role override for {role_name} references unknown platform profile: {ref.profile}"
            )

    return settings


def platform_ai_settings_from_row(
    row: PlatformAIConfig | None,
    *,
    catalog: Sequence[ProviderCatalogEntry] | None = None,
) -> PlatformAISettings:
    """Convert the DB row into validated API/settings models."""
    if row is None:
        return validate_platform_ai_settings(
            build_default_platform_ai_settings(),
            catalog=catalog,
        )

    payload = _platform_ai_row_payload(row)
    if payload is None:
        return validate_platform_ai_settings(
            build_default_platform_ai_settings(),
            catalog=catalog,
        )

    try:
        settings = PlatformAISettings.model_validate(payload)
    except ValidationError as exc:
        raise ConfigError(f"Invalid platform AI settings in database: {exc}") from exc
    return validate_platform_ai_settings(settings, catalog=catalog)


async def get_platform_ai_settings(session: AsyncSession) -> PlatformAISettings:
    """Load the validated platform AI settings, or built-in defaults when absent."""
    row = await _get_platform_ai_config(session, PLATFORM_AI_CONFIG_ID)
    catalog = await get_platform_provider_catalog(session)
    return platform_ai_settings_from_row(row, catalog=catalog)


async def upsert_platform_ai_settings(
    session: AsyncSession,
    settings: PlatformAISettings,
    *,
    updated_by: str,
) -> PlatformAIConfig:
    """Create or update the singleton platform AI settings row."""
    catalog = await get_platform_provider_catalog(session)
    validated = validate_platform_ai_settings(settings, catalog=catalog)
    row_model = await _get_platform_ai_config(session, PLATFORM_AI_CONFIG_ID)
    if row_model is None:
        row_model = PlatformAIConfig(
            id=PLATFORM_AI_CONFIG_ID,
            default_profile=validated.default_profile,
            role_defaults=validated.role_defaults.model_dump(exclude_none=True),
            profiles=_dump_profiles(validated.profiles),
            updated_by=updated_by,
        )
        session.add(row_model)
    else:
        row = _as_mutable_platform_ai_row(row_model)
        row.default_profile = validated.default_profile
        row.role_defaults = validated.role_defaults.model_dump(exclude_none=True)
        row.profiles = _dump_profiles(validated.profiles)
        row.updated_by = updated_by
    await session.flush()
    return row_model


async def get_agent_ai_override_profile(
    session: AsyncSession,
    agent_id: str,
) -> str | None:
    """Return the persisted per-agent profile override when one exists."""
    row = await _get_agent_ai_override(session, agent_id)
    if row is None:
        return None
    profile = _as_agent_ai_override_row(row).profile
    return profile if isinstance(profile, str) else None


def project_ai_settings_from_config(
    project_config: Mapping[str, Any],
    *,
    platform_settings: PlatformAISettings,
) -> ProjectAISettings:
    """Parse the project config.yaml llm block into a validated canonical model."""
    defaults = build_default_project_ai_settings(platform_settings)
    raw_llm = project_config.get("llm")
    if not isinstance(raw_llm, Mapping):
        return defaults

    normalized = {
        "default_profile": raw_llm.get("default_profile", defaults.default_profile),
        "allowed_profiles": raw_llm.get("allowed_profiles", defaults.allowed_profiles),
        "role_overrides": raw_llm.get("role_overrides", {}),
    }
    try:
        settings = ProjectAISettings.model_validate(normalized)
    except ValidationError as exc:
        raise ConfigError(f"Invalid project AI settings in config.yaml: {exc}") from exc
    return validate_project_ai_settings(settings, platform_settings)


def build_project_ai_settings_response(
    project_id: str,
    project_config: Mapping[str, Any],
    *,
    platform_settings: PlatformAISettings,
) -> ProjectAISettingsResponse:
    """Return the project AI settings payload used by the project settings UI."""
    settings = project_ai_settings_from_config(project_config, platform_settings=platform_settings)
    return ProjectAISettingsResponse(
        project_id=project_id,
        settings=settings,
        available_profiles=platform_settings.profiles,
        platform_default_profile=platform_settings.default_profile,
        platform_role_defaults=platform_settings.role_defaults,
    )


def apply_project_ai_settings_to_config(
    project_config: Mapping[str, Any],
    settings: ProjectAISettings,
) -> dict[str, Any]:
    """Return a config.yaml payload with the canonical llm block written in."""
    updated = dict(project_config)
    updated["llm"] = settings.model_dump(exclude_none=True)
    return updated


def get_group_scout_profile(
    group_config: Mapping[str, Any],
    *,
    platform_settings: PlatformAISettings,
    project_settings: ProjectAISettings,
) -> str | None:
    """Return the optional group-level Scout override profile from group config.yaml."""
    scout = group_config.get("scout")
    if not isinstance(scout, Mapping):
        return None

    raw_llm = scout.get("llm")
    if not isinstance(raw_llm, Mapping):
        return None
    if not raw_llm:
        return None

    try:
        reference = AIProfileReference.model_validate(raw_llm)
    except ValidationError as exc:
        raise ConfigError(f"Invalid group Scout AI settings in config.yaml: {exc}") from exc

    if reference.profile not in platform_settings.profiles:
        raise ConfigError(
            f"Group Scout AI settings reference unknown platform profile: {reference.profile}"
        )
    if reference.profile not in project_settings.allowed_profiles:
        raise ConfigError(
            f"Group Scout AI settings reference profile not allowed by the project: {reference.profile}"
        )
    return reference.profile


def resolve_effective_agent_ai_settings(
    *,
    project_id: str,
    agent_id: str,
    role: RoleName,
    platform_settings: PlatformAISettings,
    project_settings: ProjectAISettings | None = None,
    group_id: str | None = None,
    group_profile: str | None = None,
    agent_override_profile: str | None = None,
    explicit_llm: LLMConfig | None = None,
) -> EffectiveAgentAISettings:
    """Resolve one effective runtime LLMConfig plus explainable source metadata."""
    if explicit_llm is not None:
        return EffectiveAgentAISettings(
            agent_id=agent_id,
            project_id=project_id,
            role=role,
            group_id=group_id,
            effective_profile=explicit_llm.model,
            effective_source="task_explicit_model",
            llm_config=ResolvedLLMConfig(
                model=explicit_llm.model,
                provider=explicit_llm.provider,
                fallback_model=explicit_llm.fallback_model,
                max_tokens=explicit_llm.max_tokens,
                temperature=explicit_llm.temperature,
            ),
            source_chain=[
                AISettingsSourceEntry(
                    layer="task_explicit_model",
                    profile=explicit_llm.model,
                    selected=True,
                )
            ],
        )

    effective_project_settings = project_settings or build_default_project_ai_settings(platform_settings)
    validate_project_ai_settings(effective_project_settings, platform_settings)

    chain: list[AISettingsSourceEntry] = [
        AISettingsSourceEntry(layer="platform_default", profile=platform_settings.default_profile),
    ]

    platform_role_ref = platform_settings.role_defaults.get_for_role(role)
    if platform_role_ref is not None:
        chain.append(
            AISettingsSourceEntry(layer="platform_role_default", profile=platform_role_ref.profile)
        )

    chain.append(
        AISettingsSourceEntry(layer="project_default", profile=effective_project_settings.default_profile)
    )

    project_role_ref = effective_project_settings.role_overrides.get_for_role(role)
    if project_role_ref is not None:
        chain.append(
            AISettingsSourceEntry(layer="project_role_override", profile=project_role_ref.profile)
        )

    if role == "scout" and group_profile is not None:
        chain.append(AISettingsSourceEntry(layer="group_scout_override", profile=group_profile))

    if agent_override_profile is not None:
        if agent_override_profile not in platform_settings.profiles:
            raise ConfigError(
                f"Agent override references unknown platform profile: {agent_override_profile}"
            )
        chain.append(AISettingsSourceEntry(layer="agent_override", profile=agent_override_profile))

    selected_entry = chain[-1]
    selected_entry.selected = True
    llm_config = _llm_config_from_profile(platform_settings.profiles[selected_entry.profile])

    return EffectiveAgentAISettings(
        agent_id=agent_id,
        project_id=project_id,
        role=role,
        group_id=group_id,
        effective_profile=selected_entry.profile,
        effective_source=selected_entry.layer,
        llm_config=ResolvedLLMConfig(
            model=llm_config.model,
            provider=llm_config.provider,
            fallback_model=llm_config.fallback_model,
            max_tokens=llm_config.max_tokens,
            temperature=llm_config.temperature,
        ),
        source_chain=chain,
    )


async def resolve_keeper_ai_settings(
    session: AsyncSession,
    *,
    project_id: str,
    project_config: Mapping[str, Any],
) -> EffectiveAgentAISettings:
    """Resolve effective AI settings for one Keeper agent."""
    platform_settings = await get_platform_ai_settings(session)
    project_settings = project_ai_settings_from_config(
        project_config,
        platform_settings=platform_settings,
    )
    agent_id = f"keeper:{project_id}"
    agent_override_profile = await get_agent_ai_override_profile(session, agent_id)
    return resolve_effective_agent_ai_settings(
        project_id=project_id,
        agent_id=agent_id,
        role="keeper",
        platform_settings=platform_settings,
        project_settings=project_settings,
        agent_override_profile=agent_override_profile,
    )


async def resolve_scout_ai_settings(
    session: AsyncSession,
    *,
    project_id: str,
    group_id: str,
    group_config: Mapping[str, Any],
    group_uuid: str | None = None,
    project_config: Mapping[str, Any] | None = None,
) -> EffectiveAgentAISettings:
    """Resolve effective AI settings for one Scout agent."""
    platform_settings = await get_platform_ai_settings(session)
    effective_project_config = project_config or {}
    project_settings = project_ai_settings_from_config(
        effective_project_config,
        platform_settings=platform_settings,
    )
    group_profile = get_group_scout_profile(
        group_config,
        platform_settings=platform_settings,
        project_settings=project_settings,
    )
    agent_id = f"scout:{project_id}:{group_uuid or group_id}"
    agent_override_profile = await get_agent_ai_override_profile(session, agent_id)
    return resolve_effective_agent_ai_settings(
        project_id=project_id,
        agent_id=agent_id,
        role="scout",
        platform_settings=platform_settings,
        project_settings=project_settings,
        group_id=group_id,
        group_profile=group_profile,
        agent_override_profile=agent_override_profile,
    )


async def resolve_queen_ai_settings(session: AsyncSession) -> EffectiveAgentAISettings:
    """Resolve effective AI settings for the platform-level Queen agent."""
    platform_settings = await get_platform_ai_settings(session)
    agent_id = "queen:__platform__"
    agent_override_profile = await get_agent_ai_override_profile(session, agent_id)
    return resolve_effective_agent_ai_settings(
        project_id="__platform__",
        agent_id=agent_id,
        role="queen",
        platform_settings=platform_settings,
        agent_override_profile=agent_override_profile,
    )


def llm_config_from_effective_settings(settings: EffectiveAgentAISettings) -> LLMConfig:
    """Convert the resolved API payload into the runtime dataclass."""
    return LLMConfig(
        model=settings.llm_config.model,
        provider=settings.llm_config.provider,
        fallback_model=settings.llm_config.fallback_model,
        max_tokens=settings.llm_config.max_tokens,
        temperature=settings.llm_config.temperature,
        retry_config=RetryConfig(),
    )


def _dump_profiles(profiles: Mapping[str, AIProfileDefinition]) -> dict[str, dict[str, Any]]:
    return {
        name: profile.model_dump(exclude_none=True)
        for name, profile in profiles.items()
    }


def _validate_profile_definition(
    profile_name: str,
    profile: AIProfileDefinition,
    *,
    catalog: Sequence[ProviderCatalogEntry],
) -> None:
    if profile.model not in MODEL_REGISTRY:
        raise ConfigError(f"AI profile {profile_name!r} references unknown model: {profile.model}")
    if profile.fallback_model is not None and profile.fallback_model not in MODEL_REGISTRY:
        raise ConfigError(
            f"AI profile {profile_name!r} references unknown fallback model: {profile.fallback_model}"
        )
    if profile.provider is not None and profile.provider not in _KNOWN_PROVIDER_NAMES:
        raise ConfigError(
            f"AI profile {profile_name!r} references unknown provider: {profile.provider}"
        )
    primary_provider_id = _provider_id_for_model(profile.model, profile.provider)
    _validate_catalog_binding(
        profile_name,
        field_name="model",
        model_id=profile.model,
        provider_id=primary_provider_id,
        catalog=catalog,
    )
    if profile.fallback_model is not None:
        fallback_provider_id = _provider_id_for_model(profile.fallback_model, profile.provider)
        _validate_catalog_binding(
            profile_name,
            field_name="fallback_model",
            model_id=profile.fallback_model,
            provider_id=fallback_provider_id,
            catalog=catalog,
        )


def _llm_config_from_profile(profile: AIProfileDefinition) -> LLMConfig:
    return LLMConfig(
        model=profile.model,
        provider=profile.provider,
        fallback_model=profile.fallback_model,
        max_tokens=profile.max_tokens,
        temperature=profile.temperature,
        retry_config=RetryConfig(),
    )


async def _call_session_get(
    session: AsyncSession,
    model: type[PlatformAIConfig] | type[AgentAIOverride],
    primary_key: str,
) -> PlatformAIConfig | AgentAIOverride | None:
    result = session.get(model, primary_key)
    if isawaitable(result):
        return await result
    return result


async def _get_platform_ai_config(session: AsyncSession, primary_key: str) -> PlatformAIConfig | None:
    row = await _call_session_get(session, PlatformAIConfig, primary_key)
    return cast(PlatformAIConfig | None, row)


async def _get_agent_ai_override(session: AsyncSession, primary_key: str) -> AgentAIOverride | None:
    row = await _call_session_get(session, AgentAIOverride, primary_key)
    return cast(AgentAIOverride | None, row)


def _platform_ai_row_payload(row: PlatformAIConfig | None) -> dict[str, Any] | None:
    if row is None:
        return None

    row_view = _as_platform_ai_row(row)
    default_profile = row_view.default_profile
    role_defaults = getattr(row, "role_defaults", None)
    profiles = getattr(row, "profiles", None)
    updated_at = row_view.updated_at
    updated_by = row_view.updated_by

    if not isinstance(default_profile, str):
        return None
    if role_defaults is not None and not isinstance(role_defaults, Mapping):
        return None
    if not isinstance(profiles, Mapping):
        return None
    if updated_by is not None and not isinstance(updated_by, str):
        return None

    return {
        "default_profile": default_profile,
        "role_defaults": role_defaults or {},
        "profiles": profiles,
        "updated_at": updated_at,
        "updated_by": updated_by,
    }


def _as_platform_ai_row(row: PlatformAIConfig) -> _PlatformAIConfigRow:
    return cast(_PlatformAIConfigRow, row)


def _as_mutable_platform_ai_row(row: PlatformAIConfig) -> _MutablePlatformAIConfigRow:
    return cast(_MutablePlatformAIConfigRow, row)


def _as_agent_ai_override_row(row: AgentAIOverride) -> _AgentAIOverrideRow:
    return cast(_AgentAIOverrideRow, row)


def _provider_id_for_model(model_id: str, explicit_provider: str | None) -> str:
    if explicit_provider is not None:
        return explicit_provider
    return str(MODEL_REGISTRY[model_id]["provider"])


def _validate_catalog_binding(
    profile_name: str,
    *,
    field_name: str,
    model_id: str,
    provider_id: str,
    catalog: Sequence[ProviderCatalogEntry],
) -> None:
    if is_provider_model_enabled(catalog, provider_id=provider_id, model_id=model_id):
        return

    provider_entry = next((entry for entry in catalog if entry.provider_id == provider_id), None)
    if provider_entry is None:
        raise ConfigError(
            f"AI profile {profile_name!r} references provider not approved by the platform "
            f"for {field_name}: {provider_id}"
        )
    if not provider_entry.enabled:
        raise ConfigError(
            f"AI profile {profile_name!r} references disabled provider {provider_id} "
            f"for {field_name}: {model_id}"
        )

    model_entry = next((entry for entry in provider_entry.models if entry.model_id == model_id), None)
    if model_entry is None:
        raise ConfigError(
            f"AI profile {profile_name!r} references model {model_id} that is not approved "
            f"for provider {provider_id}"
        )
    raise ConfigError(
        f"AI profile {profile_name!r} references disabled model {model_id} "
        f"for provider {provider_id}"
    )
