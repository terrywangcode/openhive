"""Tests for prompt shadow testing API endpoints — #16."""

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.gateway.api.projects import get_current_user, get_db_session, get_pipeline_manager, get_workspace, router

_FAKE_WORKSPACE = Path("/tmp/test_workspace")


def _make_project(id: str = "proj1", pm_user_id: str = "ou_pm1"):
    p = MagicMock()
    p.id = id
    p.name = "Test Project"
    p.status = "active"
    p.pm_user_id = pm_user_id
    p.created_at = datetime(2026, 1, 1)
    return p


def _make_prompt_test(
    id: str = "test-uuid-1",
    project_id: str = "proj1",
    status: str = "pending",
    diff_count: int = 3,
    total_count: int = 10,
    shadow_prompt: str = "New prompt",
):
    t = MagicMock()
    t.id = id
    t.project_id = project_id
    t.pipeline_id = "pipeline:proj1"
    t.run_at = datetime(2026, 1, 1, 12, 0, 0)
    t.production_prompt = "Old prompt"
    t.shadow_prompt = shadow_prompt
    t.input_sample = []
    t.production_output = []
    t.shadow_output = []
    t.diff_count = diff_count
    t.total_count = total_count
    t.status = status
    t.created_at = datetime(2026, 1, 1)
    return t


def _write_pipeline_yaml(
    workspace: Path,
    project_id: str = "proj1",
    *,
    with_shadow_prompt: bool = True,
) -> Path:
    pipeline_dir = workspace / project_id / "pipeline"
    pipeline_dir.mkdir(parents=True, exist_ok=True)
    pipeline_path = pipeline_dir / "pipeline.yaml"
    pipeline_path.write_text(
        yaml.safe_dump(
            {
                "project_id": project_id,
                "pipeline_name": "reviewable-pipeline",
                "schedule": "",
                "steps": ["classify"],
                "step_configs": {
                    "classify": {
                        "prompt": "Old prompt",
                        "production_prompt": "Old prompt",
                    },
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    pipeline = yaml.safe_load(pipeline_path.read_text(encoding="utf-8"))
    if with_shadow_prompt:
        pipeline["step_configs"]["classify"]["shadow_prompt"] = "New prompt"
        pipeline_path.write_text(yaml.safe_dump(pipeline, sort_keys=False), encoding="utf-8")
    return pipeline_path


def _build_app(
    current_user: dict,
    session: AsyncMock,
    workspace: Path = _FAKE_WORKSPACE,
    *,
    pipeline_manager=None,
) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: current_user
    app.dependency_overrides[get_db_session] = lambda: session
    app.dependency_overrides[get_workspace] = lambda: workspace
    if pipeline_manager is not None:
        app.dependency_overrides[get_pipeline_manager] = lambda: pipeline_manager
    return TestClient(app)


def _project_result(project):
    result = MagicMock()
    result.scalars.return_value.first.return_value = project
    return result


def _prompt_tests_result(rows):
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    return result


# ---------------------------------------------------------------------------
# GET /api/projects/{id}/prompt-tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_prompt_tests_empty(tmp_path):
    """GET /prompt-tests returns empty list when no tests exist."""
    project = _make_project()
    session = AsyncMock()
    session.get = AsyncMock(return_value=project)
    session.execute = AsyncMock(return_value=MagicMock(
        scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))
    ))

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.get("/api/projects/proj1/prompt-tests")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_list_prompt_tests_returns_records(tmp_path):
    """GET /prompt-tests returns list of PromptTestRecord."""
    project = _make_project()
    pt = _make_prompt_test()
    session = AsyncMock()
    session.get = AsyncMock(return_value=project)
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = [pt]
    session.execute = AsyncMock(return_value=result_mock)

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.get("/api/projects/proj1/prompt-tests")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["test_id"] == "test-uuid-1"
    assert data[0]["status"] == "pending"
    assert data[0]["diff_count"] == 3


@pytest.mark.asyncio
async def test_list_prompt_tests_orders_pending_before_decided(tmp_path):
    """GET /prompt-tests uses an explicit status priority for the review queue."""
    project = _make_project()
    session = AsyncMock()
    session.get = AsyncMock(return_value=project)
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = []
    session.execute = AsyncMock(return_value=result_mock)

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.get("/api/projects/proj1/prompt-tests")

    assert resp.status_code == 200
    stmt = session.execute.call_args.args[0]
    compiled = str(stmt.compile(compile_kwargs={"literal_binds": True}))
    assert "CASE" in compiled
    assert "pending" in compiled
    assert "approved" in compiled
    assert "rejected" in compiled


# ---------------------------------------------------------------------------
# Prompt review setup and shadow-run endpoints
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_prompt_review_config_returns_pipeline_steps(tmp_path):
    """GET /prompt-review/config exposes editable step prompt candidates."""
    project = _make_project()
    _write_pipeline_yaml(tmp_path)
    session = AsyncMock()
    session.execute = AsyncMock(return_value=_project_result(project))

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session, tmp_path)
    resp = client.get("/api/projects/proj1/prompt-review/config")

    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == "proj1"
    assert data["pipeline_name"] == "reviewable-pipeline"
    assert data["steps"] == [
        {
            "step_id": "classify",
            "prompt": "Old prompt",
            "production_prompt": "Old prompt",
            "shadow_prompt": "New prompt",
        }
    ]


@pytest.mark.asyncio
async def test_get_prompt_review_config_without_pipeline_returns_empty_config(tmp_path):
    """GET /prompt-review/config lets projects without pipelines render the no-steps state."""
    project = _make_project()
    session = AsyncMock()
    session.execute = AsyncMock(return_value=_project_result(project))

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session, tmp_path)
    resp = client.get("/api/projects/proj1/prompt-review/config")

    assert resp.status_code == 200
    assert resp.json() == {
        "project_id": "proj1",
        "pipeline_id": "pipeline:proj1",
        "pipeline_name": "not configured",
        "steps": [],
    }


@pytest.mark.asyncio
async def test_update_prompt_candidate_writes_shadow_prompt_and_audit(tmp_path):
    """PUT /prompt-review/candidate writes a candidate without changing production."""
    project = _make_project()
    pipeline_path = _write_pipeline_yaml(tmp_path, with_shadow_prompt=False)
    session = AsyncMock()
    session.execute = AsyncMock(return_value=_project_result(project))
    session.commit = AsyncMock()
    session.add = MagicMock()

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session, tmp_path)
    resp = client.put(
        "/api/projects/proj1/prompt-review/candidate",
        json={"step_id": "classify", "shadow_prompt": "Candidate v2"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["updated_step_id"] == "classify"
    assert data["config"]["steps"][0]["shadow_prompt"] == "Candidate v2"
    pipeline = yaml.safe_load(pipeline_path.read_text(encoding="utf-8"))
    step_config = pipeline["step_configs"]["classify"]
    assert step_config["prompt"] == "Old prompt"
    assert step_config["production_prompt"] == "Old prompt"
    assert step_config["shadow_prompt"] == "Candidate v2"
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "prompt_update"
    assert audit_row.status == "applied"
    audit_payload = json.loads(audit_row.diff_content)
    assert audit_payload["event_type"] == "prompt_candidate_update"
    assert audit_payload["step_id"] == "classify"


@pytest.mark.asyncio
async def test_update_prompt_candidate_without_pipeline_still_requires_pipeline(tmp_path):
    """PUT /prompt-review/candidate stays fail-closed when there is no pipeline to edit."""
    project = _make_project()
    session = AsyncMock()
    session.execute = AsyncMock(return_value=_project_result(project))

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session, tmp_path)
    resp = client.put(
        "/api/projects/proj1/prompt-review/candidate",
        json={"step_id": "classify", "shadow_prompt": "Candidate v2"},
    )

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Pipeline config not found. Deploy a pipeline before creating prompt candidates."


@pytest.mark.asyncio
async def test_run_prompt_shadow_test_triggers_pipeline_and_returns_new_review_item(tmp_path):
    """POST /prompt-review/run triggers the pipeline and returns latest prompt review rows."""
    project = _make_project()
    pt = _make_prompt_test(id="test-created-1", shadow_prompt="Candidate v2")
    _write_pipeline_yaml(tmp_path)
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=[_project_result(project), _prompt_tests_result([pt])])
    session.scalar = AsyncMock(side_effect=[0, 1])
    pipeline_manager = SimpleNamespace(
        trigger=AsyncMock(
            return_value=SimpleNamespace(
                success=True,
                error=None,
            )
        )
    )

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session, tmp_path, pipeline_manager=pipeline_manager)
    resp = client.post("/api/projects/proj1/prompt-review/run")

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["pipeline_name"] == "reviewable-pipeline"
    assert data["prompt_tests_created"] == 1
    assert data["latest_prompt_tests"][0]["test_id"] == "test-created-1"
    pipeline_manager.trigger.assert_awaited_once_with("proj1")


@pytest.mark.asyncio
async def test_run_prompt_shadow_test_409_without_shadow_candidate(tmp_path):
    """POST /prompt-review/run requires a saved shadow candidate first."""
    project = _make_project()
    _write_pipeline_yaml(tmp_path, with_shadow_prompt=False)
    session = AsyncMock()
    session.execute = AsyncMock(return_value=_project_result(project))
    session.scalar = AsyncMock()
    pipeline_manager = SimpleNamespace(trigger=AsyncMock())

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session, tmp_path, pipeline_manager=pipeline_manager)
    resp = client.post("/api/projects/proj1/prompt-review/run")

    assert resp.status_code == 409
    assert resp.json()["detail"] == "Add a shadow prompt candidate before running a prompt test."
    pipeline_manager.trigger.assert_not_called()
    session.scalar.assert_not_called()


# ---------------------------------------------------------------------------
# POST /api/projects/{id}/prompt-tests/{test_id}/approve
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_approve_prompt_test_sets_approved(tmp_path):
    """POST /approve promotes the candidate prompt and sets status to 'approved'."""
    project = _make_project()
    pt = _make_prompt_test()
    pipeline_path = _write_pipeline_yaml(tmp_path)
    session = AsyncMock()
    session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=project))))
    )
    session.get = AsyncMock(return_value=pt)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session, tmp_path)
    resp = client.post("/api/projects/proj1/prompt-tests/test-uuid-1/approve")
    assert resp.status_code == 200
    assert pt.status == "approved"
    pipeline = yaml.safe_load(pipeline_path.read_text(encoding="utf-8"))
    step_config = pipeline["step_configs"]["classify"]
    assert step_config["prompt"] == "New prompt"
    assert step_config["production_prompt"] == "New prompt"
    assert "shadow_prompt" not in step_config
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "prompt_test_review"
    assert audit_row.status == "approved"
    assert "explicit review" in audit_row.description
    audit_payload = json.loads(audit_row.diff_content)
    assert audit_payload["promotion_applied"] is True
    assert audit_payload["promotion_already_applied"] is False
    assert audit_payload["promoted_steps"] == ["classify"]
    duplicate_stmt = session.execute.call_args_list[-1].args[0]
    compiled_duplicate_stmt = str(duplicate_stmt.compile(compile_kwargs={"literal_binds": True}))
    assert "UPDATE prompt_test_results" in compiled_duplicate_stmt
    assert "superseded" in compiled_duplicate_stmt


@pytest.mark.asyncio
async def test_approve_prompt_test_is_idempotent_when_candidate_already_promoted(tmp_path):
    """POST /approve succeeds for stale duplicate review rows after the candidate is already live."""
    project = _make_project()
    pt = _make_prompt_test()
    pipeline_path = _write_pipeline_yaml(tmp_path)
    pipeline = yaml.safe_load(pipeline_path.read_text(encoding="utf-8"))
    step_config = pipeline["step_configs"]["classify"]
    step_config["prompt"] = "New prompt"
    step_config["production_prompt"] = "New prompt"
    step_config.pop("shadow_prompt")
    pipeline_path.write_text(yaml.safe_dump(pipeline, sort_keys=False), encoding="utf-8")
    session = AsyncMock()
    session.execute = AsyncMock(return_value=_project_result(project))
    session.get = AsyncMock(return_value=pt)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session, tmp_path)
    resp = client.post("/api/projects/proj1/prompt-tests/test-uuid-1/approve")

    assert resp.status_code == 200
    assert pt.status == "approved"
    pipeline_after = yaml.safe_load(pipeline_path.read_text(encoding="utf-8"))
    step_config_after = pipeline_after["step_configs"]["classify"]
    assert step_config_after["prompt"] == "New prompt"
    assert step_config_after["production_prompt"] == "New prompt"
    assert "shadow_prompt" not in step_config_after
    audit_payload = json.loads(session.add.call_args.args[0].diff_content)
    assert audit_payload["promotion_applied"] is False
    assert audit_payload["promotion_already_applied"] is True
    assert audit_payload["promoted_steps"] == ["classify"]


@pytest.mark.asyncio
async def test_approve_prompt_test_409_when_candidate_no_longer_matches(tmp_path):
    """POST /approve fails loudly if the candidate cannot be promoted safely."""
    project = _make_project()
    pt = _make_prompt_test()
    pipeline_path = _write_pipeline_yaml(tmp_path)
    pipeline = yaml.safe_load(pipeline_path.read_text(encoding="utf-8"))
    pipeline["step_configs"]["classify"]["shadow_prompt"] = "Different candidate"
    pipeline_path.write_text(yaml.safe_dump(pipeline, sort_keys=False), encoding="utf-8")
    session = AsyncMock()
    session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=project))))
    )
    session.get = AsyncMock(return_value=pt)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session, tmp_path)
    resp = client.post("/api/projects/proj1/prompt-tests/test-uuid-1/approve")

    assert resp.status_code == 409
    assert pt.status == "pending"
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_approve_prompt_test_404_when_missing(tmp_path):
    """POST /approve returns 404 when test_id not found."""
    project = _make_project()
    session = AsyncMock()
    session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=project))))
    )
    session.get = AsyncMock(return_value=None)

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.post("/api/projects/proj1/prompt-tests/nonexistent/approve")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_approve_prompt_test_requires_pending_status(tmp_path):
    """POST /approve returns 409 when the test is no longer pending."""
    project = _make_project()
    pt = _make_prompt_test(status="approved")
    session = AsyncMock()
    session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=project))))
    )
    session.get = AsyncMock(return_value=pt)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.post("/api/projects/proj1/prompt-tests/test-uuid-1/approve")
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Prompt test is not awaiting review"
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


# ---------------------------------------------------------------------------
# POST /api/projects/{id}/prompt-tests/{test_id}/reject
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reject_prompt_test_sets_rejected(tmp_path):
    """POST /reject sets status to 'rejected'."""
    project = _make_project()
    pt = _make_prompt_test()
    session = AsyncMock()
    session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=project))))
    )
    session.get = AsyncMock(return_value=pt)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.post("/api/projects/proj1/prompt-tests/test-uuid-1/reject")
    assert resp.status_code == 200
    assert pt.status == "rejected"
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "prompt_test_review"
    assert audit_row.status == "rejected"
