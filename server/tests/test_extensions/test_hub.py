"""Tests for local marketplace sync/import workflows."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from hive.extensions.catalog import InstallState, MarketplaceSourceRecord, MarketplaceSourceType
from hive.extensions.hub import LocalExtensionMarketplaceService, MarketplaceSourceSyncError
from hive.extensions.state import InstalledExtensionStateStore, MarketplaceSourceStateStore
from hive.extensions.sync import MarketplaceSourceImportPayload, SyncedCatalogEntry


def _write_manifest(
    root: Path,
    relative_dir: str,
    payload: dict[str, object],
    *,
    filename: str = "extension.yaml",
    with_readme: bool = False,
) -> Path:
    directory = root / relative_dir
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / filename
    if path.suffix == ".json":
        path.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")
    else:
        path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    if with_readme:
        (directory / "README.md").write_text("# Docs\n", encoding="utf-8")
    return path


def _plugin_payload(
    *,
    extension_id: str,
    version: str = "1.0.0",
    display_name: str | None = None,
) -> dict[str, object]:
    return {
        "extension": {
            "extension_id": extension_id,
            "extension_type": "plugin",
            "version": version,
            "publisher": "openhive",
            "display_name": display_name or extension_id,
            "description": "Marketplace hub test manifest.",
            "runtime": "builtin",
            "abi_version": 1,
            "trust_tier": "verified_public",
            "capabilities_provided": [],
            "capabilities_required": [],
            "recipe_ids": [],
            "supported_channel_providers": ["feishu"],
            "default_enabled": False,
            "required_secret_classes": [],
            "network_mode_hint": "none",
            "dependencies": [],
        }
    }


class _FakeSyncClient:
    def __init__(self, entries: list[SyncedCatalogEntry]) -> None:
        self._entries = tuple(entries)

    def fetch_catalog(self, source: MarketplaceSourceRecord) -> MarketplaceSourceImportPayload:
        assert source.base_url == "https://marketplace.example"
        return MarketplaceSourceImportPayload(
            items=self._entries,
            fetched_at=datetime(2026, 4, 11, 9, 15, 0),
        )


def _build_service(
    tmp_path: Path,
    *,
    sync_entries: list[SyncedCatalogEntry] | None = None,
) -> LocalExtensionMarketplaceService:
    builtin_root = tmp_path / "builtin"
    community_root = tmp_path / "community"
    _write_manifest(
        builtin_root,
        "plugin-alpha",
        _plugin_payload(extension_id="plugin.alpha", display_name="Plugin Alpha"),
        with_readme=True,
    )

    return LocalExtensionMarketplaceService(
        sources=[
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
                root_path=community_root,
                base_url="https://marketplace.example",
                priority=30,
            ),
        ],
        install_store=InstalledExtensionStateStore(tmp_path / "installed.json"),
        source_state_store=MarketplaceSourceStateStore(tmp_path / "sources.json"),
        sync_client=_FakeSyncClient(sync_entries or []),
    )


def _synced_entry(*, extension_id: str = "plugin.community") -> SyncedCatalogEntry:
    slug = extension_id.replace(".", "-")
    return SyncedCatalogEntry.model_validate(
        {
            "manifest": _plugin_payload(
                extension_id=extension_id,
                display_name="Community Plugin",
            ),
            "manifest_filename": "extension.json",
            "readme": "# Community\n",
            "relative_dir": slug,
        }
    )


def test_sync_source_imports_remote_entries_and_updates_catalog(tmp_path: Path) -> None:
    service = _build_service(tmp_path, sync_entries=[_synced_entry()])

    before = {item.extension_id for item in service.list_catalog_entries()}
    result = service.sync_source("community")
    after = {item.extension_id for item in service.list_catalog_entries()}

    assert before == {"plugin.alpha"}
    assert result.source_id == "community"
    assert result.status == "synced"
    assert result.imported_count == 1
    assert after == {"plugin.alpha", "plugin.community"}
    synced_source = next(item for item in service.list_sources() if item.source_id == "community")
    assert synced_source.last_sync_status == "synced"
    assert synced_source.last_sync_at is not None
    assert (tmp_path / "community" / "plugin-community" / "extension.json").exists()
    assert (tmp_path / "community" / "plugin-community" / "README.md").exists()


def test_sync_source_replaces_stale_remote_entries(tmp_path: Path) -> None:
    service = _build_service(tmp_path, sync_entries=[_synced_entry(extension_id="plugin.one")])
    service.sync_source("community")
    service._sync_client = _FakeSyncClient([_synced_entry(extension_id="plugin.two")])

    result = service.sync_source("community")
    entries = {item.extension_id for item in service.list_catalog_entries()}

    assert result.status == "synced"
    assert entries == {"plugin.alpha", "plugin.two"}
    assert not (tmp_path / "community" / "plugin-one").exists()
    assert (tmp_path / "community" / "plugin-two" / "README.md").exists()


def test_sync_source_scans_local_source_without_remote_import(tmp_path: Path) -> None:
    service = _build_service(tmp_path)

    result = service.sync_source("builtin")

    assert result.status == "scanned"
    assert result.imported_count == 0
    builtin_source = next(item for item in service.list_sources() if item.source_id == "builtin")
    assert builtin_source.last_sync_status == "scanned"


def test_sync_source_rejects_escape_relative_dir_and_preserves_existing_catalog(tmp_path: Path) -> None:
    service = _build_service(tmp_path, sync_entries=[_synced_entry(extension_id="plugin.safe")])
    service.sync_source("community")
    service._sync_client = _FakeSyncClient(
        [_synced_entry(extension_id="plugin.escape").model_copy(update={"relative_dir": "../escape"})]
    )

    with pytest.raises(MarketplaceSourceSyncError, match="invalid relative_dir"):
        service.sync_source("community")

    entries = {item.extension_id for item in service.list_catalog_entries()}
    assert entries == {"plugin.alpha", "plugin.safe"}
    synced_source = next(item for item in service.list_sources() if item.source_id == "community")
    assert synced_source.last_sync_status == "failed"
    assert not (tmp_path / "escape").exists()
    assert not (tmp_path / ".community-sync-tmp").exists()


def test_sync_source_rejects_duplicate_import_targets_and_preserves_existing_catalog(tmp_path: Path) -> None:
    service = _build_service(tmp_path, sync_entries=[_synced_entry(extension_id="plugin.safe")])
    service.sync_source("community")
    service._sync_client = _FakeSyncClient(
        [
            _synced_entry(extension_id="plugin.one").model_copy(update={"relative_dir": "shared-target"}),
            _synced_entry(extension_id="plugin.two").model_copy(update={"relative_dir": "shared-target"}),
        ]
    )

    with pytest.raises(MarketplaceSourceSyncError, match="overwrite another import target"):
        service.sync_source("community")

    entries = {item.extension_id for item in service.list_catalog_entries()}
    assert entries == {"plugin.alpha", "plugin.safe"}
    synced_source = next(item for item in service.list_sources() if item.source_id == "community")
    assert synced_source.last_sync_status == "failed"
    assert not (tmp_path / ".community-sync-tmp").exists()


def test_remove_extension_marks_record_removed_and_disabled(tmp_path: Path) -> None:
    service = _build_service(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.alpha", enabled=True)

    removed = service.remove_extension(extension_id="plugin.alpha")

    assert removed.install_state == InstallState.REMOVED
    assert removed.enabled is False
    stored = service.list_installed_extensions()[0]
    assert stored.install_state == InstallState.REMOVED


def test_install_extension_can_reinstall_removed_record(tmp_path: Path) -> None:
    service = _build_service(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.remove_extension(extension_id="plugin.alpha")

    reinstalled = service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )

    assert reinstalled.install_state == InstallState.INSTALLED
    assert reinstalled.enabled is False


def test_install_extension_can_upgrade_to_new_version(tmp_path: Path) -> None:
    service = _build_service(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    builtin_root = next(source.root_path for source in service.list_sources() if source.source_id == "builtin")
    _write_manifest(
        builtin_root,
        "plugin-alpha",
        _plugin_payload(extension_id="plugin.alpha", version="2.0.0", display_name="Plugin Alpha"),
    )
    upgraded = service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="2.0.0",
        installed_by="ou_admin",
    )

    assert upgraded.version == "2.0.0"
    assert upgraded.install_state == InstallState.INSTALLED
    assert service.list_installed_extensions()[0].version == "2.0.0"
