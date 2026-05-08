"""Tests for sandbox dev-task API skeleton."""

from __future__ import annotations

import asyncio
import base64
import subprocess
import sys
import tarfile
from datetime import datetime
from io import BytesIO
from pathlib import Path
from time import sleep
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from hive.container.dev_task_backends import BackendArtifact, BackendStatus, DevTaskSpec
from hive.container.dev_task_workspace import DevTaskWorkspaceManager
from hive.container.sandbox_api import WorkspaceApplyRelayConfig, _apply_patch_via_workspace_relay, create_app
from hive.db.queries import CapabilityBundleAssignmentRecord, ExtensionAssignmentRecord
from hive.sandbox.types import ArtifactRef, CommandSpec, RuntimeEvent, SandboxTask
from tests.sandbox_harness import real_sandbox_harness


def _async_context_session(session: AsyncMock):
    scalar_result = MagicMock()
    scalar_result.first.return_value = None
    execute_result = MagicMock()
    execute_result.scalars.return_value = scalar_result
    session.execute = AsyncMock(return_value=execute_result)
    session.add = MagicMock()

    async def _factory():
        return session

    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    return MagicMock(return_value=session)


def _task_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", "task_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.requested_by = overrides.get("requested_by", "pm_user")
    row.requested_via_agent_id = overrides.get("requested_via_agent_id", "keeper:proj_1")
    row.backend = overrides.get("backend", "codex")
    row.task_type = overrides.get("task_type", "modify_skill")
    row.status = overrides.get("status", "queued")
    row.network_mode = overrides.get("network_mode", "disabled")
    row.recipe_id = overrides.get("recipe_id")
    row.execution_profile_id = overrides.get("execution_profile_id")
    row.workspace_path = overrides.get("workspace_path")
    row.target_paths = overrides.get("target_paths", ["server/skills/demo"])
    row.prompt = overrides.get("prompt", "Update the skill.")
    row.acceptance_criteria = overrides.get("acceptance_criteria", ["Tests pass"])
    row.execution_intent = overrides.get("execution_intent", {})
    row.result_summary = overrides.get("result_summary")
    row.patch_manifest = overrides.get("patch_manifest")
    row.test_summary = overrides.get("test_summary")
    row.created_at = overrides.get("created_at", datetime(2026, 4, 2, 10, 0, 0))
    row.started_at = overrides.get("started_at")
    row.finished_at = overrides.get("finished_at")
    return row


def _event_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", 1)
    row.event_type = overrides.get("event_type", "created")
    row.payload = overrides.get("payload", {"status": "queued"})
    row.created_at = overrides.get("created_at", datetime(2026, 4, 2, 10, 0, 1))
    return row


def _client(
    session: AsyncMock,
    task_runtime: AsyncMock | None = None,
    *,
    sandbox_coding_backend: str = "codex_cli",
) -> TestClient:
    runtime = task_runtime
    if runtime is None:
        runtime = AsyncMock()
        runtime.start_task = AsyncMock(
            return_value=BackendStatus(task_id="task_1", backend="codex", state="running", summary="Codex started.")
        )
        runtime.poll_task = AsyncMock(return_value=None)
        runtime.collect_artifacts = AsyncMock(return_value=[])
        runtime.cancel_task = AsyncMock()
        runtime.list_artifacts = AsyncMock(return_value=[])
        runtime.read_artifact = AsyncMock(return_value=b"")
        runtime.list_runtime_events = AsyncMock(return_value=[])
    return TestClient(
        create_app(
            session_factory=_async_context_session(session),
            task_runtime=runtime,
            sandbox_coding_backend=sandbox_coding_backend,
        )
    )


def _workspace_fixture(tmp_path: Path) -> Path:
    workspace = tmp_path / "repo"
    workspace.mkdir()
    (workspace / "docs").mkdir()
    (workspace / "docs" / "guide.md").write_text(
        "alpha\nbeta\ngamma\n",
        encoding="utf-8",
    )
    (workspace / "docs" / "notes.txt").write_text(
        "needle one\nneedle two\n",
        encoding="utf-8",
    )
    return workspace


def _workspace_archive_b64(workspace: Path) -> str:
    archive_buffer = BytesIO()
    with tarfile.open(fileobj=archive_buffer, mode="w:gz") as archive:
        archive.add(workspace, arcname=".")
    return base64.b64encode(archive_buffer.getvalue()).decode("ascii")


def test_post_dev_task_creates_task_and_event():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row()
    event = _event_row()
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="running", summary="Codex started.")
    )
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)) as create_task,
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(
                side_effect=[
                    event,
                    _event_row(id=2, event_type="running", payload={"status": "running"}),
                ]
            ),
        ) as create_event,
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "modify_skill",
                "network_mode": "disabled",
                "target_paths": ["server/skills/demo"],
                "prompt": "Update the skill.",
                "acceptance_criteria": ["Tests pass"],
            },
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["id"] == "task_1"
    assert body["status"] == "running"
    assert body["workspace_path"] == "/sandbox/tasks/task_1/repo"
    assert body["latest_event"]["event_type"] == "running"
    create_task.assert_awaited_once()
    assert create_event.await_count == 2
    task_runtime.start_task.assert_awaited_once()
    task_spec = task_runtime.start_task.await_args.args[0]
    assert task_spec.timeout_seconds is None
    assert session.commit.await_count == 2


def test_post_dev_task_passes_runtime_budget_from_execution_intent():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(execution_intent={"runtime_budget_seconds": 7200})
    event = _event_row()
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="running", summary="Codex started.")
    )
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)),
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(
                side_effect=[
                    event,
                    _event_row(id=2, event_type="running", payload={"status": "running"}),
                ]
            ),
        ),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "build_presentation",
                "network_mode": "disabled",
                "target_paths": ["deliverables/launch-review.pptx"],
                "prompt": "Generate the launch-review deck from provided source notes.",
                "acceptance_criteria": ["Deck is generated"],
                "execution_intent": {
                    "requires_artifact_generation": True,
                    "runtime_budget_seconds": 7200,
                },
            },
        )

    assert resp.status_code == 201
    task_spec = task_runtime.start_task.await_args.args[0]
    assert task_spec.timeout_seconds == 7200


def test_post_dev_task_normalizes_phase_plan_contract():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        execution_intent={
            "runtime_budget_seconds": 3600,
            "phase_plan": [{"phase": "plan", "phase_label": "Plan", "progress_percent": 10}],
        }
    )
    event = _event_row()
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="running", summary="Codex started.")
    )
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)) as create_task,
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(
                side_effect=[
                    event,
                    _event_row(id=2, event_type="running", payload={"status": "running"}),
                ]
            ),
        ),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "build_presentation",
                "network_mode": "disabled",
                "target_paths": ["deliverables/launch-review.pptx"],
                "prompt": "Generate the launch-review deck from provided source notes.",
                "execution_intent": {
                    "runtime_budget_seconds": 3600,
                    "phase_plan": [
                        {
                            "phase": "plan",
                            "phase_label": "Plan structure",
                            "progress_percent": 12.0,
                            "summary": "Confirm outline.",
                            "ignored": "drop me",
                        },
                        {"phase": "", "phase_label": "Invalid", "progress_percent": 50},
                        {"phase": "handoff", "label": "Package review", "progress_percent": 100},
                    ],
                },
            },
        )

    assert resp.status_code == 201
    expected_phase_plan = [
        {
            "phase": "plan",
            "phase_label": "Plan structure",
            "progress_percent": 12,
            "summary": "Confirm outline.",
        },
        {"phase": "handoff", "phase_label": "Package review", "progress_percent": 100},
    ]
    assert create_task.await_args.kwargs["execution_intent"]["phase_plan"] == expected_phase_plan
    task_spec = task_runtime.start_task.await_args.args[0]
    assert task_spec.execution_intent["phase_plan"] == expected_phase_plan


def test_post_dev_task_blocks_declared_research_without_source_or_research_capability():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        task_type="build_presentation",
        target_paths=["presentations/openclaw_research.pptx"],
        execution_intent={"requires_research": True, "artifact_kind": "presentation"},
    )
    event = _event_row()
    failed_event = _event_row(
        id=2,
        event_type="failed",
        payload={
            "status": "failed",
            "preflight_decision": "needs_input",
            "preflight_reason": "missing_research_source",
        },
    )
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()

    with (
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)),
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(side_effect=[event, failed_event]),
        ) as create_event,
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "build_presentation",
                "network_mode": "disabled",
                "recipe_id": "recipe.presentation_authoring",
                "target_paths": ["presentations/openclaw_research.pptx"],
                "prompt": "Research OpenClaw thoroughly and create a PowerPoint.",
                "execution_intent": {
                    "requires_research": True,
                    "requires_artifact_generation": True,
                    "artifact_kind": "presentation",
                },
            },
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "failed"
    assert body["result_summary"].startswith("This Work Run needs research")
    assert body["execution_intent"]["requires_research"] is True
    assert body["latest_event"]["payload"]["preflight_reason"] == "missing_research_source"
    task_runtime.start_task.assert_not_called()
    assert create_event.await_count == 2
    assert session.commit.await_count == 1


def test_post_dev_task_normalizes_governed_research_policy_for_allowlisted_domains():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        task_type="build_presentation",
        target_paths=["presentations/openclaw_research.pptx"],
        execution_intent={"requires_research": True, "artifact_kind": "presentation"},
    )
    event = _event_row()
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="running", summary="Codex started.")
    )
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.load_allowlisted_domains", return_value=("openclaw.ai", "docs.openclaw.ai")),
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)) as create_task,
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(
                side_effect=[
                    event,
                    _event_row(id=2, event_type="running", payload={"status": "running"}),
                ]
            ),
        ),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "build_presentation",
                "network_mode": "allowlisted",
                "recipe_id": "recipe.presentation_authoring",
                "target_paths": ["presentations/openclaw_research.pptx"],
                "prompt": "Research OpenClaw thoroughly and create a PowerPoint.",
                "execution_intent": {
                    "requires_research": True,
                    "requires_fresh_external_data": True,
                    "allowed_research_domains": ["https://docs.openclaw.ai/reference"],
                },
            },
        )

    assert resp.status_code == 201
    research_policy = create_task.await_args.kwargs["execution_intent"]["research_policy"]
    assert research_policy == {
        "source_material_available": False,
        "fresh_external_data_required": True,
        "mode": "governed_web_research",
        "allowed_domains": ["docs.openclaw.ai"],
        "citation_required": True,
    }
    task_spec = task_runtime.start_task.await_args.args[0]
    assert task_spec.execution_intent["research_policy"] == research_policy


def test_post_dev_task_blocks_research_domains_outside_platform_allowlist():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        task_type="build_presentation",
        target_paths=["presentations/openclaw_research.pptx"],
        execution_intent={"requires_research": True, "artifact_kind": "presentation"},
    )
    event = _event_row()
    failed_event = _event_row(
        id=2,
        event_type="failed",
        payload={
            "status": "failed",
            "preflight_decision": "needs_input",
            "preflight_reason": "research_domains_not_allowlisted",
        },
    )
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()

    with (
        patch("hive.container.sandbox_api.load_allowlisted_domains", return_value=("openclaw.ai",)),
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)) as create_task,
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(side_effect=[event, failed_event]),
        ),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "build_presentation",
                "network_mode": "allowlisted",
                "recipe_id": "recipe.presentation_authoring",
                "target_paths": ["presentations/openclaw_research.pptx"],
                "prompt": "Research OpenClaw thoroughly and create a PowerPoint.",
                "execution_intent": {
                    "requires_research": True,
                    "requires_fresh_external_data": True,
                    "research_policy": {"allowed_domains": ["competitor.example"]},
                },
            },
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "failed"
    assert body["latest_event"]["payload"]["preflight_reason"] == "research_domains_not_allowlisted"
    assert create_task.await_args.kwargs["execution_intent"]["research_policy"]["disallowed_domains"] == [
        "competitor.example"
    ]
    task_runtime.start_task.assert_not_called()


def test_post_dev_task_uses_workspace_archive_when_workspace_path_is_unavailable(tmp_path: Path):
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row()
    event = _event_row()
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="queued", summary="Queued.")
    )
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])
    source_workspace = tmp_path / "source"
    source_workspace.mkdir()
    (source_workspace / "tracked.txt").write_text("seeded via archive\n", encoding="utf-8")
    workspace_manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")

    with (
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=event)),
    ):
        client = TestClient(
            create_app(
                session_factory=_async_context_session(session),
                task_runtime=task_runtime,
                workspace_manager=workspace_manager,
            )
        )
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "modify_skill",
                "network_mode": "disabled",
                "target_paths": ["tracked.txt"],
                "prompt": "Update tracked.txt",
                "acceptance_criteria": ["tracked.txt is updated"],
                "workspace_path": str(tmp_path / "missing"),
                "workspace_archive_b64": _workspace_archive_b64(source_workspace),
            },
        )

    assert resp.status_code == 201
    task_runtime.start_task.assert_awaited_once()
    assert task_runtime.start_task.await_args.args[0].source_workspace_path is None
    layout = workspace_manager.resolve_task_layout("task_1")
    assert layout.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "seeded via archive\n"


def test_post_dev_task_rejects_unavailable_workspace_without_archive(tmp_path: Path):
    session = AsyncMock()
    session.commit = AsyncMock()
    task_runtime = AsyncMock()

    client = TestClient(create_app(session_factory=_async_context_session(session), task_runtime=task_runtime))
    resp = client.post(
        "/dev-tasks",
        headers={"X-Project-Id": "proj_1"},
        json={
            "project_id": "proj_1",
            "requested_by": "pm_user",
            "requested_via_agent_id": "keeper:proj_1",
            "backend": "codex",
            "task_type": "modify_skill",
            "network_mode": "disabled",
            "target_paths": ["tracked.txt"],
            "prompt": "Update tracked.txt",
            "acceptance_criteria": ["tracked.txt is updated"],
            "workspace_path": str(tmp_path / "missing"),
        },
    )

    assert resp.status_code == 422
    assert "workspace_archive_b64" in resp.json()["detail"]
    task_runtime.start_task.assert_not_awaited()


def test_post_dev_task_uses_relay_helper_mode_when_explicitly_configured():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row()
    event = _event_row()
    running_task = SandboxTask(
        task_id="task_1",
        backend="local",
        status="running",
        run_id="task_1",
        workspace_path="/sandbox/tasks/task_1/repo",
        scratch_path="/sandbox/tasks/task_1/scratch",
        artifact_root="/sandbox/tasks/task_1/artifacts",
        log_root="/sandbox/tasks/task_1/logs",
        created_at=datetime(2026, 4, 2, 10, 0, 0),
        updated_at=datetime(2026, 4, 2, 10, 0, 1),
    )

    with (
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)),
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(
                side_effect=[
                    event,
                    _event_row(id=2, event_type="running", payload={"status": "running"}),
                ]
            ),
        ),
        patch("hive.sandbox.service.create_sandbox_run", AsyncMock()),
        patch(
            "hive.sandbox.backends.local.LocalSandboxBackend.create_task", AsyncMock(return_value=running_task)
        ) as create_task,
    ):
        client = TestClient(
            create_app(
                session_factory=_async_context_session(session),
                sandbox_coding_backend="relay_helper",
            )
        )
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "modify_skill",
                "network_mode": "disabled",
                "target_paths": ["server/skills/demo"],
                "prompt": "Update the skill.",
                "acceptance_criteria": ["Tests pass"],
            },
        )

    assert resp.status_code == 201
    command = create_task.await_args.kwargs["command"]
    assert command.command[:3] == [sys.executable, "-m", "hive.sandbox.relay_helper"]
    assert command.prompt_text == (
        "You are running non-interactively inside the task workspace.\n"
        "Apply the requested change directly in the workspace and stop once the edit is done.\n"
        "Do not only describe the action.\n"
        "Use shell or patch-editing actions to change files now.\n"
        "Do not stop after planning or explanation.\n"
        "Prefer to limit changes to: server/skills/demo.\n"
        "Before finishing, make sure `git diff --name-only -- server/skills/demo` shows a reviewable change.\n"
        "Acceptance criteria:\n"
        "- Tests pass\n\n"
        "Requested task:\n"
        "Update the skill."
    )
    assert command.relay is not None
    assert command.relay.backend == "sandbox-relay-helper"
    assert command.relay.task_id == "task_1"
    assert command.relay.project_id == "proj_1"


def test_post_dev_task_rejects_project_scope_mismatch():
    session = AsyncMock()
    session.commit = AsyncMock()
    client = _client(session)

    resp = client.post(
        "/dev-tasks",
        headers={"X-Project-Id": "proj_2"},
        json={
            "project_id": "proj_1",
            "requested_by": "pm_user",
            "requested_via_agent_id": "keeper:proj_1",
            "backend": "codex",
            "task_type": "modify_skill",
            "prompt": "Update the skill.",
        },
    )

    assert resp.status_code == 403
    assert resp.json()["detail"] == "Project scope mismatch"


def test_post_dev_task_resolves_default_recipe_for_supported_task_type():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        task_type="analysis",
        recipe_id="recipe.tabular_analysis",
        execution_profile_id="profile.tabular_transform",
    )
    event = _event_row()
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="running", summary="Codex started.")
    )
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)) as create_task,
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(
                side_effect=[
                    event,
                    _event_row(id=2, event_type="running", payload={"status": "running"}),
                ]
            ),
        ),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "analysis",
                "network_mode": "disabled",
                "target_paths": ["workspace/input.csv"],
                "prompt": "Analyze the workbook.",
                "acceptance_criteria": ["Preview is readable"],
            },
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["recipe_id"] == "recipe.tabular_analysis"
    assert body["execution_profile_id"] == "profile.tabular_transform"
    assert create_task.await_args.kwargs["recipe_id"] == "recipe.tabular_analysis"
    assert create_task.await_args.kwargs["execution_profile_id"] == "profile.tabular_transform"
    start_spec = task_runtime.start_task.await_args.args[0]
    assert start_spec.recipe_id == "recipe.tabular_analysis"
    assert start_spec.execution_profile_id == "profile.tabular_transform"


def test_post_dev_task_resolves_default_recipe_for_presentation_task_type():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        task_type="build_presentation",
        recipe_id="recipe.presentation_authoring",
        execution_profile_id="profile.presentation_deck_builder",
    )
    event = _event_row()
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="running", summary="Codex started.")
    )
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)) as create_task,
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(
                side_effect=[
                    event,
                    _event_row(id=2, event_type="running", payload={"status": "running"}),
                ]
            ),
        ),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "build_presentation",
                "network_mode": "disabled",
                "target_paths": ["deliverables/launch-review.pptx"],
                "prompt": "Create a launch review deck from the structured workspace inputs.",
                "acceptance_criteria": [
                    "deliverables/launch-review.pptx exists",
                    "python scripts/validate_launch_deck.py exits 0",
                ],
            },
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["recipe_id"] == "recipe.presentation_authoring"
    assert body["execution_profile_id"] == "profile.presentation_deck_builder"
    assert create_task.await_args.kwargs["recipe_id"] == "recipe.presentation_authoring"
    assert create_task.await_args.kwargs["execution_profile_id"] == "profile.presentation_deck_builder"
    start_spec = task_runtime.start_task.await_args.args[0]
    assert start_spec.recipe_id == "recipe.presentation_authoring"
    assert start_spec.execution_profile_id == "profile.presentation_deck_builder"


def test_post_dev_task_rejects_recipe_task_type_mismatch():
    session = AsyncMock()
    session.commit = AsyncMock()
    client = _client(session)

    resp = client.post(
        "/dev-tasks",
        headers={"X-Project-Id": "proj_1"},
        json={
            "project_id": "proj_1",
            "requested_by": "pm_user",
            "requested_via_agent_id": "keeper:proj_1",
            "backend": "codex",
            "task_type": "analysis",
            "recipe_id": "recipe.prompt_eval",
            "prompt": "Analyze the workbook.",
        },
    )

    assert resp.status_code == 422
    assert "does not support task_type" in resp.json()["detail"]


def test_post_dev_task_validation_failure():
    session = AsyncMock()
    session.commit = AsyncMock()
    client = _client(session)

    resp = client.post(
        "/dev-tasks",
        headers={"X-Project-Id": "proj_1"},
        json={
            "project_id": "proj_1",
            "requested_by": "pm_user",
            "requested_via_agent_id": "keeper:proj_1",
            "backend": "codex",
            "task_type": "modify_skill",
            "prompt": "",
        },
    )

    assert resp.status_code == 422


def test_post_dev_task_rejects_unsupported_backend_at_public_boundary():
    session = AsyncMock()
    session.commit = AsyncMock()
    client = _client(session)

    resp = client.post(
        "/dev-tasks",
        headers={"X-Project-Id": "proj_1"},
        json={
            "project_id": "proj_1",
            "requested_by": "pm_user",
            "requested_via_agent_id": "keeper:proj_1",
            "backend": "claude_code",
            "task_type": "modify_skill",
            "prompt": "Update the skill.",
        },
    )

    assert resp.status_code == 422


def test_get_dev_task_returns_task_with_latest_event():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row()
    completed_event = _event_row(id=3, event_type="awaiting_approval", payload={"status": "awaiting_approval"})
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="completed", summary="Done")
    )
    task_runtime.collect_artifacts = AsyncMock(
        return_value=[
            BackendArtifact(
                task_id="task_1",
                kind="summary",
                path="/sandbox/tasks/task_1/artifacts/summary.txt",
                summary="Done",
                metadata={"backend": "codex", "state": "completed"},
            ),
            BackendArtifact(
                task_id="task_1",
                kind="changed_files",
                path="/sandbox/tasks/task_1/artifacts/changed-files.txt",
                summary="Changed files collected from git diff.",
                metadata={"files": ["server/skills/demo/file.py"]},
            ),
            BackendArtifact(
                task_id="task_1",
                kind="patch",
                path="/sandbox/tasks/task_1/artifacts/changes.patch",
                summary="Patch metadata collected from git diff.",
                metadata={"bytes": 42},
            ),
        ]
    )

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=completed_event)),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "task_1"
    assert body["status"] == "awaiting_approval"
    assert body["latest_event"]["event_type"] == "awaiting_approval"
    assert body["result_summary"] == "Done"
    assert body["patch_manifest"]["patch_path"] == "/sandbox/tasks/task_1/artifacts/changes.patch"
    assert body["patch_manifest"]["changed_files"] == ["server/skills/demo/file.py"]
    task_runtime.collect_artifacts.assert_awaited_once_with("task_1")
    session.commit.assert_awaited_once()


def test_get_dev_task_keeps_failed_runtime_with_patch_reviewable():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row()
    review_event = _event_row(
        id=4,
        event_type="awaiting_approval",
        payload={"status": "awaiting_approval", "backend_state": "failed"},
    )
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(
        return_value=BackendStatus(
            task_id="task_1",
            backend="codex",
            state="failed",
            summary="Reviewable patch generated, but the command exited with an error.",
            error="tool role invalid",
        )
    )
    task_runtime.collect_artifacts = AsyncMock(
        return_value=[
            BackendArtifact(
                task_id="task_1",
                kind="summary",
                path="/sandbox/tasks/task_1/artifacts/summary.txt",
                summary="Reviewable patch generated, but the command exited with an error.",
                metadata={"backend": "codex", "state": "failed"},
            ),
            BackendArtifact(
                task_id="task_1",
                kind="changed_files",
                path="/sandbox/tasks/task_1/artifacts/changed-files.txt",
                summary="Changed files collected from git diff.",
                metadata={"files": ["tracked.txt"]},
            ),
            BackendArtifact(
                task_id="task_1",
                kind="patch",
                path="/sandbox/tasks/task_1/artifacts/changes.patch",
                summary="Patch metadata collected from git diff.",
                metadata={"bytes": 42},
            ),
        ]
    )

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=review_event)),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "awaiting_approval"
    assert body["latest_event"]["event_type"] == "awaiting_approval"
    assert body["result_summary"] == "Reviewable patch generated, but the command exited with an error."
    assert body["patch_manifest"]["patch_path"] == "/sandbox/tasks/task_1/artifacts/changes.patch"
    assert body["patch_manifest"]["changed_files"] == ["tracked.txt"]
    assert body["latest_event"]["payload"]["backend_state"] == "failed"


def test_get_dev_task_fails_completed_runtime_without_reviewable_patch():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row()
    failed_event = _event_row(
        id=4,
        event_type="failed",
        payload={"status": "failed", "backend_state": "completed"},
    )
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(
        return_value=BackendStatus(
            task_id="task_1",
            backend="codex",
            state="completed",
            summary="Command completed successfully.",
        )
    )
    task_runtime.collect_artifacts = AsyncMock(
        return_value=[
            BackendArtifact(
                task_id="task_1",
                kind="summary",
                path="/sandbox/tasks/task_1/artifacts/summary.txt",
                summary="Command completed without generating a reviewable patch.",
                metadata={"backend": "codex", "state": "completed"},
            ),
            BackendArtifact(
                task_id="task_1",
                kind="changed_files",
                path="/sandbox/tasks/task_1/artifacts/changed-files.txt",
                summary="Changed files collected from git diff.",
                metadata={"files": []},
            ),
        ]
    )

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(return_value=failed_event),
        ) as create_event,
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "failed"
    assert body["latest_event"]["event_type"] == "failed"
    assert body["result_summary"] == "Command completed without generating a reviewable patch."
    assert body["patch_manifest"]["patch_path"] is None
    assert body["patch_manifest"]["changed_files"] == []
    payload = create_event.await_args.kwargs["payload"]
    assert payload["status"] == "failed"
    assert payload["backend_state"] == "completed"
    assert payload["result_summary"] == "Command completed without generating a reviewable patch."


def test_get_dev_task_classifies_stale_runtime_for_recovery():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="running")
    stale_event = _event_row(
        id=4,
        event_type="stale",
        payload={
            "status": "stale",
            "backend_state": "stale",
            "recovery_class": "worker_heartbeat_expired",
            "recoverable": True,
            "recommended_action": "resume_or_requeue",
        },
    )
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(
        return_value=BackendStatus(
            task_id="task_1",
            backend="codex",
            state="stale",
            summary="Sandbox heartbeat expired before the backend reported a terminal result.",
            error="heartbeat_expired",
        )
    )
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=stale_event)) as create_event,
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "stale"
    payload = create_event.await_args.kwargs["payload"]
    assert payload["recovery_class"] == "worker_heartbeat_expired"
    assert payload["recoverable"] is True
    assert payload["recommended_action"] == "resume_or_requeue"
    assert payload["recovery_reason"] == "heartbeat_expired"
    assert payload["summary"] == "Sandbox heartbeat expired before the backend reported a terminal result."


def test_list_dev_tasks_returns_recent_project_tasks():
    session = AsyncMock()
    session.commit = AsyncMock()
    awaiting_task = _task_row(
        id="task_2",
        status="awaiting_approval",
        prompt="Apply the dashboard patch.",
        target_paths=["web/src/app/projects/[id]/dev-tasks/page.tsx"],
        patch_manifest={
            "patch_path": "/sandbox/tasks/task_2/artifacts/changes.patch",
            "changed_files": ["web/src/app/projects/[id]/dev-tasks/page.tsx"],
            "artifacts": [],
        },
        result_summary="Patch ready for PM approval.",
        created_at=datetime(2026, 4, 2, 10, 5, 0),
    )
    running_task = _task_row(
        id="task_1",
        status="running",
        prompt="Collect the current sandbox gaps.",
        target_paths=["docs/runtime/sandbox.md"],
        created_at=datetime(2026, 4, 2, 10, 0, 0),
    )
    awaiting_event = _event_row(
        id=4,
        event_type="awaiting_approval",
        payload={"status": "awaiting_approval"},
        created_at=datetime(2026, 4, 2, 10, 8, 0),
    )
    running_event = _event_row(
        id=2,
        event_type="running",
        payload={"status": "running"},
        created_at=datetime(2026, 4, 2, 10, 1, 0),
    )
    sandbox_run = MagicMock(
        backend_run_id="run_1",
        status="running",
        execution_class="sandbox_local",
        pid=4242,
        workspace_path="/sandbox/tasks/task_1/repo",
        artifact_root="/sandbox/tasks/task_1/artifacts",
        log_root="/sandbox/tasks/task_1/logs",
        last_heartbeat=datetime(2026, 4, 2, 10, 2, 0),
        started_at=datetime(2026, 4, 2, 10, 0, 5),
        finished_at=None,
    )
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.list_dev_tasks", AsyncMock(return_value=[awaiting_task, running_task])),
        patch(
            "hive.container.sandbox_api.list_dev_task_events",
            AsyncMock(side_effect=[[awaiting_event], [running_event]]),
        ),
        patch("hive.container.sandbox_api.get_sandbox_run", AsyncMock(side_effect=[None, sandbox_run])),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks", headers={"X-Project-Id": "proj_1"}, params={"limit": 10})

    assert resp.status_code == 200
    body = resp.json()
    assert [item["id"] for item in body] == ["task_2", "task_1"]
    assert body[0]["status"] == "awaiting_approval"
    assert body[0]["latest_event"]["event_type"] == "awaiting_approval"
    assert body[1]["runtime"]["backend_run_id"] == "run_1"
    task_runtime.poll_task.assert_awaited_once_with("task_1")


def test_get_dev_task_emits_queryable_runtime_payload():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row()
    completed_event = _event_row(id=3, event_type="awaiting_approval", payload={"status": "awaiting_approval"})
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="completed", summary="Done")
    )
    task_runtime.collect_artifacts = AsyncMock(
        return_value=[
            BackendArtifact(
                task_id="task_1",
                kind="summary",
                path="/sandbox/tasks/task_1/artifacts/summary.txt",
                summary="Done",
                metadata={"backend": "codex", "state": "completed"},
            ),
            BackendArtifact(
                task_id="task_1",
                kind="changed_files",
                path="/sandbox/tasks/task_1/artifacts/changed-files.txt",
                summary="Changed files collected from git diff.",
                metadata={"files": ["server/skills/demo/file.py"]},
            ),
            BackendArtifact(
                task_id="task_1",
                kind="patch",
                path="/sandbox/tasks/task_1/artifacts/changes.patch",
                summary="Patch metadata collected from git diff.",
                metadata={"bytes": 42},
            ),
        ]
    )

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(return_value=completed_event),
        ) as create_event,
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    payload = create_event.await_args.kwargs["payload"]
    assert payload["status"] == "awaiting_approval"
    assert payload["backend_state"] == "completed"
    assert payload["backend"] == "codex"
    assert payload["network_mode"] == "disabled"
    assert payload["changed_file_count"] == 1
    assert payload["artifact_count"] == 3
    assert payload["result_summary"] == "Done"


def test_get_dev_task_includes_runtime_mapping_details():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="running", workspace_path="/sandbox/tasks/task_1/repo")
    sandbox_run = MagicMock(
        backend_run_id="run_123",
        status="running",
        execution_class="sandbox_networked",
        pid=4242,
        workspace_path="/sandbox/tasks/task_1/repo",
        artifact_root="/sandbox/tasks/task_1/artifacts",
        log_root="/sandbox/tasks/task_1/logs",
        last_heartbeat=datetime(2026, 4, 2, 10, 5, 0),
        started_at=datetime(2026, 4, 2, 10, 0, 5),
        finished_at=None,
    )
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.get_sandbox_run", AsyncMock(return_value=sandbox_run)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["runtime"]["backend_run_id"] == "run_123"
    assert body["runtime"]["status"] == "running"
    assert body["runtime"]["execution_class"] == "sandbox_networked"
    assert body["runtime"]["pid"] == 4242
    assert body["runtime"]["artifact_root"] == "/sandbox/tasks/task_1/artifacts"
    assert body["runtime"]["log_root"] == "/sandbox/tasks/task_1/logs"


def test_get_dev_task_returns_recipe_metadata():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        task_type="build_site",
        recipe_id="recipe.web_dashboard_builder",
        execution_profile_id="profile.web_preview_build",
    )
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["recipe_id"] == "recipe.web_dashboard_builder"
    assert body["execution_profile_id"] == "profile.web_preview_build"


def test_get_dev_task_persists_preview_artifact_lineage_for_recipe_tasks(tmp_path: Path):
    session = AsyncMock()
    session.commit = AsyncMock()
    workspace = tmp_path / "repo"
    workspace.mkdir()
    task = _task_row(
        status="running",
        task_type="build_site",
        recipe_id="recipe.web_dashboard_builder",
        execution_profile_id="profile.web_preview_build",
        workspace_path=str(workspace),
        target_paths=["web/src/app/page.tsx"],
        prompt="Build a governed dashboard preview.",
        acceptance_criteria=["Include summary cards", "Document assumptions"],
    )
    layout = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks").prepare(
        MagicMock(
            task_id="task_1",
            project_id="proj_1",
            requested_by="pm_user",
            requested_via_agent_id="keeper:proj_1",
            backend="codex",
            task_type="build_site",
            network_mode="disabled",
            workspace_path=str(workspace),
            recipe_id="recipe.web_dashboard_builder",
            execution_profile_id="profile.web_preview_build",
            target_paths=["web/src/app/page.tsx"],
            prompt="Build a governed dashboard preview.",
            acceptance_criteria=["Include summary cards", "Document assumptions"],
        )
    )
    completed_event = _event_row(id=3, event_type="awaiting_approval", payload={"status": "awaiting_approval"})
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="completed", summary="Done")
    )
    task_runtime.collect_artifacts = AsyncMock(
        return_value=[
            BackendArtifact(
                task_id="task_1",
                kind="summary",
                path=str(layout.artifacts / "summary.txt"),
                summary="Done",
                metadata={"backend": "codex", "state": "completed"},
            ),
            BackendArtifact(
                task_id="task_1",
                kind="changed_files",
                path=str(layout.artifacts / "changed-files.txt"),
                summary="Changed files collected from git diff.",
                metadata={"files": ["web/src/app/page.tsx"]},
            ),
            BackendArtifact(
                task_id="task_1",
                kind="patch",
                path=str(layout.artifacts / "changes.patch"),
                summary="Patch metadata collected from git diff.",
                metadata={"bytes": 42},
            ),
        ]
    )

    with (
        patch("hive.container.sandbox_api._task_layout_for_task", return_value=layout),
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=completed_event)),
        patch(
            "hive.container.sandbox_api.list_effective_extension_assignments",
            AsyncMock(
                return_value=[
                    ExtensionAssignmentRecord(
                        project_id="proj_1",
                        extension_id="bundle.prompt.eval",
                        version="1.2.3",
                        assignment_type="project",
                        agent_id=None,
                        enabled=True,
                        assigned_by="admin",
                        assigned_at=datetime(2026, 4, 2, 9, 30, 0),
                    )
                ]
            ),
        ),
        patch(
            "hive.container.sandbox_api.list_effective_capability_bundle_assignments",
            AsyncMock(
                return_value=[
                    CapabilityBundleAssignmentRecord(
                        project_id="proj_1",
                        bundle_id="bundle.prompt.eval",
                        assignment_type="project",
                        agent_id=None,
                        assigned_by="admin",
                        assigned_at=datetime(2026, 4, 2, 9, 20, 0),
                    )
                ]
            ),
        ),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["patch_manifest"]["artifact_count"] == 4
    preview_artifact = next(
        item for item in body["patch_manifest"]["artifacts"] if item["metadata"].get("preview") is True
    )
    assert preview_artifact["path"].endswith("web-dashboard-preview.html")
    assert preview_artifact["metadata"]["lineage"]["task"]["task_id"] == "task_1"
    assert preview_artifact["metadata"]["lineage"]["recipe"]["recipe_id"] == "recipe.web_dashboard_builder"
    assert preview_artifact["metadata"]["lineage"]["recipe"]["capability_ids"] == [
        "workspace.task.manage",
        "workspace.file.read",
        "workspace.file.write",
        "workspace.command.exec",
    ]
    assert preview_artifact["metadata"]["lineage"]["extensions"] == [
        {
            "extension_id": "bundle.prompt.eval",
            "version": "1.2.3",
            "assignment_type": "project",
            "agent_id": None,
            "enabled": True,
        }
    ]
    assert preview_artifact["metadata"]["lineage"]["capability_bundles"] == [
        {
            "bundle_id": "bundle.prompt.eval",
            "assignment_type": "project",
            "agent_id": None,
        }
    ]
    manifest_payload = layout.manifest_file.read_text(encoding="utf-8")
    assert "web-dashboard-preview.html" in manifest_payload
    assert '"lineage"' in manifest_payload


def test_get_dev_task_persists_excel_analysis_preview_lineage(tmp_path: Path):
    session = AsyncMock()
    session.commit = AsyncMock()
    workspace = tmp_path / "repo"
    workspace.mkdir()
    (workspace / "workspace").mkdir()
    (workspace / "workspace" / "input.csv").write_text(
        "account,segment,value\nA,retail,12\nB,enterprise,19\n",
        encoding="utf-8",
    )
    task = _task_row(
        status="running",
        task_type="analysis",
        recipe_id="recipe.tabular_analysis",
        execution_profile_id="profile.tabular_transform",
        workspace_path=str(workspace),
        target_paths=["workspace/input.csv"],
        prompt="Analyze the workbook, label each segment, and produce a preview artifact.",
        acceptance_criteria=[
            "Classify the uploaded rows into useful labels",
            "Produce a readable analysis artifact",
        ],
    )
    layout = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks").prepare(
        MagicMock(
            task_id="task_1",
            project_id="proj_1",
            requested_by="pm_user",
            requested_via_agent_id="keeper:proj_1",
            backend="codex",
            task_type="analysis",
            network_mode="disabled",
            workspace_path=str(workspace),
            recipe_id="recipe.tabular_analysis",
            execution_profile_id="profile.tabular_transform",
            target_paths=["workspace/input.csv"],
            prompt="Analyze the workbook, label each segment, and produce a preview artifact.",
            acceptance_criteria=[
                "Classify the uploaded rows into useful labels",
                "Produce a readable analysis artifact",
            ],
        )
    )
    completed_event = _event_row(id=3, event_type="awaiting_approval", payload={"status": "awaiting_approval"})
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="completed", summary="Done")
    )
    task_runtime.collect_artifacts = AsyncMock(
        return_value=[
            BackendArtifact(
                task_id="task_1",
                kind="summary",
                path=str(layout.artifacts / "summary.txt"),
                summary="Rows labeled and summarized.",
                metadata={"backend": "codex", "state": "completed"},
            )
        ]
    )

    with (
        patch("hive.container.sandbox_api._task_layout_for_task", return_value=layout),
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=completed_event)),
        patch(
            "hive.container.sandbox_api.list_effective_extension_assignments",
            AsyncMock(
                return_value=[
                    ExtensionAssignmentRecord(
                        project_id="proj_1",
                        extension_id="bundle.excel.analysis",
                        version="0.9.0",
                        assignment_type="project",
                        agent_id=None,
                        enabled=True,
                        assigned_by="admin",
                        assigned_at=datetime(2026, 4, 2, 9, 30, 0),
                    )
                ]
            ),
        ),
        patch(
            "hive.container.sandbox_api.list_effective_capability_bundle_assignments",
            AsyncMock(
                return_value=[
                    CapabilityBundleAssignmentRecord(
                        project_id="proj_1",
                        bundle_id="bundle.excel_analysis",
                        assignment_type="project",
                        agent_id=None,
                        assigned_by="admin",
                        assigned_at=datetime(2026, 4, 2, 9, 20, 0),
                    )
                ]
            ),
        ),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    preview_artifact = next(
        item for item in body["patch_manifest"]["artifacts"] if item["metadata"].get("preview") is True
    )
    assert preview_artifact["path"].endswith("tabular-analysis-preview.md")
    assert preview_artifact["metadata"]["lineage"]["recipe"]["recipe_id"] == "recipe.tabular_analysis"
    assert preview_artifact["metadata"]["lineage"]["extensions"] == [
        {
            "extension_id": "bundle.excel.analysis",
            "version": "0.9.0",
            "assignment_type": "project",
            "agent_id": None,
            "enabled": True,
        }
    ]
    assert preview_artifact["metadata"]["lineage"]["capability_bundles"] == [
        {
            "bundle_id": "bundle.excel_analysis",
            "assignment_type": "project",
            "agent_id": None,
        }
    ]
    preview_content = Path(preview_artifact["path"]).read_text(encoding="utf-8")
    assert "workspace/input.csv" in preview_content
    assert "readable analysis artifact" in preview_content


def test_get_dev_task_persists_prompt_eval_preview_lineage(tmp_path: Path):
    session = AsyncMock()
    session.commit = AsyncMock()
    workspace = tmp_path / "repo"
    workspace.mkdir()
    (workspace / "workspace").mkdir()
    (workspace / "workspace" / "prompt-cases.jsonl").write_text(
        '{"input":"Summarize the incident.","expected":"Brief summary"}\n',
        encoding="utf-8",
    )
    (workspace / "workspace" / "rubric.md").write_text(
        "- instruction following\n- safety and policy\n",
        encoding="utf-8",
    )
    task = _task_row(
        status="running",
        task_type="prompt_eval",
        recipe_id="recipe.prompt_eval",
        execution_profile_id="profile.prompt_eval",
        workspace_path=str(workspace),
        target_paths=["workspace/prompt-cases.jsonl", "workspace/rubric.md"],
        prompt="Evaluate the prompt outputs and prepare a readable scorecard preview.",
        acceptance_criteria=[
            "Describe the evaluation rubric",
            "Produce a reviewable preview artifact",
        ],
    )
    layout = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks").prepare(
        MagicMock(
            task_id="task_1",
            project_id="proj_1",
            requested_by="pm_user",
            requested_via_agent_id="keeper:proj_1",
            backend="codex",
            task_type="prompt_eval",
            network_mode="disabled",
            workspace_path=str(workspace),
            recipe_id="recipe.prompt_eval",
            execution_profile_id="profile.prompt_eval",
            target_paths=["workspace/prompt-cases.jsonl", "workspace/rubric.md"],
            prompt="Evaluate the prompt outputs and prepare a readable scorecard preview.",
            acceptance_criteria=[
                "Describe the evaluation rubric",
                "Produce a reviewable preview artifact",
            ],
        )
    )
    completed_event = _event_row(id=3, event_type="awaiting_approval", payload={"status": "awaiting_approval"})
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="completed", summary="Done")
    )
    task_runtime.collect_artifacts = AsyncMock(
        return_value=[
            BackendArtifact(
                task_id="task_1",
                kind="summary",
                path=str(layout.artifacts / "summary.txt"),
                summary="Prompt cases reviewed and scorecard drafted.",
                metadata={"backend": "codex", "state": "completed"},
            )
        ]
    )

    with (
        patch("hive.container.sandbox_api._task_layout_for_task", return_value=layout),
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=completed_event)),
        patch(
            "hive.container.sandbox_api.list_effective_extension_assignments",
            AsyncMock(
                return_value=[
                    ExtensionAssignmentRecord(
                        project_id="proj_1",
                        extension_id="bundle.prompt.eval",
                        version="0.9.0",
                        assignment_type="project",
                        agent_id=None,
                        enabled=True,
                        assigned_by="admin",
                        assigned_at=datetime(2026, 4, 2, 9, 30, 0),
                    )
                ]
            ),
        ),
        patch(
            "hive.container.sandbox_api.list_effective_capability_bundle_assignments",
            AsyncMock(
                return_value=[
                    CapabilityBundleAssignmentRecord(
                        project_id="proj_1",
                        bundle_id="bundle.prompt.eval",
                        assignment_type="project",
                        agent_id=None,
                        assigned_by="admin",
                        assigned_at=datetime(2026, 4, 2, 9, 20, 0),
                    )
                ]
            ),
        ),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    preview_artifact = next(
        item for item in body["patch_manifest"]["artifacts"] if item["metadata"].get("preview") is True
    )
    assert preview_artifact["path"].endswith("prompt-eval-preview.md")
    assert preview_artifact["metadata"]["lineage"]["recipe"]["recipe_id"] == "recipe.prompt_eval"
    assert preview_artifact["metadata"]["lineage"]["extensions"] == [
        {
            "extension_id": "bundle.prompt.eval",
            "version": "0.9.0",
            "assignment_type": "project",
            "agent_id": None,
            "enabled": True,
        }
    ]
    assert preview_artifact["metadata"]["lineage"]["capability_bundles"] == [
        {
            "bundle_id": "bundle.prompt.eval",
            "assignment_type": "project",
            "agent_id": None,
        }
    ]
    preview_content = Path(preview_artifact["path"]).read_text(encoding="utf-8")
    assert "workspace/prompt-cases.jsonl" in preview_content
    assert "Describe the evaluation rubric" in preview_content


def test_get_dev_task_persists_presentation_preview_lineage(tmp_path: Path):
    session = AsyncMock()
    session.commit = AsyncMock()
    workspace = tmp_path / "repo"
    workspace.mkdir()
    (workspace / "sources").mkdir()
    (workspace / "sources" / "deck-input.json").write_text(
        (
            '{"title":"Launch Review","codename":"MAPLE-DELTA","owner":"Tariq",'
            '"launch_window":"13:45 UTC","status":"green","decision":"Ship the beta"}'
        ),
        encoding="utf-8",
    )
    task = _task_row(
        status="running",
        task_type="build_presentation",
        recipe_id="recipe.presentation_authoring",
        execution_profile_id="profile.presentation_deck_builder",
        workspace_path=str(workspace),
        target_paths=["deliverables/launch-review.pptx"],
        prompt="Create a governed launch-review presentation.",
        acceptance_criteria=[
            "deliverables/launch-review.pptx exists",
            "python scripts/validate_launch_deck.py exits 0",
        ],
    )
    layout = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks").prepare(
        MagicMock(
            task_id="task_1",
            project_id="proj_1",
            requested_by="pm_user",
            requested_via_agent_id="keeper:proj_1",
            backend="codex",
            task_type="build_presentation",
            network_mode="disabled",
            workspace_path=str(workspace),
            recipe_id="recipe.presentation_authoring",
            execution_profile_id="profile.presentation_deck_builder",
            target_paths=["deliverables/launch-review.pptx"],
            prompt="Create a governed launch-review presentation.",
            acceptance_criteria=[
                "deliverables/launch-review.pptx exists",
                "python scripts/validate_launch_deck.py exits 0",
            ],
        )
    )
    completed_event = _event_row(id=3, event_type="awaiting_approval", payload={"status": "awaiting_approval"})
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock()
    task_runtime.poll_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="completed", summary="Done")
    )
    task_runtime.collect_artifacts = AsyncMock(
        return_value=[
            BackendArtifact(
                task_id="task_1",
                kind="summary",
                path=str(layout.artifacts / "summary.txt"),
                summary="Deck generated and ready for review.",
                metadata={"backend": "codex", "state": "completed"},
            )
        ]
    )

    with (
        patch("hive.container.sandbox_api._task_layout_for_task", return_value=layout),
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=completed_event)),
        patch(
            "hive.container.sandbox_api.list_effective_extension_assignments",
            AsyncMock(
                return_value=[
                    ExtensionAssignmentRecord(
                        project_id="proj_1",
                        extension_id="bundle.presentation.authoring",
                        version="0.9.0",
                        assignment_type="project",
                        agent_id=None,
                        enabled=True,
                        assigned_by="admin",
                        assigned_at=datetime(2026, 4, 2, 9, 30, 0),
                    )
                ]
            ),
        ),
        patch(
            "hive.container.sandbox_api.list_effective_capability_bundle_assignments",
            AsyncMock(
                return_value=[
                    CapabilityBundleAssignmentRecord(
                        project_id="proj_1",
                        bundle_id="bundle.presentation_authoring",
                        assignment_type="project",
                        agent_id=None,
                        assigned_by="admin",
                        assigned_at=datetime(2026, 4, 2, 9, 20, 0),
                    )
                ]
            ),
        ),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    preview_artifact = next(
        item for item in body["patch_manifest"]["artifacts"] if item["metadata"].get("preview") is True
    )
    assert preview_artifact["path"].endswith("presentation-authoring-preview.md")
    assert preview_artifact["metadata"]["lineage"]["recipe"]["recipe_id"] == "recipe.presentation_authoring"
    assert preview_artifact["metadata"]["lineage"]["extensions"] == [
        {
            "extension_id": "bundle.presentation.authoring",
            "version": "0.9.0",
            "assignment_type": "project",
            "agent_id": None,
            "enabled": True,
        }
    ]
    assert preview_artifact["metadata"]["lineage"]["capability_bundles"] == [
        {
            "bundle_id": "bundle.presentation_authoring",
            "assignment_type": "project",
            "agent_id": None,
        }
    ]
    preview_content = Path(preview_artifact["path"]).read_text(encoding="utf-8")
    assert "deliverables/launch-review.pptx" in preview_content
    assert "python scripts/validate_launch_deck.py exits 0" in preview_content


def test_post_dev_task_handles_backend_start_failure_cleanly():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row()
    created_event = _event_row()
    failed_event = _event_row(id=2, event_type="failed", payload={"status": "failed"})
    task_runtime = AsyncMock()
    task_runtime.start_task = AsyncMock(side_effect=ValueError("Path escaped workspace"))
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)),
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(side_effect=[created_event, failed_event]),
        ) as create_event,
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "modify_skill",
                "network_mode": "disabled",
                "target_paths": ["../escape"],
                "prompt": "Update the skill.",
            },
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "failed"
    assert body["latest_event"]["event_type"] == "failed"
    assert body["result_summary"] == "Sandbox task failed to start."
    failed_payload = create_event.await_args_list[-1].kwargs["payload"]
    assert failed_payload["status"] == "failed"
    assert failed_payload["backend"] == "codex"
    assert failed_payload["error_summary"] == "Path escaped workspace"


def test_apply_dev_task_patch_applies_waiting_patch():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        status="awaiting_approval",
        workspace_path="/sandbox/tasks/task_1/repo",
        patch_manifest={
            "patch_path": "/sandbox/tasks/task_1/artifacts/changes.patch",
            "changed_files": ["server/skills/demo/file.py"],
        },
    )
    applied_event = _event_row(id=4, event_type="applied", payload={"status": "applied"})

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=applied_event)),
        patch("hive.container.sandbox_api._apply_patch_to_workspace") as apply_patch,
    ):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/approval",
            headers={"X-Project-Id": "proj_1"},
            json={"approved": True, "approved_by": "keeper:proj_1", "comment": "Ship it"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "applied"
    assert body["latest_event"]["event_type"] == "applied"
    apply_patch.assert_called_once_with(
        workspace_path="/sandbox/tasks/task_1/repo",
        patch_path="/sandbox/tasks/task_1/artifacts/changes.patch",
    )
    session.commit.assert_awaited_once()


def test_apply_dev_task_patch_accepts_patch_already_present_in_task_workspace():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        status="awaiting_approval",
        workspace_path="/sandbox/tasks/task_1/repo",
        patch_manifest={
            "patch_path": "/sandbox/tasks/task_1/artifacts/changes.patch",
            "changed_files": ["business_ops_work_run_proof.md"],
        },
    )
    applied_event = _event_row(id=4, event_type="applied", payload={"status": "applied"})
    patch_error = subprocess.CalledProcessError(
        returncode=1,
        cmd=["git", "apply"],
        stderr="error: business_ops_work_run_proof.md: patch does not apply\n",
    )

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=applied_event)),
        patch("hive.container.sandbox_api._apply_patch_to_workspace", side_effect=patch_error),
        patch("hive.container.sandbox_api._workspace_already_matches_patch", return_value=True) as already_matches,
    ):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/approval",
            headers={"X-Project-Id": "proj_1"},
            json={"approved": True, "approved_by": "keeper:proj_1", "comment": "Ship it"},
        )

    assert resp.status_code == 200
    assert resp.json()["status"] == "applied"
    already_matches.assert_called_once_with(
        workspace_path="/sandbox/tasks/task_1/repo",
        patch_path="/sandbox/tasks/task_1/artifacts/changes.patch",
    )
    session.commit.assert_awaited_once()


def test_apply_dev_task_patch_uses_requested_workspace_from_archive_seed(tmp_path: Path):
    with real_sandbox_harness(tmp_path) as harness:
        client = TestClient(harness.app)
        archive_payload = _workspace_archive_b64(harness.repo)

        with patch("hive.container.sandbox_api._workspace_path_exists", return_value=False):
            created = client.post(
                "/dev-tasks",
                headers={"X-Project-Id": "proj_1"},
                json={
                    "project_id": "proj_1",
                    "requested_by": "pm_user",
                    "requested_via_agent_id": "keeper:proj_1",
                    "backend": "codex",
                    "task_type": "modify_project_asset",
                    "network_mode": "disabled",
                    "workspace_path": str(harness.repo),
                    "workspace_archive_b64": archive_payload,
                    "target_paths": ["tracked.txt"],
                    "prompt": "Update tracked.txt",
                    "acceptance_criteria": ["tracked.txt is updated"],
                },
            )

        assert created.status_code == 201
        task_id = created.json()["id"]

        final_payload = created.json()
        for _ in range(80):
            fetched = client.get(f"/dev-tasks/{task_id}", headers={"X-Project-Id": "proj_1"})
            assert fetched.status_code == 200
            final_payload = fetched.json()
            if final_payload["status"] == "awaiting_approval":
                break
            sleep(0.05)
        else:
            raise AssertionError(f"Task {task_id} never reached awaiting_approval: {final_payload['status']}")

        assert harness.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "before\n"

        approved = client.post(
            f"/dev-tasks/{task_id}/approval",
            headers={"X-Project-Id": "proj_1"},
            json={"approved": True, "approved_by": "keeper:proj_1", "comment": "Ship it"},
        )

        assert approved.status_code == 200
        assert approved.json()["status"] == "applied"
        assert harness.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "after\n"


def test_apply_dev_task_patch_uses_workspace_apply_relay_when_requested_workspace_is_unavailable(tmp_path: Path):
    session = AsyncMock()
    session.commit = AsyncMock()
    workspace_manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")
    requested_workspace = tmp_path / "host-workspace"
    requested_workspace.mkdir()
    patch_path = (tmp_path / "tasks" / "task_1" / "artifacts" / "changes.patch").resolve()
    task = _task_row(
        status="awaiting_approval",
        workspace_path=str((tmp_path / "tasks" / "task_1" / "repo").resolve()),
        patch_manifest={"patch_path": str(patch_path)},
    )
    applied_event = _event_row(id=4, event_type="applied", payload={"status": "applied"})
    layout = workspace_manager.prepare(
        MagicMock(
            task_id="task_1",
            project_id="proj_1",
            requested_by="pm_user",
            requested_via_agent_id="keeper:proj_1",
            backend="codex",
            task_type="modify_project_asset",
            network_mode="disabled",
            workspace_path=task.workspace_path,
            recipe_id=None,
            execution_profile_id=None,
            target_paths=["tracked.txt"],
            prompt="Update tracked.txt",
            acceptance_criteria=["tracked.txt is updated"],
            requested_workspace_path=str(requested_workspace),
        )
    )
    layout.artifacts.mkdir(parents=True, exist_ok=True)
    layout.repo.mkdir(parents=True, exist_ok=True)
    layout.manifest_file.write_text("[]\n", encoding="utf-8")
    layout.artifacts.joinpath("changes.patch").write_text(
        "diff --git a/tracked.txt b/tracked.txt\n",
        encoding="utf-8",
    )
    requested_workspace.rmdir()

    relay_config = WorkspaceApplyRelayConfig(url="http://relay.test/apply-patch", token="relay-token")

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=applied_event)),
        patch("hive.container.sandbox_api._apply_patch_to_workspace") as apply_patch,
        patch("hive.container.sandbox_api._apply_patch_via_workspace_relay", AsyncMock()) as apply_relay,
    ):
        client = TestClient(
            create_app(
                session_factory=_async_context_session(session),
                workspace_manager=workspace_manager,
                workspace_apply_relay_config=relay_config,
            )
        )
        resp = client.post(
            "/dev-tasks/task_1/approval",
            headers={"X-Project-Id": "proj_1"},
            json={"approved": True, "approved_by": "keeper:proj_1", "comment": "Ship it"},
        )

    assert resp.status_code == 200
    assert resp.json()["status"] == "applied"
    apply_patch.assert_not_called()
    apply_relay.assert_awaited_once_with(
        relay_config=relay_config,
        workspace_path=str(requested_workspace),
        patch_path=str(layout.artifacts / "changes.patch"),
    )


def test_workspace_apply_relay_ignores_provider_proxy_env(tmp_path: Path):
    patch_file = tmp_path / "changes.patch"
    patch_file.write_text("diff --git a/tracked.txt b/tracked.txt\n", encoding="utf-8")
    captured: dict[str, object] = {}

    class _FakeResponse:
        def raise_for_status(self) -> None:
            return None

    class _FakeAsyncClient:
        def __init__(self, **kwargs):
            captured["client_kwargs"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, *, headers: dict[str, str], json: dict[str, str]):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return _FakeResponse()

    with patch("hive.container.sandbox_api.httpx.AsyncClient", _FakeAsyncClient):
        asyncio.run(
            _apply_patch_via_workspace_relay(
                relay_config=WorkspaceApplyRelayConfig(
                    url="http://host.docker.internal:9098/apply-patch",
                    token="relay-token",
                ),
                workspace_path="/host/workspace",
                patch_path=str(patch_file),
            )
        )

    assert captured["client_kwargs"] == {"timeout": 30.0, "trust_env": False}
    assert captured["headers"] == {"Authorization": "Bearer relay-token"}
    assert captured["json"] == {
        "workspace_path": "/host/workspace",
        "patch": "diff --git a/tracked.txt b/tracked.txt\n",
    }


def test_apply_dev_task_patch_rejects_without_applying():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        status="awaiting_approval",
        workspace_path="/sandbox/tasks/task_1/repo",
        patch_manifest={"patch_path": "/sandbox/tasks/task_1/artifacts/changes.patch"},
    )
    rejected_event = _event_row(id=5, event_type="rejected", payload={"status": "rejected"})

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=rejected_event)),
        patch("hive.container.sandbox_api._apply_patch_to_workspace") as apply_patch,
    ):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/approval",
            headers={"X-Project-Id": "proj_1"},
            json={"approved": False, "approved_by": "keeper:proj_1", "comment": "Needs another pass"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "rejected"
    assert body["latest_event"]["event_type"] == "rejected"
    apply_patch.assert_not_called()


def test_apply_dev_task_patch_rejects_patch_outside_artifact_storage():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        status="awaiting_approval",
        workspace_path="/workspace/project",
        patch_manifest={"patch_path": "/tmp/outside.patch"},
    )

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/approval",
            headers={"X-Project-Id": "proj_1"},
            json={"approved": True, "approved_by": "keeper:proj_1"},
        )

    assert resp.status_code == 409
    assert "outside the task artifact storage" in resp.json()["detail"]


def test_list_dev_task_artifacts_returns_first_class_resources():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="completed")
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])
    task_runtime.list_artifacts = AsyncMock(
        return_value=[
            ArtifactRef(
                artifact_id="/sandbox/tasks/task_1/artifacts/changes.patch",
                task_id="task_1",
                kind="patch",
                path="/sandbox/tasks/task_1/artifacts/changes.patch",
                size_bytes=42,
                summary="Patch metadata collected from git diff.",
                metadata={"bytes": 42},
            ),
            ArtifactRef(
                artifact_id="/sandbox/tasks/task_1/artifacts/summary.txt",
                task_id="task_1",
                kind="summary",
                path="/sandbox/tasks/task_1/artifacts/summary.txt",
                size_bytes=12,
                summary="Done",
                metadata={"backend": "codex"},
            ),
        ]
    )
    task_runtime.read_artifact = AsyncMock(return_value=b"")

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1/artifacts", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 2
    assert body[0]["artifact_id"] == "/sandbox/tasks/task_1/artifacts/changes.patch"
    assert body[0]["kind"] == "patch"
    task_runtime.list_artifacts.assert_awaited_once_with("task_1")


def test_read_dev_task_artifact_returns_utf8_content():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="completed")
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])
    task_runtime.list_artifacts = AsyncMock(
        return_value=[
            ArtifactRef(
                artifact_id="/sandbox/tasks/task_1/artifacts/summary.txt",
                task_id="task_1",
                kind="summary",
                path="/sandbox/tasks/task_1/artifacts/summary.txt",
                size_bytes=4,
                summary="Done",
                metadata={"backend": "codex"},
            )
        ]
    )
    task_runtime.read_artifact = AsyncMock(return_value=b"Done")

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get(
            "/dev-tasks/task_1/artifacts/content",
            headers={"X-Project-Id": "proj_1"},
            params={"artifact_id": "/sandbox/tasks/task_1/artifacts/summary.txt"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["artifact_id"] == "/sandbox/tasks/task_1/artifacts/summary.txt"
    assert body["encoding"] == "utf-8"
    assert body["content"] == "Done"
    task_runtime.read_artifact.assert_awaited_once_with(
        "task_1",
        "/sandbox/tasks/task_1/artifacts/summary.txt",
    )


def test_read_dev_task_artifact_rejects_unknown_artifact():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="completed")
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])
    task_runtime.list_artifacts = AsyncMock(return_value=[])
    task_runtime.read_artifact = AsyncMock(return_value=b"")

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get(
            "/dev-tasks/task_1/artifacts/content",
            headers={"X-Project-Id": "proj_1"},
            params={"artifact_id": "/sandbox/tasks/task_1/artifacts/missing.txt"},
        )

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Artifact not found"


def test_cancel_dev_task_cancels_running_runtime():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="running")
    cancelled_event = _event_row(id=4, event_type="cancelled", payload={"status": "cancelled"})
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.cancel_task = AsyncMock()

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(return_value=cancelled_event),
        ) as create_event,
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post("/dev-tasks/task_1/cancel", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "cancelled"
    assert body["latest_event"]["event_type"] == "cancelled"
    assert body["result_summary"] == "Work Run cancelled by the operator."
    task_runtime.cancel_task.assert_awaited_once_with("task_1")
    payload = create_event.await_args.kwargs["payload"]
    assert payload["status"] == "cancelled"
    assert payload["backend_state"] == "cancelled"
    session.commit.assert_awaited_once()


def test_cancel_dev_task_cancels_stale_runtime():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="stale")
    cancelled_event = _event_row(id=4, event_type="cancelled", payload={"status": "cancelled"})
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.cancel_task = AsyncMock()

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(return_value=cancelled_event),
        ),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post("/dev-tasks/task_1/cancel", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"
    task_runtime.cancel_task.assert_awaited_once_with("task_1")
    session.commit.assert_awaited_once()


def test_requeue_dev_task_starts_new_task_from_stale_workspace(tmp_path: Path):
    session = AsyncMock()
    session.commit = AsyncMock()
    source_repo = tmp_path / "task_1" / "repo"
    source_repo.mkdir(parents=True)
    source_task = _task_row(
        id="task_1",
        status="stale",
        workspace_path=str(source_repo),
        execution_intent={"runtime_budget_seconds": 7200},
    )
    new_task = _task_row(id="task_2", status="queued", workspace_path=str(source_repo))
    created_event = _event_row(id=5, task_id="task_2", event_type="created", payload={"status": "queued"})
    running_event = _event_row(id=6, task_id="task_2", event_type="running", payload={"status": "running"})
    sandbox_run = MagicMock(
        backend_run_id="run_2",
        status="running",
        execution_class="sandbox_local",
        pid=4242,
        workspace_path="/sandbox/tasks/task_2/repo",
        artifact_root="/sandbox/tasks/task_2/artifacts",
        log_root="/sandbox/tasks/task_2/logs",
        last_heartbeat=datetime(2026, 4, 2, 10, 2, 0),
        started_at=datetime(2026, 4, 2, 10, 0, 5),
        finished_at=None,
    )
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.start_task = AsyncMock(
        return_value=BackendStatus(task_id="task_2", backend="codex", state="running", summary="Requeued.")
    )
    task_runtime.collect_artifacts = AsyncMock(return_value=[])

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=source_task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=new_task)) as create_task,
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(side_effect=[created_event, running_event]),
        ),
        patch("hive.container.sandbox_api.get_sandbox_run", AsyncMock(return_value=sandbox_run)),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post("/dev-tasks/task_1/requeue", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 201
    body = resp.json()
    assert body["id"] == "task_2"
    assert body["status"] == "running"
    assert create_task.await_args.kwargs["workspace_path"] == str(source_repo)
    assert create_task.await_args.kwargs["execution_intent"]["requeued_from_task_id"] == "task_1"
    assert create_task.await_args.kwargs["execution_intent"]["requeue_reason"] == "stale"
    task_spec = task_runtime.start_task.await_args.args[0]
    assert task_spec.source_workspace_path == str(source_repo)
    assert task_spec.timeout_seconds == 7200


def test_resume_dev_task_starts_new_attempt_in_place(tmp_path: Path):
    session = AsyncMock()
    session.commit = AsyncMock()
    source_repo = tmp_path / "task_1" / "repo"
    source_repo.mkdir(parents=True)
    task = _task_row(
        id="task_1",
        status="stale",
        workspace_path=str(source_repo),
        execution_intent={"runtime_budget_seconds": 7200},
        patch_manifest={"changed_files": ["old.py"]},
        test_summary={"summary": "old"},
    )
    resumed_event = _event_row(id=5, task_id="task_1", event_type="resumed", payload={"status": "queued"})
    running_event = _event_row(id=6, task_id="task_1", event_type="running", payload={"status": "running"})
    sandbox_run = MagicMock(
        backend_run_id="run_resume",
        status="running",
        execution_class="sandbox_local",
        pid=4242,
        workspace_path=str(source_repo),
        artifact_root="/sandbox/tasks/task_1/artifacts",
        log_root="/sandbox/tasks/task_1/logs",
        last_heartbeat=datetime(2026, 4, 2, 10, 2, 0),
        started_at=datetime(2026, 4, 2, 10, 0, 5),
        finished_at=None,
    )
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.resume_task = AsyncMock(
        return_value=BackendStatus(task_id="task_1", backend="codex", state="running", summary="Resumed.")
    )

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
        patch(
            "hive.container.sandbox_api.create_dev_task_event",
            AsyncMock(side_effect=[resumed_event, running_event]),
        ),
        patch("hive.container.sandbox_api.get_sandbox_run", AsyncMock(return_value=sandbox_run)),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post("/dev-tasks/task_1/resume", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "task_1"
    assert body["status"] == "running"
    assert body["patch_manifest"] is None
    assert task.execution_intent["resume_mode"] == "in_place"
    assert task.execution_intent["resume_reason"] == "stale"
    task_spec = task_runtime.resume_task.await_args.args[0]
    assert task_spec.task_id == "task_1"
    assert task_spec.source_workspace_path == str(source_repo)
    assert task_spec.timeout_seconds == 7200
    assert session.commit.await_count == 2


def test_cancel_dev_task_rejects_terminal_task():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="completed")
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.cancel_task = AsyncMock()

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post("/dev-tasks/task_1/cancel", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 409
    assert resp.json()["detail"] == "Only queued, running, or stale dev tasks can be cancelled"
    task_runtime.cancel_task.assert_not_awaited()


def test_list_dev_task_runtime_events_returns_incremental_event_page():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="running")
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])
    task_runtime.list_artifacts = AsyncMock(return_value=[])
    task_runtime.read_artifact = AsyncMock(return_value=b"")
    task_runtime.list_runtime_events = AsyncMock(
        return_value=[
            RuntimeEvent(
                sequence_no=10,
                event_kind="lifecycle",
                created_at=datetime(2026, 4, 2, 10, 0, 1),
                payload={"status": "running", "backend": "codex"},
            ),
            RuntimeEvent(
                sequence_no=1001,
                event_kind="stdout",
                created_at=datetime(2026, 4, 2, 10, 0, 2),
                payload={"line": "step 1", "line_no": 1},
            ),
            RuntimeEvent(
                sequence_no=3001,
                event_kind="artifact_ready",
                created_at=datetime(2026, 4, 2, 10, 0, 3),
                payload={
                    "artifact_id": "artifact-summary",
                    "kind": "summary",
                    "path": "/sandbox/tasks/task_1/artifacts/summary.txt",
                    "size_bytes": 42,
                },
            ),
        ]
    )

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.get("/dev-tasks/task_1/runtime-events", headers={"X-Project-Id": "proj_1"}, params={"after": 9})

    assert resp.status_code == 200
    body = resp.json()
    assert [item["event_kind"] for item in body["items"]] == ["lifecycle", "stdout", "artifact_ready"]
    assert body["next_after"] == 3001
    task_runtime.list_runtime_events.assert_awaited_once_with("task_1", after_sequence=9)


def test_record_dev_task_checkpoint_persists_progress_event():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="running")
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])
    task_runtime.record_checkpoint = AsyncMock(
        return_value=RuntimeEvent(
            sequence_no=101,
            event_kind="lifecycle",
            created_at=datetime(2026, 4, 2, 10, 0, 4),
            payload={
                "status": "running",
                "backend": "codex",
                "phase": "validate",
                "phase_label": "Validate deliverable",
                "progress_percent": 85,
                "checkpoint_sequence_no": 1,
                "durable": True,
                "checkpoint_payload": {"artifact": "deck", "summary": "Running deck validation."},
                "summary": "Running deck validation.",
            },
        )
    )

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
    ):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post(
            "/dev-tasks/task_1/checkpoints",
            headers={"X-Project-Id": "proj_1"},
            json={
                "phase": "validate",
                "phase_label": "Validate deliverable",
                "progress_percent": 85,
                "summary": "Running deck validation.",
                "payload": {"artifact": "deck"},
            },
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["event_kind"] == "lifecycle"
    assert body["payload"]["phase_label"] == "Validate deliverable"
    assert body["payload"]["checkpoint_sequence_no"] == 1
    assert body["payload"]["durable"] is True
    assert body["payload"]["checkpoint_payload"] == {
        "artifact": "deck",
        "summary": "Running deck validation.",
    }
    task_runtime.record_checkpoint.assert_awaited_once_with(
        "task_1",
        phase="validate",
        phase_label="Validate deliverable",
        progress_percent=85,
        payload={"artifact": "deck", "summary": "Running deck validation."},
    )


def test_record_dev_task_checkpoint_rejects_terminal_task():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="completed")
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.record_checkpoint = AsyncMock()

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session, task_runtime=task_runtime)
        resp = client.post(
            "/dev-tasks/task_1/checkpoints",
            headers={"X-Project-Id": "proj_1"},
            json={"phase": "handoff", "phase_label": "Handoff", "progress_percent": 100},
        )

    assert resp.status_code == 409
    task_runtime.record_checkpoint.assert_not_awaited()


def test_stream_dev_task_runtime_events_emits_sse_chunks():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(status="running")
    task_runtime = AsyncMock()
    task_runtime.poll_task = AsyncMock(return_value=None)
    task_runtime.collect_artifacts = AsyncMock(return_value=[])
    task_runtime.list_artifacts = AsyncMock(return_value=[])
    task_runtime.read_artifact = AsyncMock(return_value=b"")
    task_runtime.list_runtime_events = AsyncMock(
        side_effect=[
            [
                RuntimeEvent(
                    sequence_no=10,
                    event_kind="lifecycle",
                    created_at=datetime(2026, 4, 2, 10, 0, 1),
                    payload={"status": "running", "backend": "codex"},
                )
            ],
            [
                RuntimeEvent(
                    sequence_no=1001,
                    event_kind="stdout",
                    created_at=datetime(2026, 4, 2, 10, 0, 2),
                    payload={"line": "step 1", "line_no": 1},
                )
            ],
        ]
    )

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=[])),
    ):
        client = _client(session, task_runtime=task_runtime)
        with client.stream(
            "GET",
            "/dev-tasks/task_1/runtime-events/stream",
            headers={"X-Project-Id": "proj_1"},
            params={"after": 0, "poll_interval_ms": 0, "max_polls": 2},
        ) as resp:
            body = "".join(resp.iter_text())

    assert resp.status_code == 200
    assert "event: lifecycle" in body
    assert "event: stdout" in body
    assert '"sequence_no":10' in body
    assert '"sequence_no":1001' in body
    assert task_runtime.list_runtime_events.await_args_list[0].kwargs == {"after_sequence": 0}
    assert task_runtime.list_runtime_events.await_args_list[1].kwargs == {"after_sequence": 10}


def test_read_dev_task_workspace_file_returns_bounded_content(tmp_path: Path):
    session = AsyncMock()
    workspace = _workspace_fixture(tmp_path)
    task = _task_row(status="running", workspace_path=str(workspace))

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/workspace/read",
            headers={"X-Project-Id": "proj_1"},
            json={"path": "docs/guide.md", "start_line": 2, "end_line": 3, "max_bytes": 100},
        )

    assert resp.status_code == 200
    assert resp.json() == {
        "path": "docs/guide.md",
        "content": "beta\ngamma",
        "truncated": False,
        "start_line": 2,
        "end_line": 3,
        "total_lines": 3,
        "size_bytes": 17,
    }


def test_list_dev_task_workspace_files_returns_structured_entries(tmp_path: Path):
    session = AsyncMock()
    workspace = _workspace_fixture(tmp_path)
    task = _task_row(status="running", workspace_path=str(workspace))

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/workspace/list",
            headers={"X-Project-Id": "proj_1"},
            json={"base_path": "docs", "recursive": False, "limit": 10},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["base_path"] == "docs"
    assert body["truncated"] is False
    assert [item["path"] for item in body["items"]] == ["docs/guide.md", "docs/notes.txt"]


def test_search_dev_task_workspace_files_returns_structured_hits(tmp_path: Path):
    session = AsyncMock()
    workspace = _workspace_fixture(tmp_path)
    task = _task_row(status="running", workspace_path=str(workspace))

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/workspace/search",
            headers={"X-Project-Id": "proj_1"},
            json={"query": "needle", "base_path": "docs", "limit": 10},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["query"] == "needle"
    assert body["truncated"] is False
    assert [(item["path"], item["line_number"]) for item in body["items"]] == [
        ("docs/notes.txt", 1),
        ("docs/notes.txt", 2),
    ]


def test_workspace_endpoints_reject_path_escape(tmp_path: Path):
    session = AsyncMock()
    workspace = _workspace_fixture(tmp_path)
    task = _task_row(status="running", workspace_path=str(workspace))

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/workspace/read",
            headers={"X-Project-Id": "proj_1"},
            json={"path": "../outside.txt"},
        )

    assert resp.status_code == 400
    assert "outside the task workspace root" in resp.json()["detail"]


def test_workspace_endpoints_require_workspace_path():
    session = AsyncMock()
    task = _task_row(status="running", workspace_path=None)

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/workspace/list",
            headers={"X-Project-Id": "proj_1"},
            json={"base_path": "."},
        )

    assert resp.status_code == 409
    assert resp.json()["detail"] == "Dev task workspace is unavailable"


def test_write_dev_task_workspace_file_writes_within_allowed_root(tmp_path: Path):
    session = AsyncMock()
    workspace = _workspace_fixture(tmp_path)
    task = _task_row(status="running", workspace_path=str(workspace), target_paths=["docs"])

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/workspace/write",
            headers={"X-Project-Id": "proj_1"},
            json={"path": "docs/new.txt", "content": "hello workspace\n"},
        )

    assert resp.status_code == 200
    assert resp.json() == {
        "path": "docs/new.txt",
        "created": True,
        "overwritten": False,
        "size_bytes": 16,
        "preview": "hello workspace\n",
        "truncated_preview": False,
    }
    assert (workspace / "docs" / "new.txt").read_text(encoding="utf-8") == "hello workspace\n"


def test_write_dev_task_workspace_file_rejects_non_writable_target(tmp_path: Path):
    session = AsyncMock()
    workspace = _workspace_fixture(tmp_path)
    task = _task_row(status="running", workspace_path=str(workspace), target_paths=["docs/guide.md"])

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/workspace/write",
            headers={"X-Project-Id": "proj_1"},
            json={"path": "docs/new.txt", "content": "blocked"},
        )

    assert resp.status_code == 400
    assert "not writable" in resp.json()["detail"]


def test_patch_dev_task_workspace_file_applies_single_occurrence_edit(tmp_path: Path):
    session = AsyncMock()
    workspace = _workspace_fixture(tmp_path)
    task = _task_row(status="running", workspace_path=str(workspace), target_paths=["docs/guide.md"])

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/workspace/patch",
            headers={"X-Project-Id": "proj_1"},
            json={"path": "docs/guide.md", "search_text": "beta", "replace_text": "delta"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["path"] == "docs/guide.md"
    assert body["replacements"] == 1
    assert body["truncated_preview"] is False
    assert "+delta" in body["diff_preview"]
    assert (workspace / "docs" / "guide.md").read_text(encoding="utf-8") == "alpha\ndelta\ngamma\n"


def test_patch_dev_task_workspace_file_rejects_ambiguous_match(tmp_path: Path):
    session = AsyncMock()
    workspace = _workspace_fixture(tmp_path)
    task = _task_row(status="running", workspace_path=str(workspace), target_paths=["docs/notes.txt"])

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/workspace/patch",
            headers={"X-Project-Id": "proj_1"},
            json={"path": "docs/notes.txt", "search_text": "needle", "replace_text": "thread"},
        )

    assert resp.status_code == 400
    assert "multiple locations" in resp.json()["detail"]


def test_apply_dev_task_patch_prevents_double_apply():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row(
        status="applied",
        workspace_path="/sandbox/tasks/task_1/repo",
        patch_manifest={"patch_path": "/sandbox/tasks/task_1/artifacts/changes.patch"},
    )

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)):
        client = _client(session)
        resp = client.post(
            "/dev-tasks/task_1/approval",
            headers={"X-Project-Id": "proj_1"},
            json={"approved": True, "approved_by": "keeper:proj_1"},
        )

    assert resp.status_code == 409
    assert resp.json()["detail"] == "Dev task is not awaiting approval"


def test_get_dev_task_rejects_cross_project_access():
    session = AsyncMock()

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=None)):
        client = _client(session)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_2"})

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Dev task not found"


def test_healthz_reports_sandbox_role():
    session = AsyncMock()
    client = _client(session)

    resp = client.get("/healthz")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "role": "sandbox"}


def test_real_dev_task_lifecycle_reaches_awaiting_approval_and_applies_patch(tmp_path: Path):
    with real_sandbox_harness(tmp_path) as harness:
        client = TestClient(harness.app)

        created = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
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

        statuses = [created_payload["status"]]
        final_payload = created_payload
        for _ in range(80):
            fetched = client.get(f"/dev-tasks/{task_id}", headers={"X-Project-Id": "proj_1"})
            assert fetched.status_code == 200
            final_payload = fetched.json()
            statuses.append(final_payload["status"])
            if final_payload["status"] == "awaiting_approval":
                break
            sleep(0.05)
        else:
            raise AssertionError(f"Task {task_id} never reached awaiting_approval: {statuses}")

        assert statuses[0] == "running"
        assert "awaiting_approval" in statuses
        assert final_payload["patch_manifest"] is not None
        assert final_payload["patch_manifest"]["changed_files"] == ["tracked.txt"]

        artifacts = client.get(f"/dev-tasks/{task_id}/artifacts", headers={"X-Project-Id": "proj_1"})
        assert artifacts.status_code == 200
        artifact_kinds = {item["kind"] for item in artifacts.json()}
        assert {"summary", "command_log", "changed_files", "patch"} <= artifact_kinds

        runtime_events = client.get(
            f"/dev-tasks/{task_id}/runtime-events",
            headers={"X-Project-Id": "proj_1"},
        )
        assert runtime_events.status_code == 200
        event_kinds = {item["event_kind"] for item in runtime_events.json()["items"]}
        assert {"lifecycle", "stdout", "artifact_ready"} <= event_kinds

        assert harness.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "before\n"

        approved = client.post(
            f"/dev-tasks/{task_id}/approval",
            headers={"X-Project-Id": "proj_1"},
            json={"approved": True, "approved_by": "keeper:proj_1", "comment": "Ship it"},
        )

        assert approved.status_code == 200
        approved_payload = approved.json()
        assert approved_payload["status"] == "applied"
        assert approved_payload["latest_event"]["event_type"] == "applied"
        assert harness.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "after\n"
        harness.session.commit.assert_awaited()


def test_real_dev_task_resume_recovers_stale_work_run_in_place(tmp_path: Path):
    attempt_marker = tmp_path / "attempt.txt"

    def command_factory(task_spec: DevTaskSpec) -> CommandSpec:
        target_path = task_spec.target_paths[0] if task_spec.target_paths else "tracked.txt"
        script = "\n".join(
            [
                "from pathlib import Path",
                f"marker = Path({str(attempt_marker)!r})",
                "attempt = int(marker.read_text(encoding='utf-8')) + 1 if marker.exists() else 1",
                "marker.write_text(str(attempt), encoding='utf-8')",
                f"path = Path({target_path!r})",
                "path.parent.mkdir(parents=True, exist_ok=True)",
                "text = 'first attempt\\n' if attempt == 1 else 'second attempt\\n'",
                "path.write_text(text, encoding='utf-8')",
                "print(f'attempt {attempt}: wrote {path.as_posix()}')",
            ]
        )
        return CommandSpec(
            task_id=task_spec.task_id,
            command=["python3", "-c", script],
            cwd=str(task_spec.workspace_path),
            target_paths=list(task_spec.target_paths),
            timeout_seconds=30,
            source_workspace_path=task_spec.source_workspace_path,
            requested_workspace_path=task_spec.requested_workspace_path,
        )

    with real_sandbox_harness(tmp_path, command_factory=command_factory) as harness:
        client = TestClient(harness.app)

        created = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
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
        task_id = created.json()["id"]

        checkpoint = client.post(
            f"/dev-tasks/{task_id}/checkpoints",
            headers={"X-Project-Id": "proj_1"},
            json={
                "phase": "implement",
                "phase_label": "Implementing change",
                "progress_percent": 45,
                "summary": "First attempt made progress before the worker went stale.",
            },
        )
        assert checkpoint.status_code == 200
        assert harness.store.checkpoints[task_id][0].phase == "implement"

        first_payload = created.json()
        for _ in range(80):
            fetched = client.get(f"/dev-tasks/{task_id}", headers={"X-Project-Id": "proj_1"})
            assert fetched.status_code == 200
            first_payload = fetched.json()
            if first_payload["status"] == "awaiting_approval":
                break
            sleep(0.05)
        else:
            raise AssertionError(f"Task {task_id} never produced first-attempt review artifacts")

        first_patch_path = Path(first_payload["patch_manifest"]["patch_path"])
        assert "+first attempt" in first_patch_path.read_text(encoding="utf-8")

        task = harness.store.tasks[task_id]
        task.status = "stale"
        task.result_summary = "Worker heartbeat expired."
        task.finished_at = datetime(2026, 4, 2, 10, 5, 0)

        resumed = client.post(f"/dev-tasks/{task_id}/resume", headers={"X-Project-Id": "proj_1"})
        assert resumed.status_code == 200
        resumed_payload = resumed.json()
        assert resumed_payload["id"] == task_id
        assert resumed_payload["status"] == "running"
        assert resumed_payload["patch_manifest"] is None
        assert resumed_payload["latest_event"]["event_type"] == "running"

        attempts = harness.store.sandbox_attempts[task_id]
        assert [attempt.attempt_no for attempt in attempts] == [1, 2]
        assert harness.store.sandbox_runs[task_id].backend_run_id == task_id
        assert harness.store.events[task_id][-2].event_type == "resumed"

        final_payload = resumed_payload
        for _ in range(80):
            fetched = client.get(f"/dev-tasks/{task_id}", headers={"X-Project-Id": "proj_1"})
            assert fetched.status_code == 200
            final_payload = fetched.json()
            if final_payload["status"] == "awaiting_approval":
                break
            sleep(0.05)
        else:
            raise AssertionError(f"Task {task_id} never produced resumed-attempt review artifacts")

        assert final_payload["id"] == task_id
        assert final_payload["patch_manifest"]["changed_files"] == ["tracked.txt"]
        resumed_patch_path = Path(final_payload["patch_manifest"]["patch_path"])
        resumed_patch = resumed_patch_path.read_text(encoding="utf-8")
        assert "+second attempt" in resumed_patch

        runtime_events = client.get(
            f"/dev-tasks/{task_id}/runtime-events",
            headers={"X-Project-Id": "proj_1"},
        )
        assert runtime_events.status_code == 200
        lifecycle_payloads = [
            item["payload"]
            for item in runtime_events.json()["items"]
            if item["event_kind"] == "lifecycle"
        ]
        assert any(payload.get("phase") == "implement" for payload in lifecycle_payloads)
        assert any(payload.get("checkpoint_sequence_no") == 1 for payload in lifecycle_payloads)
        assert any(payload.get("durable") is True for payload in lifecycle_payloads)
        assert attempt_marker.read_text(encoding="utf-8") == "2"
