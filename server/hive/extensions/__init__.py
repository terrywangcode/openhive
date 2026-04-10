"""Stable extension manifest models."""

from hive.extensions.catalog import (
    CatalogMergeResult,
    ExtensionCatalogRecord,
    InstalledExtensionRecord,
    InstallState,
    LocalExtensionCatalogService,
    MarketplaceSourceRecord,
    MarketplaceSourceType,
)
from hive.extensions.hub import (
    CatalogEntryNotFoundError,
    ExtensionCatalogQuery,
    ExtensionEnablementNotAllowedError,
    InstalledExtensionNotFoundError,
    LocalExtensionMarketplaceService,
    build_default_marketplace_sources,
    build_local_extension_marketplace_service,
)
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
from hive.extensions.state import InstalledExtensionStateStore

__all__ = [
    "AgentArchetype",
    "BlueprintManifest",
    "BundleManifest",
    "CatalogMergeResult",
    "CatalogEntryNotFoundError",
    "ExtensionLoadFailure",
    "ExtensionLoadReport",
    "ExtensionLoader",
    "ExtensionCatalogRecord",
    "ExtensionCatalogQuery",
    "ExtensionManifest",
    "ExtensionRuntime",
    "ExtensionSource",
    "ExtensionEnablementNotAllowedError",
    "ExtensionType",
    "InstallState",
    "InstalledExtensionRecord",
    "InstalledExtensionNotFoundError",
    "InstalledExtensionStateStore",
    "InteractionMode",
    "LocalExtensionCatalogService",
    "LocalExtensionMarketplaceService",
    "LoadedExtension",
    "MarketplaceSourceRecord",
    "MarketplaceSourceType",
    "PluginManifest",
    "SkillPackManifest",
    "TrustModel",
    "TrustTier",
    "build_default_marketplace_sources",
    "build_local_extension_marketplace_service",
    "extension_enablement_decision",
    "parse_extension_manifest",
]
