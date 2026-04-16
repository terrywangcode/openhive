"""Local marketplace catalog models and source-merging service."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal

from packaging.version import Version
from pydantic import BaseModel, ConfigDict, Field

from hive.extensions.loader import ExtensionLoader, ExtensionLoadFailure, ExtensionSource
from hive.extensions.models import ExtensionManifestModel, TrustTier, unwrap_extension_manifest


class MarketplaceSourceType(StrEnum):
    """Source families visible in the Extension Hub."""

    BUILT_IN = "built_in"
    COMMUNITY_REGISTRY = "community_registry"
    PRIVATE_REGISTRY = "private_registry"
    LOCAL_UPLOAD = "local_upload"


class InstallState(StrEnum):
    """Local install lifecycle states for one extension."""

    INSTALLED = "installed"
    FAILED = "failed"
    PENDING = "pending"
    REMOVED = "removed"


class ExtensionCatalogRecord(BaseModel):
    """Merged catalog metadata for one extension entry."""

    model_config = ConfigDict(frozen=True)

    extension_id: str
    extension_type: str
    version: str
    publisher: str
    display_name: str
    description: str
    source_type: MarketplaceSourceType
    source_id: str
    trust_tier: TrustTier
    review_status: str
    runtime: str
    supported_channel_providers: tuple[str, ...] = Field(default_factory=tuple)
    capabilities_provided: tuple[str, ...] = Field(default_factory=tuple)
    capabilities_required: tuple[str, ...] = Field(default_factory=tuple)
    install_ref: str | None = None
    docs_url: str | None = None


class InstalledExtensionRecord(BaseModel):
    """Local operational state for an installed extension."""

    model_config = ConfigDict(frozen=True)

    extension_id: str
    version: str
    installed_from_source_id: str
    installed_from_source_type: MarketplaceSourceType
    install_state: InstallState
    enabled: bool
    installed_at: datetime
    installed_by: str
    local_runtime_ref: str | None = None
    error: str | None = None


class MarketplaceSourceRecord(BaseModel):
    """One configured marketplace source."""

    model_config = ConfigDict(frozen=True)

    source_id: str = Field(min_length=1, max_length=120)
    source_type: MarketplaceSourceType
    display_name: str = Field(min_length=1, max_length=160)
    root_path: Path
    base_url: str | None = None
    enabled: bool = True
    priority: int = 100
    requires_auth: bool = False
    last_sync_at: datetime | None = None
    last_sync_status: str | None = None


class ImportedCatalogMetadata(BaseModel):
    """Optional remote-catalog metadata persisted beside a synced manifest."""

    model_config = ConfigDict(frozen=True)

    review_status: str | None = None
    docs_url: str | None = None


class CatalogMergeResult(BaseModel):
    """Catalog entries plus surfaced load failures."""

    model_config = ConfigDict(frozen=True)

    items: tuple[ExtensionCatalogRecord, ...] = Field(default_factory=tuple)
    failures: tuple[ExtensionLoadFailure, ...] = Field(default_factory=tuple)


class LocalExtensionCatalogService:
    """Merge extension entries from multiple local source roots."""

    def __init__(self, *, loader: ExtensionLoader | None = None) -> None:
        self._loader = loader or ExtensionLoader()

    def list_catalog_entries(self, sources: list[MarketplaceSourceRecord]) -> CatalogMergeResult:
        enabled_sources = sorted(
            (source for source in sources if source.enabled),
            key=lambda item: (item.priority, item.source_id),
        )
        source_lookup = {source.source_id: source for source in enabled_sources}
        loaded_records = []
        failures = []
        for source in enabled_sources:
            load_report = self._loader.load(
                [
                    ExtensionSource(
                        source_id=source.source_id,
                        source_type=_loader_source_type_for(source.source_type),
                        root_path=source.root_path,
                    )
                ]
            )
            loaded_records.extend(load_report.loaded)
            failures.extend(load_report.failures)

        candidates: dict[str, list[ExtensionCatalogRecord]] = {}
        for loaded in loaded_records:
            source = source_lookup[loaded.source_id]
            record = self._catalog_record_for_manifest(
                manifest=loaded.manifest,
                source=source,
                manifest_path=loaded.manifest_path,
            )
            candidates.setdefault(record.extension_id, []).append(record)

        merged = tuple(
            self._select_preferred_record(records, source_lookup)
            for _, records in sorted(candidates.items(), key=lambda item: item[0])
        )
        return CatalogMergeResult(items=merged, failures=tuple(failures))

    @staticmethod
    def list_installed_extensions(
        installed_extensions: list[InstalledExtensionRecord],
    ) -> tuple[InstalledExtensionRecord, ...]:
        return tuple(
            sorted(
                installed_extensions,
                key=lambda item: (item.extension_id, Version(item.version), item.installed_at),
            )
        )

    @staticmethod
    def _catalog_record_for_manifest(
        *,
        manifest: ExtensionManifestModel,
        source: MarketplaceSourceRecord,
        manifest_path: Path,
    ) -> ExtensionCatalogRecord:
        extension = unwrap_extension_manifest(manifest)
        record = ExtensionCatalogRecord(
            extension_id=extension.extension_id,
            extension_type=extension.extension_type.value,
            version=extension.version,
            publisher=extension.publisher,
            display_name=extension.display_name,
            description=extension.description,
            source_type=source.source_type,
            source_id=source.source_id,
            trust_tier=extension.trust_tier,
            review_status=_review_status_for_trust_tier(extension.trust_tier),
            runtime=extension.runtime.value,
            supported_channel_providers=extension.supported_channel_providers,
            capabilities_provided=extension.capabilities_provided,
            capabilities_required=extension.capabilities_required,
            install_ref=str(manifest_path),
            docs_url=_docs_url_for_manifest(manifest_path),
        )
        imported_metadata = load_imported_catalog_metadata(manifest_path)
        if imported_metadata is None:
            return record
        return record.model_copy(update=imported_metadata.model_dump(exclude_none=True))

    @staticmethod
    def _select_preferred_record(
        records: list[ExtensionCatalogRecord],
        source_lookup: dict[str, MarketplaceSourceRecord],
    ) -> ExtensionCatalogRecord:
        top_priority = min(source_lookup[item.source_id].priority for item in records)
        top_records = [item for item in records if source_lookup[item.source_id].priority == top_priority]
        return max(
            top_records,
            key=lambda item: (Version(item.version), item.source_id),
        )


def _loader_source_type_for(source_type: MarketplaceSourceType) -> Literal["builtin", "local", "private"]:
    if source_type == MarketplaceSourceType.BUILT_IN:
        return "builtin"
    if source_type == MarketplaceSourceType.PRIVATE_REGISTRY:
        return "private"
    return "local"


def _review_status_for_trust_tier(trust_tier: TrustTier) -> str:
    if trust_tier == TrustTier.FIRST_PARTY:
        return "first_party"
    if trust_tier == TrustTier.VERIFIED_PUBLIC:
        return "verified"
    if trust_tier == TrustTier.PRIVATE_SIGNED:
        return "signed"
    if trust_tier == TrustTier.PRIVATE_UNREVIEWED:
        return "unreviewed"
    return "experimental"


def _docs_url_for_manifest(manifest_path: Path) -> str | None:
    for filename in ("README.md", "readme.md"):
        candidate = manifest_path.parent / filename
        if candidate.exists():
            return str(candidate)
    return None


def imported_catalog_metadata_path(manifest_path: Path) -> Path:
    """Return the sidecar path used for synced remote-catalog metadata."""
    return manifest_path.parent / ".catalog-metadata.json"


def load_imported_catalog_metadata(manifest_path: Path) -> ImportedCatalogMetadata | None:
    """Load optional remote catalog metadata persisted beside a manifest."""
    metadata_path = imported_catalog_metadata_path(manifest_path)
    if not metadata_path.exists():
        return None

    try:
        payload = metadata_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RuntimeError(f"Failed to read imported catalog metadata {metadata_path}: {exc}") from exc

    try:
        return ImportedCatalogMetadata.model_validate_json(payload)
    except Exception as exc:
        raise RuntimeError(f"Imported catalog metadata file {metadata_path} is not valid JSON.") from exc
