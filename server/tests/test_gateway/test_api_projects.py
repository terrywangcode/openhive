"""Tests for Dashboard projects API endpoints."""

import base64
import tarfile
from datetime import datetime
from io import BytesIO
from pathlib import Path
from time import sleep
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import hive.gateway.api.projects as projects_api
from hive.agent.run_state import RunResumeStatus
from hive.connectors.models import ConnectorTargetBinding
from hive.gateway.api.projects import (
    get_current_user,
    get_db_session,
    get_encryption_key,
    get_pool,
    get_project_ws_manager,
    get_workspace,
    router,
)
from hive.pool.base import AgentResumeRunResult
from hive.runtime.post_run_review import (
    ContinuityNoteCandidatePayload,
    DurableFactCandidatePayload,
    InstalledSkillPatchCandidatePayload,
    PostRunReviewCandidateRecord,
    PostRunReviewQueueSummary,
    PostRunReviewQueueTypeStats,
    ReviewEvidenceRef,
)
from tests.sandbox_harness import real_sandbox_harness
from tests.test_governance.test_operational_execution import _metadata

_FAKE_WORKSPACE = Path("/tmp/test_workspace")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_post_run_review_candidate(
    *,
    candidate_id: str = "candidate-1",
    project_id: str = "proj1",
    agent_id: str = "keeper:proj1",
    run_id: str | None = "run-1",
    trace_id: str = "trace-1",
    candidate_type: str = "durable_fact",
    status: str = "pending",
    summary: str = "Remember the PM preference.",
    target_surface: str = "project_memory",
    detail_payload: object | None = None,
):
    return PostRunReviewCandidateRecord(
        candidate_id=candidate_id,
        project_id=project_id,
        agent_id=agent_id,
        run_id=run_id,
        trace_id=trace_id,
        candidate_type=candidate_type,
        status=status,
        state_classification="runtime_continuity",
        summary=summary,
        rationale="The run used explicit durable language.",
        evidence_refs=(
            ReviewEvidenceRef(
                ref_type="run_event",
                ref_id=f"{run_id or 'run'}:input",
                label="input",
                excerpt="Please remember the Friday deadline.",
            ),
        ),
        target_surface=target_surface,
        confidence=0.72,
        source_message_count=2,
        source_tool_result_count=1,
        review_count=0,
        last_reviewed_at=None,
        expires_at=datetime(2026, 4, 25, 9, 0, 0),
        expired_at=None,
        detail_payload=detail_payload
        or DurableFactCandidatePayload(
            suggested_destination="MEMORY.md",
            fact_category="operator_preference",
            promotion_risk="low",
        ),
        detail_payload_ref=None,
        created_at=datetime(2026, 4, 23, 9, 0, 0),
    )


def _make_post_run_review_summary() -> PostRunReviewQueueSummary:
    return PostRunReviewQueueSummary(
        generated_at=datetime(2026, 4, 23, 10, 0, 0),
        total_pending=2,
        total_stale=1,
        total_expired=0,
        type_stats=(
            PostRunReviewQueueTypeStats(
                candidate_type="durable_fact",
                total_count=2,
                pending_count=1,
                reviewed_count=1,
                promoted_count=1,
                rejected_count=0,
                failed_count=0,
                expired_count=0,
                stale_count=1,
                promotion_rate=1.0,
            ),
            PostRunReviewQueueTypeStats(
                candidate_type="installed_skill_patch",
                total_count=1,
                pending_count=1,
                reviewed_count=0,
                promoted_count=0,
                rejected_count=0,
                failed_count=0,
                expired_count=0,
                stale_count=0,
                promotion_rate=0.0,
            ),
            PostRunReviewQueueTypeStats(
                candidate_type="continuity_note",
                total_count=0,
                pending_count=0,
                reviewed_count=0,
                promoted_count=0,
                rejected_count=0,
                failed_count=0,
                expired_count=0,
                stale_count=0,
                promotion_rate=0.0,
            ),
        ),
    )


def _make_project(
    id: str = "proj1",
    name: str = "Test Project",
    status: str = "active",
    pm_user_id: str = "ou_pm1",
):
    p = MagicMock()
    p.id = id
    p.name = name
    p.status = status
    p.pm_user_id = pm_user_id
    p.created_at = datetime(2026, 1, 1)
    return p


def _make_agent(
    id: str = "keeper:proj1",
    role: str = "keeper",
    status: str = "active",
    project_id: str = "proj1",
    group_id: str | None = None,
):
    a = MagicMock()
    a.id = id
    a.role = role
    a.status = status
    a.project_id = project_id
    a.group_id = group_id
    a.config_path = None
    a.deleted_at = None
    return a


def _make_group(id: str = "gc_group1", name: str = "Group 1", group_type: str = "internal", project_id: str = "proj1"):
    g = MagicMock()
    g.id = "uuid_" + id  # UUID PK — different from chat_id
    g.chat_id = id  # Feishu chat_id (was old PK)
    g.channel_id = None  # must be str | None for Pydantic
    g.name = name
    g.group_type = group_type
    g.project_id = project_id
    g.config_path = None
    g.created_at = datetime(2026, 1, 1)
    return g


def _make_platform_skill_user_grant(
    *,
    operator_user_id: str = "ou_pm1",
    target_agent_role: str = "keeper",
    allow_any: bool = False,
    allow_override: bool = False,
    allowed_skills: list[str] | None = None,
):
    row = MagicMock()
    row.operator_user_id = operator_user_id
    row.target_agent_role = target_agent_role
    row.allow_any = allow_any
    row.allow_override = allow_override
    row.allowed_skills = allowed_skills or []
    return row


def _make_change(
    id: int = 1,
    project_id: str = "proj1",
    agent_id: str = "keeper:proj1",
    change_type: str = "config_update",
    description: str = "Updated config",
    triggered_by: str = "keeper",
    status: str = "applied",
    diff_content: str | None = None,
):
    c = MagicMock()
    c.id = id
    c.project_id = project_id
    c.agent_id = agent_id
    c.change_type = change_type
    c.description = description
    c.triggered_by = triggered_by
    c.status = status
    c.diff_content = diff_content
    c.created_at = datetime(2026, 1, 1)
    return c


def _make_extension_assignment(
    *,
    project_id: str = "proj1",
    extension_id: str = "bundle.document.assistant",
    version: str = "0.9.0",
    assignment_type: str = "project",
    agent_id: str = "",
    enabled: bool = True,
    assigned_by: str = "ou_pm1",
):
    assignment = MagicMock()
    assignment.project_id = project_id
    assignment.extension_id = extension_id
    assignment.version = version
    assignment.assignment_type = assignment_type
    assignment.agent_id = agent_id
    assignment.enabled = enabled
    assignment.assigned_by = assigned_by
    assignment.assigned_at = datetime(2026, 1, 2, 3, 4, 5)
    assignment.id = 1
    return assignment


def _make_signal(
    id: int = 1,
    project_id: str = "proj1",
    group_id: str = "gc_group1",
    raw_content: str = "test signal",
    signal_type: str = "negative",
    severity: str = "medium",
    processed: bool = False,
):
    f = MagicMock()
    f.id = id
    f.project_id = project_id
    f.group_id = group_id
    f.raw_content = raw_content
    f.signal_type = signal_type
    f.severity = severity
    f.processed = processed
    f.processed_at = None
    f.created_at = datetime(2026, 1, 1)
    return f


def _write_skill(
    skills_root: Path,
    skill_name: str,
    *,
    version: str = "1.0.0",
    network_access: bool,
    script_body: str,
    compatible_roles: list[str] | None = None,
) -> None:
    skill_root = skills_root / skill_name
    scripts_dir = skill_root / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    role_lines = ""
    if compatible_roles is not None:
        role_lines = "compatible_agent_roles:\n" + "".join(f"  - {role}\n" for role in compatible_roles)
    (skill_root / "SKILL.md").write_text(
        (
            f"---\nname: {skill_name}\nversion: '{version}'\n"
            f"network_access: {'true' if network_access else 'false'}\n{role_lines}---\n"
        ),
        encoding="utf-8",
    )
    (scripts_dir / "run.py").write_text(script_body, encoding="utf-8")


def _build_app(current_user: dict) -> TestClient:
    """Build a TestClient with dependency overrides."""
    app = FastAPI()
    app.include_router(router)

    app.dependency_overrides[get_current_user] = lambda: current_user

    return TestClient(app)


def _build_archived_project_client(tmp_path: Path) -> tuple[TestClient, AsyncMock]:
    archived_project = _make_project(status="archived")
    session = AsyncMock()
    session.execute.return_value = _scalar_result([archived_project])
    session.get = AsyncMock(return_value=archived_project)
    session.add = MagicMock()
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path
    app.dependency_overrides[get_pool] = lambda: MagicMock()
    app.dependency_overrides[get_encryption_key] = lambda: "test-encryption-key"
    app.dependency_overrides[get_project_ws_manager] = lambda: SimpleNamespace(
        start_channel=MagicMock(),
        stop_channel=MagicMock(),
    )
    return TestClient(app), session


def _mock_httpx_response(
    *,
    status_code: int = 200,
    json_data: object | None = None,
    text: str = "",
):
    response = MagicMock(spec=httpx.Response)
    response.status_code = status_code
    response.text = text
    response.json = MagicMock(return_value=json_data)
    response.is_error = status_code >= 400
    return response


def _mock_httpx_client(response):
    client = MagicMock()
    client.request = AsyncMock(return_value=response)
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=client)
    ctx.__aexit__ = AsyncMock(return_value=None)
    return ctx, client


def _workspace_archive_b64(workspace: Path) -> str:
    archive_buffer = BytesIO()
    with tarfile.open(fileobj=archive_buffer, mode="w:gz") as archive:
        archive.add(workspace, arcname=".")
    return base64.b64encode(archive_buffer.getvalue()).decode("ascii")


def _full_skill_policy_payload() -> dict[str, object]:
    return {
        "install_grants": {
            "pm": {
                "keeper": {
                    "allow_any": False,
                    "allow_override": False,
                    "allowed_skills": ["keeper-planner", "keeper-planner", ""],
                },
                "scout": {
                    "allow_any": False,
                    "allow_override": False,
                    "allowed_skills": ["intent-classifier"],
                },
            },
            "admin": {
                "keeper": {
                    "allow_any": True,
                    "allow_override": True,
                    "allowed_skills": [],
                },
                "scout": {
                    "allow_any": True,
                    "allow_override": True,
                    "allowed_skills": [],
                },
            },
            "system": {
                "keeper": {
                    "allow_any": True,
                    "allow_override": True,
                    "allowed_skills": [],
                },
                "scout": {
                    "allow_any": True,
                    "allow_override": True,
                    "allowed_skills": [],
                },
            },
        }
    }


# ---------------------------------------------------------------------------
# list_projects
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_projects_pm_sees_own_projects():
    """PM only sees their own projects."""
    project = _make_project()
    agent = _make_agent()

    session = AsyncMock()
    # project query
    session.execute.side_effect = [
        _scalar_result([project]),  # list projects
        _scalar_result([agent]),  # keeper query
        _scalar_single(0),  # signal count
    ]
    session.scalar = AsyncMock(side_effect=[1, 0])  # scout_count, pending_signals

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_list_projects_pm_can_request_archived_discovery():
    """PM can opt into archived project discovery for their own workspaces."""
    active_project = _make_project(id="proj_active", name="Active Project", status="active")
    archived_project = _make_project(id="proj_archived", name="Archived Project", status="archived")
    active_keeper = _make_agent(project_id="proj_active")
    archived_keeper = _make_agent(id="keeper:proj_archived", project_id="proj_archived", status="stopped")

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([active_project, archived_project]),
        _scalar_result([active_keeper]),
        _scalar_result([archived_keeper]),
    ]
    session.scalar = AsyncMock(side_effect=[1, 0, 0, 0])

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/?status=active&status=archived")

    assert resp.status_code == 200
    assert [project["status"] for project in resp.json()] == ["active", "archived"]


@pytest.mark.asyncio
async def test_list_projects_returns_empty_for_pm_without_projects():
    """PM with no projects gets empty list."""
    session = AsyncMock()
    session.execute.return_value = _scalar_result([])

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm_no_projects", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/")
    assert resp.status_code == 200
    assert resp.json() == []


# ---------------------------------------------------------------------------
# get_project_detail
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_project_detail_404_for_missing_project():
    """Returns 404 when project does not exist."""
    session = AsyncMock()
    session.execute.return_value = _scalar_result([])  # project not found

    app = FastAPI()
    app.include_router(router)

    admin_user = {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    client = TestClient(app)
    resp = client.get("/api/projects/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_project_detail_403_for_wrong_pm():
    """PM cannot access another PM's project."""
    project = _make_project(pm_user_id="ou_other_pm")

    session = AsyncMock()
    session.execute.return_value = _scalar_result([project])

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    client = TestClient(app)
    resp = client.get("/api/projects/proj1")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_get_project_detail_admin_can_access_any():
    """Admin can access any project."""
    project = _make_project(pm_user_id="ou_other_pm")
    agent = _make_agent()
    group = _make_group()
    change = _make_change()

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),  # project lookup
        _scalar_result([agent]),  # agents
        _scalar_result([group]),  # scouts
        _scalar_result([]),  # extension assignments
        _scalar_result([change]),  # changes
    ]

    app = FastAPI()
    app.include_router(router)

    admin_user = {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    client = TestClient(app)
    resp = client.get("/api/projects/proj1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == "proj1"
    # 1 keeper from agents table + 1 synthesized scout (group exists but no agent row)
    assert len(data["agents"]) == 2
    agent_types = {a["agent_type"] for a in data["agents"]}
    assert "keeper" in agent_types
    assert "scout" in agent_types


@pytest.mark.asyncio
async def test_get_project_detail_defaults_unknown_group_type_instead_of_500():
    """Unexpected runtime group_type values must not break project detail rendering."""
    project = _make_project(pm_user_id="ou_other_pm")
    agent = _make_agent()
    group = _make_group(group_type="external_proof")
    change = _make_change()

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),  # project lookup
        _scalar_result([agent]),  # agents
        _scalar_result([group]),  # scouts
        _scalar_result([]),  # extension assignments
        _scalar_result([change]),  # changes
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    client = TestClient(app)
    resp = client.get("/api/projects/proj1")

    assert resp.status_code == 200
    assert resp.json()["scouts"][0]["group_type"] == "internal"


@pytest.mark.asyncio
async def test_get_project_detail_allows_archived_read_only_inspection(tmp_path: Path):
    """Archived projects remain readable for project detail inspection."""
    project = _make_project(status="archived")

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),  # project lookup
        _scalar_result([]),  # agents
        _scalar_result([]),  # scouts
        _scalar_result([]),  # extension assignments
        _scalar_result([]),  # changes
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    client = TestClient(app)
    resp = client.get("/api/projects/proj1")

    assert resp.status_code == 200
    assert resp.json()["status"] == "archived"


def test_get_operational_action_settings_reflects_enabled_target_bindings(tmp_path: Path):
    """Operational settings report target-binding mode from scoped connector bindings."""
    project = _make_project()
    session = AsyncMock()
    session.execute.return_value = _scalar_result([project])
    fake_store = SimpleNamespace(
        registry=projects_api.build_default_connector_registry(),
        list_target_bindings=AsyncMock(
            return_value=[
                ConnectorTargetBinding(
                    binding_id="fixture-binding",
                    project_id="proj1",
                    connector_id="fixture.external_action",
                    capability_id="fixture.action.create",
                    target_type="fixture",
                    target_ref={"ref": "safe-fixture"},
                    display_name="Fixture external action",
                    allowed_actions=["fixture.action.create"],
                    approval_policy_ref=None,
                    credential_ref="credential-handle://project/proj1/connector/fixture/test-handle",
                    enabled=True,
                )
            ]
        ),
    )
    fake_pack_store = SimpleNamespace(list_installations=AsyncMock(return_value=[]))

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with (
        patch.object(projects_api, "_build_connector_installation_store", return_value=fake_store),
        patch.object(projects_api, "_build_operational_pack_installation_store", return_value=fake_pack_store),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/operational-action-settings")

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["policy"]["connector_mode"] == "target_binding"
    assert payload["policy"]["external_writeback_enabled"] is True
    assert any("fixture_external" in note for note in payload["boundary_notes"])


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("POST", "/api/projects/proj1/changes/22/review", {"approved": True, "comment": "approve"}),
        (
            "POST",
            "/api/projects/proj1/post-run-review/candidates/candidate-1/review",
            {"approved": True, "comment": "approve"},
        ),
        (
            "POST",
            "/api/projects/proj1/skill-evolution/candidates/candidate-1/review",
            {"approved": True, "comment": "approve"},
        ),
        ("POST", "/api/projects/proj1/prompt-tests/test-1/approve", None),
        ("POST", "/api/projects/proj1/prompt-tests/test-1/reject", None),
        (
            "POST",
            "/api/projects/proj1/dev-tasks",
            {
                "project_id": "proj1",
                "requested_by": "ou_pm1",
                "requested_via_agent_id": "keeper:proj1",
                "backend": "codex",
                "task_type": "patch",
                "prompt": "Fix the issue.",
            },
        ),
        (
            "POST",
            "/api/projects/proj1/dev-tasks/task-1/approval",
            {"approved": True, "approved_by": "ou_pm1"},
        ),
        ("POST", "/api/projects/proj1/dev-tasks/task-1/cancel", None),
        ("POST", "/api/projects/proj1/dev-tasks/task-1/resume", None),
        (
            "POST",
            "/api/projects/proj1/work-runs",
            {
                "project_id": "proj1",
                "requested_by": "ou_pm1",
                "requested_via_agent_id": "keeper:proj1",
                "backend": "codex",
                "run_kind": "report",
                "prompt": "Generate the report.",
            },
        ),
        (
            "POST",
            "/api/projects/proj1/work-runs/task-1/review",
            {"action": "accept", "reviewed_by": "ou_pm1"},
        ),
        ("POST", "/api/projects/proj1/work-runs/task-1/cancel", None),
        ("POST", "/api/projects/proj1/work-runs/task-1/resume", None),
        (
            "PUT",
            "/api/projects/proj1/ai-settings",
            {"default_profile": "balanced", "allowed_profiles": ["balanced"], "role_overrides": {}},
        ),
        ("POST", "/api/projects/proj1/keeper-pairing-code", None),
        ("POST", "/api/projects/proj1/keeper-sessions", {"content_text": "hello"}),
        ("POST", "/api/projects/proj1/sessions/session-1/messages", {"content_text": "hello"}),
        ("POST", "/api/projects/proj1/local-chat/rooms", {"room_name": "Room 1"}),
        (
            "POST",
            "/api/projects/proj1/local-chat/rooms/room-1/messages",
            {"sender_id": "u1", "sender_name": "User 1", "content_text": "hello"},
        ),
        (
            "POST",
            "/api/projects/proj1/channels",
            {"feishu_app_id": "cli_app", "app_secret": "secret", "label": "Bot"},
        ),
        ("PATCH", "/api/projects/proj1/channels/channel-1", {"label": "Updated"}),
        ("DELETE", "/api/projects/proj1/channels/channel-1", None),
        ("POST", "/api/projects/proj1/channels/channel-1/set-keeper", None),
        ("POST", "/api/projects/proj1/channels/test", {"app_id": "cli_app", "app_secret": "secret"}),
        (
            "POST",
            "/api/projects/proj1/scouts",
            {
                "chat_id": "oc_group_1",
                "group_name": "Group 1",
                "group_type": "internal",
                "role_description": "Scout role",
                "channel_id": "channel-1",
            },
        ),
        ("PATCH", "/api/projects/proj1/scouts/oc_group_1", {"group_name": "Updated Group"}),
        ("DELETE", "/api/projects/proj1/scouts/oc_group_1", None),
        ("PUT", "/api/projects/proj1/skill-policy", _full_skill_policy_payload()),
        (
            "PUT",
            "/api/projects/proj1/operational-action-settings",
            {"enabled_pack_ids": ["customer_signal_triage"], "approval_required": True, "required_role": "pm"},
        ),
        (
            "POST",
            "/api/projects/proj1/operational-action-packs/installations",
            {"pack_id": "customer_signal_triage"},
        ),
        (
            "PATCH",
            "/api/projects/proj1/operational-action-packs/installations/customer_signal_triage",
            {"enabled": False},
        ),
        ("POST", "/api/projects/proj1/operational-executions/30/outcome", {"status": "resolved"}),
        ("POST", "/api/projects/proj1/operational-executions/30/outcome/sync", None),
        ("POST", "/api/projects/proj1/operational-executions/30/retry", {}),
        (
            "POST",
            "/api/projects/proj1/connectors/source-bindings",
            {
                "connector_id": "fixture.source",
                "source_type": "market_signal",
                "external_ref": {"feed_id": "fixture-feed"},
                "display_name": "Fixture market feed",
            },
        ),
        (
            "PATCH",
            "/api/projects/proj1/connectors/source-bindings/source_binding_1",
            {"display_name": "Disabled market feed", "enabled": False},
        ),
        (
            "POST",
            "/api/projects/proj1/skills/install",
            {"target_agent_role": "keeper", "skill_name": "document-reader"},
        ),
        (
            "POST",
            "/api/projects/proj1/skills/upgrade",
            {"target_agent_role": "keeper", "skill_name": "document-reader", "target_version": "1.0.0"},
        ),
        (
            "POST",
            "/api/projects/proj1/skills/remove",
            {"target_agent_role": "keeper", "skill_name": "document-reader"},
        ),
        (
            "PUT",
            "/api/projects/proj1/skills/installed/document-reader/content",
            {
                "target_agent_id": "keeper:proj1",
                "skill_markdown": "# Skill",
                "script_content": "print('hi')",
            },
        ),
        (
            "PUT",
            "/api/projects/proj1/skills/drafts/document-reader",
            {"skill_markdown": "# Skill", "script_content": "print('hi')"},
        ),
        ("POST", "/api/projects/proj1/skills/drafts/document-reader/evaluate", None),
        ("POST", "/api/projects/proj1/skills/drafts/document-reader/promote", None),
    ],
)
def test_archived_projects_reject_mutating_project_routes(
    tmp_path: Path,
    method: str,
    path: str,
    payload: dict[str, object] | None,
):
    """Archived projects must reject project-scoped mutations at the gateway boundary."""
    client, _session = _build_archived_project_client(tmp_path)

    resp = client.request(method, path, json=payload)

    assert resp.status_code == 409
    detail = resp.json()["detail"]
    assert detail["code"] == "project_archived_read_only"
    assert detail["project_id"] == "proj1"
    assert detail["project_status"] == "archived"
    assert detail["message"].startswith("Project 'proj1' is archived and read-only.")


def test_create_project_dev_task_proxies_to_sandbox_for_authorized_pm():
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())

    task_response = _mock_httpx_response(
        status_code=201,
        json_data={
            "id": "task_1",
            "project_id": "proj1",
            "requested_by": "pm_bob",
            "requested_via_agent_id": "keeper:proj1",
            "backend": "codex",
            "task_type": "modify_project_asset",
            "status": "running",
            "network_mode": "disabled",
            "recipe_id": None,
            "execution_profile_id": None,
            "workspace_path": "/sandbox/tasks/task_1/repo",
            "target_paths": ["tracked.txt"],
            "prompt": "Update tracked.txt",
            "acceptance_criteria": ["tracked.txt is updated"],
            "result_summary": None,
            "patch_manifest": None,
            "test_summary": None,
            "created_at": "2026-04-16T10:00:00",
            "started_at": None,
            "finished_at": None,
            "latest_event": None,
            "runtime": None,
        },
    )
    ctx, mock_client = _mock_httpx_client(task_response)

    with (
        patch.object(
            projects_api,
            "_get_project_for_user",
            AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
        ),
        patch.object(projects_api.httpx, "AsyncClient", return_value=ctx),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/dev-tasks",
            json={
                "project_id": "proj1",
                "requested_by": "pm_bob",
                "requested_via_agent_id": "keeper:proj1",
                "backend": "codex",
                "task_type": "modify_project_asset",
                "network_mode": "disabled",
                "target_paths": ["tracked.txt"],
                "prompt": "Update tracked.txt",
                "acceptance_criteria": ["tracked.txt is updated"],
                "workspace_path": "/tmp/workspace",
            },
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["id"] == "task_1"
    mock_client.request.assert_awaited_once()
    call = mock_client.request.await_args
    assert call.args == ("POST", "http://127.0.0.1:8091/dev-tasks")
    assert call.kwargs["headers"] == {"X-Project-Id": "proj1"}
    assert call.kwargs["json"]["project_id"] == "proj1"
    assert call.kwargs["json"]["prompt"] == "Update tracked.txt"


def test_create_project_dev_task_rejects_project_scope_mismatch():
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/dev-tasks",
            json={
                "project_id": "proj2",
                "requested_by": "pm_bob",
                "requested_via_agent_id": "keeper:proj1",
                "backend": "codex",
                "task_type": "modify_project_asset",
                "network_mode": "disabled",
                "target_paths": [],
                "prompt": "Update tracked.txt",
                "acceptance_criteria": [],
                "workspace_path": "/tmp/workspace",
            },
        )

    assert resp.status_code == 403
    assert resp.json()["detail"] == "Project scope mismatch"


def test_create_project_dev_task_forwards_workspace_archive_payload(tmp_path: Path):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    workspace = tmp_path / "repo"
    workspace.mkdir()
    (workspace / "tracked.txt").write_text("before\n", encoding="utf-8")
    task_response = httpx.Response(
        status_code=201,
        json={
            "id": "task_1",
            "project_id": "proj1",
            "requested_by": "pm_bob",
            "requested_via_agent_id": "keeper:proj1",
            "backend": "codex",
            "task_type": "modify_project_asset",
            "status": "queued",
            "network_mode": "disabled",
            "recipe_id": None,
            "execution_profile_id": None,
            "workspace_path": "/sandbox/tasks/task_1/repo",
            "target_paths": ["tracked.txt"],
            "prompt": "Update tracked.txt",
            "acceptance_criteria": ["tracked.txt is updated"],
            "result_summary": None,
            "patch_manifest": None,
            "test_summary": None,
            "created_at": "2026-04-16T10:00:00",
            "started_at": None,
            "finished_at": None,
            "latest_event": None,
            "runtime": None,
        },
    )
    ctx, mock_client = _mock_httpx_client(task_response)

    with (
        patch.object(
            projects_api,
            "_get_project_for_user",
            AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
        ),
        patch.object(projects_api.httpx, "AsyncClient", return_value=ctx),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/dev-tasks",
            json={
                "project_id": "proj1",
                "requested_by": "pm_bob",
                "requested_via_agent_id": "keeper:proj1",
                "backend": "codex",
                "task_type": "modify_project_asset",
                "network_mode": "disabled",
                "target_paths": ["tracked.txt"],
                "prompt": "Update tracked.txt",
                "acceptance_criteria": ["tracked.txt is updated"],
                "workspace_path": "/tmp/workspace",
                "workspace_archive_b64": _workspace_archive_b64(workspace),
            },
        )

    assert resp.status_code == 201
    forwarded = mock_client.request.await_args.kwargs["json"]
    assert forwarded["workspace_path"] == "/tmp/workspace"
    assert isinstance(forwarded["workspace_archive_b64"], str)
    assert forwarded["workspace_archive_b64"]


def test_list_project_dev_tasks_proxies_to_sandbox():
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())

    task_response = _mock_httpx_response(
        status_code=200,
        json_data=[
            {
                "id": "task_2",
                "project_id": "proj1",
                "requested_by": "pm_bob",
                "requested_via_agent_id": "keeper:proj1",
                "backend": "codex",
                "task_type": "modify_project_asset",
                "status": "awaiting_approval",
                "network_mode": "disabled",
                "recipe_id": None,
                "execution_profile_id": None,
                "workspace_path": "/sandbox/tasks/task_2/repo",
                "target_paths": ["tracked.txt"],
                "prompt": "Update tracked.txt",
                "acceptance_criteria": ["tracked.txt is updated"],
                "result_summary": "Patch ready",
                "patch_manifest": None,
                "test_summary": None,
                "created_at": "2026-04-16T10:00:00",
                "started_at": None,
                "finished_at": None,
                "latest_event": None,
                "runtime": None,
            }
        ],
    )
    ctx, mock_client = _mock_httpx_client(task_response)

    with (
        patch.object(
            projects_api,
            "_get_project_for_user",
            AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
        ),
        patch.object(projects_api.httpx, "AsyncClient", return_value=ctx),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/dev-tasks", params={"limit": 10, "status": "awaiting_approval"})

    assert resp.status_code == 200
    assert resp.json()[0]["id"] == "task_2"
    call = mock_client.request.await_args
    assert call.args == ("GET", "http://127.0.0.1:8091/dev-tasks")
    assert call.kwargs["params"] == {"limit": 10, "status": "awaiting_approval"}


def test_list_project_dev_tasks_omits_none_status_filter():
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())

    task_response = _mock_httpx_response(
        status_code=200,
        json_data=[
            {
                "id": "task_2",
                "project_id": "proj1",
                "requested_by": "pm_bob",
                "requested_via_agent_id": "keeper:proj1",
                "backend": "codex",
                "task_type": "modify_project_asset",
                "status": "awaiting_approval",
                "network_mode": "disabled",
                "recipe_id": None,
                "execution_profile_id": None,
                "workspace_path": "/sandbox/tasks/task_2/repo",
                "target_paths": ["tracked.txt"],
                "prompt": "Update tracked.txt",
                "acceptance_criteria": ["tracked.txt is updated"],
                "result_summary": "Patch ready",
                "patch_manifest": None,
                "test_summary": None,
                "created_at": "2026-04-16T10:00:00",
                "started_at": None,
                "finished_at": None,
                "latest_event": None,
                "runtime": None,
            }
        ],
    )
    ctx, mock_client = _mock_httpx_client(task_response)

    with (
        patch.object(
            projects_api,
            "_get_project_for_user",
            AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
        ),
        patch.object(projects_api.httpx, "AsyncClient", return_value=ctx),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/dev-tasks", params={"limit": 10})

    assert resp.status_code == 200
    assert resp.json()[0]["id"] == "task_2"
    call = mock_client.request.await_args
    assert call.args == ("GET", "http://127.0.0.1:8091/dev-tasks")
    assert call.kwargs["params"] == {"limit": 10}


def test_get_project_dev_task_403_for_wrong_pm():
    project = _make_project(pm_user_id="ou_other_pm")

    session = AsyncMock()
    session.execute.return_value = _scalar_result([project])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/dev-tasks/task_1")
    assert resp.status_code == 403


def test_approve_project_dev_task_overrides_approved_by_from_current_user():
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())

    task_response = _mock_httpx_response(
        status_code=200,
        json_data={
            "id": "task_1",
            "project_id": "proj1",
            "requested_by": "pm_bob",
            "requested_via_agent_id": "keeper:proj1",
            "backend": "codex",
            "task_type": "modify_project_asset",
            "status": "applied",
            "network_mode": "disabled",
            "recipe_id": None,
            "execution_profile_id": None,
            "workspace_path": "/sandbox/tasks/task_1/repo",
            "target_paths": ["tracked.txt"],
            "prompt": "Update tracked.txt",
            "acceptance_criteria": ["tracked.txt is updated"],
            "result_summary": "Patch applied",
            "patch_manifest": None,
            "test_summary": None,
            "created_at": "2026-04-16T10:00:00",
            "started_at": None,
            "finished_at": "2026-04-16T10:01:00",
            "latest_event": None,
            "runtime": None,
        },
    )
    ctx, mock_client = _mock_httpx_client(task_response)

    with (
        patch.object(
            projects_api,
            "_get_project_for_user",
            AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
        ),
        patch.object(projects_api.httpx, "AsyncClient", return_value=ctx),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/dev-tasks/task_1/approval",
            json={
                "approved": True,
                "approved_by": "placeholder-user",
                "comment": "LGTM",
            },
        )

    assert resp.status_code == 200
    call = mock_client.request.await_args
    assert call.args == ("POST", "http://127.0.0.1:8091/dev-tasks/task_1/approval")
    assert call.kwargs["json"]["approved"] is True
    assert call.kwargs["json"]["approved_by"] == "pm_bob"
    assert call.kwargs["json"]["comment"] == "LGTM"


def test_cancel_project_work_run_proxies_to_sandbox():
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())

    task_response = _mock_httpx_response(
        status_code=200,
        json_data={
            "id": "task_1",
            "project_id": "proj1",
            "requested_by": "pm_bob",
            "requested_via_agent_id": "keeper:proj1",
            "backend": "codex",
            "task_type": "analysis",
            "status": "cancelled",
            "network_mode": "disabled",
            "recipe_id": None,
            "execution_profile_id": None,
            "workspace_path": "/sandbox/tasks/task_1/repo",
            "target_paths": [],
            "prompt": "Summarize the data.",
            "acceptance_criteria": [],
            "execution_intent": {},
            "result_summary": "Work Run cancelled by the operator.",
            "patch_manifest": None,
            "test_summary": None,
            "created_at": "2026-04-16T10:00:00",
            "started_at": "2026-04-16T10:00:05",
            "finished_at": "2026-04-16T10:01:00",
            "latest_event": None,
            "runtime": None,
        },
    )
    ctx, mock_client = _mock_httpx_client(task_response)

    with (
        patch.object(
            projects_api,
            "_get_project_for_user",
            AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
        ),
        patch.object(projects_api.httpx, "AsyncClient", return_value=ctx),
    ):
        client = TestClient(app)
        resp = client.post("/api/projects/proj1/work-runs/task_1/cancel")

    assert resp.status_code == 200
    body = resp.json()
    assert body["work_run_id"] == "task_1"
    assert body["status"] == "cancelled"
    assert body["review_status"] == "cancelled"
    call = mock_client.request.await_args
    assert call.args == ("POST", "http://127.0.0.1:8091/dev-tasks/task_1/cancel")


def test_project_dev_task_gateway_flow_reaches_awaiting_approval_and_applies_patch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())

    with real_sandbox_harness(tmp_path) as harness:
        monkeypatch.setenv("HIVE_SANDBOX_URL", "http://sandbox.test")
        real_async_client = httpx.AsyncClient

        def _sandbox_client(*args, **kwargs):
            kwargs.setdefault("transport", httpx.ASGITransport(app=harness.app))
            kwargs.setdefault("base_url", "http://sandbox.test")
            return real_async_client(*args, **kwargs)

        with (
            patch.object(
                projects_api,
                "_get_project_for_user",
                AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
            ),
            patch.object(projects_api.httpx, "AsyncClient", side_effect=_sandbox_client),
        ):
            client = TestClient(app)

            created = client.post(
                "/api/projects/proj1/dev-tasks",
                json={
                    "project_id": "proj1",
                    "requested_by": "pm_bob",
                    "requested_via_agent_id": "keeper:proj1",
                    "backend": "codex",
                    "task_type": "modify_project_asset",
                    "network_mode": "disabled",
                    "workspace_path": str(harness.repo),
                    "target_paths": ["tracked.txt"],
                    "prompt": "Update tracked.txt",
                    "acceptance_criteria": ["tracked.txt is updated"],
                },
            )

            assert created.status_code == 201
            created_payload = created.json()
            assert created_payload["status"] == "running"
            task_id = created_payload["id"]

            final_payload = created_payload
            statuses = [created_payload["status"]]
            for _ in range(80):
                fetched = client.get(f"/api/projects/proj1/dev-tasks/{task_id}")
                assert fetched.status_code == 200
                final_payload = fetched.json()
                statuses.append(final_payload["status"])
                if final_payload["status"] == "awaiting_approval":
                    break
                sleep(0.05)
            else:
                raise AssertionError(f"Task {task_id} never reached awaiting_approval: {statuses}")

            assert final_payload["patch_manifest"] is not None
            assert final_payload["patch_manifest"]["changed_files"] == ["tracked.txt"]

            listed = client.get(
                "/api/projects/proj1/dev-tasks",
                params={"status": "awaiting_approval", "limit": 10},
            )
            assert listed.status_code == 200
            assert [item["id"] for item in listed.json()] == [task_id]

            artifacts = client.get(f"/api/projects/proj1/dev-tasks/{task_id}/artifacts")
            assert artifacts.status_code == 200
            artifact_items = artifacts.json()
            artifact_kinds = {item["kind"] for item in artifact_items}
            assert {"summary", "command_log", "changed_files", "patch"} <= artifact_kinds

            patch_artifact = next(item for item in artifact_items if item["kind"] == "patch")
            patch_content = client.get(
                f"/api/projects/proj1/dev-tasks/{task_id}/artifacts/content",
                params={"artifact_id": patch_artifact["artifact_id"]},
            )
            assert patch_content.status_code == 200
            patch_payload = patch_content.json()
            assert patch_payload["artifact_id"] == patch_artifact["artifact_id"]
            assert "tracked.txt" in patch_payload["content"]

            runtime_events = client.get(f"/api/projects/proj1/dev-tasks/{task_id}/runtime-events")
            assert runtime_events.status_code == 200
            event_kinds = {item["event_kind"] for item in runtime_events.json()["items"]}
            assert {"lifecycle", "stdout", "artifact_ready"} <= event_kinds

            assert harness.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "before\n"

            approved = client.post(
                f"/api/projects/proj1/dev-tasks/{task_id}/approval",
                json={
                    "approved": True,
                    "approved_by": "placeholder-user",
                    "comment": "LGTM",
                },
            )

            assert approved.status_code == 200
            approved_payload = approved.json()
            assert approved_payload["status"] == "applied"
            assert approved_payload["latest_event"]["event_type"] == "applied"
            assert harness.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "after\n"


def test_scan_skill_security_returns_report(tmp_path):
    """Security scan endpoint falls back to builtin skills when needed."""
    workspace = tmp_path / "projects"
    workspace.mkdir()
    _write_skill(
        tmp_path / "skills",
        "net-skill",
        network_access=True,
        script_body='import requests\nrequests.get("https://example.com")\n',
    )

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    app.dependency_overrides[get_workspace] = lambda: workspace

    with patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())):
        client = TestClient(app)
        resp = client.post("/api/projects/proj1/skills/net-skill/security-scan")

    assert resp.status_code == 200
    data = resp.json()
    assert data["skill_name"] == "net-skill"
    assert data["risk_level"] == "LOW"
    assert any(f["dimension"] == "network" for f in data["findings"])


def test_scan_skill_security_prefers_project_local_draft(tmp_path):
    workspace = tmp_path / "projects"
    workspace.mkdir()
    _write_skill(
        workspace / "proj1" / "skills" / "drafts",
        "shared-skill",
        network_access=True,
        script_body='import requests\nrequests.get("https://draft.example.com")\n',
    )
    _write_skill(
        tmp_path / "skills",
        "shared-skill",
        network_access=False,
        script_body='print("builtin copy")\n',
    )

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    app.dependency_overrides[get_workspace] = lambda: workspace

    with patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())):
        client = TestClient(app)
        resp = client.post("/api/projects/proj1/skills/shared-skill/security-scan")

    assert resp.status_code == 200
    data = resp.json()
    assert data["skill_name"] == "shared-skill"
    assert any(f["dimension"] == "network" for f in data["findings"])


def test_scan_skill_security_prefers_project_local_promoted_before_builtin(tmp_path):
    workspace = tmp_path / "projects"
    workspace.mkdir()
    _write_skill(
        workspace / "proj1" / "skills" / "promoted",
        "shared-skill",
        network_access=True,
        script_body='import requests\nrequests.get("https://promoted.example.com")\n',
    )
    _write_skill(
        tmp_path / "skills",
        "shared-skill",
        network_access=False,
        script_body='print("builtin copy")\n',
    )

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    app.dependency_overrides[get_workspace] = lambda: workspace

    with patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())):
        client = TestClient(app)
        resp = client.post("/api/projects/proj1/skills/shared-skill/security-scan")

    assert resp.status_code == 200
    data = resp.json()
    assert data["skill_name"] == "shared-skill"
    assert any(f["dimension"] == "network" for f in data["findings"])


def test_scan_skill_security_prefers_promoted_copy_when_draft_and_promoted_both_exist(tmp_path):
    workspace = tmp_path / "projects"
    workspace.mkdir()
    _write_skill(
        workspace / "proj1" / "skills" / "drafts",
        "shared-skill",
        network_access=False,
        script_body='print("draft copy")\n',
    )
    _write_skill(
        workspace / "proj1" / "skills" / "promoted",
        "shared-skill",
        network_access=True,
        script_body='import requests\nrequests.get("https://promoted.example.com")\n',
    )

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    app.dependency_overrides[get_workspace] = lambda: workspace

    with patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())):
        client = TestClient(app)
        resp = client.post("/api/projects/proj1/skills/shared-skill/security-scan")

    assert resp.status_code == 200
    data = resp.json()
    assert data["skill_name"] == "shared-skill"
    assert any(f["dimension"] == "network" for f in data["findings"])


def test_scan_skill_security_prefers_project_local_promoted_even_when_builtin_has_higher_version(tmp_path):
    workspace = tmp_path / "projects"
    workspace.mkdir()
    _write_skill(
        workspace / "proj1" / "skills" / "promoted",
        "shared-skill",
        version="1.0.0",
        network_access=True,
        script_body='import requests\nrequests.get("https://promoted.example.com")\n',
    )
    _write_skill(
        tmp_path / "skills",
        "shared-skill",
        version="2.0.0",
        network_access=False,
        script_body='print("builtin higher version")\n',
    )

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    app.dependency_overrides[get_workspace] = lambda: workspace

    with patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())):
        client = TestClient(app)
        resp = client.post("/api/projects/proj1/skills/shared-skill/security-scan")

    assert resp.status_code == 200
    data = resp.json()
    assert data["skill_name"] == "shared-skill"
    assert any(f["dimension"] == "network" for f in data["findings"])


def test_scan_skill_security_404_when_missing(tmp_path):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    app.dependency_overrides[get_workspace] = lambda: tmp_path / "projects"

    with patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())):
        client = TestClient(app)
        resp = client.post("/api/projects/proj1/skills/missing-skill/security-scan")

    assert resp.status_code == 404


def test_get_project_run_detail_prefers_run_scoped_spans_for_empty_trace_id():
    """Run detail should avoid querying the global empty-trace bucket."""
    run = MagicMock()
    run.id = "run-1"
    run.trace_id = ""
    run.project_id = "proj1"
    run.agent_id = "keeper:proj1"
    run.role = "keeper"
    run.invocation_source = "scheduler"
    run.sender_name = "Scheduler"
    run.status = "completed"
    run.llm_calls = 1
    run.tool_calls = 0
    run.total_input_tokens = 10
    run.total_output_tokens = 5
    run.duration_ms = 100
    run.started_at = datetime(2026, 4, 2, 9, 30, 0)
    run.finished_at = datetime(2026, 4, 2, 9, 30, 1)
    run.error_message = None

    span = MagicMock()
    span.span_id = "span-1"
    span.parent_span_id = None
    span.operation = "agent.run"
    span.status = "ok"
    span.start_time = datetime(2026, 4, 2, 9, 30, 0)
    span.duration_ms = 100
    span.attributes = {"sender": "Scheduler"}

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())

    with (
        patch.object(
            projects_api,
            "_get_project_for_user",
            AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
        ),
        patch.object(projects_api, "get_agent_run", AsyncMock(return_value=run)),
        patch.object(projects_api, "list_agent_run_events", AsyncMock(return_value=[])),
        patch.object(projects_api, "get_run_spans", AsyncMock(return_value=[span])) as get_run_spans,
        patch.object(projects_api, "get_trace_spans", AsyncMock(return_value=[])) as get_trace_spans,
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/runs/run-1")

    assert resp.status_code == 200
    body = resp.json()
    assert body["trace_id"] is None
    assert len(body["spans"]) == 1
    get_run_spans.assert_awaited_once()
    get_trace_spans.assert_not_awaited()


def test_resume_project_run_approval_relays_decision_through_pool(tmp_path: Path):
    run = MagicMock()
    run.id = "run-approval"
    run.project_id = "proj1"
    run.agent_id = "keeper:proj1"
    run.role = "keeper"
    pool = MagicMock()
    pool.resume_run = AsyncMock(
        return_value=AgentResumeRunResult(status=RunResumeStatus.RESUMED, reply="resumed reply")
    )
    config = MagicMock()
    config.agent_id = "keeper:proj1"

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    app.dependency_overrides[get_pool] = lambda: pool
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with (
        patch.object(
            projects_api,
            "_get_project_for_user",
            AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
        ),
        patch.object(projects_api, "get_agent_run", AsyncMock(return_value=run)),
        patch.object(projects_api, "_build_project_run_agent_config", AsyncMock(return_value=config)),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/runs/run-approval/approval-resume",
            json={
                "approval_request_id": "approval_1",
                "tool_use_id": "tool_1",
                "status": "rejected",
                "model_visible_message": "Rejected.",
                "reason": "operator_rejected",
                "session_id": "session_1",
            },
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "resumed"
    assert body["reply"] == "resumed reply"
    pool.resume_run.assert_awaited_once()
    call = pool.resume_run.await_args
    assert call.kwargs["config"] is config
    assert call.kwargs["session_id"] == "session_1"
    resume_request = call.kwargs["request"]
    assert resume_request.run_id == "run-approval"
    assert resume_request.approval_result.status.value == "rejected"
    assert resume_request.approval_result.audit_metadata["actor_id"] == "pm_bob"


def test_resume_project_run_approval_rejects_conflicting_duplicate(tmp_path: Path):
    from hive.agent.run_state import RunResumeConflictError

    run = MagicMock()
    run.id = "run-approval"
    run.project_id = "proj1"
    run.agent_id = "keeper:proj1"
    run.role = "keeper"
    pool = MagicMock()
    pool.resume_run = AsyncMock(side_effect=RunResumeConflictError("conflict"))

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    app.dependency_overrides[get_pool] = lambda: pool
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with (
        patch.object(
            projects_api,
            "_get_project_for_user",
            AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
        ),
        patch.object(projects_api, "get_agent_run", AsyncMock(return_value=run)),
        patch.object(projects_api, "_build_project_run_agent_config", AsyncMock(return_value=MagicMock())),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/runs/run-approval/approval-resume",
            json={
                "approval_request_id": "approval_1",
                "tool_use_id": "tool_1",
                "status": "approved",
            },
        )

    assert resp.status_code == 409
    assert resp.json()["detail"] == "conflict"


# ---------------------------------------------------------------------------
# get_project_metrics
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_project_metrics_returns_empty_when_no_agents():
    """Metrics endpoint returns empty data points when project has no agents."""
    project = _make_project()

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),  # project lookup
        _row_result([]),  # agent_ids query → empty
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/metrics?metric_name=signal_count&days=7")
    assert resp.status_code == 200
    assert resp.json()["metric_name"] == "signal_count"
    assert resp.json()["data_points"] == []
    assert resp.json()["total"] == 0


# ---------------------------------------------------------------------------
# get_project_changes
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_project_changes_returns_change_records():
    """Changes endpoint returns list of ChangeRecord."""
    project = _make_project()
    change = _make_change(diff_content="event=restart_keeper\nrun_id=queen-run-1\ntrace_id=trace-queen-1")

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_single(1),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/changes")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_count"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["change_type"] == "config_update"
    assert data["items"][0]["related_run_id"] == "queen-run-1"
    assert data["items"][0]["related_trace_id"] == "trace-queen-1"
    assert data["items"][0]["created_at"].endswith("Z") or data["items"][0]["created_at"].endswith("+00:00")
    assert data["items"][0]["applied_at"] is None


@pytest.mark.asyncio
async def test_get_project_changes_accepts_memory_promotion_change_type():
    project = _make_project()
    change = _make_change(
        change_type="memory_promotion",
        description="Promote a durable fact into MEMORY.md",
    )

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_single(1),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/changes")

    assert resp.status_code == 200
    assert resp.json()["items"][0]["change_type"] == "memory_promotion"


@pytest.mark.asyncio
async def test_get_project_changes_serializes_structured_proposal_fields():
    """Changes endpoint exposes structured proposal metadata when present."""
    project = _make_project()
    change = _make_change(status="pending", description="Lower threshold after miss reports")
    change.proposal_risk_level = "low"
    change.proposal_auto_apply = False
    change.proposal_application_safe = True
    change.proposal_metadata = {
        "trigger": "miss_reports",
        "source_signal_ids": [11, 12, 13],
        "application": {
            "status": "applied",
            "applied_at": "2026-04-13T10:00:00+00:00",
        },
    }
    change.shadow_test_result = {"passed": True, "report": "ok", "confidence": 0.9}

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_single(1),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/changes")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_count"] == 1
    assert data["items"][0]["proposal_risk_level"] == "low"
    assert data["items"][0]["proposal_auto_apply"] is False
    assert data["items"][0]["proposal_application_safe"] is True
    assert data["items"][0]["proposal_metadata"]["trigger"] == "miss_reports"
    assert data["items"][0]["shadow_test_result"]["passed"] is True
    assert data["items"][0]["applied_at"] == "2026-04-13T10:00:00Z"


@pytest.mark.asyncio
async def test_review_project_change_applies_pending_governed_change():
    project = _make_project()
    change = _make_change(
        id=22,
        change_type="skill_update",
        description="Apply the benchmark brief reader local-copy edit.",
        status="pending",
    )
    reviewed_change = _make_change(
        id=22,
        change_type="skill_update",
        description="Apply the benchmark brief reader local-copy edit.",
        status="applied",
    )
    reviewed_change.proposal_metadata = {
        "application": {
            "status": "applied",
            "affected_paths": ["agents/keeper__proj1/skills/benchmark-brief-reader/SKILL.md"],
        }
    }

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([change]),
        _scalar_result([reviewed_change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    review_service = MagicMock()
    review_service.review_change = AsyncMock(
        return_value=SimpleNamespace(
            status="applied",
            message="Change #22 approved and applied.",
            affected_paths=("agents/keeper__proj1/skills/benchmark-brief-reader/SKILL.md",),
            commit_hash=None,
        )
    )

    with patch.object(projects_api, "GovernedChangeService", return_value=review_service):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/changes/22/review",
            json={"approved": True, "comment": "Apply the local-copy patch."},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["change_id"] == "22"
    assert body["requested_decision"] == "approve"
    assert body["result_status"] == "applied"
    assert body["reviewed_change"]["status"] == "applied"
    assert body["affected_paths"] == ["agents/keeper__proj1/skills/benchmark-brief-reader/SKILL.md"]
    review_service.review_change.assert_awaited_once_with(
        change_id=22,
        approved=True,
        approved_by="ou_pm1",
        comment="Apply the local-copy patch.",
        target_binding=None,
    )


def test_review_business_action_can_pass_connector_target_binding() -> None:
    project = _make_project()
    change = _make_change(
        id=23,
        change_type="business_action",
        description="Publish reviewed artifact.",
        status="pending",
    )
    reviewed_change = _make_change(
        id=23,
        change_type="business_action",
        description="Publish reviewed artifact.",
        status="applied",
    )
    target_binding = ConnectorTargetBinding(
        binding_id="fixture.publish.default",
        project_id="proj1",
        connector_id="fixture.publish",
        capability_id="fixture.publish.create",
        target_type="fixture_publish_space",
        target_ref={"channel": "fixture.default"},
        display_name="Fixture publish target",
        allowed_actions=["publish_artifact"],
        credential_ref="credential-handle://project/proj1/connector/fixture/publish-handle",
        enabled=True,
    )

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([change]),
        _scalar_result([reviewed_change]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE
    review_service = MagicMock()
    review_service.review_change = AsyncMock(
        return_value=SimpleNamespace(
            status="applied",
            message="Change #23 approved and applied.",
            affected_paths=(),
            commit_hash=None,
        )
    )
    installation_store = MagicMock()
    installation_store.registry = projects_api.build_default_connector_registry()
    installation_store.get_target_binding = AsyncMock(return_value=target_binding)

    with (
        patch.object(projects_api, "_load_project_config_or_defaults", return_value={}),
        patch.object(projects_api, "_build_connector_installation_store", return_value=installation_store),
        patch.object(projects_api, "GovernedChangeService", return_value=review_service),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/changes/23/review",
            json={"approved": True, "target_binding_id": "fixture.publish.default"},
        )

    assert resp.status_code == 200
    installation_store.get_target_binding.assert_awaited_once_with("fixture.publish.default")
    review_service.review_change.assert_awaited_once_with(
        change_id=23,
        approved=True,
        approved_by="ou_pm1",
        comment=None,
        target_binding=target_binding,
    )


def test_review_target_bound_business_action_requires_binding() -> None:
    project = _make_project()
    change = _make_change(
        id=23,
        change_type="business_action",
        description="Publish reviewed artifact.",
        status="pending",
    )
    metadata = _metadata()
    metadata["proposed_action"]["payload"].update(
        {
            "requires_target_binding": True,
            "connector_action": "publish_artifact",
        }
    )
    change.proposal_metadata = metadata

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    with patch.object(projects_api, "_load_project_config_or_defaults", return_value={}):
        client = TestClient(app)
        resp = client.post("/api/projects/proj1/changes/23/review", json={"approved": True})

    assert resp.status_code == 400
    assert "target binding" in resp.json()["detail"]


def test_review_business_action_rejects_incompatible_target_binding_action() -> None:
    project = _make_project()
    change = _make_change(
        id=23,
        change_type="business_action",
        description="Publish reviewed artifact.",
        status="pending",
    )
    metadata = _metadata()
    metadata["proposed_action"]["payload"].update(
        {
            "requires_target_binding": True,
            "connector_action": "publish_artifact",
        }
    )
    change.proposal_metadata = metadata
    target_binding = ConnectorTargetBinding(
        binding_id="fixture.publish.default",
        project_id="proj1",
        connector_id="fixture.publish",
        capability_id="fixture.publish.create",
        target_type="fixture_publish_space",
        target_ref={"channel": "fixture.default"},
        display_name="Fixture publish target",
        allowed_actions=["other_action"],
        credential_ref="credential-handle://project/proj1/connector/fixture/publish-handle",
        enabled=True,
    )

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE
    installation_store = MagicMock()
    installation_store.registry = projects_api.build_default_connector_registry()
    installation_store.get_target_binding = AsyncMock(return_value=target_binding)

    with (
        patch.object(projects_api, "_load_project_config_or_defaults", return_value={}),
        patch.object(projects_api, "_build_connector_installation_store", return_value=installation_store),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/changes/23/review",
            json={"approved": True, "target_binding_id": "fixture.publish.default"},
        )

    assert resp.status_code == 400
    assert "does not allow" in resp.json()["detail"]


def test_review_business_action_rejects_target_binding_with_incompatible_capability() -> None:
    project = _make_project()
    change = _make_change(
        id=23,
        change_type="business_action",
        description="Publish reviewed artifact.",
        status="pending",
    )
    target_binding = ConnectorTargetBinding(
        binding_id="fixture.publish.default",
        project_id="proj1",
        connector_id="fixture.publish",
        capability_id="fixture.action.create",
        target_type="fixture_publish_space",
        target_ref={"channel": "fixture.default"},
        display_name="Fixture publish target",
        allowed_actions=["publish_artifact"],
        credential_ref="credential-handle://project/proj1/connector/fixture/publish-handle",
        enabled=True,
    )

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE
    installation_store = MagicMock()
    installation_store.registry = projects_api.build_default_connector_registry()
    installation_store.get_target_binding = AsyncMock(return_value=target_binding)

    with (
        patch.object(projects_api, "_load_project_config_or_defaults", return_value={}),
        patch.object(projects_api, "_build_connector_installation_store", return_value=installation_store),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/changes/23/review",
            json={"approved": True, "target_binding_id": "fixture.publish.default"},
        )

    assert resp.status_code == 400
    assert "capability" in resp.json()["detail"]


def test_review_business_action_rejects_target_binding_missing_required_credential() -> None:
    project = _make_project()
    change = _make_change(
        id=23,
        change_type="business_action",
        description="Publish reviewed artifact.",
        status="pending",
    )
    target_binding = ConnectorTargetBinding(
        binding_id="fixture.publish.default",
        project_id="proj1",
        connector_id="fixture.publish",
        capability_id="fixture.publish.create",
        target_type="fixture_publish_space",
        target_ref={"channel": "fixture.default"},
        display_name="Fixture publish target",
        allowed_actions=["publish_artifact"],
        enabled=True,
    )

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE
    installation_store = MagicMock()
    installation_store.registry = projects_api.build_default_connector_registry()
    installation_store.get_target_binding = AsyncMock(return_value=target_binding)

    with (
        patch.object(projects_api, "_load_project_config_or_defaults", return_value={}),
        patch.object(projects_api, "_build_connector_installation_store", return_value=installation_store),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/changes/23/review",
            json={"approved": True, "target_binding_id": "fixture.publish.default"},
        )

    assert resp.status_code == 400
    assert "credential handle" in resp.json()["detail"]


def test_retry_operational_execution_reapplies_business_action_with_recorded_binding() -> None:
    project = _make_project()
    change = _make_change(
        id=23,
        change_type="business_action",
        description="Publish reviewed artifact.",
        status="failed",
    )
    reviewed_change = _make_change(
        id=23,
        change_type="business_action",
        description="Publish reviewed artifact.",
        status="applied",
    )
    target_binding = ConnectorTargetBinding(
        binding_id="fixture.publish.default",
        project_id="proj1",
        connector_id="fixture.publish",
        capability_id="fixture.publish.create",
        target_type="fixture_publish_space",
        target_ref={"channel": "fixture.default"},
        display_name="Fixture publish target",
        allowed_actions=["publish_artifact"],
        credential_ref="credential-handle://project/proj1/connector/fixture/retry-handle",
        enabled=True,
    )
    execution = {
        "id": 30,
        "project_id": "proj1",
        "proposal_id": 20,
        "change_id": 23,
        "connector_id": "fixture.publish",
        "status": "retryable",
        "result": {"target_binding_id": "fixture.publish.default"},
    }

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([change]),
        _scalar_result([reviewed_change]),
    ]
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE
    action_store = MagicMock()
    action_store.db.get_by_id = AsyncMock(return_value=execution)
    installation_store = MagicMock()
    installation_store.get_target_binding = AsyncMock(return_value=target_binding)
    review_service = MagicMock()
    review_service.review_change = AsyncMock(
        return_value=SimpleNamespace(
            status="applied",
            message="Change #23 approved and applied.",
            affected_paths=(),
            commit_hash=None,
        )
    )

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=project)),
        patch.object(projects_api, "_load_project_config_or_defaults", return_value={}),
        patch.object(projects_api, "_build_operational_action_store", return_value=action_store),
        patch.object(projects_api, "_build_connector_installation_store", return_value=installation_store),
        patch.object(projects_api, "GovernedChangeService", return_value=review_service),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/operational-executions/30/retry",
            json={"comment": "Retry after target binding repair."},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["change_id"] == "23"
    assert body["result_status"] == "applied"
    action_store.db.get_by_id.assert_awaited_once_with("operational_action_executions", 30)
    installation_store.get_target_binding.assert_awaited_once_with("fixture.publish.default")
    review_service.review_change.assert_awaited_once_with(
        change_id=23,
        approved=True,
        approved_by="ou_pm1",
        comment="Retry after target binding repair.",
        target_binding=target_binding,
    )


def test_retry_operational_execution_rejects_target_binding_missing_required_credential() -> None:
    project = _make_project()
    change = _make_change(
        id=23,
        change_type="business_action",
        description="Publish reviewed artifact.",
        status="failed",
    )
    target_binding = ConnectorTargetBinding(
        binding_id="fixture.publish.default",
        project_id="proj1",
        connector_id="fixture.publish",
        capability_id="fixture.publish.create",
        target_type="fixture_publish_space",
        target_ref={"channel": "fixture.default"},
        display_name="Fixture publish target",
        allowed_actions=["publish_artifact"],
        credential_ref=None,
        enabled=True,
    )
    execution = {
        "id": 30,
        "project_id": "proj1",
        "proposal_id": 20,
        "change_id": 23,
        "connector_id": "fixture.publish",
        "status": "retryable",
        "result": {"target_binding_id": "fixture.publish.default"},
    }

    session = AsyncMock()
    session.execute.side_effect = [_scalar_result([change])]
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE
    action_store = MagicMock()
    action_store.db.get_by_id = AsyncMock(return_value=execution)
    installation_store = MagicMock()
    installation_store.get_target_binding = AsyncMock(return_value=target_binding)
    review_service = MagicMock()
    review_service.review_change = AsyncMock()

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=project)),
        patch.object(projects_api, "_load_project_config_or_defaults", return_value={}),
        patch.object(projects_api, "_build_operational_action_store", return_value=action_store),
        patch.object(projects_api, "_build_connector_installation_store", return_value=installation_store),
        patch.object(projects_api, "GovernedChangeService", return_value=review_service),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/operational-executions/30/retry",
            json={"comment": "Retry after target binding repair."},
        )

    assert resp.status_code == 400
    assert "credential handle" in resp.json()["detail"]
    review_service.review_change.assert_not_called()


def test_list_operational_executions_redacts_public_payloads() -> None:
    sentinel = "sk_live_DO_NOT_PERSIST_CONNECTOR_SECRET"
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    action_store = MagicMock()
    action_store.list_executions = AsyncMock(
        return_value=[
            {
                "id": 30,
                "project_id": "proj1",
                "proposal_id": 20,
                "change_id": 23,
                "connector_id": "fixture.external_action",
                "idempotency_key": "proj1:23:fixture.external_action",
                "status": "failed",
                "dry_run_result": {"redacted_payload_preview": {"api_key": sentinel}},
                "result": {"error": f"secret={sentinel}"},
                "external_ref": {"system": "fixture", "token": sentinel},
                "affected_paths": [],
                "error_detail": f"connector failed secret={sentinel}",
                "attempt_count": 1,
                "created_at": datetime(2026, 5, 5, 1, 0, 0),
                "updated_at": datetime(2026, 5, 5, 1, 1, 0),
            }
        ]
    )

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())),
        patch.object(projects_api, "_build_operational_action_store", return_value=action_store),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/operational-executions")

    assert resp.status_code == 200
    body = resp.json()
    assert sentinel not in resp.text
    item = body["items"][0]
    assert "[REDACTED]" in item["error_detail"]
    assert item["dry_run_result"]["redacted_payload_preview"]["api_key"] == "[REDACTED]"
    assert item["external_ref"]["token"] == "[REDACTED]"


def test_get_operational_action_redacts_latest_execution_and_audit_payloads() -> None:
    sentinel = "sk_live_DO_NOT_PERSIST_CONNECTOR_SECRET"
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    action_store = MagicMock()
    action_store.db = MagicMock()
    action_store.get_proposal = AsyncMock(
        return_value={
            "id": 20,
            "project_id": "proj1",
            "proposal_key": "proposal:fixture",
            "finding_id": None,
            "change_id": 23,
            "title": "Review failed external action",
            "summary": "Connector returned a failed result.",
            "action_type": "fixture.execute",
            "target": {},
            "payload": {},
            "approval_policy": {},
            "status": "failed",
            "created_at": datetime(2026, 5, 5, 1, 0, 0),
            "updated_at": datetime(2026, 5, 5, 1, 1, 0),
        }
    )
    action_store.latest_execution_for_proposal = AsyncMock(
        return_value={
            "id": 30,
            "project_id": "proj1",
            "proposal_id": 20,
            "change_id": 23,
            "connector_id": "fixture.external_action",
            "idempotency_key": "proj1:23:fixture.external_action",
            "status": "failed",
            "dry_run_result": {"redacted_payload_preview": {"api_key": sentinel}},
            "result": {"error": f"secret={sentinel}"},
            "external_ref": {"system": "fixture", "token": sentinel},
            "affected_paths": [],
            "error_detail": f"connector failed secret={sentinel}",
            "attempt_count": 1,
            "created_at": datetime(2026, 5, 5, 1, 0, 0),
        }
    )
    action_store.list_audit_events = AsyncMock(
        return_value=[
            {
                "id": 40,
                "project_id": "proj1",
                "proposal_id": 20,
                "execution_id": 30,
                "change_id": 23,
                "event_type": "proposal_failed",
                "actor_id": "ou_pm1",
                "message": f"Execution failed secret={sentinel}",
                "extra": {"error_detail": f"secret={sentinel}"},
                "created_at": datetime(2026, 5, 5, 1, 2, 0),
            }
        ]
    )
    outcome_store = MagicMock()
    outcome_store.latest_for_execution = AsyncMock(return_value=None)

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())),
        patch.object(projects_api, "_build_operational_action_store", return_value=action_store),
        patch.object(projects_api, "OperationalOutcomeStore", return_value=outcome_store),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/operational-actions/20")

    assert resp.status_code == 200
    body = resp.json()
    assert sentinel not in resp.text
    assert "[REDACTED]" in body["latest_execution"]["error_detail"]
    assert body["audit_events"][0]["metadata"]["error_detail"] == "[REDACTED]"
    assert "[REDACTED]" in body["audit_events"][0]["message"]


def test_retry_operational_execution_rejects_non_failed_execution() -> None:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE
    action_store = MagicMock()
    action_store.db.get_by_id = AsyncMock(
        return_value={
            "id": 30,
            "project_id": "proj1",
            "proposal_id": 20,
            "change_id": 23,
            "connector_id": "fixture.publish",
            "status": "succeeded",
        }
    )

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())),
        patch.object(projects_api, "_build_operational_action_store", return_value=action_store),
    ):
        client = TestClient(app)
        resp = client.post("/api/projects/proj1/operational-executions/30/retry", json={})

    assert resp.status_code == 409
    assert resp.json()["detail"] == "Only failed or retryable executions can be retried."


# ---------------------------------------------------------------------------
# post-run review candidates
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_project_post_run_review_candidates_returns_typed_records():
    project = _make_project()
    session = AsyncMock()
    store = MagicMock()
    store.list_candidates = AsyncMock(return_value=[_make_post_run_review_candidate()])
    lifecycle = MagicMock()
    lifecycle.expire_stale_candidates = AsyncMock(return_value=())
    services = MagicMock(store=store, lifecycle=lifecycle)

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=project)),
        patch.object(projects_api, "_build_project_post_run_review_services", return_value=services),
    ):
        client = TestClient(app)
        resp = client.get(
            "/api/projects/proj1/post-run-review/candidates"
            "?status=pending&candidate_type=durable_fact&run_id=run-1&limit=5"
        )

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["candidate_id"] == "candidate-1"
    assert body[0]["candidate_type"] == "durable_fact"
    assert body[0]["detail_payload"]["payload_type"] == "durable_fact"
    assert body[0]["detail_payload"]["suggested_destination"] == "MEMORY.md"
    store.list_candidates.assert_awaited_once_with(
        run_id="run-1",
        status="pending",
        candidate_type="durable_fact",
        limit=5,
    )
    lifecycle.expire_stale_candidates.assert_awaited_once_with(limit=200)


@pytest.mark.asyncio
async def test_get_project_post_run_review_candidate_404_when_missing():
    project = _make_project()
    session = AsyncMock()
    store = MagicMock()
    store.get_candidate = AsyncMock(return_value=None)
    lifecycle = MagicMock()
    lifecycle.expire_stale_candidates = AsyncMock(return_value=())
    services = MagicMock(store=store, lifecycle=lifecycle)

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=project)),
        patch.object(projects_api, "_build_project_post_run_review_services", return_value=services),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/post-run-review/candidates/missing")

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Post-run review candidate not found"
    lifecycle.expire_stale_candidates.assert_awaited_once_with(limit=200)


@pytest.mark.asyncio
async def test_get_project_post_run_review_summary_returns_lifecycle_stats():
    project = _make_project()
    session = AsyncMock()
    lifecycle = MagicMock()
    lifecycle.expire_stale_candidates = AsyncMock(return_value=("candidate-1",))
    lifecycle.summarize_queue = AsyncMock(return_value=_make_post_run_review_summary())
    services = MagicMock(store=MagicMock(), lifecycle=lifecycle)

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=project)),
        patch.object(projects_api, "_build_project_post_run_review_services", return_value=services),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/post-run-review/summary")

    assert resp.status_code == 200
    body = resp.json()
    assert body["total_pending"] == 2
    assert body["total_stale"] == 1
    assert body["type_stats"][0]["candidate_type"] == "durable_fact"
    assert body["type_stats"][0]["promotion_rate"] == 1.0
    lifecycle.expire_stale_candidates.assert_awaited_once_with(limit=200)


@pytest.mark.asyncio
async def test_review_project_post_run_review_candidate_applies_durable_fact():
    project = _make_project()
    session = AsyncMock()
    candidate = _make_post_run_review_candidate()
    reviewed_candidate = _make_post_run_review_candidate(status="applied")
    store = MagicMock()
    store.get_candidate = AsyncMock(side_effect=[candidate, reviewed_candidate])
    durable_fact_governance = MagicMock()
    durable_fact_governance.review_candidate = AsyncMock(
        return_value=SimpleNamespace(
            candidate_status="applied",
            message="Applied memory promotion.",
            change_id=12,
            change_status="applied",
            affected_paths=("proj1/MEMORY.md",),
            commit_hash="abc123",
        )
    )
    services = MagicMock(
        store=store,
        lifecycle=MagicMock(expire_stale_candidates=AsyncMock(return_value=())),
        durable_fact_governance=durable_fact_governance,
        installed_skill_governance=MagicMock(),
    )

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=project)),
        patch.object(projects_api, "_build_project_post_run_review_services", return_value=services),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/post-run-review/candidates/candidate-1/review",
            json={"approved": True, "comment": "Looks durable."},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["requested_decision"] == "approve"
    assert body["result_status"] == "applied"
    assert body["reviewed_candidate"]["status"] == "applied"
    assert body["change_id"] == "12"
    assert body["affected_paths"] == ["proj1/MEMORY.md"]
    durable_fact_governance.review_candidate.assert_awaited_once_with(
        candidate_id="candidate-1",
        approved=True,
        approved_by="ou_pm1",
        comment="Looks durable.",
    )


@pytest.mark.asyncio
async def test_review_project_post_run_review_candidate_applies_installed_skill_patch_immediately():
    project = _make_project()
    session = AsyncMock()
    candidate = _make_post_run_review_candidate(
        candidate_id="candidate-skill",
        agent_id="keeper:proj1",
        candidate_type="installed_skill_patch",
        target_surface="installed_local_copy",
        detail_payload=InstalledSkillPatchCandidatePayload(
            target_agent_id="keeper:proj1",
            skill_name="intent-classifier",
            local_path="/runtime/proj1/agents/keeper__proj1/skills/intent-classifier",
            patch_preview='{"files":[{"path":"SKILL.md","replacements":[{"old":"a","new":"b"}]}]}',
        ),
    )
    reviewed_candidate = _make_post_run_review_candidate(
        candidate_id="candidate-skill",
        agent_id="keeper:proj1",
        candidate_type="installed_skill_patch",
        status="applied",
        target_surface="installed_local_copy",
        detail_payload=InstalledSkillPatchCandidatePayload(
            target_agent_id="keeper:proj1",
            skill_name="intent-classifier",
            local_path="/runtime/proj1/agents/keeper__proj1/skills/intent-classifier",
            patch_preview='{"files":[{"path":"SKILL.md","replacements":[{"old":"a","new":"b"}]}]}',
        ),
    )
    store = MagicMock()
    store.get_candidate = AsyncMock(side_effect=[candidate, reviewed_candidate])
    installed_skill_governance = MagicMock()
    installed_skill_governance.review_candidate = AsyncMock(
        return_value=SimpleNamespace(
            candidate_status="applied",
            message="Change #22 approved and applied.",
            change_id=22,
            change_status="applied",
            affected_paths=("proj1/agents/keeper__proj1/skills/intent-classifier/SKILL.md",),
            commit_hash="def456",
        )
    )
    services = MagicMock(
        store=store,
        lifecycle=MagicMock(expire_stale_candidates=AsyncMock(return_value=())),
        durable_fact_governance=MagicMock(),
        installed_skill_governance=installed_skill_governance,
    )

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=project)),
        patch.object(projects_api, "_build_project_post_run_review_services", return_value=services),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/post-run-review/candidates/candidate-skill/review",
            json={"approved": True},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["requested_decision"] == "approve"
    assert body["result_status"] == "applied"
    assert body["change_status"] == "applied"
    assert body["affected_paths"] == ["proj1/agents/keeper__proj1/skills/intent-classifier/SKILL.md"]
    assert body["commit_hash"] == "def456"
    assert body["reviewed_candidate"]["candidate_type"] == "installed_skill_patch"
    assert body["reviewed_candidate"]["status"] == "applied"
    installed_skill_governance.review_candidate.assert_awaited_once_with(
        candidate_id="candidate-skill",
        approved=True,
        approved_by="ou_pm1",
        comment=None,
    )


@pytest.mark.asyncio
async def test_review_project_post_run_review_candidate_surfaces_unavailable_continuity_note_promotion():
    project = _make_project()
    session = AsyncMock()
    candidate = _make_post_run_review_candidate(
        candidate_id="candidate-note",
        candidate_type="continuity_note",
        target_surface="runtime_continuity",
        detail_payload=ContinuityNoteCandidatePayload(note_class="handoff"),
    )
    store = MagicMock()
    store.get_candidate = AsyncMock(return_value=candidate)
    services = MagicMock(
        store=store,
        lifecycle=MagicMock(expire_stale_candidates=AsyncMock(return_value=())),
        durable_fact_governance=MagicMock(),
        installed_skill_governance=MagicMock(),
    )

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=project)),
        patch.object(projects_api, "_build_project_post_run_review_services", return_value=services),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/post-run-review/candidates/candidate-note/review",
            json={"approved": True},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["result_status"] == "unavailable"
    assert body["reviewed_candidate"]["candidate_type"] == "continuity_note"
    assert body["reviewed_candidate"]["status"] == "pending"
    assert "runtime-managed continuity state" in body["message"]


@pytest.mark.asyncio
async def test_review_project_post_run_review_candidate_returns_noop_after_lifecycle_expiration():
    project = _make_project()
    session = AsyncMock()
    expired_candidate = _make_post_run_review_candidate(status="expired")
    store = MagicMock()
    store.get_candidate = AsyncMock(return_value=expired_candidate)
    lifecycle = MagicMock()
    lifecycle.expire_stale_candidates = AsyncMock(return_value=("candidate-1",))
    durable_fact_governance = MagicMock()
    durable_fact_governance.review_candidate = AsyncMock()
    services = MagicMock(
        store=store,
        lifecycle=lifecycle,
        durable_fact_governance=durable_fact_governance,
        installed_skill_governance=MagicMock(),
    )

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=project)),
        patch.object(projects_api, "_build_project_post_run_review_services", return_value=services),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/post-run-review/candidates/candidate-1/review",
            json={"approved": True},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["result_status"] == "noop"
    assert body["reviewed_candidate"]["status"] == "expired"
    assert "already expired" in body["message"]
    lifecycle.expire_stale_candidates.assert_awaited_once_with(limit=200)
    durable_fact_governance.review_candidate.assert_not_called()


# ---------------------------------------------------------------------------
# get_project_signals
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_project_signals_maps_processed_to_status():
    """Signal records: processed=False maps to status='pending'."""
    project = _make_project()
    fb = _make_signal(processed=False)

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([fb]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/signals")
    assert resp.status_code == 200
    data = resp.json()
    assert data[0]["status"] == "pending"


@pytest.mark.asyncio
async def test_get_project_signals_processed_maps_to_status():
    """Signal records: processed=True maps to status='processed'."""
    project = _make_project()
    fb = _make_signal(processed=True)

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([fb]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/signals")
    assert resp.status_code == 200
    assert resp.json()[0]["status"] == "processed"


# ---------------------------------------------------------------------------
# list_projects — admin sees all
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_projects_admin_sees_all_projects():
    """Admin can see projects that don't belong to them."""
    other_pm_project = _make_project(pm_user_id="ou_someone_else")
    agent = _make_agent()

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([other_pm_project]),  # list projects (no pm filter for admin)
        _scalar_result([agent]),  # keeper query
    ]
    session.scalar = AsyncMock(side_effect=[0, 0])  # scout_count, pending_signals

    app = FastAPI()
    app.include_router(router)

    admin_user = {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["pm_user_id"] == "ou_someone_else"


@pytest.mark.asyncio
async def test_list_projects_admin_can_filter_to_archived_only():
    """Admin can discover archived projects explicitly through the list contract."""
    archived_project = _make_project(
        id="proj_archived",
        name="Archived Project",
        status="archived",
        pm_user_id="ou_pm2",
    )
    archived_keeper = _make_agent(id="keeper:proj_archived", project_id="proj_archived", status="stopped")

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([archived_project]),
        _scalar_result([archived_keeper]),
    ]
    session.scalar = AsyncMock(side_effect=[0, 0])

    app = FastAPI()
    app.include_router(router)

    admin_user = {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/?status=archived")

    assert resp.status_code == 200
    assert resp.json() == [{
        "project_id": "proj_archived",
        "project_name": "Archived Project",
        "status": "archived",
        "pm_user_id": "ou_pm2",
        "keeper_status": "stopped",
        "scout_count": 0,
        "pipeline_status": None,
        "today_signal_count": 0,
        "pending_signal_count": 0,
        "created_at": "2026-01-01T00:00:00Z",
    }]


# ---------------------------------------------------------------------------
# get_project_detail — PM accesses own project
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_project_detail_pm_can_access_own():
    """PM can access their own project."""
    project = _make_project(pm_user_id="ou_pm1")
    agent = _make_agent(role="keeper")
    group = _make_group()
    change = _make_change()

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([agent]),
        _scalar_result([group]),
        _scalar_result([]),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    client = TestClient(app)
    resp = client.get("/api/projects/proj1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == "proj1"
    assert len(data["scouts"]) == 1
    assert data["scouts"][0]["group_name"] == "Group 1"
    assert len(data["recent_changes"]) == 1
    assert data["recent_changes"][0]["agent_id"] == "keeper:proj1"


@pytest.mark.asyncio
async def test_get_project_detail_includes_keeper_installed_skills(tmp_path: Path):
    project = _make_project(pm_user_id="ou_pm1")
    agent = _make_agent(role="keeper")
    group = _make_group()
    change = _make_change()

    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    _write_skill(
        project_dir / "skills" / "promoted",
        "project-planner",
        version="1.0.0",
        network_access=False,
        script_body='print("keeper")\n',
        compatible_roles=["keeper"],
    )
    (project_dir / "config.yaml").write_text(
        (
            "project:\n  id: proj1\nkeeper:\n  installed_skills:\n"
            "    - name: project-planner\n"
            "      version: 1.0.0\n"
            "      source: project-local\n"
        ),
        encoding="utf-8",
    )
    group_dir = project_dir / "groups" / "gc_group1"
    group_dir.mkdir(parents=True)
    _write_skill(
        project_dir / "skills" / "promoted",
        "intent-classifier",
        version="2.1.0",
        network_access=False,
        script_body='print("scout")\n',
        compatible_roles=["scout"],
    )
    (group_dir / "config.yaml").write_text(
        (
            "group:\n  id: gc_group1\n"
            "installed_skills:\n"
            "  - name: intent-classifier\n"
            "    version: 2.1.0\n"
            "    source: project-local\n"
        ),
        encoding="utf-8",
    )
    group.config_path = "projects/proj1/groups/gc_group1/config.yaml"

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([agent]),
        _scalar_result([group]),
        _scalar_result([]),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    client = TestClient(app)
    resp = client.get("/api/projects/proj1")
    assert resp.status_code == 200
    body = resp.json()
    assert body["keeper_installed_skills"] == ["project-planner"]
    assert body["keeper_skill_assignments"] == [
        {
            "name": "project-planner",
            "version": "1.0.0",
            "source": "project-local",
            "template_name": "project-planner",
            "local_path": "agents/keeper__proj1/skills/project-planner",
            "local_state": "clean",
            "install_mode": "catalog",
            "managed_by_extensions": [],
        }
    ]
    assert body["scouts"][0]["installed_skills"] == ["intent-classifier"]
    assert body["scouts"][0]["installed_skill_assignments"] == [
        {
            "name": "intent-classifier",
            "version": "2.1.0",
            "source": "project-local",
            "template_name": "intent-classifier",
            "local_path": "agents/scout__proj1__uuid_gc_group1/skills/intent-classifier",
            "local_state": "clean",
            "install_mode": "catalog",
            "managed_by_extensions": [],
        }
    ]
    assert (project_dir / "agents" / "keeper__proj1" / "skills" / "project-planner").exists()
    assert (project_dir / "agents" / "scout__proj1__uuid_gc_group1" / "skills" / "intent-classifier").exists()


@pytest.mark.asyncio
async def test_get_project_detail_includes_enabled_extension_assignments(tmp_path: Path):
    project = _make_project(pm_user_id="ou_pm1")
    agent = _make_agent(role="keeper")
    group = _make_group()
    change = _make_change()
    keeper_assignment = _make_extension_assignment()
    scout_assignment = _make_extension_assignment(
        assignment_type="agent",
        agent_id="scout:proj1:uuid_gc_group1",
        extension_id="skill_pack.document.reader",
        version="0.9.1",
    )

    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text("project:\n  id: proj1\n", encoding="utf-8")
    group_dir = project_dir / "groups" / "gc_group1"
    group_dir.mkdir(parents=True)
    (group_dir / "config.yaml").write_text("group:\n  id: gc_group1\n", encoding="utf-8")
    group.config_path = "projects/proj1/groups/gc_group1/config.yaml"

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([agent]),
        _scalar_result([group]),
        _scalar_result([keeper_assignment, scout_assignment]),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    client = TestClient(app)
    resp = client.get("/api/projects/proj1")

    assert resp.status_code == 200
    body = resp.json()
    assert body["keeper_extension_assignments"] == [
        {
            "project_id": "proj1",
            "extension_id": "bundle.document.assistant",
            "version": "0.9.0",
            "assignment_type": "project",
            "agent_id": None,
            "enabled": True,
            "assigned_at": "2026-01-02T03:04:05Z",
            "assigned_by": "ou_pm1",
        }
    ]
    assert body["scouts"][0]["extension_assignments"] == [
        {
            "project_id": "proj1",
            "extension_id": "skill_pack.document.reader",
            "version": "0.9.1",
            "assignment_type": "agent",
            "agent_id": "scout:proj1:uuid_gc_group1",
            "enabled": True,
            "assigned_at": "2026-01-02T03:04:05Z",
            "assigned_by": "ou_pm1",
        }
    ]


@pytest.mark.asyncio
async def test_list_project_skill_catalog_applies_actor_grants_and_role_compatibility(tmp_path: Path):
    project = _make_project(pm_user_id="ou_pm1")
    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text("project:\n  id: proj1\n", encoding="utf-8")

    keeper_skill = project_dir / "skills" / "promoted" / "keeper-planner"
    (keeper_skill / "scripts").mkdir(parents=True)
    (keeper_skill / "SKILL.md").write_text(
        "---\nname: keeper-planner\nversion: 2.0.0\ndescription: planner\nskill_type: handler\n"
        "compatible_agent_roles:\n  - keeper\n---\n",
        encoding="utf-8",
    )
    (keeper_skill / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    scout_skill = project_dir / "skills" / "promoted" / "scout-only"
    (scout_skill / "scripts").mkdir(parents=True)
    (scout_skill / "SKILL.md").write_text(
        "---\nname: scout-only\nversion: 1.0.0\ndescription: scout\nskill_type: handler\n"
        "compatible_agent_roles:\n  - scout\n---\n",
        encoding="utf-8",
    )
    (scout_skill / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    admin_only_keeper_skill = project_dir / "skills" / "promoted" / "keeper-admin-only"
    (admin_only_keeper_skill / "scripts").mkdir(parents=True)
    (admin_only_keeper_skill / "SKILL.md").write_text(
        "---\nname: keeper-admin-only\nversion: 1.0.0\ndescription: admin only\nskill_type: handler\n"
        "compatible_agent_roles:\n  - keeper\n---\n",
        encoding="utf-8",
    )
    (admin_only_keeper_skill / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    session = AsyncMock()
    session.execute.return_value = _scalar_result([
        _make_platform_skill_user_grant(
            operator_user_id="ou_pm1",
            target_agent_role="keeper",
            allowed_skills=["keeper-planner"],
        )
    ])

    app = FastAPI()
    app.include_router(router)
    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=project)):
        client = TestClient(app)
        resp = client.get(
            "/api/projects/proj1/skills/catalog",
            params={"actor_role": "pm", "target_agent_role": "keeper"},
        )
        spoof_resp = client.get(
            "/api/projects/proj1/skills/catalog",
            params={"actor_role": "admin", "target_agent_role": "keeper"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["actor_role"] == "pm"
    assert body["total"] == 1
    assert body["items"][0]["skill_name"] == "keeper-planner"
    assert body["items"][0]["source"] == "project-local"

    assert spoof_resp.status_code == 200
    spoof_body = spoof_resp.json()
    assert spoof_body["actor_role"] == "pm"
    assert [item["skill_name"] for item in spoof_body["items"]] == ["keeper-planner"]


def test_project_skill_catalog_uses_defaults_when_config_missing(tmp_path: Path):
    project_dir = tmp_path / "proj1"
    keeper_skill = project_dir / "skills" / "promoted" / "keeper-planner"
    (keeper_skill / "scripts").mkdir(parents=True)
    (keeper_skill / "SKILL.md").write_text(
        "---\nname: keeper-planner\nversion: 1.0.0\ndescription: keeper\nskill_type: handler\n"
        "compatible_agent_roles:\n  - keeper\n---\n",
        encoding="utf-8",
    )
    (keeper_skill / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    session = AsyncMock()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/skills/catalog", params={"target_agent_role": "keeper"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["actor_role"] == "admin"
    assert body["total"] == 1
    assert body["items"][0]["skill_name"] == "keeper-planner"


def test_get_project_skill_policy_returns_resolved_matrix(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "skill_policy": {
                    "install_grants": {
                        "pm": {
                            "keeper": {
                                "allow_any": False,
                                "allow_override": False,
                                "allowed_skills": ["keeper-planner"],
                            }
                        }
                    }
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session = AsyncMock()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/skill-policy")

    assert resp.status_code == 200
    body = resp.json()
    assert body["install_grants"]["pm"]["keeper"] == {
        "allow_any": False,
        "allow_override": False,
        "allowed_skills": ["keeper-planner"],
    }
    assert body["install_grants"]["admin"]["keeper"]["allow_override"] is True
    assert body["install_grants"]["admin"]["scout"]["allow_any"] is True


def test_get_project_skill_policy_uses_defaults_when_config_missing(tmp_path: Path):
    session = AsyncMock()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/skill-policy")

    assert resp.status_code == 200
    body = resp.json()
    assert body["install_grants"]["pm"]["keeper"] == {
        "allow_any": False,
        "allow_override": False,
        "allowed_skills": [],
    }
    assert body["install_grants"]["admin"]["keeper"]["allow_any"] is True


def test_get_project_skill_policy_requires_admin(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": "proj1", "name": "Project 1"}}, sort_keys=False),
        encoding="utf-8",
    )

    session = AsyncMock()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/skill-policy")

    assert resp.status_code == 403


def test_update_project_skill_policy_requires_admin(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {"project": {"id": "proj1", "name": "Project 1"}},
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.execute.return_value = _scalar_result([])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.put("/api/projects/proj1/skill-policy", json=_full_skill_policy_payload())

    assert resp.status_code == 403
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


def test_update_project_skill_policy_writes_config_and_audits(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": "proj1", "name": "Project 1"}}, sort_keys=False),
        encoding="utf-8",
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.execute.return_value = _scalar_result([])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.put("/api/projects/proj1/skill-policy", json=_full_skill_policy_payload())

    assert resp.status_code == 200
    body = resp.json()
    assert body["install_grants"]["pm"]["keeper"]["allowed_skills"] == ["keeper-planner"]

    saved = yaml.safe_load((project_dir / "config.yaml").read_text(encoding="utf-8"))
    assert saved["skill_policy"]["install_grants"]["pm"]["keeper"] == {
        "allow_any": False,
        "allow_override": False,
        "allowed_skills": ["keeper-planner"],
    }
    session.commit.assert_awaited_once()
    session.add.assert_called_once()
    audit_row = session.add.call_args[0][0]
    assert audit_row.agent_id == "gateway:project-skills"
    assert audit_row.triggered_by == "admin"
    assert audit_row.status == "approved"


def test_install_project_skill_installs_keeper_assignment(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": "proj1", "name": "Project 1"}}, sort_keys=False),
        encoding="utf-8",
    )
    _write_skill(
        project_dir / "skills" / "promoted",
        "project-planner",
        version="2.1.0",
        network_access=False,
        script_body="print('ok')\n",
        compatible_roles=["keeper"],
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.execute.return_value = _scalar_result([])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
            client = TestClient(app)
            resp = client.post(
                "/api/projects/proj1/skills/install",
                json={
                    "target_agent_role": "keeper",
                    "skill_name": "project-planner",
                    "source": "project-local",
                    "install_mode": "override",
                    "override_reason": "Bootstrap Keeper local working copy",
                },
            )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "installed"
    assert body["target_agent_id"] == "keeper:proj1"
    assert body["template_name"] == "project-planner"
    assert body["version"] == "2.1.0"
    assert body["source"] == "project-local"
    assert body["local_state"] == "clean"
    assert body["local_path"].startswith("agents/keeper__proj1/skills/project-planner")
    assert (project_dir / body["local_path"]).exists()
    saved = yaml.safe_load((project_dir / "config.yaml").read_text(encoding="utf-8"))
    assert saved["keeper"]["installed_skills"][0]["name"] == "project-planner"
    assert saved["keeper"]["installed_skills"][0]["template_name"] == "project-planner"
    assert saved["keeper"]["installed_skills"][0]["version"] == "2.1.0"
    assert saved["keeper"]["installed_skills"][0]["source"] == "project-local"
    assert saved["keeper"]["installed_skills"][0]["install_mode"] == "override"
    assert saved["keeper"]["installed_skills"][0]["local_path"] == body["local_path"]
    session.commit.assert_awaited_once()
    audit_row = session.add.call_args[0][0]
    assert audit_row.status == "applied"
    assert audit_row.triggered_by == "admin"


def test_pm_installs_keeper_skill_when_admin_user_grant_allows_access(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": "proj1", "name": "Project 1"}}, sort_keys=False),
        encoding="utf-8",
    )
    _write_skill(
        project_dir / "skills" / "promoted",
        "project-planner",
        version="2.1.0",
        network_access=False,
        script_body="print('ok')\n",
        compatible_roles=["keeper"],
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.execute.return_value = _scalar_result([
        _make_platform_skill_user_grant(
            operator_user_id="ou_pm1",
            target_agent_role="keeper",
            allowed_skills=["project-planner"],
        )
    ])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="ou_pm1")),
    ):
        with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
            client = TestClient(app)
            resp = client.post(
                "/api/projects/proj1/skills/install",
                json={
                    "target_agent_role": "keeper",
                    "skill_name": "project-planner",
                    "source": "project-local",
                },
            )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "installed"
    saved = yaml.safe_load((project_dir / "config.yaml").read_text(encoding="utf-8"))
    assert saved["keeper"]["installed_skills"][0]["name"] == "project-planner"
    assert saved["keeper"]["installed_skills"][0]["install_mode"] == "catalog"
    audit_row = session.add.call_args[0][0]
    assert audit_row.status == "applied"
    assert audit_row.triggered_by == "pm"


def test_install_project_skill_installs_scout_assignment(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    group_dir = project_dir / "groups" / "oc_grp1"
    group_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "skill_policy": {
                    "install_grants": {
                        "pm": {
                            "scout": {
                                "allow_any": False,
                                "allow_override": False,
                                "allowed_skills": ["intent-classifier"],
                            }
                        }
                    }
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": "oc_grp1", "name": "Group 1", "type": "client"},
                "scout": {"role": "assistant"},
                "installed_skills": [],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _write_skill(
        project_dir / "skills" / "promoted",
        "intent-classifier",
        version="1.3.0",
        network_access=False,
        script_body="print('ok')\n",
        compatible_roles=["scout"],
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="ou_pm1")),
    ):
        with patch.object(
            projects_api,
            "_get_agent_for_project",
            AsyncMock(return_value=_make_agent(id="scout:proj1:oc_grp1", role="scout", group_id="oc_grp1")),
        ):
            with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
                client = TestClient(app)
                resp = client.post(
                    "/api/projects/proj1/skills/install",
                    json={
                        "target_agent_id": "scout:proj1:oc_grp1",
                        "skill_name": "intent-classifier",
                        "source": "project-local",
                        "install_mode": "override",
                        "override_reason": "Admin compatibility lane coverage",
                    },
                )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "installed"
    assert body["target_agent_id"] == "scout:proj1:oc_grp1"
    assert body["group_id"] == "oc_grp1"
    assert body["template_name"] == "intent-classifier"
    assert body["local_state"] == "clean"
    assert body["local_path"].startswith("agents/scout__proj1__oc_grp1/skills/intent-classifier")
    assert (project_dir / body["local_path"]).exists()
    saved = yaml.safe_load((group_dir / "config.yaml").read_text(encoding="utf-8"))
    assert saved["installed_skills"][0]["name"] == "intent-classifier"
    assert saved["installed_skills"][0]["template_name"] == "intent-classifier"
    assert saved["installed_skills"][0]["version"] == "1.3.0"
    assert saved["installed_skills"][0]["source"] == "project-local"
    assert saved["installed_skills"][0]["local_path"] == body["local_path"]


def test_pm_direct_skill_install_route_requires_extension_flow(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    group_dir = project_dir / "groups" / "oc_grp1"
    group_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "skill_policy": {
                    "install_grants": {
                        "pm": {
                            "scout": {
                                "allow_any": False,
                                "allow_override": False,
                                "allowed_skills": ["allowed-skill"],
                            }
                        }
                    }
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": "oc_grp1", "name": "Group 1", "type": "client"},
                "scout": {"role": "assistant"},
                "installed_skills": [],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _write_skill(
        project_dir / "skills" / "promoted",
        "blocked-skill",
        version="1.0.0",
        network_access=False,
        script_body="print('ok')\n",
        compatible_roles=["scout"],
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.execute.return_value = _scalar_result([])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="ou_pm1")),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/skills/install",
            json={
                "target_agent_role": "scout",
                "group_id": "oc_grp1",
                "skill_name": "blocked-skill",
                "source": "project-local",
            },
    )

    assert resp.status_code == 403
    assert "may not assign skill 'blocked-skill' to scout" in resp.json()["detail"]


def test_upgrade_project_skill_upgrades_keeper_assignment(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "skill_policy": {
                    "install_grants": {
                        "pm": {
                            "keeper": {
                                "allow_any": False,
                                "allow_override": False,
                                "allowed_skills": ["project-planner"],
                            }
                        }
                    }
                },
                "keeper": {"installed_skills": [{"name": "project-planner", "version": "1.0.0"}]},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _write_skill(
        project_dir / "skills" / "promoted",
        "project-planner",
        version="2.0.0",
        network_access=False,
        script_body="print('ok')\n",
        compatible_roles=["keeper"],
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="ou_pm1")),
    ):
        with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
            client = TestClient(app)
            resp = client.post(
                "/api/projects/proj1/skills/upgrade",
                json={
                    "target_agent_role": "keeper",
                    "skill_name": "project-planner",
                    "target_version": "2.0.0",
                    "install_mode": "override",
                    "override_reason": "Admin compatibility lane coverage",
                },
            )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "upgraded"
    assert body["previous_version"] == "1.0.0"
    assert body["version"] == "2.0.0"
    assert body["local_state"] == "clean"
    saved = yaml.safe_load((project_dir / "config.yaml").read_text(encoding="utf-8"))
    assert saved["keeper"]["installed_skills"][0]["version"] == "2.0.0"
    assert saved["keeper"]["installed_skills"][0]["template_name"] == "project-planner"
    assert saved["keeper"]["installed_skills"][0]["local_path"] == body["local_path"]
    session.commit.assert_awaited_once()
    audit_row = session.add.call_args[0][0]
    assert audit_row.status == "applied"


def test_pm_direct_skill_upgrade_route_requires_extension_flow(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "keeper": {"installed_skills": [{"name": "project-planner", "version": "1.0.0"}]},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.execute.return_value = _scalar_result([])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="ou_pm1")),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/skills/upgrade",
            json={
                "target_agent_role": "keeper",
                "skill_name": "project-planner",
                "target_version": "2.0.0",
            },
    )

    assert resp.status_code == 403
    assert "may not assign skill 'project-planner' to keeper" in resp.json()["detail"]


def test_upgrade_project_skill_upgrades_scout_assignment(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    group_dir = project_dir / "groups" / "oc_grp1"
    group_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "skill_policy": {
                    "install_grants": {
                        "pm": {
                            "scout": {
                                "allow_any": False,
                                "allow_override": False,
                                "allowed_skills": ["intent-classifier"],
                            }
                        }
                    }
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": "oc_grp1", "name": "Group 1", "type": "client"},
                "scout": {"role": "assistant"},
                "installed_skills": [{"name": "intent-classifier", "version": "1.0.0", "source": "project-local"}],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _write_skill(
        project_dir / "skills" / "promoted",
        "intent-classifier",
        version="1.2.0",
        network_access=False,
        script_body="print('ok')\n",
        compatible_roles=["scout"],
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="ou_pm1")),
    ):
        with patch.object(
            projects_api,
            "_get_agent_for_project",
            AsyncMock(return_value=_make_agent(id="scout:proj1:oc_grp1", role="scout", group_id="oc_grp1")),
        ):
            with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
                client = TestClient(app)
                resp = client.post(
                    "/api/projects/proj1/skills/upgrade",
                    json={
                        "target_agent_id": "scout:proj1:oc_grp1",
                        "skill_name": "intent-classifier",
                        "target_version": "1.2.0",
                        "install_mode": "override",
                        "override_reason": "Admin compatibility lane coverage",
                    },
                )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "upgraded"
    assert body["version"] == "1.2.0"
    assert body["target_agent_id"] == "scout:proj1:oc_grp1"
    saved = yaml.safe_load((group_dir / "config.yaml").read_text(encoding="utf-8"))
    assert saved["installed_skills"][0]["version"] == "1.2.0"
    assert saved["installed_skills"][0]["template_name"] == "intent-classifier"
    assert saved["installed_skills"][0]["local_path"] == body["local_path"]


def test_remove_project_skill_removes_keeper_assignment(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    project_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "keeper": {
                    "installed_skills": [
                        {"name": "project-planner", "version": "2.0.0"},
                        {"name": "release-checklist", "version": "1.1.0"},
                    ]
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    materialized_dir = project_dir / "agents" / "keeper__proj1" / "skills" / "project-planner"
    materialized_dir.mkdir(parents=True)
    (materialized_dir / "SKILL.md").write_text("---\nname: project-planner\nversion: 2.0.0\n---\n", encoding="utf-8")

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
            client = TestClient(app)
            resp = client.post(
                "/api/projects/proj1/skills/remove",
                json={
                    "target_agent_role": "keeper",
                    "skill_name": "project-planner",
                    "install_mode": "override",
                    "override_reason": "Remove Keeper override copy",
                },
            )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "removed"
    assert body["target_agent_id"] == "keeper:proj1"
    assert body["version"] == "2.0.0"
    saved = yaml.safe_load((project_dir / "config.yaml").read_text(encoding="utf-8"))
    assert saved["keeper"]["installed_skills"] == [{"name": "release-checklist", "version": "1.1.0"}]
    assert not materialized_dir.exists()
    audit_row = session.add.call_args[0][0]
    assert audit_row.status == "applied"


def test_pm_direct_skill_remove_route_requires_extension_flow(tmp_path: Path):
    import yaml

    project_dir = tmp_path / "proj1"
    group_dir = project_dir / "groups" / "oc_grp1"
    group_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": "proj1", "name": "Project 1"}}, sort_keys=False),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": "oc_grp1", "name": "Group 1", "type": "client"},
                "scout": {"role": "assistant"},
                "installed_skills": [],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.execute.return_value = _scalar_result([])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="ou_pm1")),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj1/skills/remove",
            json={
                "target_agent_role": "scout",
                "group_id": "oc_grp1",
                "skill_name": "blocked-skill",
            },
    )

    assert resp.status_code == 403
    assert "may not assign skill 'blocked-skill' to scout" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_get_project_detail_accepts_validator_triggered_changes():
    """Project detail serializes validator-authored audit rows."""
    project = _make_project(pm_user_id="ou_pm1")
    agent = _make_agent(role="keeper")
    group = _make_group()
    change = _make_change(triggered_by="validator", status="rejected", change_type="manual")

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([agent]),
        _scalar_result([group]),
        _scalar_result([]),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    client = TestClient(app)
    resp = client.get("/api/projects/proj1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["recent_changes"][0]["triggered_by"] == "validator"


@pytest.mark.asyncio
async def test_get_project_detail_accepts_admin_triggered_changes():
    """Project detail serializes admin-authored audit rows."""
    project = _make_project(pm_user_id="ou_pm1")
    agent = _make_agent(role="keeper")
    group = _make_group()
    change = _make_change(triggered_by="admin", status="applied", change_type="manual")

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([agent]),
        _scalar_result([group]),
        _scalar_result([]),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    client = TestClient(app)
    resp = client.get("/api/projects/proj1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["recent_changes"][0]["triggered_by"] == "admin"


@pytest.mark.asyncio
async def test_get_project_detail_accepts_suppressed_change_status():
    """Project detail serializes suppressed audit rows."""
    project = _make_project(pm_user_id="ou_pm1")
    agent = _make_agent(role="keeper")
    group = _make_group()
    change = _make_change(triggered_by="keeper", status="suppressed", change_type="manual")

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([agent]),
        _scalar_result([group]),
        _scalar_result([]),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE

    client = TestClient(app)
    resp = client.get("/api/projects/proj1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["recent_changes"][0]["status"] == "suppressed"


# ---------------------------------------------------------------------------
# get_project_metrics — with actual data
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_project_metrics_with_data():
    """Metrics endpoint aggregates values by date from AgentMetric records."""
    project = _make_project()

    metric1 = MagicMock()
    metric1.agent_id = "keeper:proj1"
    metric1.metric_type = "signal_count"
    metric1.created_at = datetime(2026, 3, 20, 10, 0, 0)
    metric1.value = 3  # numeric value

    metric2 = MagicMock()
    metric2.agent_id = "keeper:proj1"
    metric2.metric_type = "signal_count"
    metric2.created_at = datetime(2026, 3, 20, 15, 0, 0)  # same date, different time
    metric2.value = {"count": 2}  # JSONB dict value

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),  # project lookup
        _row_result([("keeper:proj1",)]),  # agent_ids
        _scalar_result([metric1, metric2]),  # metrics
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/metrics?metric_name=signal_count&days=7")
    assert resp.status_code == 200
    data = resp.json()
    assert data["metric_name"] == "signal_count"
    assert len(data["data_points"]) == 1  # both on same date → aggregated
    assert data["data_points"][0]["date"] == "2026-03-20"
    assert data["data_points"][0]["value"] == 5  # 3 + 2
    assert data["total"] == 5


@pytest.mark.asyncio
async def test_get_project_metrics_rejects_legacy_negative_count_alias():
    """Legacy negative_count requests now fail loudly with a migration hint."""
    project = _make_project()

    metric = MagicMock()
    metric.agent_id = "keeper:proj1"
    metric.metric_type = "signal_count"
    metric.created_at = datetime(2026, 3, 20, 10, 0, 0)
    metric.value = {"count": 3}

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _row_result([("keeper:proj1",)]),
        _scalar_result([metric]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/metrics?metric_name=negative_count&days=7")

    assert resp.status_code == 400
    assert "signal_count" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# get_project_changes — type filter
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_project_changes_type_filter_applied():
    """change_type query param is forwarded to the DB query."""
    project = _make_project()
    change = _make_change(change_type="skill_install")

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_single(1),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/changes?change_type=skill_install")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_count"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["change_type"] == "skill_install"


@pytest.mark.asyncio
async def test_get_project_changes_accepts_validator_triggered_rows():
    """Changes endpoint serializes validator-authored audit rows."""
    project = _make_project()
    change = _make_change(triggered_by="validator", status="rejected", change_type="manual")

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_single(1),
        _scalar_result([change]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/changes")
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"][0]["triggered_by"] == "validator"


# ---------------------------------------------------------------------------
# get_project_signals — status filter
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_project_signals_only_pending_returned():
    """Filtering by status=pending only returns unprocessed signal."""
    project = _make_project()
    pending_fb = _make_signal(id=1, processed=False)
    _make_signal(id=2, processed=True)

    session = AsyncMock()
    # Only pending_fb is returned when filtering (DB handles the filter)
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([pending_fb]),
    ]

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/signals?status=pending")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["status"] == "pending"


@pytest.mark.asyncio
async def test_get_project_detail_includes_stopped_keeper():
    """Keeper status is 'stopped' when no keeper agent exists."""
    project = _make_project()

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([project]),  # list projects
        _scalar_result([]),  # keeper → none
    ]
    session.scalar = AsyncMock(side_effect=[0, 0])

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/projects/")
    assert resp.status_code == 200
    assert resp.json()[0]["keeper_status"] == "stopped"


def test_create_keeper_pairing_code_returns_active_code():
    session = AsyncMock()
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    code_row = MagicMock()
    code_row.code = "ABC123DEF456"
    code_row.expires_at = datetime(2026, 4, 1, 12, 0, 0)

    with (
        patch.object(
            projects_api,
            "_get_project_for_user",
            AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
        ),
        patch.object(projects_api, "create_keeper_pairing_code", AsyncMock(return_value=code_row)),
    ):
        client = TestClient(app)
        resp = client.post("/api/projects/proj1/keeper-pairing-code")

    assert resp.status_code == 201
    body = resp.json()
    assert body["code"] == "ABC123DEF456"
    assert body["project_id"] == "proj1"
    assert body["status"] == "active"


def test_get_project_ai_settings_returns_platform_profiles(tmp_path):
    import yaml

    project_dir = tmp_path / "proj1"
    project_dir.mkdir()
    (project_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": "proj1", "name": "Project 1"}}, sort_keys=False),
        encoding="utf-8",
    )

    session = AsyncMock()
    session.get = AsyncMock(return_value=None)
    session.execute.return_value = _scalar_result([])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/ai-settings")

    assert resp.status_code == 200
    data = resp.json()
    assert data["settings"]["default_profile"] == "balanced"
    assert "premium" in data["available_profiles"]


def test_get_project_ai_settings_uses_defaults_when_config_missing(tmp_path):
    session = AsyncMock()
    session.get = AsyncMock(return_value=None)
    session.execute.return_value = _scalar_result([])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/ai-settings")

    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == "proj1"
    assert data["settings"]["default_profile"] == "balanced"
    assert all(value is None for value in data["settings"]["role_overrides"].values())


def test_update_project_ai_settings_writes_canonical_llm_block(tmp_path):
    import yaml

    project_dir = tmp_path / "proj1"
    project_dir.mkdir()
    (project_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": "proj1", "name": "Project 1"}}, sort_keys=False),
        encoding="utf-8",
    )

    session = AsyncMock()
    session.get = AsyncMock(return_value=None)
    session.execute.return_value = _scalar_result([])
    session.add = MagicMock()
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.put(
            "/api/projects/proj1/ai-settings",
            json={
                "default_profile": "premium",
                "allowed_profiles": ["economy", "premium"],
                "role_overrides": {"keeper": {"profile": "premium"}},
            },
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["settings"]["default_profile"] == "premium"
    saved = yaml.safe_load((project_dir / "config.yaml").read_text(encoding="utf-8"))
    assert saved["llm"]["default_profile"] == "premium"
    assert saved["llm"]["role_overrides"]["keeper"]["profile"] == "premium"


def test_get_effective_agent_ai_settings_returns_group_override_source(tmp_path):
    import yaml

    project_dir = tmp_path / "proj1"
    group_dir = project_dir / "groups" / "oc_group_1"
    group_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "llm": {
                    "default_profile": "balanced",
                    "allowed_profiles": ["economy", "balanced", "premium"],
                    "role_overrides": {"scout": {"profile": "economy"}},
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": "oc_group_1", "name": "Group 1", "type": "client"},
                "scout": {
                    "role": "assistant",
                    "llm": {"profile": "premium"},
                },
                "installed_skills": [],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    agent = _make_agent(id="scout:proj1:uuid_group_1", role="scout", project_id="proj1")
    agent.group_id = "oc_group_1"

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([agent]),
        _scalar_result([]),
    ]
    session.get = AsyncMock(side_effect=[None, None])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/agents/scout%3Aproj1%3Auuid_group_1/ai-settings/effective")

    assert resp.status_code == 200
    data = resp.json()
    assert data["effective_profile"] == "premium"
    assert data["effective_source"] == "group_scout_override"
    assert data["llm_config"]["model"] == "claude-sonnet-4-6"


def test_get_project_effective_ai_settings_summary_groups_scouts(tmp_path):
    import yaml

    project_dir = tmp_path / "proj1"
    group_dir = project_dir / "groups" / "oc_group_1"
    group_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "proj1", "name": "Project 1"},
                "llm": {
                    "default_profile": "balanced",
                    "allowed_profiles": ["economy", "balanced", "premium"],
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": "oc_group_1", "name": "Group 1", "type": "client"},
                "scout": {
                    "role": "assistant",
                    "llm": {"profile": "premium"},
                },
                "installed_skills": [],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    keeper = _make_agent(id="keeper:proj1", role="keeper", project_id="proj1")
    default_scout = _make_agent(id="scout:proj1:default", role="scout", project_id="proj1")
    override_scout = _make_agent(
        id="scout:proj1:override",
        role="scout",
        project_id="proj1",
        group_id="oc_group_1",
    )

    session = AsyncMock()
    session.get = AsyncMock(return_value=None)
    session.execute.side_effect = [
        _scalar_result([]),
        _scalar_result([]),
        _scalar_result([keeper, default_scout, override_scout]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/agents/ai-settings/effective-summary")

    assert resp.status_code == 200
    data = resp.json()
    assert data["keeper"]["effective_profile"] == "balanced"
    assert data["scout_total"] == 2
    assert sorted(group["count"] for group in data["scout_groups"]) == [1, 1]
    assert {group["effective_source"] for group in data["scout_groups"]} == {
        "group_scout_override",
        "project_default",
    }
    assert [item["agent_id"] for item in data["scout_exceptions"]] == ["scout:proj1:override"]


def test_get_project_effective_ai_settings_summary_uses_defaults_when_config_missing(tmp_path):
    keeper = _make_agent(id="keeper:proj1", role="keeper", project_id="proj1")

    session = AsyncMock()
    session.get = AsyncMock(return_value=None)
    session.execute.side_effect = [
        _scalar_result([]),
        _scalar_result([]),
        _scalar_result([keeper]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "pm_bob", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_workspace] = lambda: tmp_path

    with patch.object(
        projects_api,
        "_get_project_for_user",
        AsyncMock(return_value=_make_project(id="proj1", pm_user_id="pm_bob")),
    ):
        client = TestClient(app)
        resp = client.get("/api/projects/proj1/agents/ai-settings/effective-summary")

    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == "proj1"
    assert data["keeper"]["effective_profile"] == "balanced"
    assert data["scout_total"] == 0


# ---------------------------------------------------------------------------
# Mock helpers
# ---------------------------------------------------------------------------


def _scalar_result(items: list):
    """Mock execute() result that returns items via scalars().all()."""
    result = MagicMock()
    scalars = MagicMock()
    scalars.all.return_value = items
    scalars.first.return_value = items[0] if items else None
    result.scalars.return_value = scalars
    return result


def _scalar_single(value):
    """Mock execute() result for scalar() single-value queries."""
    result = MagicMock()
    result.scalar.return_value = value
    return result


def _row_result(rows: list):
    """Mock execute() result that returns rows via .all()."""
    result = MagicMock()
    result.all.return_value = rows
    return result


def _async_gen(session):
    """Return a FastAPI dependency that yields the given session mock."""

    async def dep():
        yield session

    return dep
