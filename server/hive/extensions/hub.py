"""Local marketplace service for catalog, install, and enable flows."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import yaml

from hive.extensions.catalog import (
    ExtensionCatalogRecord,
    InstalledExtensionRecord,
    InstallState,
    LocalExtensionCatalogService,
    MarketplaceSourceRecord,
    MarketplaceSourceType,
)
from hive.extensions.models import ExtensionManifestModel, TrustTier, parse_extension_manifest
from hive.extensions.policy import extension_enablement_decision, extension_installation_decision
from hive.extensions.state import InstalledExtensionStateStore
from hive.policy import PolicyDecision, PolicyEffect


class ExtensionMarketplaceError(Exception):
    """Base error for local marketplace operations."""


class CatalogEntryNotFoundError(ExtensionMarketplaceError):
    """Raised when a catalog entry cannot be resolved for an action."""


class InstalledExtensionNotFoundError(ExtensionMarketplaceError):
    """Raised when a local install record does not exist."""


class ExtensionInstallationNotAllowedError(ExtensionMarketplaceError):
    """Raised when policy blocks an extension installation request."""

    def __init__(self, decision: PolicyDecision) -> None:
        super().__init__(decision.reason)
        self.decision = decision


class ExtensionEnablementNotAllowedError(ExtensionMarketplaceError):
    """Raised when policy blocks an extension enablement request."""

    def __init__(self, decision: PolicyDecision) -> None:
        super().__init__(decision.reason)
        self.decision = decision


@dataclass(frozen=True)
class ExtensionCatalogQuery:
    """Optional filters for the merged catalog listing."""

    extension_type: str | None = None
    source_type: MarketplaceSourceType | None = None
    trust_tier: TrustTier | None = None
    installed: bool | None = None
    enabled: bool | None = None
    q: str | None = None
    channel_provider: str | None = None


class LocalExtensionMarketplaceService:
    """Serve preview-era local marketplace install and enable workflows."""

    def __init__(
        self,
        *,
        sources: list[MarketplaceSourceRecord],
        install_store: InstalledExtensionStateStore,
        catalog_service: LocalExtensionCatalogService | None = None,
    ) -> None:
        self._sources = tuple(sorted(sources, key=lambda item: (item.priority, item.source_id)))
        self._source_lookup = {source.source_id: source for source in self._sources}
        self._install_store = install_store
        self._catalog_service = catalog_service or LocalExtensionCatalogService()

    def list_catalog_entries(
        self,
        query: ExtensionCatalogQuery | None = None,
    ) -> tuple[ExtensionCatalogRecord, ...]:
        effective_query = query or ExtensionCatalogQuery()
        merged = self._catalog_service.list_catalog_entries(list(self._sources))
        installed_lookup = {
            record.extension_id: record
            for record in self.list_installed_extensions()
            if record.install_state != InstallState.REMOVED
        }
        filtered = [
            item
            for item in merged.items
            if self._matches_query(item, installed_lookup.get(item.extension_id), effective_query)
        ]
        return tuple(filtered)

    def list_installed_extensions(self) -> tuple[InstalledExtensionRecord, ...]:
        return self._install_store.list_records()

    def install_extension(
        self,
        *,
        source_id: str,
        extension_id: str,
        version: str,
        installed_by: str,
    ) -> InstalledExtensionRecord:
        catalog_entry = self._require_catalog_entry(
            extension_id=extension_id,
            source_id=source_id,
            version=version,
        )
        manifest = self._load_manifest_for_catalog_entry(catalog_entry)
        decision = extension_installation_decision(
            manifest,
            source_type=catalog_entry.source_type,
        )
        if decision.effect in {PolicyEffect.DENY, PolicyEffect.REQUIRE_APPROVAL}:
            raise ExtensionInstallationNotAllowedError(decision)
        existing = self._install_store.get_record(extension_id)
        if existing is not None and existing.version == version and existing.installed_from_source_id == source_id:
            return existing

        record = InstalledExtensionRecord(
            extension_id=catalog_entry.extension_id,
            version=catalog_entry.version,
            installed_from_source_id=catalog_entry.source_id,
            installed_from_source_type=catalog_entry.source_type,
            install_state=InstallState.INSTALLED,
            enabled=False,
            installed_at=datetime.now(UTC).replace(tzinfo=None, microsecond=0),
            installed_by=installed_by,
            local_runtime_ref=catalog_entry.install_ref,
            error=None,
        )
        return self._install_store.save_record(record)

    def set_enabled(
        self,
        *,
        extension_id: str,
        enabled: bool,
    ) -> tuple[InstalledExtensionRecord, PolicyDecision | None]:
        record = self._install_store.get_record(extension_id)
        if record is None:
            raise InstalledExtensionNotFoundError(
                f"Installed extension {extension_id!r} was not found."
            )

        if not enabled:
            updated = record.model_copy(update={"enabled": False})
            return self._install_store.save_record(updated), None

        manifest = self._load_manifest_for_record(record)
        decision = extension_enablement_decision(manifest)
        if decision.effect in {PolicyEffect.DENY, PolicyEffect.REQUIRE_APPROVAL}:
            raise ExtensionEnablementNotAllowedError(decision)

        updated = record.model_copy(update={"enabled": True, "error": None})
        return self._install_store.save_record(updated), decision

    def _require_catalog_entry(
        self,
        *,
        extension_id: str,
        source_id: str,
        version: str,
    ) -> ExtensionCatalogRecord:
        for item in self.list_catalog_entries():
            if (
                item.extension_id == extension_id
                and item.source_id == source_id
                and item.version == version
            ):
                return item
        raise CatalogEntryNotFoundError(
            f"Catalog entry {extension_id!r} from source {source_id!r} at version {version!r} was not found."
        )

    def _load_manifest_for_record(
        self,
        record: InstalledExtensionRecord,
    ) -> ExtensionManifestModel:
        if record.local_runtime_ref:
            manifest_path = Path(record.local_runtime_ref)
            if manifest_path.exists():
                return _load_manifest_from_path(manifest_path)

        source = self._source_lookup.get(record.installed_from_source_id)
        if source is None:
            raise CatalogEntryNotFoundError(
                "Source "
                f"{record.installed_from_source_id!r} is not configured for "
                f"installed extension {record.extension_id!r}."
            )

        load_report = self._catalog_service.list_catalog_entries([source])
        for item in load_report.items:
            if item.extension_id == record.extension_id and item.version == record.version:
                install_ref = item.install_ref
                if install_ref is None:
                    break
                manifest_path = Path(install_ref)
                if manifest_path.exists():
                    return _load_manifest_from_path(manifest_path)

        raise CatalogEntryNotFoundError(
            f"Manifest for installed extension {record.extension_id!r} is no longer available."
        )

    def get_installed_manifest(self, extension_id: str) -> ExtensionManifestModel:
        """Return the typed manifest for one installed extension."""
        record = self._install_store.get_record(extension_id)
        if record is None:
            raise InstalledExtensionNotFoundError(
                f"Installed extension {extension_id!r} was not found."
            )
        return self._load_manifest_for_record(record)

    @staticmethod
    def _load_manifest_for_catalog_entry(
        entry: ExtensionCatalogRecord,
    ) -> ExtensionManifestModel:
        if entry.install_ref is None:
            raise CatalogEntryNotFoundError(
                f"Catalog entry {entry.extension_id!r} does not expose an installable manifest path."
            )
        manifest_path = Path(entry.install_ref)
        if not manifest_path.exists():
            raise CatalogEntryNotFoundError(
                f"Catalog entry {entry.extension_id!r} no longer has a readable manifest."
            )
        return _load_manifest_from_path(manifest_path)

    @staticmethod
    def _matches_query(
        item: ExtensionCatalogRecord,
        installed_record: InstalledExtensionRecord | None,
        query: ExtensionCatalogQuery,
    ) -> bool:
        if query.extension_type is not None and item.extension_type != query.extension_type:
            return False
        if query.source_type is not None and item.source_type != query.source_type:
            return False
        if query.trust_tier is not None and item.trust_tier != query.trust_tier:
            return False
        if query.installed is not None:
            is_installed = installed_record is not None and installed_record.install_state != InstallState.REMOVED
            if is_installed != query.installed:
                return False
        if query.enabled is not None:
            is_enabled = installed_record.enabled if installed_record is not None else False
            if is_enabled != query.enabled:
                return False
        if query.channel_provider is not None and query.channel_provider not in item.supported_channel_providers:
            return False
        if query.q is not None:
            needle = query.q.strip().lower()
            if needle:
                haystack = " ".join(
                    [
                        item.extension_id,
                        item.display_name,
                        item.description,
                        item.publisher,
                    ]
                ).lower()
                if needle not in haystack:
                    return False
        return True


def build_default_marketplace_sources(workspace: Path) -> list[MarketplaceSourceRecord]:
    """Return the preview-era local marketplace source layout for one workspace."""
    root = workspace.parent / "extensions"
    return [
        MarketplaceSourceRecord(
            source_id="builtin",
            source_type=MarketplaceSourceType.BUILT_IN,
            display_name="Built-in",
            root_path=root / "builtin",
            priority=10,
        ),
        MarketplaceSourceRecord(
            source_id="private",
            source_type=MarketplaceSourceType.PRIVATE_REGISTRY,
            display_name="Private",
            root_path=root / "private",
            priority=40,
        ),
        MarketplaceSourceRecord(
            source_id="uploaded",
            source_type=MarketplaceSourceType.LOCAL_UPLOAD,
            display_name="Uploaded",
            root_path=root / "uploaded",
            priority=60,
        ),
    ]


def build_local_extension_marketplace_service(workspace: Path) -> LocalExtensionMarketplaceService:
    """Construct the default local marketplace service for one workspace root."""
    root = workspace.parent / "extensions"
    install_store = InstalledExtensionStateStore(root / "installed.json")
    return LocalExtensionMarketplaceService(
        sources=build_default_marketplace_sources(workspace),
        install_store=install_store,
    )


def _load_manifest_from_path(manifest_path: Path) -> ExtensionManifestModel:
    if manifest_path.suffix == ".json":
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        payload = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))

    if not isinstance(payload, dict):
        raise RuntimeError(f"Manifest {manifest_path} must parse to an object.")
    return parse_extension_manifest(payload)
