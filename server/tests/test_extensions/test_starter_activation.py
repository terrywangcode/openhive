"""Integration coverage for curated starter extension activation."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml

from hive.db.models import Agent, ExtensionAssignment
from hive.extensions.activation import sync_extension_managed_skills_for_project
from hive.extensions.hub import build_local_extension_marketplace_service
from hive.skills.registry import SkillRegistry


def _write_project_config(workspace: Path, project_id: str) -> None:
    project_dir = workspace / project_id
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "project": {"id": project_id},
                "keeper": {"installed_skills": []},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )


def _write_group_config(workspace: Path, project_id: str, group_id: str) -> None:
    group_dir = workspace / project_id / "groups" / group_id
    group_dir.mkdir(parents=True, exist_ok=True)
    (group_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "group": {"id": group_id},
                "installed_skills": [],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )


def _keeper_skill_names(workspace: Path, project_id: str) -> list[str]:
    config = yaml.safe_load((workspace / project_id / "config.yaml").read_text(encoding="utf-8")) or {}
    entries = config.get("keeper", {}).get("installed_skills", [])
    return [entry["name"] for entry in entries if isinstance(entry, dict)]


def _keeper_skill_entries(workspace: Path, project_id: str) -> list[dict[str, object]]:
    config = yaml.safe_load((workspace / project_id / "config.yaml").read_text(encoding="utf-8")) or {}
    entries = config.get("keeper", {}).get("installed_skills", [])
    return [entry for entry in entries if isinstance(entry, dict)]


def _keeper_enabled_extensions(workspace: Path, project_id: str) -> list[str]:
    config = yaml.safe_load((workspace / project_id / "config.yaml").read_text(encoding="utf-8")) or {}
    entries = config.get("keeper", {}).get("enabled_extensions", [])
    return [entry for entry in entries if isinstance(entry, str)]


def _scout_skill_entries(workspace: Path, project_id: str, group_id: str) -> list[dict[str, object]]:
    config_path = workspace / project_id / "groups" / group_id / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    entries = config.get("installed_skills", [])
    return [entry for entry in entries if isinstance(entry, dict)]


def _scout_enabled_extensions(workspace: Path, project_id: str, group_id: str) -> list[str]:
    config_path = workspace / project_id / "groups" / group_id / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    entries = config.get("enabled_extensions", [])
    return [entry for entry in entries if isinstance(entry, str)]


def _scalar_result_many(items):
    result = MagicMock()
    scalars = MagicMock()
    materialized = list(items)
    scalars.all.return_value = materialized
    scalars.first.return_value = materialized[0] if materialized else None
    result.scalars.return_value = scalars
    return result


@pytest.mark.asyncio
async def test_starter_builtin_catalog_includes_document_and_presentation_entries(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    service = build_local_extension_marketplace_service(workspace)

    catalog_ids = {item.extension_id for item in service.list_catalog_entries()}

    assert "plugin.governed.browser" in catalog_ids
    assert "plugin.live.search" in catalog_ids
    assert "skill_pack.document.reader" in catalog_ids
    assert "bundle.document.assistant" in catalog_ids
    assert "blueprint.document.assistant" in catalog_ids
    assert "plugin.presentation.authoring" in catalog_ids
    assert "bundle.presentation.authoring" in catalog_ids
    assert "blueprint.presentation.authoring" in catalog_ids


def test_builtin_skill_pack_manifest_names_resolve_to_executable_skills() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    registry = SkillRegistry()

    for manifest_path in sorted((repo_root / "extensions" / "builtin").glob("skill-pack-*/extension.yaml")):
        payload = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
        skill_names = payload.get("skill_names", [])
        assert skill_names, f"{manifest_path} must declare skill_names"
        for skill_name in skill_names:
            assert isinstance(skill_name, str)
            for role in ("keeper", "scout"):
                meta = registry.get_for_agent_role(skill_name, agent_role=role, provenance="builtin")
                assert meta.script_path.exists()
                assert meta.script_path.name == "run.py"


@pytest.mark.asyncio
async def test_project_assignment_materializes_keeper_document_skills(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    project_id = "proj-docs"
    _write_project_config(workspace, project_id)

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result_many(
            [
                ExtensionAssignment(
                    project_id=project_id,
                    extension_id="skill_pack.document.reader",
                    version="0.9.0",
                    assignment_type="project",
                    agent_id="",
                    enabled=True,
                    assigned_by="ou_admin",
                )
            ]
        ),
        _scalar_result_many([]),
    ]

    service = build_local_extension_marketplace_service(workspace)
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="skill_pack.document.reader", enabled=True)

    result = await sync_extension_managed_skills_for_project(
        session=session,
        workspace=workspace,
        service=service,
        project_id=project_id,
    )

    assert set(_keeper_skill_names(workspace, project_id)) == {
        "document-reader-pdf",
        "document-reader-docx",
        "document-reader-xlsx",
    }
    assert result.keeper.added_skills == (
        "document-reader-docx",
        "document-reader-pdf",
        "document-reader-xlsx",
    )
    assert _keeper_enabled_extensions(workspace, project_id) == ["skill_pack.document.reader"]


@pytest.mark.asyncio
async def test_project_assignment_adopts_existing_keeper_document_copies(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    project_id = "proj-docs"
    _write_project_config(workspace, project_id)
    config_path = workspace / project_id / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    config["keeper"]["installed_skills"] = [
        {
            "name": "document-reader-pdf",
            "version": "1.0.0",
            "source": "builtin",
            "template_name": "document-reader-pdf",
            "local_path": "agents/keeper__proj-docs/skills/document-reader-pdf",
            "materialized_fingerprint": "pdf-fingerprint",
            "install_mode": "catalog",
        },
        {
            "name": "document-reader-docx",
            "version": "1.0.0",
            "source": "builtin",
            "template_name": "document-reader-docx",
            "local_path": "agents/keeper__proj-docs/skills/document-reader-docx",
            "materialized_fingerprint": "docx-fingerprint",
            "install_mode": "catalog",
        },
        {
            "name": "document-reader-xlsx",
            "version": "1.0.0",
            "source": "builtin",
            "template_name": "document-reader-xlsx",
            "local_path": "agents/keeper__proj-docs/skills/document-reader-xlsx",
            "materialized_fingerprint": "xlsx-fingerprint",
            "install_mode": "catalog",
        },
    ]
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result_many(
            [
                ExtensionAssignment(
                    project_id=project_id,
                    extension_id="bundle.document.assistant",
                    version="0.9.0",
                    assignment_type="project",
                    agent_id="",
                    enabled=True,
                    assigned_by="ou_admin",
                )
            ]
        ),
        _scalar_result_many([]),
    ]

    service = build_local_extension_marketplace_service(workspace)
    service.install_extension(
        source_id="builtin",
        extension_id="bundle.document.assistant",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="bundle.document.assistant", enabled=True)

    result = await sync_extension_managed_skills_for_project(
        session=session,
        workspace=workspace,
        service=service,
        project_id=project_id,
    )

    entries = _keeper_skill_entries(workspace, project_id)
    assert {entry["name"] for entry in entries} == {
        "document-reader-pdf",
        "document-reader-docx",
        "document-reader-xlsx",
    }
    assert result.keeper.added_skills == (
        "document-reader-docx",
        "document-reader-pdf",
        "document-reader-xlsx",
    )
    for entry in entries:
        assert entry["managed_assignment_source"] == "extension"
        assert entry["managed_assignment_type"] == "project"
        assert entry["managed_target_id"] == project_id
        assert entry["managed_by_extensions"] == ["bundle.document.assistant"]
        assert entry["local_path"] == f"agents/keeper__proj-docs/skills/{entry['name']}"
        assert entry["materialized_fingerprint"] == f"{entry['name'].removeprefix('document-reader-')}-fingerprint"


@pytest.mark.asyncio
async def test_agent_assignment_materializes_scout_document_skills(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    project_id = "proj-docs"
    group_id = "grp-docs"
    agent_id = f"scout:{project_id}:{group_id}"
    _write_project_config(workspace, project_id)
    _write_group_config(workspace, project_id, group_id)

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result_many(
            [
                ExtensionAssignment(
                    project_id=project_id,
                    extension_id="bundle.document.assistant",
                    version="0.9.0",
                    assignment_type="agent",
                    agent_id=agent_id,
                    enabled=True,
                    assigned_by="ou_admin",
                )
            ]
        ),
        _scalar_result_many(
            [
                Agent(
                    id=agent_id,
                    project_id=project_id,
                    role="scout",
                    group_id=group_id,
                    config_path=f"projects/{project_id}/groups/{group_id}/config.yaml",
                    status="active",
                )
            ]
        ),
    ]

    service = build_local_extension_marketplace_service(workspace)
    service.install_extension(
        source_id="builtin",
        extension_id="bundle.document.assistant",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="bundle.document.assistant", enabled=True)

    result = await sync_extension_managed_skills_for_project(
        session=session,
        workspace=workspace,
        service=service,
        project_id=project_id,
    )

    scout_entries = _scout_skill_entries(workspace, project_id, group_id)
    assert {entry["name"] for entry in scout_entries} == {
        "document-reader-pdf",
        "document-reader-docx",
        "document-reader-xlsx",
    }
    assert result.scouts[0].target_id == agent_id
    assert result.scouts[0].added_skills == (
        "document-reader-docx",
        "document-reader-pdf",
        "document-reader-xlsx",
    )
    assert _scout_enabled_extensions(workspace, project_id, group_id) == ["bundle.document.assistant"]


@pytest.mark.asyncio
async def test_disable_or_remove_revokes_managed_document_skills(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    project_id = "proj-docs"
    _write_project_config(workspace, project_id)

    assignment = ExtensionAssignment(
        project_id=project_id,
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        assignment_type="project",
        agent_id="",
        enabled=True,
        assigned_by="ou_admin",
    )
    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result_many([assignment]),
        _scalar_result_many([]),
        _scalar_result_many([assignment]),
        _scalar_result_many([]),
    ]

    service = build_local_extension_marketplace_service(workspace)
    service.install_extension(
        source_id="builtin",
        extension_id="skill_pack.document.reader",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="skill_pack.document.reader", enabled=True)

    await sync_extension_managed_skills_for_project(
        session=session,
        workspace=workspace,
        service=service,
        project_id=project_id,
    )
    assert set(_keeper_skill_names(workspace, project_id)) == {
        "document-reader-pdf",
        "document-reader-docx",
        "document-reader-xlsx",
    }

    service.set_enabled(extension_id="skill_pack.document.reader", enabled=False)
    result = await sync_extension_managed_skills_for_project(
        session=session,
        workspace=workspace,
        service=service,
        project_id=project_id,
    )

    assert _keeper_skill_names(workspace, project_id) == []
    assert _keeper_enabled_extensions(workspace, project_id) == []
    assert result.keeper.removed_skills == (
        "document-reader-docx",
        "document-reader-pdf",
        "document-reader-xlsx",
    )


@pytest.mark.asyncio
async def test_presentation_bundle_assignment_keeps_keeper_skill_inventory_unchanged(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    project_id = "proj-presentations"
    _write_project_config(workspace, project_id)

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result_many(
            [
                ExtensionAssignment(
                    project_id=project_id,
                    extension_id="bundle.presentation.authoring",
                    version="0.9.0",
                    assignment_type="project",
                    agent_id="",
                    enabled=True,
                    assigned_by="ou_admin",
                )
            ]
        ),
        _scalar_result_many([]),
    ]

    service = build_local_extension_marketplace_service(workspace)
    service.install_extension(
        source_id="builtin",
        extension_id="bundle.presentation.authoring",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="bundle.presentation.authoring", enabled=True)

    result = await sync_extension_managed_skills_for_project(
        session=session,
        workspace=workspace,
        service=service,
        project_id=project_id,
    )

    assert _keeper_skill_names(workspace, project_id) == []
    assert result.keeper.added_skills == ()
    assert result.keeper.active_managed_skills == ()
    assert _keeper_enabled_extensions(workspace, project_id) == ["bundle.presentation.authoring"]


@pytest.mark.asyncio
async def test_project_assignment_materializes_keeper_enabled_browser_extension(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    project_id = "proj-browser"
    _write_project_config(workspace, project_id)

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result_many(
            [
                ExtensionAssignment(
                    project_id=project_id,
                    extension_id="plugin.governed.browser",
                    version="0.9.0",
                    assignment_type="project",
                    agent_id="",
                    enabled=True,
                    assigned_by="ou_admin",
                )
            ]
        ),
        _scalar_result_many([]),
    ]

    service = build_local_extension_marketplace_service(workspace)
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.governed.browser",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.governed.browser", enabled=True)

    await sync_extension_managed_skills_for_project(
        session=session,
        workspace=workspace,
        service=service,
        project_id=project_id,
    )

    assert _keeper_skill_names(workspace, project_id) == []
    assert _keeper_enabled_extensions(workspace, project_id) == ["plugin.governed.browser"]


@pytest.mark.asyncio
async def test_agent_assignment_materializes_scout_enabled_live_search_extension(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    project_id = "proj-search"
    group_id = "grp-search"
    agent_id = f"scout:{project_id}:{group_id}"
    _write_project_config(workspace, project_id)
    _write_group_config(workspace, project_id, group_id)

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result_many(
            [
                ExtensionAssignment(
                    project_id=project_id,
                    extension_id="plugin.live.search",
                    version="0.9.0",
                    assignment_type="agent",
                    agent_id=agent_id,
                    enabled=True,
                    assigned_by="ou_admin",
                )
            ]
        ),
        _scalar_result_many(
            [
                Agent(
                    id=agent_id,
                    project_id=project_id,
                    role="scout",
                    group_id=group_id,
                    config_path=f"projects/{project_id}/groups/{group_id}/config.yaml",
                    status="active",
                )
            ]
        ),
    ]

    service = build_local_extension_marketplace_service(workspace)
    service.install_extension(
        source_id="builtin",
        extension_id="plugin.live.search",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="plugin.live.search", enabled=True)

    result = await sync_extension_managed_skills_for_project(
        session=session,
        workspace=workspace,
        service=service,
        project_id=project_id,
    )

    assert _scout_skill_entries(workspace, project_id, group_id) == []
    assert _scout_enabled_extensions(workspace, project_id, group_id) == ["plugin.live.search"]
    assert result.scouts[0].active_managed_skills == ()
