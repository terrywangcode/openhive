"""Stable extension manifest models."""

from hive.extensions.loader import (
    ExtensionLoader,
    ExtensionLoadFailure,
    ExtensionLoadReport,
    ExtensionSource,
    LoadedExtension,
)
from hive.extensions.models import (
    AgentArchetype,
    BlueprintManifest,
    BundleManifest,
    ExtensionManifest,
    ExtensionRuntime,
    ExtensionType,
    InteractionMode,
    PluginManifest,
    SkillPackManifest,
    TrustModel,
    TrustTier,
    parse_extension_manifest,
)
from hive.extensions.policy import extension_enablement_decision

__all__ = [
    "AgentArchetype",
    "BlueprintManifest",
    "BundleManifest",
    "ExtensionLoadFailure",
    "ExtensionLoadReport",
    "ExtensionLoader",
    "ExtensionManifest",
    "ExtensionRuntime",
    "ExtensionSource",
    "ExtensionType",
    "InteractionMode",
    "LoadedExtension",
    "PluginManifest",
    "SkillPackManifest",
    "TrustModel",
    "TrustTier",
    "extension_enablement_decision",
    "parse_extension_manifest",
]
