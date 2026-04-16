"""Stable backend manifest models for OpenHive extensions."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Any

from packaging.version import InvalidVersion, Version
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ExtensionType(StrEnum):
    """Supported public extension types."""

    PLUGIN = "plugin"
    SKILL_PACK = "skill_pack"
    BUNDLE = "bundle"
    BLUEPRINT = "blueprint"


class ExtensionRuntime(StrEnum):
    """Supported runtime packaging strategies for extensions."""

    BUILTIN = "builtin"
    SANDBOXED_PACKAGE = "sandboxed_package"
    REMOTE_PLUGIN = "remote_plugin"


class TrustTier(StrEnum):
    """Recommended review and trust classification for an extension."""

    FIRST_PARTY = "first_party"
    VERIFIED_PUBLIC = "verified_public"
    PRIVATE_SIGNED = "private_signed"
    PRIVATE_UNREVIEWED = "private_unreviewed"
    EXPERIMENTAL = "experimental"


class AgentArchetype(StrEnum):
    """Supported blueprint archetypes."""

    KEEPER = "keeper"
    SCOUT = "scout"
    WORKER = "worker"
    ANALYST = "analyst"
    REVIEWER = "reviewer"


class InteractionMode(StrEnum):
    """Ways an agent blueprint can be exercised."""

    DIRECT = "direct"
    GROUP = "group"
    SCHEDULED = "scheduled"
    API = "api"
    WORKFLOW = "workflow"


class TrustModel(StrEnum):
    """Identity or trigger boundary a blueprint expects."""

    PERSON_BOUND = "person_bound"
    GROUP_BOUND = "group_bound"
    TOKEN_BOUND = "token_bound"
    SCHEDULE_BOUND = "schedule_bound"


def _stable_id_field() -> Any:
    return Field(
        min_length=3,
        max_length=120,
        pattern=r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$",
    )


class ExtensionManifest(BaseModel):
    """Common manifest envelope shared by all extension types."""

    model_config = ConfigDict(frozen=True)

    extension_id: str = _stable_id_field()
    extension_type: ExtensionType
    version: str = Field(min_length=1, max_length=64)
    publisher: str = Field(min_length=1, max_length=120)
    display_name: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=1000)
    runtime: ExtensionRuntime
    abi_version: int = Field(ge=1)
    trust_tier: TrustTier
    capabilities_provided: tuple[str, ...] = Field(default_factory=tuple)
    capabilities_required: tuple[str, ...] = Field(default_factory=tuple)
    recipe_ids: tuple[str, ...] = Field(default_factory=tuple)
    supported_channel_providers: tuple[str, ...] = Field(default_factory=tuple)
    default_enabled: bool = False
    required_secret_classes: tuple[str, ...] = Field(default_factory=tuple)
    network_mode_hint: str = Field(default="none", min_length=1, max_length=32)
    dependencies: tuple[str, ...] = Field(default_factory=tuple)

    @field_validator("version")
    @classmethod
    def validate_version(cls, value: str) -> str:
        try:
            Version(value)
        except InvalidVersion as exc:
            raise ValueError(f"Invalid semantic version: {value}") from exc
        return value

    @field_validator(
        "capabilities_provided",
        "capabilities_required",
        "recipe_ids",
        "supported_channel_providers",
        "required_secret_classes",
        "dependencies",
        mode="before",
    )
    @classmethod
    def coerce_string_sequences(cls, value: object) -> tuple[str, ...]:
        return _normalize_string_sequence(value)


class PluginManifest(BaseModel):
    """Manifest for a plugin extension."""

    model_config = ConfigDict(frozen=True)

    extension: ExtensionManifest

    @model_validator(mode="after")
    def validate_extension_type(self) -> PluginManifest:
        _ensure_extension_type(self.extension, ExtensionType.PLUGIN)
        return self


class SkillPackManifest(BaseModel):
    """Manifest for one reusable skill pack."""

    model_config = ConfigDict(frozen=True)

    extension: ExtensionManifest
    skill_names: tuple[str, ...] = Field(min_length=1)
    recommended_capability_bundles: tuple[str, ...] = Field(default_factory=tuple)
    evolution_allowed: bool = False

    @field_validator("skill_names", "recommended_capability_bundles", mode="before")
    @classmethod
    def coerce_string_sequences(cls, value: object) -> tuple[str, ...]:
        return _normalize_string_sequence(value)

    @model_validator(mode="after")
    def validate_extension_type(self) -> SkillPackManifest:
        _ensure_extension_type(self.extension, ExtensionType.SKILL_PACK)
        return self


class BundleManifest(BaseModel):
    """Manifest for one installable bundle of extensions."""

    model_config = ConfigDict(frozen=True)

    extension: ExtensionManifest
    included_extensions: tuple[str, ...] = Field(min_length=1)
    default_capability_bundle_ids: tuple[str, ...] = Field(default_factory=tuple)
    default_recipe_ids: tuple[str, ...] = Field(default_factory=tuple)
    dashboard_presets: tuple[str, ...] = Field(default_factory=tuple)

    @field_validator(
        "included_extensions",
        "default_capability_bundle_ids",
        "default_recipe_ids",
        "dashboard_presets",
        mode="before",
    )
    @classmethod
    def coerce_string_sequences(cls, value: object) -> tuple[str, ...]:
        return _normalize_string_sequence(value)

    @model_validator(mode="after")
    def validate_extension_type(self) -> BundleManifest:
        _ensure_extension_type(self.extension, ExtensionType.BUNDLE)
        return self


class BlueprintManifest(BaseModel):
    """Manifest for a project or agent blueprint."""

    model_config = ConfigDict(frozen=True)

    extension: ExtensionManifest
    archetype: AgentArchetype
    interaction_modes: tuple[InteractionMode, ...] = Field(min_length=1)
    trust_model: TrustModel
    default_bundle_ids: tuple[str, ...] = Field(default_factory=tuple)
    default_extension_ids: tuple[str, ...] = Field(default_factory=tuple)
    default_channel_provider_ids: tuple[str, ...] = Field(default_factory=tuple)

    @field_validator(
        "interaction_modes",
        "default_bundle_ids",
        "default_extension_ids",
        "default_channel_provider_ids",
        mode="before",
    )
    @classmethod
    def coerce_sequences(cls, value: object) -> tuple[str, ...]:
        return _normalize_string_sequence(value)

    @model_validator(mode="after")
    def validate_extension_type(self) -> BlueprintManifest:
        _ensure_extension_type(self.extension, ExtensionType.BLUEPRINT)
        return self


ExtensionManifestModel = PluginManifest | SkillPackManifest | BundleManifest | BlueprintManifest


def unwrap_extension_manifest(manifest: ExtensionManifest | ExtensionManifestModel) -> ExtensionManifest:
    """Return the shared extension envelope regardless of concrete manifest wrapper."""
    if isinstance(manifest, ExtensionManifest):
        return manifest
    return manifest.extension


def parse_extension_manifest(payload: Mapping[str, object]) -> ExtensionManifestModel:
    """Parse a manifest payload into the appropriate strongly typed model."""
    extension_payload = payload.get("extension")
    if not isinstance(extension_payload, Mapping):
        raise ValueError("Manifest payload must include an 'extension' object.")

    extension_type = extension_payload.get("extension_type")
    try:
        parsed_type = ExtensionType(extension_type)
    except ValueError as exc:
        raise ValueError(f"Unknown extension_type: {extension_type!r}") from exc

    model_by_type: dict[ExtensionType, type[ExtensionManifestModel]] = {
        ExtensionType.PLUGIN: PluginManifest,
        ExtensionType.SKILL_PACK: SkillPackManifest,
        ExtensionType.BUNDLE: BundleManifest,
        ExtensionType.BLUEPRINT: BlueprintManifest,
    }
    return model_by_type[parsed_type].model_validate(payload)


def _normalize_string_sequence(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        items = (value,)
    elif isinstance(value, Sequence):
        items = tuple(value)
    else:
        raise TypeError("Expected a string or a sequence of strings.")

    normalized: list[str] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, str):
            raise TypeError("Expected a string or a sequence of strings.")
        if item in seen:
            raise ValueError(f"Found duplicate value {item!r}.")
        seen.add(item)
        normalized.append(item)
    return tuple(normalized)


def _ensure_extension_type(
    extension: ExtensionManifest,
    expected_type: ExtensionType,
) -> None:
    if extension.extension_type != expected_type:
        raise ValueError(
            "Manifest extension_type mismatch: "
            f"expected {expected_type.value!r}, got {extension.extension_type.value!r}."
        )
