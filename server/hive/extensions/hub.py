"""Local marketplace service for catalog, install, and enable flows."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import yaml

from hive.extensions.catalog import (
    ExtensionCatalogRecord,
    InstalledExtensionRecord,
    InstallState,
    LocalExtensionCatalogService,
    MarketplaceSourceRecord,
    MarketplaceSourceType,
    imported_catalog_metadata_path,
)
from hive.extensions.models import ExtensionManifestModel, TrustTier, parse_extension_manifest
from hive.extensions.policy import extension_enablement_decision, extension_installation_decision
from hive.extensions.state import InstalledExtensionStateStore, MarketplaceSourceStateStore
from hive.extensions.sync import (
    DefaultMarketplaceSyncClient,
    MarketplaceSourceImportPayload,
    MarketplaceSourceSyncClient,
    MarketplaceSourceSyncClientError,
    MarketplaceSourceSyncResult,
    SyncedCatalogEntry,
)
from hive.policy import PolicyDecision, PolicyEffect
from hive.runtime_workspace import extensions_root_from_projects_root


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


class MarketplaceSourceNotFoundError(ExtensionMarketplaceError):
    """Raised when a marketplace source id is unknown."""


class MarketplaceSourceSyncError(ExtensionMarketplaceError):
    """Raised when a marketplace source sync/import operation fails."""


_REPO_ROOT = Path(__file__).resolve().parents[3]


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
        source_state_store: MarketplaceSourceStateStore,
        catalog_service: LocalExtensionCatalogService | None = None,
        sync_client: MarketplaceSourceSyncClient | None = None,
    ) -> None:
        self._configured_sources = tuple(sorted(sources, key=lambda item: (item.priority, item.source_id)))
        self._source_lookup = {source.source_id: source for source in self._configured_sources}
        self._install_store = install_store
        self._source_state_store = source_state_store
        self._catalog_service = catalog_service or LocalExtensionCatalogService()
        self._sync_client = sync_client or DefaultMarketplaceSyncClient()

    def list_catalog_entries(
        self,
        query: ExtensionCatalogQuery | None = None,
    ) -> tuple[ExtensionCatalogRecord, ...]:
        effective_query = query or ExtensionCatalogQuery()
        merged = self._catalog_service.list_catalog_entries(list(self.list_sources()))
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

    def list_sources(self) -> tuple[MarketplaceSourceRecord, ...]:
        """Return configured sources merged with persisted sync status."""
        return self._source_state_store.list_records(list(self._configured_sources))

    def sync_source(self, source_id: str) -> MarketplaceSourceSyncResult:
        """Sync one source into the local marketplace catalog roots."""
        source = self._require_source(source_id)
        synced_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
        status = "scanned"
        imported_count = 0

        try:
            if source.base_url:
                import_payload = self._sync_client.fetch_catalog(source)
                self._replace_source_contents(source, import_payload)
                imported_count = len(import_payload.items)
                synced_at = import_payload.fetched_at
                status = "synced"
            scan_report = self._catalog_service.list_catalog_entries([source])
            if scan_report.failures:
                status = f"{status}_with_errors"
        except MarketplaceSourceSyncClientError as exc:
            self._source_state_store.save_sync_state(
                source_id=source.source_id,
                synced_at=synced_at,
                status="failed",
            )
            raise MarketplaceSourceSyncError(str(exc)) from exc
        except Exception as exc:
            self._source_state_store.save_sync_state(
                source_id=source.source_id,
                synced_at=synced_at,
                status="failed",
            )
            raise MarketplaceSourceSyncError(f"Failed to sync marketplace source {source.source_id!r}: {exc}") from exc

        self._source_state_store.save_sync_state(
            source_id=source.source_id,
            synced_at=synced_at,
            status=status,
        )
        return MarketplaceSourceSyncResult(
            source_id=source.source_id,
            accepted=True,
            status=status,
            imported_count=imported_count,
            synced_at=synced_at,
        )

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
        if (
            existing is not None
            and existing.version == version
            and existing.installed_from_source_id == source_id
            and existing.install_state == InstallState.INSTALLED
        ):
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

    def remove_extension(
        self,
        *,
        extension_id: str,
    ) -> InstalledExtensionRecord:
        record = self._install_store.get_record(extension_id)
        if record is None:
            raise InstalledExtensionNotFoundError(f"Installed extension {extension_id!r} was not found.")

        removed = record.model_copy(
            update={
                "install_state": InstallState.REMOVED,
                "enabled": False,
                "error": None,
            }
        )
        return self._install_store.save_record(removed)

    def set_enabled(
        self,
        *,
        extension_id: str,
        enabled: bool,
    ) -> tuple[InstalledExtensionRecord, PolicyDecision | None]:
        record = self._install_store.get_record(extension_id)
        if record is None:
            raise InstalledExtensionNotFoundError(f"Installed extension {extension_id!r} was not found.")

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
            if item.extension_id == extension_id and item.source_id == source_id and item.version == version:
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
            raise InstalledExtensionNotFoundError(f"Installed extension {extension_id!r} was not found.")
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
            raise CatalogEntryNotFoundError(f"Catalog entry {entry.extension_id!r} no longer has a readable manifest.")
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

    def _require_source(self, source_id: str) -> MarketplaceSourceRecord:
        source = next((item for item in self.list_sources() if item.source_id == source_id), None)
        if source is None:
            raise MarketplaceSourceNotFoundError(f"Marketplace source {source_id!r} is not configured.")
        return source

    def _replace_source_contents(
        self,
        source: MarketplaceSourceRecord,
        import_payload: MarketplaceSourceImportPayload,
    ) -> None:
        temp_root = source.root_path.parent / f".{source.source_id}-sync-tmp"
        backup_root = source.root_path.parent / f".{source.source_id}-sync-prev"
        if temp_root.exists():
            shutil.rmtree(temp_root)
        if backup_root.exists():
            shutil.rmtree(backup_root)
        temp_root.mkdir(parents=True, exist_ok=True)

        try:
            planned_entries = _plan_synced_entry_dirs(temp_root, import_payload.items)
            for item, item_dir in planned_entries:
                _write_synced_entry(item_dir, item)

            if source.root_path.exists():
                source.root_path.replace(backup_root)
            temp_root.replace(source.root_path)
        except Exception:
            if temp_root.exists():
                shutil.rmtree(temp_root)
            if backup_root.exists() and not source.root_path.exists():
                backup_root.replace(source.root_path)
            raise
        finally:
            if backup_root.exists():
                shutil.rmtree(backup_root)


def build_default_marketplace_sources(
    workspace: Path,
    *,
    community_registry_base_url: str | None = None,
    private_registry_base_url: str | None = None,
) -> list[MarketplaceSourceRecord]:
    """Return the preview-era local marketplace source layout for one workspace."""
    runtime_root = extensions_root_from_projects_root(workspace)
    builtin_root = runtime_root / "builtin"
    if not builtin_root.exists():
        repo_builtin_root = _REPO_ROOT / "extensions" / "builtin"
        if repo_builtin_root.exists():
            builtin_root = repo_builtin_root
    community_base_url = (
        community_registry_base_url
        if isinstance(community_registry_base_url, str) and community_registry_base_url.strip()
        else None
    )
    private_base_url = (
        private_registry_base_url
        if isinstance(private_registry_base_url, str) and private_registry_base_url.strip()
        else None
    )
    return [
        MarketplaceSourceRecord(
            source_id="builtin",
            source_type=MarketplaceSourceType.BUILT_IN,
            display_name="Built-in",
            root_path=builtin_root,
            priority=10,
        ),
        MarketplaceSourceRecord(
            source_id="community",
            source_type=MarketplaceSourceType.COMMUNITY_REGISTRY,
            display_name="Community",
            root_path=runtime_root / "community",
            base_url=community_base_url,
            priority=30,
        ),
        MarketplaceSourceRecord(
            source_id="private",
            source_type=MarketplaceSourceType.PRIVATE_REGISTRY,
            display_name="Private",
            root_path=runtime_root / "private",
            base_url=private_base_url,
            priority=40,
        ),
        MarketplaceSourceRecord(
            source_id="uploaded",
            source_type=MarketplaceSourceType.LOCAL_UPLOAD,
            display_name="Uploaded",
            root_path=runtime_root / "uploaded",
            priority=60,
        ),
    ]


def build_local_extension_marketplace_service(
    workspace: Path,
    *,
    community_registry_base_url: str | None = None,
    private_registry_base_url: str | None = None,
) -> LocalExtensionMarketplaceService:
    """Construct the default local marketplace service for one workspace root."""
    runtime_root = extensions_root_from_projects_root(workspace)
    install_store = InstalledExtensionStateStore(runtime_root / "installed.json")
    source_state_store = MarketplaceSourceStateStore(runtime_root / "sources.json")
    return LocalExtensionMarketplaceService(
        sources=build_default_marketplace_sources(
            workspace,
            community_registry_base_url=community_registry_base_url,
            private_registry_base_url=private_registry_base_url,
        ),
        install_store=install_store,
        source_state_store=source_state_store,
    )


def _load_manifest_from_path(manifest_path: Path) -> ExtensionManifestModel:
    if manifest_path.suffix == ".json":
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        payload = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))

    if not isinstance(payload, dict):
        raise RuntimeError(f"Manifest {manifest_path} must parse to an object.")
    return parse_extension_manifest(payload)


def _write_synced_manifest(manifest_path: Path, manifest: ExtensionManifestModel) -> None:
    payload = manifest.model_dump(mode="json")
    if manifest_path.suffix == ".json":
        manifest_path.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")
        return
    manifest_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")


def _write_synced_readme(readme_path: Path, readme: str | None) -> None:
    if readme is None:
        return
    readme_path.write_text(readme, encoding="utf-8")


def _write_synced_catalog_metadata(
    manifest_path: Path,
    entry: SyncedCatalogEntry,
) -> None:
    if entry.catalog_metadata is None:
        return
    imported_catalog_metadata_path(manifest_path).write_text(
        entry.catalog_metadata.model_dump_json(indent=2),
        encoding="utf-8",
    )


def _default_sync_relative_dir(entry: SyncedCatalogEntry) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", entry.extension_id).strip("-")
    return f"{slug}-{entry.version}"


def _plan_synced_entry_dirs(
    root: Path,
    entries: tuple[SyncedCatalogEntry, ...],
) -> tuple[tuple[SyncedCatalogEntry, Path], ...]:
    root_resolved = root.resolve()
    seen_targets: set[Path] = set()
    planned_entries: list[tuple[SyncedCatalogEntry, Path]] = []

    for entry in entries:
        relative_dir = entry.relative_dir or _default_sync_relative_dir(entry)
        target = _resolve_synced_entry_dir(root_resolved, entry, relative_dir)
        if target in seen_targets:
            raise ValueError(
                "Synced catalog entry "
                f"{entry.extension_id!r} would overwrite another import target at {relative_dir!r}."
            )
        seen_targets.add(target)
        planned_entries.append((entry, target))

    return tuple(planned_entries)


def _resolve_synced_entry_dir(
    root: Path,
    entry: SyncedCatalogEntry,
    relative_dir: str,
) -> Path:
    if "\\" in relative_dir:
        raise ValueError(f"Synced catalog entry {entry.extension_id!r} must use forward slashes in relative_dir.")

    relative_path = PurePosixPath(relative_dir)
    if relative_path.is_absolute() or any(part in {"", ".", ".."} for part in relative_path.parts):
        raise ValueError(f"Synced catalog entry {entry.extension_id!r} has an invalid relative_dir {relative_dir!r}.")

    target = (root / Path(*relative_path.parts)).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError(
            f"Synced catalog entry {entry.extension_id!r} resolves outside the sync root: {relative_dir!r}."
        ) from exc
    return target


def _write_synced_entry(item_dir: Path, entry: SyncedCatalogEntry) -> None:
    item_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = item_dir / entry.manifest_filename
    _write_synced_manifest(manifest_path, entry.manifest)
    _write_synced_catalog_metadata(manifest_path, entry)
    _write_synced_readme(item_dir / "README.md", entry.readme)
