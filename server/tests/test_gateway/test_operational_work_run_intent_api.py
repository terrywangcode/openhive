"""Tests for Work Run intents derived from operational action proposals."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.db.models import Project


def _make_app() -> FastAPI:
    from hive.gateway.api.projects import get_current_user, get_db_session, router

    app = FastAPI()
    app.include_router(router)

    async def _user():
        return {"user_id": "pm@example.com", "role": "pm"}

    async def _session():
        yield AsyncMock()

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_db_session] = _session
    return app


def _project(project_id: str = "proj1") -> MagicMock:
    project = MagicMock(spec=Project)
    project.id = project_id
    project.pm_user_id = "pm@example.com"
    project.status = "active"
    return project


def _proposal_row(action_type: str = "start_work_run_report") -> dict[str, object]:
    return {
        "id": 20,
        "project_id": "proj1",
        "proposal_key": "proposal:market_intelligence:competitor_launch_report:4",
        "finding_id": 10,
        "change_id": 101,
        "title": "Generate competitor launch report",
        "summary": "Create a cited market report for human review.",
        "action_type": action_type,
        "target": {"system": "openhive", "label": "Work Run report"},
        "payload": {
            "run_kind": "market_intelligence_report",
            "artifact_kind": "report",
            "requires_review_before_publish": True,
            "secret_token": "do-not-render",
        },
        "approval_policy": {"required_role": "pm"},
        "status": "pending",
        "created_at": datetime(2026, 5, 4, 9, 0, tzinfo=UTC),
        "updated_at": datetime(2026, 5, 4, 9, 1, tzinfo=UTC),
    }


def _finding_row() -> dict[str, object]:
    return {
        "id": 10,
        "project_id": "proj1",
        "finding_key": "finding:market_intelligence:competitor_launch_report:4",
        "title": "Competitor launch signal detected",
        "summary": "An authorized source indicates a competitor launch.",
        "severity": "medium",
        "confidence": 0.78,
        "subject": {"kind": "competitor", "label": "Configurable Competitor"},
        "status": "open",
        "evidence": {
            "why_it_matters": "Launch signals should be reviewed before publish.",
            "refs": [{"ref_type": "signal", "ref_id": "4", "label": "Authorized market feed"}],
            "excerpts": [{"text": "token=do-not-render should not enter prompt"}],
        },
        "source_pack_id": "market_intelligence",
        "rule_id": "competitor_launch_report",
        "extra": {},
        "created_at": datetime(2026, 5, 4, 9, 0, tzinfo=UTC),
        "updated_at": datetime(2026, 5, 4, 9, 1, tzinfo=UTC),
    }


def _fake_store(*, action_type: str = "start_work_run_report") -> MagicMock:
    store = MagicMock()
    store.get_proposal = AsyncMock(return_value=_proposal_row(action_type=action_type))
    store.get_finding = AsyncMock(return_value=_finding_row())
    store.latest_execution_for_proposal = AsyncMock(return_value=None)
    store.list_audit_events = AsyncMock(return_value=[])
    return store


def test_work_run_intent_returns_safe_create_payload_without_starting_sandbox() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    fake_store = _fake_store()

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_operational_action_store", return_value=fake_store),
        patch("hive.gateway.api.projects._sandbox_request", AsyncMock()) as sandbox_request,
    ):
        response = client.get("/api/projects/proj1/operational-actions/20/work-run-intent")

    assert response.status_code == 200
    payload = response.json()
    assert payload["proposal_id"] == "20"
    assert payload["source_refs"] == [{"ref_type": "signal", "ref_id": "4", "label": "Authorized market feed"}]
    request = payload["work_run_request"]
    assert request["project_id"] == "proj1"
    assert request["requested_by"] == "pm@example.com"
    assert request["requested_via_agent_id"] == "keeper:proj1"
    assert request["run_kind"] == "market_intelligence_report"
    assert request["network_mode"] == "disabled"
    assert "Authorized market feed" in request["prompt"]
    assert "do-not-render" not in request["prompt"]
    assert any("Do not publish" in item for item in request["acceptance_criteria"])
    sandbox_request.assert_not_called()


def test_work_run_intent_rejects_non_work_run_operational_action() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch(
            "hive.gateway.api.projects._build_operational_action_store",
            return_value=_fake_store(action_type="notify_owner"),
        ),
    ):
        response = client.get("/api/projects/proj1/operational-actions/20/work-run-intent")

    assert response.status_code == 409
    assert response.json()["detail"] == "Operational action is not a Work Run trigger proposal."
