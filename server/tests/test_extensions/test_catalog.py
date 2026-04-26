"""Tests for local extension catalog models and merge service."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import yaml

from hive.extensions import (
    InstalledExtensionRecord,
    InstallState,
    LocalExtensionCatalogService,
    MarketplaceSourceRecord,
    MarketplaceSourceType,
    build_default_marketplace_sources,
)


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


def _extension_payload(*, extension_type: str, extension_id: str, version: str = "1.0.0") -> dict[str, object]:
    return {
        "extension": {
            "extension_id": extension_id,
            "extension_type": extension_type,
            "version": version,
            "publisher": "openhive",
            "display_name": extension_id,
            "description": "Catalog test manifest.",
            "runtime": "builtin",
            "abi_version": 1,
            "trust_tier": "first_party",
            "capabilities_provided": [],
            "capabilities_required": [],
            "recipe_ids": [],
            "supported_channel_providers": [],
            "default_enabled": False,
            "required_secret_classes": [],
            "network_mode_hint": "none",
            "dependencies": [],
        }
    }


def test_catalog_service_merges_sources_by_priority_and_exposes_docs_url(tmp_path: Path) -> None:
    builtin_root = tmp_path / "builtin"
    imported_root = tmp_path / "imported"
    private_root = tmp_path / "private"

    _write_manifest(
        imported_root,
        "plugin-alpha",
        _extension_payload(
            extension_type="plugin",
            extension_id="plugin.alpha",
            version="1.1.0",
        ),
        with_readme=True,
    )
    _write_manifest(
        builtin_root,
        "plugin-alpha",
        _extension_payload(
            extension_type="plugin",
            extension_id="plugin.alpha",
            version="1.0.0",
        ),
    )
    _write_manifest(
        private_root,
        "skill-review",
        {
            **_extension_payload(
                extension_type="skill_pack",
                extension_id="skill_pack.review",
            ),
            "skill_names": ["review"],
        },
    )

    service = LocalExtensionCatalogService()
    result = service.list_catalog_entries(
        [
            MarketplaceSourceRecord(
                source_id="builtin",
                source_type=MarketplaceSourceType.BUILT_IN,
                display_name="Built-in",
                root_path=builtin_root,
                priority=100,
            ),
            MarketplaceSourceRecord(
                source_id="imported",
                source_type=MarketplaceSourceType.LOCAL_UPLOAD,
                display_name="Imported",
                root_path=imported_root,
                priority=50,
            ),
            MarketplaceSourceRecord(
                source_id="private",
                source_type=MarketplaceSourceType.PRIVATE_REGISTRY,
                display_name="Private",
                root_path=private_root,
                priority=75,
            ),
        ]
    )

    assert {item.extension_id for item in result.items} == {"plugin.alpha", "skill_pack.review"}
    plugin_alpha = next(item for item in result.items if item.extension_id == "plugin.alpha")
    assert plugin_alpha.source_id == "imported"
    assert plugin_alpha.version == "1.1.0"
    assert plugin_alpha.docs_url is not None
    skill_pack = next(item for item in result.items if item.extension_id == "skill_pack.review")
    assert skill_pack.source_type == MarketplaceSourceType.PRIVATE_REGISTRY
    assert result.failures == ()


def test_catalog_service_surfaces_loader_failures(tmp_path: Path) -> None:
    source_root = tmp_path / "imported"
    _write_manifest(
        source_root,
        "bad",
        {
            "extension": {
                "extension_id": "plugin.bad",
                "extension_type": "plugin",
            }
        },
    )

    result = LocalExtensionCatalogService().list_catalog_entries(
        [
            MarketplaceSourceRecord(
                source_id="imported",
                source_type=MarketplaceSourceType.LOCAL_UPLOAD,
                display_name="Imported",
                root_path=source_root,
            )
        ]
    )

    assert result.items == ()
    assert len(result.failures) == 1
    assert result.failures[0].code == "manifest_validation_error"


def test_catalog_service_applies_imported_remote_metadata_sidecar(tmp_path: Path) -> None:
    source_root = tmp_path / "community"
    manifest_path = _write_manifest(
        source_root,
        "plugin-community",
        _extension_payload(
            extension_type="plugin",
            extension_id="plugin.community",
            version="1.0.0",
        ),
    )
    (manifest_path.parent / ".catalog-metadata.json").write_text(
        json.dumps(
            {
                "review_status": "approved",
                "docs_url": "https://marketplace.example/extensions/plugin.community",
            },
            ensure_ascii=True,
            indent=2,
        ),
        encoding="utf-8",
    )

    result = LocalExtensionCatalogService().list_catalog_entries(
        [
            MarketplaceSourceRecord(
                source_id="community",
                source_type=MarketplaceSourceType.COMMUNITY_REGISTRY,
                display_name="Community",
                root_path=source_root,
            )
        ]
    )

    assert len(result.items) == 1
    entry = result.items[0]
    assert entry.review_status == "approved"
    assert entry.docs_url == "https://marketplace.example/extensions/plugin.community"


def test_list_installed_extensions_returns_sorted_records() -> None:
    service = LocalExtensionCatalogService()
    records = service.list_installed_extensions(
        [
            InstalledExtensionRecord(
                extension_id="plugin.beta",
                version="1.0.0",
                installed_from_source_id="builtin",
                installed_from_source_type=MarketplaceSourceType.BUILT_IN,
                install_state=InstallState.INSTALLED,
                enabled=True,
                installed_at=datetime(2026, 4, 10, 10, 0, 0),
                installed_by="admin",
            ),
            InstalledExtensionRecord(
                extension_id="plugin.alpha",
                version="1.0.0",
                installed_from_source_id="private",
                installed_from_source_type=MarketplaceSourceType.PRIVATE_REGISTRY,
                install_state=InstallState.PENDING,
                enabled=False,
                installed_at=datetime(2026, 4, 10, 11, 0, 0),
                installed_by="admin",
            ),
        ]
    )

    assert [item.extension_id for item in records] == ["plugin.alpha", "plugin.beta"]


def test_repo_builtin_catalog_includes_shipped_first_party_bundle_families() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    workspace = repo_root / "projects"

    result = LocalExtensionCatalogService().list_catalog_entries(build_default_marketplace_sources(workspace))

    ids = {item.extension_id for item in result.items}
    assert "plugin.governed.browser" in ids
    assert "plugin.live.search" in ids
    assert "skill_pack.excel.analysis" in ids
    assert "bundle.excel.analysis" in ids
    assert "blueprint.excel.analysis" in ids
    assert "skill_pack.prompt.eval" in ids
    assert "bundle.prompt.eval" in ids
    assert "blueprint.prompt.eval" in ids

    for extension_id in (
        "plugin.governed.browser",
        "plugin.live.search",
        "bundle.excel.analysis",
        "bundle.prompt.eval",
    ):
        bundle = next(item for item in result.items if item.extension_id == extension_id)
        assert bundle.source_id == "builtin"
        assert bundle.docs_url is not None


def test_runtime_workspace_uses_repo_builtin_catalog_with_runtime_state_dirs() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    workspace = repo_root / ".runtime" / "projects"

    sources = build_default_marketplace_sources(workspace)

    builtin = next(item for item in sources if item.source_id == "builtin")
    uploaded = next(item for item in sources if item.source_id == "uploaded")

    assert builtin.root_path == repo_root / "extensions" / "builtin"
    assert uploaded.root_path == repo_root / ".runtime" / "extensions" / "uploaded"


def test_repo_builtin_catalog_preserves_browser_and_search_capability_pack_wording() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    workspace = repo_root / "projects"

    result = LocalExtensionCatalogService().list_catalog_entries(build_default_marketplace_sources(workspace))
    descriptions = {item.extension_id: item.description for item in result.items}

    assert "Optional built-in capability pack" in descriptions["plugin.governed.browser"]
    assert "deterministic local fixture automation" in descriptions["plugin.governed.browser"]
    assert "Optional built-in capability pack" in descriptions["plugin.live.search"]
    assert "provider-backed Tavily proof" in descriptions["plugin.live.search"]
