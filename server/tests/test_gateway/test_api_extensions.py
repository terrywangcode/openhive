"""Tests for the local marketplace Extension Hub API."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from hive.db.models import (
    AgentChange,
    ExtensionAssignment,
    PlatformExtensionEntitlement,
    PlatformExtensionGovernance,
)
from hive.extensions.catalog import MarketplaceSourceRecord, MarketplaceSourceType
from hive.extensions.hub import LocalExtensionMarketplaceService
from hive.extensions.state import InstalledExtensionStateStore, MarketplaceSourceStateStore
from hive.extensions.sync import MarketplaceSourceImportPayload, MarketplaceSourceSyncClientError, SyncedCatalogEntry
from hive.gateway.api.extensions import (
    get_current_user,
    get_db_session,
    get_extension_marketplace_service,
    get_workspace,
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
    description: str = "Marketplace API test manifest.",
    runtime: str = "builtin",
    capabilities_required: list[str] | None = None,
) -> dict[str, object]:
    return {
        "extension": {
            "extension_id": extension_id,
            "extension_type": "plugin",
            "version": version,
            "publisher": "openhive",
            "display_name": display_name or extension_id,
            "description": description,
            "runtime": runtime,
            "abi_version": 1,
            "trust_tier": trust_tier,
            "capabilities_provided": [],
            "capabilities_required": capabilities_required or [],
            "recipe_ids": [],
            "supported_channel_providers": ["feishu"],
            "default_enabled": False,
            "required_secret_classes": [],
            "network_mode_hint": "none",
            "dependencies": [],
        }
    }


def _skill_pack_payload(
    *,
    extension_id: str,
    display_name: str,
    skill_names: list[str],
    version: str = "0.9.0",
) -> dict[str, object]:
    return {
        "extension": {
            "extension_id": extension_id,
            "extension_type": "skill_pack",
            "version": version,
            "publisher": "openhive",
            "display_name": display_name,
            "description": "Starter document reader skill pack.",
            "runtime": "builtin",
            "abi_version": 1,
            "trust_tier": "first_party",
            "capabilities_provided": [],
            "capabilities_required": ["workspace.file.read"],
            "recipe_ids": [],
            "supported_channel_providers": ["feishu", "web_local"],
            "default_enabled": False,
            "required_secret_classes": [],
            "network_mode_hint": "none",
            "dependencies": [],
        },
        "skill_names": skill_names,
        "recommended_capability_bundles": ["bundle.document_reader"],
        "evolution_allowed": False,
    }


def _bundle_payload(
    *,
    extension_id: str,
    display_name: str,
    included_extensions: list[str],
    version: str = "0.9.0",
) -> dict[str, object]:
    return {
        "extension": {
            "extension_id": extension_id,
            "extension_type": "bundle",
            "version": version,
            "publisher": "openhive",
            "display_name": display_name,
            "description": "Starter document bundle.",
            "runtime": "builtin",
            "abi_version": 1,
            "trust_tier": "first_party",
            "capabilities_provided": [],
            "capabilities_required": ["workspace.file.read"],
            "recipe_ids": [],
            "supported_channel_providers": ["feishu", "web_local"],
            "default_enabled": False,
            "required_secret_classes": [],
            "network_mode_hint": "none",
            "dependencies": included_extensions,
        },
        "included_extensions": included_extensions,
        "default_capability_bundle_ids": ["bundle.document_reader"],
        "default_recipe_ids": [],
        "dashboard_presets": ["preset.document-assistant"],
    }


def _blueprint_payload(
    *,
    extension_id: str,
    display_name: str,
    default_bundle_ids: list[str],
    default_extension_ids: list[str],
    version: str = "0.9.0",
) -> dict[str, object]:
    return {
        "extension": {
            "extension_id": extension_id,
            "extension_type": "blueprint",
            "version": version,
            "publisher": "openhive",
            "display_name": display_name,
            "description": "Starter document blueprint.",
            "runtime": "builtin",
            "abi_version": 1,
            "trust_tier": "first_party",
            "capabilities_provided": [],
            "capabilities_required": ["workspace.file.read"],
            "recipe_ids": [],
            "supported_channel_providers": ["feishu", "web_local"],
            "default_enabled": False,
            "required_secret_classes": [],
            "network_mode_hint": "none",
            "dependencies": [*default_bundle_ids, *default_extension_ids],
        },
        "archetype": "keeper",
        "interaction_modes": ["direct", "workflow"],
        "trust_model": "person_bound",
        "default_bundle_ids": default_bundle_ids,
        "default_extension_ids": default_extension_ids,
        "default_channel_provider_ids": ["feishu", "web_local"],
    }


def _build_service(tmp_path: Path) -> LocalExtensionMarketplaceService:
    builtin_root = tmp_path / "builtin"
    community_root = tmp_path / "community"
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
    _write_manifest(
        builtin_root,
        "plugin-remote",
        _plugin_payload(
            extension_id="plugin.remote",
            display_name="Remote Plugin",
            runtime="remote_plugin",
        ),
    )
    _write_manifest(
        builtin_root,
        "plugin-governed-browser",
        _plugin_payload(
            extension_id="plugin.governed.browser",
            display_name="Governed Browser Tools",
            description=(
                "Optional built-in capability pack for governed browser sessions and deterministic "
                "local fixture automation proof."
            ),
        ),
        with_readme=True,
    )
    _write_manifest(
        builtin_root,
        "plugin-live-search",
        _plugin_payload(
            extension_id="plugin.live.search",
            display_name="Governed Live Search",
            description=(
                "Optional built-in capability pack for the first-class search_live tool with "
                "fixture coverage and provider-backed proof references."
            ),
        ),
        with_readme=True,
    )
    _write_manifest(
        builtin_root,
        "skill-pack-document-reader",
        _skill_pack_payload(
            extension_id="skill_pack.document.reader",
            display_name="Document Reader Skills",
            skill_names=["document-reader-pdf", "document-reader-docx", "document-reader-xlsx"],
        ),
        with_readme=True,
    )
    _write_manifest(
        builtin_root,
        "bundle-document-assistant",
        _bundle_payload(
            extension_id="bundle.document.assistant",
            display_name="Document Assistant Bundle",
            included_extensions=["skill_pack.document.reader"],
        ),
        with_readme=True,
    )
    _write_manifest(
        builtin_root,
        "blueprint-document-assistant",
        _blueprint_payload(
            extension_id="blueprint.document.assistant",
            display_name="Document Assistant Blueprint",
            default_bundle_ids=["bundle.document.assistant"],
            default_extension_ids=["skill_pack.document.reader"],
        ),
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
        source_state_store=MarketplaceSourceStateStore(tmp_path / "sources.json"),
    )


def _scalar_result(item):
    result = MagicMock()
    scalars = MagicMock()
    scalars.first.return_value = item
    scalars.all.return_value = [item] if item is not None else []
    result.scalars.return_value = scalars
    return result


def _scalar_result_many(items):
    result = MagicMock()
    scalars = MagicMock()
    materialized = list(items)
    scalars.first.return_value = materialized[0] if materialized else None
    scalars.all.return_value = materialized
    result.scalars.return_value = scalars
    return result


def _async_gen(session):
    async def dep():
        yield session

    return dep


def _build_project(*, pm_user_id: str = "ou_admin", status: str = "active"):
    project = MagicMock()
    project.id = "proj-001"
    project.pm_user_id = pm_user_id
    project.status = status
    return project


def _build_agent(*, project_id: str = "proj-001", agent_id: str = "keeper:proj-001"):
    agent = MagicMock()
    agent.id = agent_id
    agent.project_id = project_id
    return agent


def _build_platform_extension_governance(
    *,
    extension_id: str = "plugin.alpha",
    visibility: str = "published",
    updated_by: str = "ou_admin",
) -> PlatformExtensionGovernance:
    return PlatformExtensionGovernance(
        extension_id=extension_id,
        visibility=visibility,
        created_at=datetime(2026, 4, 28, 9, 0, 0),
        updated_at=datetime(2026, 4, 28, 9, 5, 0),
        updated_by=updated_by,
    )


def _build_platform_extension_entitlement(
    *,
    extension_id: str = "plugin.alpha",
    operator_user_id: str = "ou_pm1",
    updated_by: str = "ou_admin",
    can_assign: bool = True,
    can_edit_local_copy: bool = True,
    can_pin_version: bool = True,
    can_upgrade_version: bool = True,
    can_override_source: bool = False,
    can_promote_shared: bool = False,
) -> PlatformExtensionEntitlement:
    return PlatformExtensionEntitlement(
        id=1,
        extension_id=extension_id,
        operator_user_id=operator_user_id,
        can_assign=can_assign,
        can_edit_local_copy=can_edit_local_copy,
        can_pin_version=can_pin_version,
        can_upgrade_version=can_upgrade_version,
        can_override_source=can_override_source,
        can_promote_shared=can_promote_shared,
        created_at=datetime(2026, 4, 28, 9, 0, 0),
        updated_at=datetime(2026, 4, 28, 9, 5, 0),
        updated_by=updated_by,
    )


class _FakeSyncClient:
    def __init__(self, entries: list[SyncedCatalogEntry] | None = None) -> None:
        self._entries = tuple(entries or [])

    def fetch_catalog(self, source: MarketplaceSourceRecord) -> MarketplaceSourceImportPayload:
        assert source.source_id == "community"
        return MarketplaceSourceImportPayload(
            items=self._entries,
            fetched_at=_SYNCED_AT,
        )


class _RaisingSyncClient:
    def __init__(self, message: str) -> None:
        self._message = message

    def fetch_catalog(self, source: MarketplaceSourceRecord) -> MarketplaceSourceImportPayload:
        raise MarketplaceSourceSyncClientError(self._message)


_SYNCED_AT = datetime(2026, 4, 11, 9, 15, 0)


def _community_synced_entry() -> SyncedCatalogEntry:
    return SyncedCatalogEntry.model_validate(
        {
            "manifest": _plugin_payload(
                extension_id="plugin.community",
                display_name="Community Plugin",
            ),
            "manifest_filename": "extension.json",
            "readme": "# Community\n",
            "relative_dir": "plugin-community",
        }
    )


def _build_app(
    tmp_path: Path,
    *,
    authenticated: bool = True,
    user_role: str = "admin",
    user_id: str = "ou_admin",
    sync_entries: list[SyncedCatalogEntry] | None = None,
) -> tuple[FastAPI, LocalExtensionMarketplaceService, AsyncMock]:
    service = _build_service(tmp_path)
    if sync_entries is not None:
        service._sync_client = _FakeSyncClient(sync_entries)
    app = FastAPI()
    app.include_router(router)
    session = AsyncMock()
    session.add = MagicMock()
    workspace = tmp_path / "projects"
    (workspace / "proj-001").mkdir(parents=True, exist_ok=True)
    (workspace / "proj-001" / "config.yaml").write_text(
        "project:\n  id: proj-001\nkeeper:\n  installed_skills: []\n",
        encoding="utf-8",
    )

    if authenticated:
        app.dependency_overrides[get_current_user] = lambda: {"user_id": user_id, "role": user_role}
    else:

        async def _reject() -> dict:
            raise HTTPException(status_code=401, detail="Not authenticated")

        app.dependency_overrides[get_current_user] = _reject

    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_extension_marketplace_service] = lambda: service
    app.dependency_overrides[get_workspace] = lambda: workspace
    return app, service, session


def test_archived_project_extension_reads_remain_allowed(tmp_path: Path) -> None:
    """Archived projects still allow extension read surfaces."""
    app, _service, session = _build_app(tmp_path)
    session.get.return_value = _build_project(status="archived")
    session.execute.return_value = _scalar_result_many([])

    client = TestClient(app)
    response = client.get("/api/extensions/projects/proj-001/authorized")

    assert response.status_code == 200
    assert response.json()["project_id"] == "proj-001"
    assert response.json()["total"] > 0


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        (
            "POST",
            "/api/extensions/assign",
            {
                "project_id": "proj-001",
                "extension_id": "plugin.alpha",
                "version": "1.0.0",
                "assignment_type": "project",
            },
        ),
        (
            "POST",
            "/api/extensions/assign/version",
            {
                "project_id": "proj-001",
                "extension_id": "plugin.alpha",
                "target_version": "1.1.0",
                "assignment_type": "project",
            },
        ),
        (
            "POST",
            "/api/extensions/unassign",
            {
                "project_id": "proj-001",
                "extension_id": "plugin.alpha",
                "assignment_type": "project",
            },
        ),
    ],
)
def test_archived_projects_reject_extension_mutations(
    tmp_path: Path,
    method: str,
    path: str,
    payload: dict[str, object] | None,
) -> None:
    """Archived projects must reject extension mutations before assignment logic runs."""
    app, _service, session = _build_app(tmp_path)
    session.get.return_value = _build_project(status="archived")

    client = TestClient(app)
    response = client.request(method, path, json=payload)

    assert response.status_code == 409
    assert response.json()["detail"] == {
        "code": "project_archived_read_only",
        "message": response.json()["detail"]["message"],
        "project_id": "proj-001",
        "project_status": "archived",
    }
    assert response.json()["detail"]["message"].startswith(
        "Project 'proj-001' is archived and read-only."
    )


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/extensions/projects/proj-001/authorizations", None),
        ("PUT", "/api/extensions/projects/proj-001/authorizations/plugin.alpha", {}),
        ("DELETE", "/api/extensions/projects/proj-001/authorizations/plugin.alpha", None),
    ],
)
def test_project_extension_authorization_routes_are_retired(
    tmp_path: Path,
    method: str,
    path: str,
    payload: dict[str, object] | None,
) -> None:
    app, _service, _session = _build_app(tmp_path)

    client = TestClient(app)
    response = client.request(method, path, json=payload)

    assert response.status_code == 410
    assert "retired" in response.json()["detail"]


def test_extension_catalog_requires_authentication(tmp_path: Path) -> None:
    app, _service, _session = _build_app(tmp_path, authenticated=False)

    client = TestClient(app)
    response = client.get("/api/extensions/catalog")

    assert response.status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/extensions/catalog", None),
        ("GET", "/api/extensions/installed", None),
        ("GET", "/api/extensions/sources", None),
        ("POST", "/api/extensions/sources/community/sync", None),
        (
            "POST",
            "/api/extensions/install",
            {"source_id": "builtin", "extension_id": "plugin.alpha", "version": "1.0.0"},
        ),
        ("POST", "/api/extensions/plugin.alpha/enable", {"enabled": True}),
        ("DELETE", "/api/extensions/plugin.alpha", None),
    ],
)
def test_platform_extension_routes_require_admin(
    tmp_path: Path,
    method: str,
    path: str,
    payload: dict[str, object] | None,
) -> None:
    app, _service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")

    client = TestClient(app)
    response = client.request(method, path, json=payload)

    assert response.status_code == 403
    assert "Only admins" in response.json()["detail"]
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


def test_update_platform_extension_governance_sets_visibility_without_entitlement_side_effects(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path)
    session.execute.side_effect = [
        _scalar_result(None),
        _scalar_result_many([]),
    ]
    session.flush = AsyncMock()

    client = TestClient(app)
    response = client.put(
        "/api/extensions/governance/plugin.alpha",
        json={"visibility": "internal", "entitled_operator_user_ids": ["ou_pm1", "ou_pm1", "ou_pm2"]},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["extension_id"] == "plugin.alpha"
    assert payload["visibility"] == "internal"
    assert payload["entitled_operator_user_ids"] == []
    added_rows = [call.args[0] for call in session.add.call_args_list]
    assert any(isinstance(row, PlatformExtensionGovernance) for row in added_rows)
    assert not any(isinstance(row, PlatformExtensionEntitlement) for row in added_rows)
    audit_rows = [row for row in added_rows if isinstance(row, AgentChange)]
    assert any(row.change_type == "extension_platform_governance_update" for row in audit_rows)
    session.commit.assert_awaited_once()


def test_update_platform_extension_governance_does_not_revoke_existing_entitlements(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path)
    governance = _build_platform_extension_governance(extension_id="plugin.alpha", visibility="published")
    entitlement = _build_platform_extension_entitlement(extension_id="plugin.alpha", operator_user_id="ou_pm1")
    session.execute.side_effect = [
        _scalar_result(governance),
        _scalar_result_many([entitlement]),
    ]
    session.flush = AsyncMock()

    client = TestClient(app)
    response = client.put(
        "/api/extensions/governance/plugin.alpha",
        json={"visibility": "hidden", "entitled_operator_user_ids": []},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["visibility"] == "hidden"
    assert payload["entitled_operator_user_ids"] == ["ou_pm1"]
    assert governance.visibility == "hidden"
    session.delete.assert_not_awaited()
    added_rows = [call.args[0] for call in session.add.call_args_list]
    assert not any(isinstance(row, PlatformExtensionEntitlement) for row in added_rows)
    session.commit.assert_awaited_once()


def test_list_platform_extension_governance_requires_admin(tmp_path: Path) -> None:
    app, _service, _session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")

    client = TestClient(app)
    response = client.get("/api/extensions/governance")

    assert response.status_code == 403


def test_visible_extension_catalog_filters_by_platform_visibility(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    governance_rows = [
        _build_platform_extension_governance(extension_id="plugin.alpha", visibility="published"),
        _build_platform_extension_governance(extension_id="plugin.review", visibility="hidden"),
        _build_platform_extension_governance(extension_id="plugin.beta", visibility="internal"),
    ]
    entitlement_rows = [
        _build_platform_extension_entitlement(extension_id="plugin.beta", operator_user_id="ou_pm1"),
    ]
    session.execute.side_effect = [
        _scalar_result_many(governance_rows),
        _scalar_result_many(entitlement_rows),
    ]

    client = TestClient(app)
    response = client.get("/api/extensions/visible-catalog")

    assert response.status_code == 200
    payload = response.json()
    visible_ids = {item["catalog"]["extension_id"] for item in payload["items"]}
    assert "plugin.alpha" in visible_ids
    assert "plugin.beta" in visible_ids
    assert "plugin.review" not in visible_ids
    assert "plugin.governed.browser" not in visible_ids


def test_visible_extension_catalog_includes_hidden_extension_for_entitled_pm(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    governance_rows = [
        _build_platform_extension_governance(extension_id="plugin.alpha", visibility="hidden"),
        _build_platform_extension_governance(extension_id="plugin.review", visibility="hidden"),
    ]
    entitlement_rows = [
        _build_platform_extension_entitlement(extension_id="plugin.alpha", operator_user_id="ou_pm1"),
    ]
    session.execute.side_effect = [
        _scalar_result_many(governance_rows),
        _scalar_result_many(entitlement_rows),
    ]

    client = TestClient(app)
    response = client.get("/api/extensions/visible-catalog")

    assert response.status_code == 200
    payload = response.json()
    visible_ids = {item["catalog"]["extension_id"] for item in payload["items"]}
    assert "plugin.alpha" in visible_ids
    assert "plugin.review" not in visible_ids
    alpha = next(item for item in payload["items"] if item["catalog"]["extension_id"] == "plugin.alpha")
    assert alpha["entitlement"]["operator_user_id"] == "ou_pm1"
    assert alpha["request_access_required"] is False


def test_list_extension_catalog_supports_filters(tmp_path: Path) -> None:
    app, service, _session = _build_app(tmp_path)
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
    assert data["items"][0]["supported_channel_providers"] == ["feishu"]


def test_list_extension_catalog_filters_by_channel_provider(tmp_path: Path) -> None:
    app, _service, _session = _build_app(tmp_path)

    client = TestClient(app)
    response = client.get("/api/extensions/catalog", params={"channel_provider": "feishu"})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 9
    assert {
        "plugin.alpha",
        "plugin.beta",
        "plugin.governed.browser",
        "plugin.live.search",
        "plugin.remote",
        "plugin.review",
    }.issubset({item["extension_id"] for item in data["items"]})
    starter_extension_ids = {
        item["extension_id"]
        for item in data["items"]
        if item["extension_id"].startswith("skill_pack.")
        or item["extension_id"].startswith("bundle.")
        or item["extension_id"].startswith("blueprint.")
    }
    assert starter_extension_ids == {
        "skill_pack.document.reader",
        "bundle.document.assistant",
        "blueprint.document.assistant",
    }
    descriptions = {item["extension_id"]: item["description"] for item in data["items"]}
    assert "Optional built-in capability pack" in descriptions["plugin.governed.browser"]
    assert "Optional built-in capability pack" in descriptions["plugin.live.search"]
    assert {
        "plugin.alpha",
        "plugin.beta",
        "plugin.governed.browser",
        "plugin.live.search",
        "plugin.remote",
        "plugin.review",
    }.issubset({item["extension_id"] for item in data["items"]})
    assert all("feishu" in item["supported_channel_providers"] for item in data["items"])


def test_list_marketplace_sources_returns_sync_metadata(tmp_path: Path) -> None:
    app, service, _session = _build_app(tmp_path)
    service.sync_source("builtin")

    client = TestClient(app)
    response = client.get("/api/extensions/sources")

    assert response.status_code == 200
    items = {item["source_id"]: item for item in response.json()["items"]}
    assert set(items) == {"builtin", "community", "private", "uploaded"}
    assert items["builtin"]["source_type"] == "built_in"
    assert items["builtin"]["last_sync_status"] == "scanned"
    assert items["community"]["base_url"] == "https://marketplace.example"


def test_sync_marketplace_source_imports_remote_catalog(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path, sync_entries=[_community_synced_entry()])

    client = TestClient(app)
    response = client.post("/api/extensions/sources/community/sync")

    assert response.status_code == 200
    assert response.json() == {
        "source_id": "community",
        "accepted": True,
        "status": "synced",
        "imported_count": 1,
        "synced_at": "2026-04-11T09:15:00Z",
    }

    catalog_response = client.get("/api/extensions/catalog")
    assert catalog_response.status_code == 200
    items = {item["extension_id"]: item for item in catalog_response.json()["items"]}
    assert items["plugin.community"]["source_id"] == "community"
    assert items["plugin.community"]["source_type"] == "community_registry"
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "extension_source_sync"
    assert "community" in audit_row.description
    session.commit.assert_awaited_once()


def test_sync_marketplace_source_returns_404_for_unknown_source(tmp_path: Path) -> None:
    app, _service, _session = _build_app(tmp_path)

    client = TestClient(app)
    response = client.post("/api/extensions/sources/unknown/sync")

    assert response.status_code == 404
    assert "not configured" in response.json()["detail"]


def test_sync_marketplace_source_returns_502_for_failed_import(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
    service._sync_client = _RaisingSyncClient("upstream sync failed")

    client = TestClient(app)
    response = client.post("/api/extensions/sources/community/sync")

    assert response.status_code == 502
    assert "upstream sync failed" in response.json()["detail"]
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


def test_install_extension_and_list_installed_records(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path)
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
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "extension_install"
    assert "plugin.beta" in audit_row.description
    session.commit.assert_awaited_once()


def test_install_extension_returns_structured_policy_failure_for_remote_runtime(tmp_path: Path) -> None:
    app, _service, _session = _build_app(tmp_path)
    client = TestClient(app)

    install_response = client.post(
        "/api/extensions/install",
        json={"source_id": "builtin", "extension_id": "plugin.remote", "version": "1.0.0"},
    )

    assert install_response.status_code == 409
    detail = install_response.json()["detail"]
    assert detail["effect"] == "deny"
    assert detail["rule_id"] == "extension.install.runtime_unsupported"
    assert "plugin.remote" in detail["reason"]


def test_enable_extension_updates_installed_state(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path)
    client = TestClient(app)
    client.post(
        "/api/extensions/install",
        json={"source_id": "builtin", "extension_id": "plugin.alpha", "version": "1.0.0"},
    )
    session.add.reset_mock()
    session.commit.reset_mock()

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
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "extension_enable"
    assert "Enabled extension" in audit_row.description
    session.commit.assert_awaited_once()


def test_disable_extension_disables_existing_assignments(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
    client = TestClient(app)
    client.post(
        "/api/extensions/install",
        json={"source_id": "builtin", "extension_id": "plugin.alpha", "version": "1.0.0"},
    )
    client.post("/api/extensions/plugin.alpha/enable", json={"enabled": True})

    assignment = MagicMock()
    assignment.project_id = "proj-001"
    assignment.enabled = True
    session.execute = AsyncMock(return_value=_scalar_result(assignment))
    session.add.reset_mock()
    session.commit.reset_mock()

    disable_response = client.post("/api/extensions/plugin.alpha/enable", json={"enabled": False})

    assert disable_response.status_code == 200
    assert disable_response.json()["enabled"] is False
    assert assignment.enabled is False
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "extension_enable"
    assert "Disabled extension" in audit_row.description
    session.commit.assert_awaited_once()


def test_enable_extension_returns_policy_failure_when_review_is_required(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path)
    client = TestClient(app)
    client.post(
        "/api/extensions/install",
        json={"source_id": "private", "extension_id": "plugin.review", "version": "1.0.0"},
    )

    enable_response = client.post("/api/extensions/plugin.review/enable", json={"enabled": True})

    assert enable_response.status_code == 409
    assert enable_response.json()["detail"]["effect"] == "require_approval"
    assert "plugin.review" in enable_response.json()["detail"]["reason"]
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "extension_policy_gate"
    assert audit_row.status == "pending_review"
    assert "enable" in audit_row.description


def test_install_extension_audits_policy_gate_for_review_required_upload(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
    uploaded_root = next(source.root_path for source in service.list_sources() if source.source_id == "uploaded")
    _write_manifest(
        uploaded_root,
        "plugin-risky",
        _plugin_payload(
            extension_id="plugin.risky",
            display_name="Risky Upload",
            trust_tier="experimental",
        ),
    )

    client = TestClient(app)
    response = client.post(
        "/api/extensions/install",
        json={"source_id": "uploaded", "extension_id": "plugin.risky", "version": "1.0.0"},
    )

    assert response.status_code == 409
    assert response.json()["detail"]["effect"] == "require_approval"
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "extension_policy_gate"
    assert audit_row.status == "pending_review"
    assert "install" in audit_row.description


def test_remove_extension_marks_record_removed_and_disables_assignments(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.alpha", enabled=True)

    assignment = MagicMock()
    assignment.project_id = "proj-001"
    assignment.enabled = True
    session.execute = AsyncMock(return_value=_scalar_result(assignment))

    client = TestClient(app)
    response = client.delete("/api/extensions/plugin.alpha")

    assert response.status_code == 200
    assert response.json() == {
        "extension_id": "plugin.alpha",
        "version": "1.0.0",
        "install_state": "removed",
        "enabled": False,
    }
    assert assignment.enabled is False
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "extension_remove"
    assert "plugin.alpha" in audit_row.description


def test_update_platform_extension_entitlement_sets_default_pm_local_copy_rights(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path)
    session.execute.side_effect = [
        _scalar_result(None),
        _scalar_result(None),
    ]
    session.flush = AsyncMock()

    client = TestClient(app)
    response = client.put(
        "/api/extensions/entitlements/plugin.alpha/ou_pm1",
        json={"rights": {"can_assign": True}},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["extension_id"] == "plugin.alpha"
    assert payload["operator_user_id"] == "ou_pm1"
    assert payload["rights"] == {
        "can_assign": True,
        "can_edit_local_copy": True,
        "can_pin_version": True,
        "can_upgrade_version": True,
        "can_override_source": False,
        "can_promote_shared": False,
    }
    entitlement_rows = [
        call.args[0] for call in session.add.call_args_list if isinstance(call.args[0], PlatformExtensionEntitlement)
    ]
    assert len(entitlement_rows) == 1
    assert entitlement_rows[0].can_edit_local_copy is True
    audit_rows = [call.args[0] for call in session.add.call_args_list if isinstance(call.args[0], AgentChange)]
    assert any(row.change_type == "extension_entitlement_update" for row in audit_rows)
    session.commit.assert_awaited_once()


def test_update_platform_extension_entitlement_requires_admin(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")

    client = TestClient(app)
    response = client.put(
        "/api/extensions/entitlements/plugin.alpha/ou_pm1",
        json={"rights": {"can_assign": True}},
    )

    assert response.status_code == 403
    assert "Only admins" in response.json()["detail"]


def test_list_platform_extension_entitlements_requires_admin(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")

    client = TestClient(app)
    response = client.get("/api/extensions/entitlements")

    assert response.status_code == 403


def test_list_project_authorized_extensions_filters_to_current_pm(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.alpha", enabled=True)
    service.install_extension(
        source_id="private",
        extension_id="plugin.review",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.review", enabled=False)
    session.get.side_effect = lambda model, row_id: (
        _build_project(pm_user_id="ou_pm1") if row_id == "proj-001" else None
    )

    entitlement = _build_platform_extension_entitlement(
        extension_id="plugin.alpha",
        operator_user_id="ou_pm1",
        can_assign=True,
    )
    assignment = ExtensionAssignment(
        project_id="proj-001",
        extension_id="plugin.alpha",
        version="1.0.0",
        assignment_type="project",
        agent_id="",
        enabled=True,
        assigned_at=datetime(2026, 4, 26, 10, 0, 0),
        assigned_by="ou_admin",
    )
    session.execute.side_effect = [
        _scalar_result_many(
            [
                _build_platform_extension_governance(extension_id="plugin.alpha", visibility="published"),
                _build_platform_extension_governance(extension_id="plugin.review", visibility="published"),
            ]
        ),
        _scalar_result_many([entitlement]),
        _scalar_result_many([assignment]),
    ]

    client = TestClient(app)
    response = client.get("/api/extensions/projects/proj-001/authorized")

    assert response.status_code == 200
    payload = response.json()
    assert payload["project_id"] == "proj-001"
    assert payload["total"] == 1
    assert payload["items"][0]["catalog"]["extension_id"] == "plugin.alpha"
    assert payload["items"][0]["installed"]["enabled"] is True
    assert payload["items"][0]["entitlement"]["rights"]["can_edit_local_copy"] is True
    assert payload["items"][0]["assignments"][0]["extension_id"] == "plugin.alpha"


def test_project_authorized_extensions_includes_hidden_extension_for_entitled_pm(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    session.get.side_effect = lambda model, row_id: (
        _build_project(pm_user_id="ou_pm1") if row_id == "proj-001" else None
    )
    entitlement = _build_platform_extension_entitlement(
        extension_id="plugin.alpha",
        operator_user_id="ou_pm1",
        can_assign=True,
    )
    session.execute.side_effect = [
        _scalar_result_many([_build_platform_extension_governance(extension_id="plugin.alpha", visibility="hidden")]),
        _scalar_result_many([entitlement]),
        _scalar_result_many([]),
    ]

    client = TestClient(app)
    response = client.get("/api/extensions/projects/proj-001/authorized")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0]["catalog"]["extension_id"] == "plugin.alpha"
    assert payload["items"][0]["entitlement"]["operator_user_id"] == "ou_pm1"


def test_project_authorized_extensions_keeps_hidden_platform_visibility_for_admin(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path)
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None
    session.execute.side_effect = [
        _scalar_result_many([_build_platform_extension_governance(extension_id="plugin.alpha", visibility="hidden")]),
        _scalar_result_many([]),
        _scalar_result_many([]),
    ]

    client = TestClient(app)
    response = client.get("/api/extensions/projects/proj-001/authorized")

    assert response.status_code == 200
    extension_ids = {item["catalog"]["extension_id"] for item in response.json()["items"]}
    assert "plugin.alpha" in extension_ids


def test_delete_platform_extension_entitlement_returns_removed_record(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path)
    entitlement = _build_platform_extension_entitlement(extension_id="plugin.alpha", operator_user_id="ou_pm1")
    session.execute.return_value = _scalar_result(entitlement)
    session.delete = AsyncMock()
    session.flush = AsyncMock()

    client = TestClient(app)
    response = client.delete("/api/extensions/entitlements/plugin.alpha/ou_pm1")

    assert response.status_code == 200
    payload = response.json()
    assert payload["extension_id"] == "plugin.alpha"
    assert payload["rights"]["can_upgrade_version"] is True
    session.delete.assert_awaited_once_with(entitlement)
    audit_rows = [call.args[0] for call in session.add.call_args_list if isinstance(call.args[0], AgentChange)]
    assert any(row.change_type == "extension_entitlement_revoke" for row in audit_rows)


def test_assign_extension_to_project(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.alpha", enabled=True)
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None
    session.execute.return_value = _scalar_result(None)

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign",
        json={
            "project_id": "proj-001",
            "extension_id": "plugin.alpha",
            "version": "1.0.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["project_id"] == "proj-001"
    assert payload["extension_id"] == "plugin.alpha"
    assert payload["assignment_type"] == "project"
    assert payload["agent_id"] is None
    assert payload["enabled"] is True
    added_rows = [call.args[0] for call in session.add.call_args_list]
    assert sum(isinstance(row, ExtensionAssignment) for row in added_rows) == 1
    session.commit.assert_awaited_once()


def test_assign_extension_to_agent(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.alpha", enabled=True)

    def _get(model, row_id):
        if row_id == "proj-001":
            return _build_project()
        if row_id == "keeper:proj-001":
            return _build_agent()
        return None

    session.get.side_effect = _get
    session.execute.return_value = _scalar_result(None)

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign",
        json={
            "project_id": "proj-001",
            "extension_id": "plugin.alpha",
            "version": "1.0.0",
            "assignment_type": "agent",
            "agent_id": "keeper:proj-001",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["assignment_type"] == "agent"
    assert payload["agent_id"] == "keeper:proj-001"
    assert payload["assigned_by"] == "ou_admin"


def test_assign_extension_reassigns_existing_target_with_new_version(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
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
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="2.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.alpha", enabled=True)
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None

    assignment = MagicMock()
    assignment.project_id = "proj-001"
    assignment.extension_id = "plugin.alpha"
    assignment.version = "1.0.0"
    assignment.assignment_type = "project"
    assignment.agent_id = ""
    assignment.enabled = False
    assignment.assigned_by = "ou_old"
    assignment.assigned_at = datetime(2026, 4, 11, 8, 0, 0)
    session.execute.return_value = _scalar_result(assignment)
    session.add.reset_mock()

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign",
        json={
            "project_id": "proj-001",
            "extension_id": "plugin.alpha",
            "version": "2.0.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["version"] == "2.0.0"
    assert payload["enabled"] is True
    assert payload["assigned_by"] == "ou_admin"
    added_rows = [call.args[0] for call in session.add.call_args_list]
    assert not any(isinstance(row, ExtensionAssignment) for row in added_rows)


def test_assign_extension_rejects_pm_without_project_access(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path, user_role="pm", user_id="ou_other")
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.alpha", enabled=True)

    def _get(model, row_id):
        if row_id == "proj-001":
            return _build_project(pm_user_id="ou_owner")
        return None

    session.get.side_effect = _get

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign",
        json={
            "project_id": "proj-001",
            "extension_id": "plugin.alpha",
            "version": "1.0.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 403


def test_assign_extension_rejects_pm_without_platform_entitlement(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.alpha", enabled=True)

    def _get(model, row_id):
        if row_id == "proj-001":
            return _build_project(pm_user_id="ou_pm1")
        return None

    session.get.side_effect = _get
    session.execute.return_value = _scalar_result(None)

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign",
        json={
            "project_id": "proj-001",
            "extension_id": "plugin.alpha",
            "version": "1.0.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 403
    detail = response.json()["detail"]
    assert detail["rule_id"] == "extension.entitlement.missing"
    audit_rows = [call.args[0] for call in session.add.call_args_list if isinstance(call.args[0], AgentChange)]
    assert any(row.change_type == "extension_policy_gate" for row in audit_rows)


def test_assign_extension_allows_pm_with_platform_entitlement(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.alpha", enabled=True)

    def _get(model, row_id):
        if row_id == "proj-001":
            return _build_project(pm_user_id="ou_pm1")
        return None

    session.get.side_effect = _get
    entitlement = _build_platform_extension_entitlement(
        extension_id="plugin.alpha",
        operator_user_id="ou_pm1",
        can_assign=True,
    )
    governance = _build_platform_extension_governance(extension_id="plugin.alpha", visibility="published")
    execute_count = {"value": 0}

    async def _execute(*args, **kwargs):
        del args, kwargs
        execute_count["value"] += 1
        if execute_count["value"] == 1:
            return _scalar_result(entitlement)
        if execute_count["value"] == 2:
            return _scalar_result(governance)
        if execute_count["value"] == 3:
            return _scalar_result(None)
        return _scalar_result_many([])

    session.execute.side_effect = _execute

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign",
        json={
            "project_id": "proj-001",
            "extension_id": "plugin.alpha",
            "version": "1.0.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 200
    assert response.json()["extension_id"] == "plugin.alpha"


def test_assign_extension_allows_pm_with_entitlement_when_platform_visibility_hidden(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.alpha", enabled=True)
    session.get.side_effect = lambda model, row_id: (
        _build_project(pm_user_id="ou_pm1") if row_id == "proj-001" else None
    )
    entitlement = _build_platform_extension_entitlement(
        extension_id="plugin.alpha",
        operator_user_id="ou_pm1",
        can_assign=True,
    )
    governance = _build_platform_extension_governance(extension_id="plugin.alpha", visibility="hidden")
    execute_count = {"value": 0}

    async def _execute(*args, **kwargs):
        del args, kwargs
        execute_count["value"] += 1
        if execute_count["value"] == 1:
            return _scalar_result(entitlement)
        if execute_count["value"] == 2:
            return _scalar_result(governance)
        return _scalar_result_many([])

    session.execute.side_effect = _execute

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign",
        json={
            "project_id": "proj-001",
            "extension_id": "plugin.alpha",
            "version": "1.0.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 200
    assert response.json()["extension_id"] == "plugin.alpha"


def test_unassign_extension_rejects_pm_after_platform_entitlement_revoke(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.alpha", enabled=True)
    session.get.side_effect = lambda model, row_id: (
        _build_project(pm_user_id="ou_pm1") if row_id == "proj-001" else None
    )
    session.execute.return_value = _scalar_result(None)

    client = TestClient(app)
    response = client.post(
        "/api/extensions/unassign",
        json={
            "project_id": "proj-001",
            "extension_id": "plugin.alpha",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"]["rule_id"] == "extension.entitlement.missing"
    audit_rows = [call.args[0] for call in session.add.call_args_list if isinstance(call.args[0], AgentChange)]
    assert any(row.change_type == "extension_policy_gate" for row in audit_rows)


def test_assign_extension_requires_enabled_extension(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.alpha",
        version="1.0.0",
        installed_by="ou_admin",
    )
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign",
        json={
            "project_id": "proj-001",
            "extension_id": "plugin.alpha",
            "version": "1.0.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["effect"] == "deny"
    assert detail["rule_id"] == "extension.assignment.not_enabled"
    assert "enabled" in detail["reason"]


def test_assign_extension_requires_installed_extension_with_structured_policy_reason(tmp_path: Path) -> None:
    app, _service, session = _build_app(tmp_path)
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign",
        json={
            "project_id": "proj-001",
            "extension_id": "plugin.alpha",
            "version": "1.0.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["effect"] == "deny"
    assert detail["rule_id"] == "extension.assignment.install_state"
    assert "installed" in detail["reason"]


def test_update_extension_assignment_version_allows_pm_upgrade_when_authorized(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        installed_by="ou_admin",
    )
    builtin_root = next(source.root_path for source in service.list_sources() if source.source_id == "builtin")
    _write_manifest(
        builtin_root,
        "skill-pack-document-reader",
        _skill_pack_payload(
            extension_id="skill_pack.document.reader",
            display_name="Document Reader Skills",
            skill_names=["document-reader-pdf", "document-reader-docx", "document-reader-xlsx"],
            version="1.2.0",
        ),
        with_readme=True,
    )
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="1.2.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="skill_pack.document.reader", enabled=True)
    session.get.side_effect = lambda model, row_id: (
        _build_project(pm_user_id="ou_pm1") if row_id == "proj-001" else None
    )

    assignment = ExtensionAssignment(
        project_id="proj-001",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        assignment_type="project",
        agent_id="",
        enabled=True,
        assigned_at=datetime(2026, 4, 26, 11, 0, 0),
        assigned_by="ou_pm1",
    )
    entitlement = _build_platform_extension_entitlement(
        extension_id="skill_pack.document.reader",
        operator_user_id="ou_pm1",
        can_upgrade_version=True,
        updated_by="ou_admin",
    )
    governance = _build_platform_extension_governance(
        extension_id="skill_pack.document.reader",
        visibility="published",
    )
    execute_count = {"value": 0}

    async def _execute(*args, **kwargs):
        del args, kwargs
        execute_count["value"] += 1
        if execute_count["value"] == 1:
            return _scalar_result(assignment)
        if execute_count["value"] == 2:
            return _scalar_result(entitlement)
        if execute_count["value"] == 3:
            return _scalar_result(governance)
        if execute_count["value"] == 4:
            return _scalar_result_many([assignment])
        return _scalar_result_many([])

    session.execute.side_effect = _execute

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign/version",
        json={
            "project_id": "proj-001",
            "extension_id": "skill_pack.document.reader",
            "target_version": "1.2.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "updated"
    assert payload["previous_version"] == "0.9.0"
    assert payload["version"] == "1.2.0"
    assert payload["target_agent_role"] == "keeper"
    assert assignment.version == "1.2.0"
    project_config = yaml.safe_load((tmp_path / "projects" / "proj-001" / "config.yaml").read_text(encoding="utf-8"))
    managed_versions = {
        entry["name"]: entry["managed_extension_versions"]["skill_pack.document.reader"]
        for entry in project_config["keeper"]["installed_skills"]
    }
    assert managed_versions == {
        "document-reader-docx": "1.2.0",
        "document-reader-pdf": "1.2.0",
        "document-reader-xlsx": "1.2.0",
    }
    audit_rows = [call.args[0] for call in session.add.call_args_list if isinstance(call.args[0], AgentChange)]
    assert any(row.change_type == "extension_version_update" for row in audit_rows)


def test_update_extension_assignment_version_denies_pm_when_upgrade_right_revoked(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    builtin_root = next(source.root_path for source in service.list_sources() if source.source_id == "builtin")
    _write_manifest(
        builtin_root,
        "skill-pack-document-reader",
        _skill_pack_payload(
            extension_id="skill_pack.document.reader",
            display_name="Document Reader Skills",
            skill_names=["document-reader-pdf", "document-reader-docx", "document-reader-xlsx"],
            version="1.2.0",
        ),
        with_readme=True,
    )
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="1.2.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="skill_pack.document.reader", enabled=True)
    session.get.side_effect = lambda model, row_id: (
        _build_project(pm_user_id="ou_pm1") if row_id == "proj-001" else None
    )

    assignment = ExtensionAssignment(
        project_id="proj-001",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        assignment_type="project",
        agent_id="",
        enabled=True,
        assigned_at=datetime(2026, 4, 26, 11, 0, 0),
        assigned_by="ou_pm1",
    )
    entitlement = _build_platform_extension_entitlement(
        extension_id="skill_pack.document.reader",
        operator_user_id="ou_pm1",
        can_upgrade_version=False,
        updated_by="ou_admin",
    )
    governance = _build_platform_extension_governance(
        extension_id="skill_pack.document.reader",
        visibility="published",
    )
    execute_count = {"value": 0}

    async def _execute(*args, **kwargs):
        del args, kwargs
        execute_count["value"] += 1
        if execute_count["value"] == 1:
            return _scalar_result(assignment)
        if execute_count["value"] == 2:
            return _scalar_result(entitlement)
        if execute_count["value"] == 3:
            return _scalar_result(governance)
        return _scalar_result_many([])

    session.execute.side_effect = _execute

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign/version",
        json={
            "project_id": "proj-001",
            "extension_id": "skill_pack.document.reader",
            "target_version": "1.2.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"]["rule_id"] == "extension.entitlement.upgrade_denied"
    assert assignment.version == "0.9.0"


def test_update_extension_assignment_version_denies_pm_when_pin_right_revoked(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    builtin_root = next(source.root_path for source in service.list_sources() if source.source_id == "builtin")
    _write_manifest(
        builtin_root,
        "skill-pack-document-reader",
        _skill_pack_payload(
            extension_id="skill_pack.document.reader",
            display_name="Document Reader Skills",
            skill_names=["document-reader-pdf", "document-reader-docx", "document-reader-xlsx"],
            version="1.2.0",
        ),
        with_readme=True,
    )
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="1.2.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="skill_pack.document.reader", enabled=True)
    session.get.side_effect = lambda model, row_id: (
        _build_project(pm_user_id="ou_pm1") if row_id == "proj-001" else None
    )

    assignment = ExtensionAssignment(
        project_id="proj-001",
        extension_id="skill_pack.document.reader",
        version="1.2.0",
        assignment_type="project",
        agent_id="",
        enabled=True,
        assigned_at=datetime(2026, 4, 26, 11, 0, 0),
        assigned_by="ou_pm1",
    )
    entitlement = _build_platform_extension_entitlement(
        extension_id="skill_pack.document.reader",
        operator_user_id="ou_pm1",
        can_pin_version=False,
        updated_by="ou_admin",
    )
    governance = _build_platform_extension_governance(
        extension_id="skill_pack.document.reader",
        visibility="published",
    )
    execute_count = {"value": 0}

    async def _execute(*args, **kwargs):
        del args, kwargs
        execute_count["value"] += 1
        if execute_count["value"] == 1:
            return _scalar_result(assignment)
        if execute_count["value"] == 2:
            return _scalar_result(entitlement)
        if execute_count["value"] == 3:
            return _scalar_result(governance)
        return _scalar_result_many([])

    session.execute.side_effect = _execute

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign/version",
        json={
            "project_id": "proj-001",
            "extension_id": "skill_pack.document.reader",
            "target_version": "1.2.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"]["rule_id"] == "extension.entitlement.pin_denied"


def test_update_extension_assignment_version_returns_conflict_for_dirty_local_copy(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path, user_role="pm", user_id="ou_pm1")
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        installed_by="ou_admin",
    )
    builtin_root = next(source.root_path for source in service.list_sources() if source.source_id == "builtin")
    _write_manifest(
        builtin_root,
        "skill-pack-document-reader",
        _skill_pack_payload(
            extension_id="skill_pack.document.reader",
            display_name="Document Reader Skills",
            skill_names=["document-reader-pdf", "document-reader-docx", "document-reader-xlsx"],
            version="1.2.0",
        ),
        with_readme=True,
    )
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="1.2.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="skill_pack.document.reader", enabled=True)
    session.get.side_effect = lambda model, row_id: (
        _build_project(pm_user_id="ou_pm1") if row_id == "proj-001" else None
    )

    assignment = ExtensionAssignment(
        project_id="proj-001",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        assignment_type="project",
        agent_id="",
        enabled=True,
        assigned_at=datetime(2026, 4, 26, 11, 0, 0),
        assigned_by="ou_pm1",
    )
    entitlement = _build_platform_extension_entitlement(
        extension_id="skill_pack.document.reader",
        operator_user_id="ou_pm1",
        updated_by="ou_admin",
    )
    governance = _build_platform_extension_governance(
        extension_id="skill_pack.document.reader",
        visibility="published",
    )
    local_dir = tmp_path / "projects" / "proj-001" / "agents" / "keeper__proj-001" / "skills" / "document-reader-pdf"
    (local_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (local_dir / "SKILL.md").write_text("# Dirty copy\n", encoding="utf-8")
    (local_dir / "scripts" / "run.py").write_text("print('dirty')\n", encoding="utf-8")
    (tmp_path / "projects" / "proj-001" / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "project": {"id": "proj-001"},
                "keeper": {
                    "installed_skills": [
                        {
                            "name": "document-reader-pdf",
                            "version": "0.9.0",
                            "source": "builtin",
                            "template_name": "document-reader-pdf",
                            "local_path": "agents/keeper__proj-001/skills/document-reader-pdf",
                            "materialized_fingerprint": "expected-fingerprint",
                            "install_mode": "catalog",
                            "managed_assignment_source": "extension",
                            "managed_assignment_type": "project",
                            "managed_target_id": "proj-001",
                            "managed_by_extensions": ["skill_pack.document.reader"],
                            "managed_extension_versions": {"skill_pack.document.reader": "0.9.0"},
                            "managed_resolution_paths": {"skill_pack.document.reader": ["skill_pack.document.reader"]},
                        }
                    ]
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    execute_count = {"value": 0}

    async def _execute(*args, **kwargs):
        del args, kwargs
        execute_count["value"] += 1
        if execute_count["value"] == 1:
            return _scalar_result(assignment)
        if execute_count["value"] == 2:
            return _scalar_result(entitlement)
        if execute_count["value"] == 3:
            return _scalar_result(governance)
        return _scalar_result_many([])

    session.execute.side_effect = _execute

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign/version",
        json={
            "project_id": "proj-001",
            "extension_id": "skill_pack.document.reader",
            "target_version": "1.2.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "conflict"
    assert payload["supported_conflict_actions"] == ["cancel", "overwrite"]
    assert payload["affected_local_copies"][0]["local_state"] == "dirty"
    assert assignment.version == "0.9.0"


def test_assign_document_skill_pack_materializes_keeper_skills(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="skill_pack.document.reader", enabled=True)
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None

    captured_assignments: list[ExtensionAssignment] = []

    def _capture_add(row):
        if isinstance(row, ExtensionAssignment):
            captured_assignments.append(row)

    session.add.side_effect = _capture_add
    execute_count = {"value": 0}

    async def _execute(*args, **kwargs):
        del args, kwargs
        execute_count["value"] += 1
        if execute_count["value"] == 1:
            return _scalar_result(None)
        if execute_count["value"] == 2:
            return _scalar_result_many(captured_assignments)
        return _scalar_result_many([])

    session.execute.side_effect = _execute

    client = TestClient(app)
    response = client.post(
        "/api/extensions/assign",
        json={
            "project_id": "proj-001",
            "extension_id": "skill_pack.document.reader",
            "version": "0.9.0",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 200
    project_config = yaml.safe_load((tmp_path / "projects" / "proj-001" / "config.yaml").read_text(encoding="utf-8"))
    installed_skills = project_config["keeper"]["installed_skills"]
    assert [entry["name"] for entry in installed_skills] == [
        "document-reader-docx",
        "document-reader-pdf",
        "document-reader-xlsx",
    ]
    audit_rows = [call.args[0] for call in session.add.call_args_list if isinstance(call.args[0], AgentChange)]
    assert any(row.change_type == "extension_assign" for row in audit_rows)


def test_unassign_document_skill_pack_from_project_removes_keeper_skills(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="skill_pack.document.reader", enabled=True)
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None

    assignment = ExtensionAssignment(
        project_id="proj-001",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        assignment_type="project",
        agent_id="",
        enabled=True,
        assigned_at=datetime(2026, 4, 19, 12, 0, 0),
        assigned_by="ou_admin",
    )
    config_path = tmp_path / "projects" / "proj-001" / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "project": {"id": "proj-001"},
                "keeper": {
                    "installed_skills": [
                        {
                            "name": "document-reader-pdf",
                            "version": "1.0.0",
                            "source": "builtin",
                            "managed_assignment_source": "extension",
                            "managed_assignment_type": "project",
                            "managed_target_id": "proj-001",
                            "managed_by_extensions": ["skill_pack.document.reader"],
                            "managed_extension_versions": {"skill_pack.document.reader": "0.9.0"},
                            "managed_resolution_paths": {"skill_pack.document.reader": ["skill_pack.document.reader"]},
                        },
                        {
                            "name": "intent-classifier",
                            "version": "1.0.0",
                            "source": "builtin",
                        },
                    ]
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session.execute.side_effect = [
        _scalar_result(assignment),
        _scalar_result_many([]),
        _scalar_result_many([]),
    ]

    client = TestClient(app)
    response = client.post(
        "/api/extensions/unassign",
        json={
            "project_id": "proj-001",
            "extension_id": "skill_pack.document.reader",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["enabled"] is False
    project_config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert project_config["keeper"]["installed_skills"] == [
        {
            "name": "intent-classifier",
            "version": "1.0.0",
            "source": "builtin",
        }
    ]
    audit_rows = [call.args[0] for call in session.add.call_args_list if isinstance(call.args[0], AgentChange)]
    assert any(row.change_type == "extension_unassign" for row in audit_rows)


def test_unassign_document_skill_pack_from_agent_removes_only_target_scout_skills(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="skill_pack.document.reader", enabled=True)

    scout = MagicMock()
    scout.id = "scout:proj-001:grp1"
    scout.project_id = "proj-001"
    scout.role = "scout"
    scout.group_id = "grp1"

    session.get.side_effect = lambda model, row_id: (
        _build_project() if row_id == "proj-001" else scout if row_id == "scout:proj-001:grp1" else None
    )

    assignment = ExtensionAssignment(
        project_id="proj-001",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        assignment_type="agent",
        agent_id="scout:proj-001:grp1",
        enabled=True,
        assigned_at=datetime(2026, 4, 19, 12, 0, 0),
        assigned_by="ou_admin",
    )
    group_dir = tmp_path / "projects" / "proj-001" / "groups" / "grp1"
    group_dir.mkdir(parents=True, exist_ok=True)
    config_path = group_dir / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "group": {"id": "grp1"},
                "installed_skills": [
                    {
                        "name": "document-reader-docx",
                        "version": "1.0.0",
                        "source": "builtin",
                        "managed_assignment_source": "extension",
                        "managed_assignment_type": "agent",
                        "managed_target_id": "scout:proj-001:grp1",
                        "managed_by_extensions": ["skill_pack.document.reader"],
                        "managed_extension_versions": {"skill_pack.document.reader": "0.9.0"},
                        "managed_resolution_paths": {"skill_pack.document.reader": ["skill_pack.document.reader"]},
                    },
                    {
                        "name": "intent-classifier",
                        "version": "1.0.0",
                        "source": "builtin",
                    },
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session.execute.side_effect = [
        _scalar_result(assignment),
        _scalar_result_many([]),
        _scalar_result_many([scout]),
    ]

    client = TestClient(app)
    response = client.post(
        "/api/extensions/unassign",
        json={
            "project_id": "proj-001",
            "extension_id": "skill_pack.document.reader",
            "assignment_type": "agent",
            "agent_id": "scout:proj-001:grp1",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["enabled"] is False
    group_config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert group_config["installed_skills"] == [
        {
            "name": "intent-classifier",
            "version": "1.0.0",
            "source": "builtin",
        }
    ]


def test_disabling_document_skill_pack_removes_keeper_skills(tmp_path: Path) -> None:
    app, service, session = _build_app(tmp_path)
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="skill_pack.document.reader", enabled=True)

    assignment = ExtensionAssignment(
        project_id="proj-001",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        assignment_type="project",
        agent_id="",
        enabled=True,
        assigned_by="ou_admin",
    )
    config_path = tmp_path / "projects" / "proj-001" / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "project": {"id": "proj-001"},
                "keeper": {
                    "installed_skills": [
                        {
                            "name": "document-reader-pdf",
                            "version": "1.0.0",
                            "source": "builtin",
                            "managed_assignment_source": "extension",
                            "managed_assignment_type": "project",
                            "managed_target_id": "proj-001",
                            "managed_by_extensions": ["skill_pack.document.reader"],
                            "managed_extension_versions": {"skill_pack.document.reader": "0.9.0"},
                            "managed_resolution_paths": {"skill_pack.document.reader": ["skill_pack.document.reader"]},
                        }
                    ]
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session.execute.side_effect = [
        _scalar_result_many([assignment]),
        _scalar_result_many([]),
        _scalar_result_many([]),
    ]

    client = TestClient(app)
    response = client.post("/api/extensions/skill_pack.document.reader/enable", json={"enabled": False})

    assert response.status_code == 200
    project_config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert project_config["keeper"]["installed_skills"] == []
