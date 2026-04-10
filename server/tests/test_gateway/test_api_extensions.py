"""Tests for the local marketplace Extension Hub API."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from hive.extensions.catalog import MarketplaceSourceRecord, MarketplaceSourceType
from hive.extensions.hub import LocalExtensionMarketplaceService
from hive.extensions.state import InstalledExtensionStateStore
from hive.gateway.api.extensions import (
    get_current_user,
    get_extension_marketplace_service,
    router,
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


def _plugin_payload(
    *,
    extension_id: str,
    version: str = "1.0.0",
    trust_tier: str = "verified_public",
    display_name: str | None = None,
) -> dict[str, object]:
    return {
        "extension": {
            "extension_id": extension_id,
            "extension_type": "plugin",
            "version": version,
            "publisher": "openhive",
            "display_name": display_name or extension_id,
            "description": "Marketplace API test manifest.",
            "runtime": "builtin",
            "abi_version": 1,
            "trust_tier": trust_tier,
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


def _build_service(tmp_path: Path) -> LocalExtensionMarketplaceService:
    builtin_root = tmp_path / "builtin"
    private_root = tmp_path / "private"
    uploaded_root = tmp_path / "uploaded"

    _write_manifest(
        builtin_root,
        "plugin-alpha",
        _plugin_payload(extension_id="plugin.alpha", display_name="Plugin Alpha"),
        with_readme=True,
    )
    _write_manifest(
        private_root,
        "plugin-review",
        _plugin_payload(
            extension_id="plugin.review",
            trust_tier="private_unreviewed",
            display_name="Review Gate Plugin",
        ),
    )
    _write_manifest(
        uploaded_root,
        "plugin-beta",
        _plugin_payload(extension_id="plugin.beta", display_name="Plugin Beta"),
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
                source_id="private",
                source_type=MarketplaceSourceType.PRIVATE_REGISTRY,
                display_name="Private",
                root_path=private_root,
                priority=40,
            ),
            MarketplaceSourceRecord(
                source_id="uploaded",
                source_type=MarketplaceSourceType.LOCAL_UPLOAD,
                display_name="Uploaded",
                root_path=uploaded_root,
                priority=60,
            ),
        ],
        install_store=InstalledExtensionStateStore(tmp_path / "installed.json"),
    )


def _build_app(tmp_path: Path, *, authenticated: bool = True) -> tuple[FastAPI, LocalExtensionMarketplaceService]:
    service = _build_service(tmp_path)
    app = FastAPI()
    app.include_router(router)

    if authenticated:
        app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    else:
        async def _reject() -> dict:
            raise HTTPException(status_code=401, detail="Not authenticated")

        app.dependency_overrides[get_current_user] = _reject

    app.dependency_overrides[get_extension_marketplace_service] = lambda: service
    return app, service


def test_extension_catalog_requires_authentication(tmp_path: Path) -> None:
    app, _service = _build_app(tmp_path, authenticated=False)

    client = TestClient(app)
    response = client.get("/api/extensions/catalog")

    assert response.status_code == 401


def test_list_extension_catalog_supports_filters(tmp_path: Path) -> None:
    app, service = _build_app(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )

    client = TestClient(app)
    response = client.get("/api/extensions/catalog", params={"installed": "true", "type": "plugin", "q": "alpha"})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["extension_id"] == "plugin.alpha"
    assert data["items"][0]["docs_url"].endswith("README.md")


def test_install_extension_and_list_installed_records(tmp_path: Path) -> None:
    app, _service = _build_app(tmp_path)
    client = TestClient(app)

    install_response = client.post(
        "/api/extensions/install",
        json={"source_id": "uploaded", "extension_id": "plugin.beta", "version": "1.0.0"},
    )
    assert install_response.status_code == 200
    assert install_response.json() == {
        "extension_id": "plugin.beta",
        "version": "1.0.0",
        "install_state": "installed",
    }

    list_response = client.get("/api/extensions/installed")
    assert list_response.status_code == 200
    items = list_response.json()["items"]
    assert len(items) == 1
    assert items[0]["extension_id"] == "plugin.beta"
    assert items[0]["installed_from_source_id"] == "uploaded"
    assert items[0]["enabled"] is False


def test_enable_extension_updates_installed_state(tmp_path: Path) -> None:
    app, _service = _build_app(tmp_path)
    client = TestClient(app)
    client.post(
        "/api/extensions/install",
        json={"source_id": "builtin", "extension_id": "plugin.alpha", "version": "1.0.0"},
    )

    enable_response = client.post("/api/extensions/plugin.alpha/enable", json={"enabled": True})

    assert enable_response.status_code == 200
    assert enable_response.json() == {
        "extension_id": "plugin.alpha",
        "version": "1.0.0",
        "install_state": "installed",
        "enabled": True,
    }

    installed_response = client.get("/api/extensions/installed")
    assert installed_response.status_code == 200
    assert installed_response.json()["items"][0]["enabled"] is True


def test_enable_extension_returns_policy_failure_when_review_is_required(tmp_path: Path) -> None:
    app, _service = _build_app(tmp_path)
    client = TestClient(app)
    client.post(
        "/api/extensions/install",
        json={"source_id": "private", "extension_id": "plugin.review", "version": "1.0.0"},
    )

    enable_response = client.post("/api/extensions/plugin.review/enable", json={"enabled": True})

    assert enable_response.status_code == 409
    assert enable_response.json()["detail"]["effect"] == "require_approval"
    assert "plugin.review" in enable_response.json()["detail"]["reason"]
