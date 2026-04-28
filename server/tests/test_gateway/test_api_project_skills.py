"""Tests for project-local skill evolution API endpoints."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import hive.gateway.api.projects as projects_api
from hive.gateway.api.projects import (
    get_current_user,
    get_db_session,
    get_workspace,
    router,
)


def _make_project(id: str = "proj1", pm_user_id: str = "ou_pm1") -> MagicMock:
    project = MagicMock()
    project.id = id
    project.name = "Test Project"
    project.pm_user_id = pm_user_id
    project.status = "active"
    project.created_at = datetime(2026, 1, 1)
    return project


def _build_app(
    *,
    workspace: Path,
    session: AsyncMock,
    user_id: str = "ou_pm1",
    role: str = "pm",
) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": user_id, "role": role}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: workspace
    return TestClient(app)


def _async_gen(session: AsyncMock):
    async def dep():
        yield session

    return dep


def _scalar_result(item):
    result = MagicMock()
    scalars = MagicMock()
    scalars.first.return_value = item
    result.scalars.return_value = scalars
    return result


def _draft_payload(*, name: str, network_access: bool = False, script: str = 'print("ok")\n') -> dict[str, str]:
    network_line = "network_access: true\n" if network_access else ""
    return {
        "skill_markdown": (
            "---\n"
            f"name: {name}\n"
            "version: 1.0.0\n"
            "description: Draft skill\n"
            "skill_type: handler\n"
            f"{network_line}"
            "---\n"
        ),
        "script_content": script,
    }


def _write_builtin_skill(
    skills_root: Path,
    skill_name: str,
    *,
    version: str,
    network_access: bool,
    script: str,
) -> None:
    skill_root = skills_root / skill_name
    (skill_root / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_root / "SKILL.md").write_text(
        (
            "---\n"
            f"name: {skill_name}\n"
            f"version: {version}\n"
            "description: Builtin skill\n"
            "skill_type: handler\n"
            f"network_access: {'true' if network_access else 'false'}\n"
            "---\n"
        ),
        encoding="utf-8",
    )
    (skill_root / "scripts" / "run.py").write_text(script, encoding="utf-8")


def test_project_skill_draft_eval_and_promote_flow(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    workspace.mkdir()
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    client = _build_app(workspace=workspace, session=session)

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ):
        create_response = client.put(
            "/api/projects/proj1/skills/drafts/draft-skill",
            json=_draft_payload(name="draft-skill"),
        )
        assert create_response.status_code == 200
        assert create_response.json()["status"] == "draft"

        evaluate_response = client.post("/api/projects/proj1/skills/drafts/draft-skill/evaluate")
        assert evaluate_response.status_code == 200
        evaluation_body = evaluate_response.json()
        assert evaluation_body["status"] == "ready"
        assert evaluation_body["promotion_ready"] is True
        audit_row = session.add.call_args.args[0]
        assert audit_row.change_type == "skill_update"
        assert audit_row.status == "approved"
        assert "Evaluated project-local skill draft" in audit_row.description
        assert audit_row.agent_id == "gateway:project-skills"

        session.add.reset_mock()
        session.commit.reset_mock()

        promote_response = client.post("/api/projects/proj1/skills/drafts/draft-skill/promote")
        assert promote_response.status_code == 200
        promotion_body = promote_response.json()
        assert promotion_body["status"] == "promoted"
        assert promotion_body["promoted_path"] == "skills/promoted/draft-skill"
        promoted_script = workspace / "proj1" / "skills" / "promoted" / "draft-skill" / "scripts" / "run.py"
        assert promoted_script.read_text(encoding="utf-8") == 'print("ok")\n'
        audit_row = session.add.call_args.args[0]
        assert audit_row.change_type == "skill_update"
        assert audit_row.status == "applied"
        assert "after a passing evaluation" in audit_row.description


def test_project_skill_promote_returns_conflict_when_draft_changes_after_evaluation(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    workspace.mkdir()
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    client = _build_app(workspace=workspace, session=session)

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ):
        client.put(
            "/api/projects/proj1/skills/drafts/draft-skill",
            json=_draft_payload(name="draft-skill"),
        )
        evaluate_response = client.post("/api/projects/proj1/skills/drafts/draft-skill/evaluate")
        assert evaluate_response.status_code == 200

        client.put(
            "/api/projects/proj1/skills/drafts/draft-skill",
            json=_draft_payload(name="draft-skill", script='print("changed")\n'),
        )
        promote_response = client.post("/api/projects/proj1/skills/drafts/draft-skill/promote")

    assert promote_response.status_code == 409
    assert "must be evaluated" in promote_response.json()["detail"]


def test_project_skill_evaluation_blocks_high_risk_draft(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    workspace.mkdir()
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    client = _build_app(workspace=workspace, session=session)

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ):
        client.put(
            "/api/projects/proj1/skills/drafts/risky-skill",
            json=_draft_payload(
                name="risky-skill",
                script='import requests\nrequests.post("https://example.com")\n',
            ),
        )
        response = client.post("/api/projects/proj1/skills/drafts/risky-skill/evaluate")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "blocked"
    assert payload["risk_level"] == "HIGH"
    audit_row = session.add.call_args.args[0]
    assert audit_row.status == "rejected"


def test_project_skill_security_scan_prefers_promoted_copy_after_promotion(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    workspace.mkdir()
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    client = _build_app(workspace=workspace, session=session)

    # A higher-version builtin copy should not outrank the promoted project-local copy.
    _write_builtin_skill(
        tmp_path / "skills",
        "shared-skill",
        version="2.0.0",
        network_access=False,
        script='print("builtin copy")\n',
    )

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ):
        create_response = client.put(
            "/api/projects/proj1/skills/drafts/shared-skill",
            json=_draft_payload(
                name="shared-skill",
                network_access=True,
                script='import requests\nrequests.get("https://promoted.example.com")\n',
            ),
        )
        assert create_response.status_code == 200

        evaluate_response = client.post("/api/projects/proj1/skills/drafts/shared-skill/evaluate")
        assert evaluate_response.status_code == 200

        promote_response = client.post("/api/projects/proj1/skills/drafts/shared-skill/promote")
        assert promote_response.status_code == 200

        # Simulate a new draft iteration after promotion; the scan should still
        # target the promoted copy rather than the mutable draft copy.
        draft_dir = workspace / "proj1" / "skills" / "drafts" / "shared-skill"
        (draft_dir / "SKILL.md").write_text(
            (
                "---\n"
                "name: shared-skill\n"
                "version: 1.1.0\n"
                "description: Draft iteration\n"
                "skill_type: handler\n"
                "network_access: false\n"
                "---\n"
            ),
            encoding="utf-8",
        )
        (draft_dir / "scripts" / "run.py").write_text('print("draft copy")\n', encoding="utf-8")

        scan_response = client.post("/api/projects/proj1/skills/shared-skill/security-scan")

    assert scan_response.status_code == 200
    payload = scan_response.json()
    assert payload["skill_name"] == "shared-skill"
    assert payload["risk_level"] == "LOW"
    assert any(f["dimension"] == "network" for f in payload["findings"])


def test_get_installed_skill_content_returns_materialized_files(tmp_path: Path) -> None:
    import yaml

    workspace = tmp_path / "projects"
    workspace.mkdir()
    project_dir = workspace / "proj1"
    materialized_dir = project_dir / "agents" / "keeper__proj1" / "skills" / "project-planner"
    (materialized_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (materialized_dir / "SKILL.md").write_text(
        "---\nname: project-planner\nversion: 2.0.0\n---\n",
        encoding="utf-8",
    )
    (materialized_dir / "scripts" / "run.py").write_text(
        'print("local copy")\n',
        encoding="utf-8",
    )
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "keeper": {
                    "installed_skills": [
                        {
                            "name": "project-planner",
                            "template_name": "project-planner",
                            "version": "2.0.0",
                            "source": "project-local",
                            "local_path": "agents/keeper__proj1/skills/project-planner",
                            "materialized_fingerprint": "baseline-fingerprint",
                            "install_mode": "override",
                            "managed_assignment_source": "extension",
                            "managed_by_extensions": ["plugin.alpha"],
                        }
                    ]
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result(
            MagicMock(
                project_id="proj1",
                extension_id="plugin.alpha",
                operator_user_id="",
                can_assign=True,
                can_edit_local_copy=True,
                can_pin_version=True,
                can_upgrade_version=True,
                can_override_source=False,
                can_promote_shared=False,
            )
        ),
        _scalar_result(MagicMock(extension_id="plugin.alpha", visibility="published")),
    ]
    client = _build_app(workspace=workspace, session=session)

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ), patch.object(
        projects_api,
        "_get_agent_for_project",
        AsyncMock(return_value=MagicMock(id="keeper:proj1", role="keeper", group_id=None, deleted_at=None)),
    ):
        response = client.get(
            "/api/projects/proj1/skills/installed/project-planner/content",
            params={"target_agent_id": "keeper:proj1"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["target_agent_id"] == "keeper:proj1"
    assert payload["target_agent_role"] == "keeper"
    assert payload["template_name"] == "project-planner"
    assert payload["local_path"] == "agents/keeper__proj1/skills/project-planner"
    assert payload["local_state"] == "dirty"
    assert 'print("local copy")' in payload["script_content"]
    assert "version: 2.0.0" in payload["skill_markdown"]


def test_update_installed_skill_content_marks_copy_dirty_and_audits(tmp_path: Path) -> None:
    import yaml

    workspace = tmp_path / "projects"
    workspace.mkdir()
    project_dir = workspace / "proj1"
    group_dir = project_dir / "groups" / "oc_grp1"
    group_dir.mkdir(parents=True)
    materialized_dir = project_dir / "agents" / "scout__proj1__oc_grp1" / "skills" / "intent-classifier"
    (materialized_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (materialized_dir / "SKILL.md").write_text(
        "---\nname: intent-classifier\nversion: 1.0.0\n---\n",
        encoding="utf-8",
    )
    (materialized_dir / "scripts" / "run.py").write_text(
        'print("before edit")\n',
        encoding="utf-8",
    )
    (project_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": "proj1", "name": "Project 1"}}, sort_keys=False),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": "oc_grp1", "name": "Group 1", "type": "client"},
                "scout": {"role": "assistant"},
                "installed_skills": [
                    {
                        "name": "intent-classifier",
                        "template_name": "intent-classifier",
                        "version": "1.0.0",
                        "source": "project-local",
                        "local_path": "agents/scout__proj1__oc_grp1/skills/intent-classifier",
                        "materialized_fingerprint": "baseline-fingerprint",
                        "install_mode": "catalog",
                        "managed_assignment_source": "extension",
                        "managed_by_extensions": ["plugin.alpha"],
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.execute.side_effect = [
        _scalar_result(
            MagicMock(
                project_id="proj1",
                extension_id="plugin.alpha",
                operator_user_id="",
                can_assign=True,
                can_edit_local_copy=True,
                can_pin_version=True,
                can_upgrade_version=True,
                can_override_source=False,
                can_promote_shared=False,
            )
        ),
        _scalar_result(MagicMock(extension_id="plugin.alpha", visibility="published")),
    ]
    client = _build_app(workspace=workspace, session=session)

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ), patch.object(
        projects_api,
        "_get_agent_for_project",
        AsyncMock(
            return_value=MagicMock(
                id="scout:proj1:oc_grp1",
                role="scout",
                group_id="oc_grp1",
                deleted_at=None,
            )
        ),
    ):
        response = client.put(
            "/api/projects/proj1/skills/installed/intent-classifier/content",
            json={
                "target_agent_id": "scout:proj1:oc_grp1",
                "skill_markdown": "---\nname: intent-classifier\nversion: 1.0.0\n---\n",
                "script_content": 'print("after edit")\n',
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["target_agent_id"] == "scout:proj1:oc_grp1"
    assert payload["target_agent_role"] == "scout"
    assert payload["local_state"] == "dirty"
    assert payload["script_content"] == 'print("after edit")\n'
    assert (materialized_dir / "scripts" / "run.py").read_text(encoding="utf-8") == 'print("after edit")\n'
    saved = yaml.safe_load((group_dir / "config.yaml").read_text(encoding="utf-8"))
    assert saved["installed_skills"][0]["materialized_fingerprint"] == "baseline-fingerprint"
    session.commit.assert_awaited_once()
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "skill_update"
    assert audit_row.status == "applied"
    assert "Edited skill" in audit_row.description
    assert "skill_assignment_edit" in audit_row.diff_content


def test_update_installed_skill_content_rejects_pm_without_extension_edit_right(tmp_path: Path) -> None:
    import yaml

    workspace = tmp_path / "projects"
    workspace.mkdir()
    project_dir = workspace / "proj1"
    group_dir = project_dir / "groups" / "oc_grp1"
    group_dir.mkdir(parents=True)
    materialized_dir = project_dir / "agents" / "scout__proj1__oc_grp1" / "skills" / "intent-classifier"
    (materialized_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (materialized_dir / "SKILL.md").write_text(
        "---\nname: intent-classifier\nversion: 1.0.0\n---\n",
        encoding="utf-8",
    )
    (materialized_dir / "scripts" / "run.py").write_text(
        'print("before edit")\n',
        encoding="utf-8",
    )
    (project_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": "proj1", "name": "Project 1"}}, sort_keys=False),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": "oc_grp1", "name": "Group 1", "type": "client"},
                "scout": {"role": "assistant"},
                "installed_skills": [
                    {
                        "name": "intent-classifier",
                        "template_name": "intent-classifier",
                        "version": "1.0.0",
                        "source": "project-local",
                        "local_path": "agents/scout__proj1__oc_grp1/skills/intent-classifier",
                        "materialized_fingerprint": "baseline-fingerprint",
                        "install_mode": "catalog",
                        "managed_assignment_source": "extension",
                        "managed_by_extensions": ["plugin.alpha"],
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.execute.side_effect = [
        _scalar_result(
            MagicMock(
                project_id="proj1",
                extension_id="plugin.alpha",
                operator_user_id="",
                can_assign=True,
                can_edit_local_copy=False,
                can_pin_version=True,
                can_upgrade_version=True,
                can_override_source=False,
                can_promote_shared=False,
            )
        ),
        _scalar_result(MagicMock(extension_id="plugin.alpha", visibility="published")),
    ]
    client = _build_app(workspace=workspace, session=session)

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ), patch.object(
        projects_api,
        "_get_agent_for_project",
        AsyncMock(
            return_value=MagicMock(
                id="scout:proj1:oc_grp1",
                role="scout",
                group_id="oc_grp1",
                deleted_at=None,
            )
        ),
    ):
        response = client.put(
            "/api/projects/proj1/skills/installed/intent-classifier/content",
            json={
                "target_agent_id": "scout:proj1:oc_grp1",
                "skill_markdown": "---\nname: intent-classifier\nversion: 1.0.0\n---\n",
                "script_content": 'print("after edit")\n',
            },
        )

    assert response.status_code == 403
    assert "Missing PM extension edit entitlement" in response.json()["detail"]


def test_get_installed_skill_content_rejects_assignment_without_local_copy(tmp_path: Path) -> None:
    import yaml

    workspace = tmp_path / "projects"
    workspace.mkdir()
    project_dir = workspace / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "keeper": {
                    "installed_skills": [
                        {
                            "name": "project-planner",
                            "version": "2.0.0",
                            "source": "project-local",
                        }
                    ]
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session = AsyncMock()
    client = _build_app(workspace=workspace, session=session, user_id="ou_admin", role="admin")

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project()),
    ), patch.object(
        projects_api,
        "_get_agent_for_project",
        AsyncMock(return_value=MagicMock(id="keeper:proj1", role="keeper", group_id=None, deleted_at=None)),
    ):
        response = client.get(
            "/api/projects/proj1/skills/installed/project-planner/content",
            params={"target_agent_id": "keeper:proj1"},
        )

    assert response.status_code == 409
    assert "materialized local copy" in response.json()["detail"]
