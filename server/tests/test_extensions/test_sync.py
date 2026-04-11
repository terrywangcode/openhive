"""Tests for marketplace sync contract adapters."""

from __future__ import annotations

import json
from datetime import datetime

import httpx
import pytest
from pydantic import ValidationError

from hive.extensions.catalog import MarketplaceSourceRecord, MarketplaceSourceType
from hive.extensions.sync import CommunityMarketplaceSyncClient, SyncedCatalogEntry


def _community_source() -> MarketplaceSourceRecord:
    return MarketplaceSourceRecord(
        source_id="community",
        source_type=MarketplaceSourceType.COMMUNITY_REGISTRY,
        display_name="Community",
        root_path="/tmp/community",
        base_url="https://marketplace.example",
        priority=30,
    )


def test_community_sync_client_consumes_catalog_record_shape() -> None:
    manifest_payload = {
        "extension": {
            "extension_id": "plugin.community",
            "extension_type": "plugin",
            "version": "1.2.3",
            "publisher": "manifest-publisher",
            "display_name": "Manifest Name",
            "description": "Manifest description",
            "runtime": "builtin",
            "abi_version": 1,
            "trust_tier": "experimental",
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

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/catalog/extensions":
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "extension_id": "plugin.community",
                            "extension_type": "plugin",
                            "version": "1.2.3",
                            "publisher": "openhive-labs",
                            "display_name": "Community Plugin",
                            "description": "Community catalog description",
                            "trust_tier": "verified_public",
                            "review_status": "approved",
                            "supported_channel_providers": ["feishu", "web"],
                            "capabilities_provided": ["analysis"],
                            "capabilities_required": ["storage"],
                            "install_ref": "/artifacts/plugin.community/extension.json",
                            "docs_url": "/extensions/plugin.community",
                        }
                    ]
                },
            )
        if request.url.path == "/artifacts/plugin.community/extension.json":
            return httpx.Response(
                200,
                text=json.dumps(manifest_payload, ensure_ascii=True),
                headers={"content-type": "application/json"},
            )
        raise AssertionError(f"Unexpected request: {request.url}")

    client = CommunityMarketplaceSyncClient(
        transport=httpx.MockTransport(_handler),
    )

    payload = client.fetch_catalog(_community_source())

    assert payload.fetched_at <= datetime.now().replace(microsecond=0)
    assert len(payload.items) == 1
    item = payload.items[0]
    extension = item.manifest.extension if hasattr(item.manifest, "extension") else item.manifest
    assert extension.publisher == "openhive-labs"
    assert extension.display_name == "Community Plugin"
    assert extension.description == "Community catalog description"
    assert extension.trust_tier == "verified_public"
    assert extension.supported_channel_providers == ("feishu", "web")
    assert extension.capabilities_provided == ("analysis",)
    assert extension.capabilities_required == ("storage",)
    assert item.catalog_metadata is not None
    assert item.catalog_metadata.review_status == "approved"
    assert item.catalog_metadata.docs_url == "https://marketplace.example/extensions/plugin.community"
    assert item.relative_dir == "plugin.community-1.2.3"


@pytest.mark.parametrize(
    ("relative_dir", "message"),
    [
        ("../escape", "parent path segments"),
        ("/absolute", "must be relative"),
        ("nested\\windows", "forward slashes"),
        ("./dot", "current"),
    ],
)
def test_synced_catalog_entry_rejects_unsafe_relative_dirs(relative_dir: str, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        SyncedCatalogEntry.model_validate(
            {
                "manifest": {
                    "extension": {
                        "extension_id": "plugin.community",
                        "extension_type": "plugin",
                        "version": "1.2.3",
                        "publisher": "openhive-labs",
                        "display_name": "Community Plugin",
                        "description": "Community catalog description",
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
                },
                "manifest_filename": "extension.json",
                "relative_dir": relative_dir,
            }
        )
