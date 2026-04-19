"""Acceptance scenario for the first closed-loop curated starter extension module."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from zipfile import ZipFile

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.agent.scope import AgentScope
from hive.agent.tools.scout_tools import RunSkillTool
from hive.db.models import Agent, ExtensionAssignment, Project
from hive.extensions.hub import build_local_extension_marketplace_service
from hive.gateway.api.extensions import (
    get_current_user,
    get_db_session,
    get_extension_marketplace_service,
    get_workspace,
    router,
)

_SERVER_SKILLS_ROOT = Path(__file__).resolve().parents[2] / "skills"


def _scalar_result_many(items):
    result = MagicMock()
    scalars = MagicMock()
    materialized = list(items)
    scalars.all.return_value = materialized
    scalars.first.return_value = materialized[0] if materialized else None
    result.scalars.return_value = scalars
    return result


def _write_project_config(workspace: Path, project_id: str) -> None:
    project_dir = workspace / project_id
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "config.yaml").write_text(
        yaml.safe_dump({"project": {"id": project_id}, "keeper": {"installed_skills": []}}, sort_keys=False),
        encoding="utf-8",
    )


def _write_group_config(workspace: Path, project_id: str, group_id: str) -> None:
    group_dir = workspace / project_id / "groups" / group_id
    group_dir.mkdir(parents=True, exist_ok=True)
    (group_dir / "config.yaml").write_text(
        yaml.safe_dump({"group": {"id": group_id}, "installed_skills": []}, sort_keys=False),
        encoding="utf-8",
    )


def _write_docx(path: Path) -> None:
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">
  <Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>
  <Default Extension=\"xml\" ContentType=\"application/xml\"/>
  <Override
    PartName=\"/word/document.xml\"
    ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"
  />
</Types>
""",
        )
        archive.writestr(
            "_rels/.rels",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">
  <Relationship
    Id=\"rId1\"
    Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\"
    Target=\"word/document.xml\"
  />
</Relationships>
""",
        )
        archive.writestr(
            "word/document.xml",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">
  <w:body>
    <w:p><w:r><w:t>Starter extension acceptance note</w:t></w:r></w:p>
    <w:p><w:r><w:t>Scout can read local DOCX files.</w:t></w:r></w:p>
  </w:body>
</w:document>
""",
        )


def _mount_builtin_skills(tmp_root: Path) -> None:
    target = tmp_root / "skills"
    if target.exists():
        return
    try:
        target.symlink_to(_SERVER_SKILLS_ROOT, target_is_directory=True)
    except OSError:
        shutil.copytree(_SERVER_SKILLS_ROOT, target)


@pytest.mark.asyncio
async def test_curated_starter_extension_closed_loop_acceptance(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    project_id = "proj-accept"
    group_id = "grp-accept"
    agent_id = f"scout:{project_id}:{group_id}"
    _mount_builtin_skills(tmp_path)
    _write_project_config(workspace, project_id)
    _write_group_config(workspace, project_id, group_id)

    project = Project(
        id=project_id,
        name="Acceptance",
        pm_user_id="ou_admin",
        config_path=f"projects/{project_id}/config.yaml",
    )
    agent = Agent(
        id=agent_id,
        project_id=project_id,
        role="scout",
        group_id=group_id,
        config_path=f"projects/{project_id}/groups/{group_id}/config.yaml",
        status="active",
    )
    assignments: list[ExtensionAssignment] = []
    session = AsyncMock()

    def _capture_add(row):
        if isinstance(row, ExtensionAssignment):
            assignments.append(row)

    session.add = MagicMock(side_effect=_capture_add)
    session.commit = AsyncMock()
    session.get.side_effect = lambda model, row_id: (
        project if row_id == project_id else agent if row_id == agent_id else None
    )

    execute_step = {"value": 0}

    async def _execute(*args, **kwargs):
        del args, kwargs
        execute_step["value"] += 1
        if execute_step["value"] == 1:
            return _scalar_result_many([])
        if execute_step["value"] == 2:
            return _scalar_result_many(assignments)
        if execute_step["value"] == 3:
            return _scalar_result_many([agent])
        if execute_step["value"] == 4:
            return _scalar_result_many(assignments)
        if execute_step["value"] == 5:
            return _scalar_result_many([])
        if execute_step["value"] == 6:
            return _scalar_result_many([agent])
        return _scalar_result_many([])

    session.execute.side_effect = _execute
    service = build_local_extension_marketplace_service(workspace)

    async def _db_dep():
        yield session

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _db_dep
    app.dependency_overrides[get_extension_marketplace_service] = lambda: service
    app.dependency_overrides[get_workspace] = lambda: workspace

    client = TestClient(app)

    catalog = client.get("/api/extensions/catalog")
    assert catalog.status_code == 200
    catalog_ids = {item["extension_id"] for item in catalog.json()["items"]}
    assert "bundle.document.assistant" in catalog_ids

    install_response = client.post(
        "/api/extensions/install",
        json={
            "source_id": "builtin",
            "extension_id": "bundle.document.assistant",
            "version": "0.9.0",
        },
    )
    assert install_response.status_code == 200

    enable_response = client.post("/api/extensions/bundle.document.assistant/enable", json={"enabled": True})
    assert enable_response.status_code == 200
    assert enable_response.json()["enabled"] is True

    assign_response = client.post(
        "/api/extensions/assign",
        json={
            "project_id": project_id,
            "extension_id": "bundle.document.assistant",
            "version": "0.9.0",
            "assignment_type": "agent",
            "agent_id": agent_id,
        },
    )
    assert assign_response.status_code == 200

    group_config_path = workspace / project_id / "groups" / group_id / "config.yaml"
    group_config = yaml.safe_load(group_config_path.read_text(encoding="utf-8"))
    installed_entries = group_config["installed_skills"]
    assert {entry["name"] for entry in installed_entries} == {
        "document-reader-pdf",
        "document-reader-docx",
        "document-reader-xlsx",
    }

    document_path = tmp_path / "starter-acceptance.docx"
    _write_docx(document_path)
    tool = RunSkillTool(
        scope=AgentScope(project_id=project_id, group_id=group_id, agent_id=agent_id),
        workspace=workspace,
        installed_skills=installed_entries,
    )
    result = await tool.execute(
        skill_name="document-reader-docx",
        input_data={"message": "Read the local DOCX", "context": {"file_path": str(document_path)}},
    )
    payload = json.loads(result)
    assert payload["error"] is None
    assert "Starter extension acceptance note" in payload["text"]

    disable_response = client.post("/api/extensions/bundle.document.assistant/enable", json={"enabled": False})
    assert disable_response.status_code == 200
    assert disable_response.json()["enabled"] is False

    disabled_group_config = yaml.safe_load(group_config_path.read_text(encoding="utf-8"))
    assert disabled_group_config["installed_skills"] == []

    denied_tool = RunSkillTool(
        scope=AgentScope(project_id=project_id, group_id=group_id, agent_id=agent_id),
        workspace=workspace,
        installed_skills=disabled_group_config["installed_skills"],
    )
    denied = await denied_tool.execute(
        skill_name="document-reader-docx",
        input_data={"message": "Read again", "context": {"file_path": str(document_path)}},
    )
    assert "Policy denied" in denied

    remove_response = client.delete("/api/extensions/bundle.document.assistant")
    assert remove_response.status_code == 200
    assert remove_response.json()["install_state"] == "removed"
