"""Tests for sandbox service tracing integration."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.container.dev_task_backends import DevTaskSpec
from hive.sandbox.service import SandboxCommandService, SandboxServiceConfig
from hive.sandbox.types import ArtifactRef, CommandResult, CommandSpec, SandboxProfile, SandboxTask
from hive.tracing import set_trace_id


def _session_factory(session: AsyncMock) -> MagicMock:
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    return MagicMock(return_value=session)


def _sandbox_row(log_root: str) -> MagicMock:
    row = MagicMock()
    row.project_id = "proj_1"
    row.backend = "codex"
    row.status = "running"
    row.log_root = log_root
    return row


@dataclass
class _ProtocolBackend:
    task: SandboxTask
    received_profile: SandboxProfile | None = None

    async def create_task(
        self,
        *,
        project_id: str,
        profile: SandboxProfile,
        command: CommandSpec,
    ) -> SandboxTask:
        assert project_id == "proj_1"
        assert profile.backend == "codex"
        assert command.command[:3] == [sys.executable, "-m", "hive.sandbox.codex_exec_wrapper"]
        assert "--" in command.command
        command_start = command.command.index("--") + 1
        assert command.command[command_start : command_start + 2] == ["codex", "exec"]
        assert "--cd" in command.command
        assert "--cwd" not in command.command
        assert "--task-file" not in command.command
        self.received_profile = profile
        return self.task

    async def get_task(self, task_id: str) -> SandboxTask:
        return self.task

    async def cancel_task(self, task_id: str) -> None:
        return None

    async def get_result(self, task_id: str) -> CommandResult:
        return CommandResult()

    async def list_artifacts(self, task_id: str) -> list[ArtifactRef]:
        return []

    async def read_artifact(self, artifact_id: str) -> bytes:
        return b""


@pytest.mark.asyncio
async def test_list_runtime_events_flushes_execution_spans(tmp_path: Path):
    stdout_path = tmp_path / "command.stdout.log"
    stdout_path.write_text("line one\nline two\n", encoding="utf-8")

    backend = AsyncMock()
    backend.get_task = AsyncMock(
        return_value=SandboxTask(
            task_id="task_1",
            backend="local",
            status="running",
            created_at=datetime(2026, 4, 3, 12, 0, 0),
            updated_at=datetime(2026, 4, 3, 12, 0, 5),
        )
    )
    backend.list_artifacts = AsyncMock(return_value=[])

    session = AsyncMock()
    service = SandboxCommandService(
        session_factory=_session_factory(session),
        backends={"codex": backend},
    )

    set_trace_id("trace_runtime_events")

    with (
        patch("hive.sandbox.service.get_sandbox_run", AsyncMock(return_value=_sandbox_row(str(tmp_path)))),
        patch("hive.sandbox.service.list_dev_task_checkpoints", AsyncMock(return_value=[])),
        patch("hive.sandbox.service.flush_spans", AsyncMock()) as flush_spans,
    ):
        events = await service.list_runtime_events("task_1", after_sequence=0)

    assert [event.event_kind for event in events] == ["lifecycle", "lifecycle", "stdout", "stdout"]
    assert events[1].payload["summary"] == "Sandbox workspace prepared."
    assert events[1].payload["phase"] == "workspace_prepared"
    assert events[1].payload["phase_label"] == "Workspace prepared"
    assert events[1].payload["progress_percent"] == 15
    flush_spans.assert_awaited_once()

    spans = flush_spans.await_args.args[0]
    assert [item.operation for item in spans] == ["sandbox.task.list_runtime_events"]
    assert spans[0].project_id == "proj_1"
    assert spans[0].agent_id == "sandbox:task_1"
    assert spans[0].run_id == "task_1"
    assert spans[0].trace_id == "trace_runtime_events"
    assert spans[0].attributes["after_sequence"] == 0


@pytest.mark.asyncio
async def test_list_runtime_events_surfaces_durable_checkpoints(tmp_path: Path):
    backend = AsyncMock()
    backend.get_task = AsyncMock(
        return_value=SandboxTask(
            task_id="task_1",
            backend="local",
            status="running",
            created_at=datetime(2026, 4, 3, 12, 0, 0),
            updated_at=datetime(2026, 4, 3, 12, 0, 5),
        )
    )
    backend.list_artifacts = AsyncMock(return_value=[])

    checkpoint = MagicMock()
    checkpoint.sequence_no = 2
    checkpoint.phase = "validating"
    checkpoint.phase_label = "Validating"
    checkpoint.progress_percent = 70
    checkpoint.payload = {"summary": "Running tests", "detail": {"command": "pytest"}}
    checkpoint.created_at = datetime(2026, 4, 3, 12, 0, 3)

    session = AsyncMock()
    service = SandboxCommandService(
        session_factory=_session_factory(session),
        backends={"codex": backend},
    )

    with (
        patch("hive.sandbox.service.get_sandbox_run", AsyncMock(return_value=_sandbox_row(str(tmp_path)))),
        patch("hive.sandbox.service.list_dev_task_checkpoints", AsyncMock(return_value=[checkpoint])),
        patch("hive.sandbox.service.flush_spans", AsyncMock()),
    ):
        events = await service.list_runtime_events("task_1", after_sequence=20)

    assert [event.sequence_no for event in events] == [102]
    assert events[0].event_kind == "lifecycle"
    assert events[0].created_at == datetime(2026, 4, 3, 12, 0, 3)
    assert events[0].payload == {
        "summary": "Running tests",
        "detail": {"command": "pytest"},
        "status": "running",
        "backend": "codex",
        "phase": "validating",
        "phase_label": "Validating",
        "progress_percent": 70,
        "checkpoint_sequence_no": 2,
        "durable": True,
        "checkpoint_payload": {"summary": "Running tests", "detail": {"command": "pytest"}},
    }


@pytest.mark.asyncio
async def test_record_checkpoint_persists_and_returns_runtime_event(tmp_path: Path):
    session = AsyncMock()
    session.commit = AsyncMock()
    checkpoint = MagicMock()
    checkpoint.sequence_no = 3
    checkpoint.phase = "implementing"
    checkpoint.phase_label = "Implementing"
    checkpoint.progress_percent = 55
    checkpoint.payload = {"summary": "Editing files"}
    checkpoint.created_at = datetime(2026, 4, 3, 12, 0, 4)

    service = SandboxCommandService(
        session_factory=_session_factory(session),
        backends={"codex": AsyncMock()},
    )

    with (
        patch("hive.sandbox.service.get_sandbox_run", AsyncMock(return_value=_sandbox_row(str(tmp_path)))),
        patch(
            "hive.sandbox.service.create_dev_task_checkpoint",
            AsyncMock(return_value=checkpoint),
        ) as create_checkpoint,
        patch("hive.sandbox.service.flush_spans", AsyncMock()),
    ):
        event = await service.record_checkpoint(
            "task_1",
            phase="implementing",
            phase_label="Implementing",
            progress_percent=55,
            payload={"summary": "Editing files"},
        )

    create_checkpoint.assert_awaited_once_with(
        session,
        task_id="task_1",
        project_id="proj_1",
        phase="implementing",
        phase_label="Implementing",
        progress_percent=55,
        payload={"summary": "Editing files"},
    )
    session.commit.assert_awaited_once()
    assert event is not None
    assert event.sequence_no == 103
    assert event.payload["durable"] is True
    assert event.payload["checkpoint_sequence_no"] == 3
    assert event.payload["checkpoint_payload"] == {"summary": "Editing files"}
    assert event.payload["summary"] == "Editing files"


@pytest.mark.asyncio
async def test_start_task_accepts_protocol_backend_without_local_backend_dependency(tmp_path: Path):
    session = AsyncMock()
    session.add = MagicMock()
    task = SandboxTask(
        task_id="task_1",
        backend="local",
        status="running",
        run_id="run_1",
        pid=123,
        workspace_path=str(tmp_path / "repo"),
        scratch_path=str(tmp_path / "scratch"),
        artifact_root=str(tmp_path / "artifacts"),
        log_root=str(tmp_path / "logs"),
        created_at=datetime(2026, 4, 3, 12, 0, 0),
        updated_at=datetime(2026, 4, 3, 12, 0, 5),
    )
    backend = _ProtocolBackend(task=task)
    service = SandboxCommandService(
        session_factory=_session_factory(session),
        backends={"codex": backend},
    )
    task_spec = MagicMock(
        task_id="task_1",
        project_id="proj_1",
        backend="codex",
        network_mode="restricted",
        target_paths=["server/hive/sandbox"],
        workspace_path=str(tmp_path / "repo"),
        prompt="Summarize the repository changes.",
    )

    with (
        patch("hive.sandbox.service.create_sandbox_run", AsyncMock()) as create_run,
        patch("hive.sandbox.service.create_sandbox_run_attempt", AsyncMock()) as create_attempt,
    ):
        status = await service.start_task(task_spec)

    assert status.task_id == "task_1"
    assert status.backend == "codex"
    assert status.state == "running"
    create_run.assert_awaited_once()
    create_attempt.assert_awaited_once()
    assert create_run.await_args.kwargs["execution_class"] == "sandbox_local"
    assert create_attempt.await_args.kwargs["backend_run_id"] == "run_1"
    assert create_attempt.await_args.kwargs["execution_class"] == "sandbox_local"


@pytest.mark.asyncio
async def test_start_task_persists_networked_execution_class(tmp_path: Path):
    session = AsyncMock()
    session.add = MagicMock()
    task = SandboxTask(
        task_id="task_2",
        backend="local",
        status="running",
        run_id="run_2",
        created_at=datetime(2026, 4, 3, 12, 0, 0),
        updated_at=datetime(2026, 4, 3, 12, 0, 5),
    )
    backend = _ProtocolBackend(task=task)
    service = SandboxCommandService(
        session_factory=_session_factory(session),
        backends={"codex": backend},
    )
    task_spec = MagicMock(
        task_id="task_2",
        project_id="proj_1",
        backend="codex",
        network_mode="allowlisted",
        target_paths=["server/hive/sandbox"],
        workspace_path=str(tmp_path / "repo"),
    )

    with (
        patch("hive.sandbox.service.create_sandbox_run", AsyncMock()) as create_run,
        patch("hive.sandbox.service.create_sandbox_run_attempt", AsyncMock()),
    ):
        await service.start_task(task_spec)

    assert create_run.await_args.kwargs["execution_class"] == "sandbox_networked"
    assert backend.received_profile is not None
    assert backend.received_profile.mode == "custom"
    assert backend.received_profile.execution_class == "sandbox_networked"


@pytest.mark.asyncio
async def test_start_task_flushes_execution_class_observability(tmp_path: Path):
    session = AsyncMock()
    session.add = MagicMock()
    task = SandboxTask(
        task_id="task_3",
        backend="local",
        status="running",
        run_id="run_3",
        created_at=datetime(2026, 4, 3, 12, 0, 0),
        updated_at=datetime(2026, 4, 3, 12, 0, 5),
    )
    backend = _ProtocolBackend(task=task)
    service = SandboxCommandService(
        session_factory=_session_factory(session),
        backends={"codex": backend},
    )
    task_spec = MagicMock(
        task_id="task_3",
        project_id="proj_1",
        backend="codex",
        network_mode="allowlisted",
        target_paths=["server/hive/sandbox"],
        workspace_path=str(tmp_path / "repo"),
    )

    with (
        patch("hive.sandbox.service.create_sandbox_run", AsyncMock()),
        patch("hive.sandbox.service.create_sandbox_run_attempt", AsyncMock()),
        patch("hive.sandbox.service.flush_spans", AsyncMock()) as flush_spans,
    ):
        await service.start_task(task_spec)

    flush_spans.assert_awaited_once()
    spans = flush_spans.await_args.args[0]
    assert len(spans) == 1
    assert spans[0].operation == "sandbox.task.start"
    assert spans[0].attributes["execution_class"] == "sandbox_networked"
    assert spans[0].attributes["persisted_output"] is True


@pytest.mark.asyncio
async def test_resume_task_uses_latest_checkpoint_and_persists_new_attempt(tmp_path: Path):
    session = AsyncMock()
    session.add = MagicMock()
    checkpoint = MagicMock()
    checkpoint.sequence_no = 2
    checkpoint.phase = "validating"
    checkpoint.phase_label = "Validating"
    checkpoint.progress_percent = 70
    checkpoint.payload = {"summary": "Tests are running"}
    checkpoint.created_at = datetime(2026, 4, 3, 12, 0, 3)
    task = SandboxTask(
        task_id="task_1",
        backend="local",
        status="running",
        run_id="run_resume",
        pid=456,
        workspace_path=str(tmp_path / "repo"),
        scratch_path=str(tmp_path / "scratch"),
        artifact_root=str(tmp_path / "artifacts"),
        log_root=str(tmp_path / "logs"),
        created_at=datetime(2026, 4, 3, 12, 10, 0),
        updated_at=datetime(2026, 4, 3, 12, 10, 5),
    )
    backend = AsyncMock()
    backend.create_task = AsyncMock(return_value=task)
    service = SandboxCommandService(
        session_factory=_session_factory(session),
        backends={"codex": backend},
    )
    task_spec = DevTaskSpec(
        task_id="task_1",
        project_id="proj_1",
        requested_by="pm_user",
        requested_via_agent_id="keeper:proj_1",
        backend="codex",
        task_type="modify_skill",
        network_mode="disabled",
        workspace_path=str(tmp_path / "repo"),
        target_paths=["server/hive/sandbox"],
        prompt="Finish the implementation.",
        acceptance_criteria=["Tests pass"],
    )

    with (
        patch("hive.sandbox.service.get_sandbox_run", AsyncMock(return_value=_sandbox_row(str(tmp_path)))),
        patch("hive.sandbox.service.list_dev_task_checkpoints", AsyncMock(return_value=[checkpoint])),
        patch("hive.sandbox.service.update_sandbox_run_current_metadata", AsyncMock()) as update_current,
        patch("hive.sandbox.service.create_sandbox_run_attempt", AsyncMock()) as create_attempt,
        patch("hive.sandbox.service.flush_spans", AsyncMock()),
    ):
        status = await service.resume_task(task_spec)

    assert status.task_id == "task_1"
    assert status.state == "running"
    command = backend.create_task.await_args.kwargs["command"]
    assert "Resume this existing Work Run in place." in command.prompt_text
    assert "Latest durable checkpoint:" in command.prompt_text
    assert "Tests are running" in command.prompt_text
    update_current.assert_awaited_once()
    assert update_current.await_args.kwargs["backend_run_id"] == "run_resume"
    assert update_current.await_args.kwargs["finished_at"] is None
    create_attempt.assert_awaited_once()
    assert create_attempt.await_args.kwargs["backend_run_id"] == "run_resume"


def test_command_for_spec_builds_relay_helper_command_when_enabled(tmp_path: Path) -> None:
    task_spec = MagicMock(
        task_id="task_helper",
        project_id="proj_1",
        backend="codex",
        network_mode="restricted",
        target_paths=["server/hive/sandbox"],
        workspace_path=str(tmp_path / "task_helper" / "repo"),
        prompt="Summarize the repository changes.",
        source_workspace_path=None,
        timeout_seconds=7200,
    )

    service = SandboxCommandService(
        session_factory=lambda: None,
        codex_execution_mode="relay_helper",
    )
    command = service._command_for_spec(task_spec)

    assert command.command == [
        sys.executable,
        "-m",
        "hive.sandbox.relay_helper",
        "--model",
        "qwen3-max",
        "--task-file",
        str(tmp_path / "task_helper" / "prompt.txt"),
        "--max-tokens",
        "4096",
        "--target-path",
        "server/hive/sandbox",
    ]
    assert command.prompt_text == (
        "You are running non-interactively inside the task workspace.\n"
        "Apply the requested change directly in the workspace and stop once the edit is done.\n"
        "Do not only describe the action.\n"
        "Use shell or patch-editing actions to change files now.\n"
        "Do not stop after planning or explanation.\n"
        "Prefer to limit changes to: server/hive/sandbox.\n"
        "Before finishing, make sure `git diff --name-only -- server/hive/sandbox` shows a reviewable change.\n\n"
        "Requested task:\n"
        "Summarize the repository changes."
    )
    assert command.relay is not None
    assert command.relay.task_id == "task_helper"
    assert command.relay.project_id == "proj_1"
    assert command.relay.backend == "sandbox-relay-helper"
    assert command.relay.allowed_models == ["qwen3-max"]
    assert command.timeout_seconds == 7200
    assert command.relay.expires_in_seconds == 7200
    assert str(Path(__file__).resolve().parents[2]) in command.env["PYTHONPATH"]


def test_command_for_spec_builds_deterministic_proof_command(tmp_path: Path) -> None:
    task_spec = MagicMock(
        task_id="task_proof",
        project_id="proj_1",
        backend="codex",
        network_mode="disabled",
        target_paths=["tracked.txt"],
        workspace_path=str(tmp_path / "task_proof" / "repo"),
        prompt="Update tracked.txt.",
        source_workspace_path=None,
        requested_workspace_path=None,
        timeout_seconds=60,
    )

    service = SandboxCommandService(
        session_factory=lambda: None,
        codex_execution_mode="deterministic_proof",
    )
    command = service._command_for_spec(task_spec)

    assert command.command[:2] == [sys.executable, "-c"]
    assert "deterministic proof attempt" in command.command[2]
    assert "tracked.txt" in command.command[2]
    assert command.cwd == str(tmp_path / "task_proof" / "repo")
    assert command.target_paths == ["tracked.txt"]
    assert command.timeout_seconds == 60
    assert command.env["HIVE_WORK_RUN_PROJECT_ID"] == "proj_1"
    assert command.prompt_text is not None
    assert "Update tracked.txt." in command.prompt_text


def test_deterministic_proof_command_persists_attempt_counter(tmp_path: Path) -> None:
    workspace_path = tmp_path / "task_proof" / "repo"
    workspace_path.mkdir(parents=True)
    task_spec = MagicMock(
        task_id="task_proof",
        project_id="proj_1",
        backend="codex",
        network_mode="disabled",
        target_paths=["tracked.txt"],
        workspace_path=str(workspace_path),
        prompt="Update tracked.txt.",
        source_workspace_path=None,
        requested_workspace_path=None,
        timeout_seconds=60,
    )
    service = SandboxCommandService(
        session_factory=lambda: None,
        codex_execution_mode="deterministic_proof",
    )
    command = service._command_for_spec(task_spec)

    for _ in range(2):
        subprocess.run(
            command.command,
            cwd=command.cwd,
            check=True,
            capture_output=True,
            text=True,
        )

    assert (workspace_path / "tracked.txt").read_text(encoding="utf-8") == "deterministic proof attempt 2\n"
    assert (workspace_path.parent / "scratch" / "deterministic-proof-attempt.txt").read_text(
        encoding="utf-8"
    ) == "2"


def test_direct_cli_prompt_includes_governed_research_policy() -> None:
    task_spec = MagicMock(
        target_paths=["deliverables/openclaw.pptx"],
        acceptance_criteria=["Cite sources in speaker notes"],
        prompt="Research OpenClaw and create a deck.",
        execution_intent={
            "requires_research": True,
            "research_policy": {
                "mode": "governed_web_research",
                "allowed_domains": ["docs.openclaw.ai"],
                "citation_required": True,
            },
        },
    )

    prompt = SandboxCommandService._build_direct_cli_prompt(task_spec)

    assert "Research governance:" in prompt
    assert "Fresh external research is allowed only through governed sandbox networking." in prompt
    assert "Allowed research domains: docs.openclaw.ai." in prompt
    assert "Cite the sources used in the generated artifact or review notes." in prompt


def test_direct_cli_prompt_includes_progress_checkpoint_instructions() -> None:
    task_spec = MagicMock(
        target_paths=["deliverables/openclaw.pptx"],
        acceptance_criteria=[],
        prompt="Create a deck.",
        execution_intent={"checkpoint_interval_seconds": 300},
    )

    prompt = SandboxCommandService._build_direct_cli_prompt(task_spec)

    assert "Progress checkpoints:" in prompt
    assert "publish a progress checkpoint about every 300 seconds" in prompt
    assert "$HIVE_WORK_RUN_CHECKPOINT_URL" in prompt
    assert "phase, phase_label, progress_percent, summary" in prompt


def test_command_for_spec_uses_configured_codex_model_for_direct_cli(tmp_path: Path) -> None:
    task_spec = MagicMock(
        task_id="task_model_override",
        project_id="proj_1",
        backend="codex",
        network_mode="restricted",
        target_paths=["server/hive/sandbox"],
        workspace_path=str(tmp_path / "task_model_override" / "repo"),
        prompt="Summarize the repository changes.",
        source_workspace_path=None,
    )

    service = SandboxCommandService(
        session_factory=lambda: None,
        codex_model="gpt-5.4",
    )
    command = service._command_for_spec(task_spec)

    assert command.command == [
        sys.executable,
        "-m",
        "hive.sandbox.codex_exec_wrapper",
        "--max-attempts",
        "3",
        "--retry-delay-sec",
        "2.0",
        "--",
        "codex",
        "exec",
        "--model",
        "gpt-5.4",
        "--full-auto",
        "--cd",
        str(tmp_path / "task_model_override" / "repo"),
        (
            "You are running non-interactively inside the task workspace.\n"
            "Apply the requested change directly in the workspace and stop once the edit is done.\n"
            "Do not only describe the action.\n"
            "Use shell or patch-editing actions to change files now.\n"
            "Do not stop after planning or explanation.\n"
            "Prefer to limit changes to: server/hive/sandbox.\n"
            "Before finishing, make sure `git diff --name-only -- server/hive/sandbox` shows a reviewable change.\n\n"
            "Requested task:\n"
            "Summarize the repository changes."
        ),
    ]


def test_command_for_spec_uses_task_runtime_budget(tmp_path: Path) -> None:
    task_spec = MagicMock(
        task_id="task_budget",
        project_id="proj_1",
        backend="codex",
        network_mode="restricted",
        target_paths=["server/hive/sandbox"],
        workspace_path=str(tmp_path / "task_budget" / "repo"),
        prompt="Summarize the repository changes.",
        source_workspace_path=None,
        requested_workspace_path=None,
        timeout_seconds=7200,
    )

    service = SandboxCommandService(session_factory=lambda: None)
    command = service._command_for_spec(task_spec)

    assert command.timeout_seconds == 7200


def test_command_for_spec_grants_workspace_write_for_direct_cli(tmp_path: Path) -> None:
    task_spec = MagicMock(
        task_id="task_workspace_write",
        project_id="proj_1",
        backend="codex",
        network_mode="restricted",
        target_paths=["server/hive/sandbox"],
        workspace_path=str(tmp_path / "task_workspace_write" / "repo"),
        prompt="Summarize the repository changes.",
        source_workspace_path=None,
    )

    service = SandboxCommandService(session_factory=lambda: None)
    command = service._command_for_spec(task_spec)

    assert command.command == [
        sys.executable,
        "-m",
        "hive.sandbox.codex_exec_wrapper",
        "--max-attempts",
        "3",
        "--retry-delay-sec",
        "2.0",
        "--",
        "codex",
        "exec",
        "--model",
        "qwen3-max",
        "--full-auto",
        "--cd",
        str(tmp_path / "task_workspace_write" / "repo"),
        (
            "You are running non-interactively inside the task workspace.\n"
            "Apply the requested change directly in the workspace and stop once the edit is done.\n"
            "Do not only describe the action.\n"
            "Use shell or patch-editing actions to change files now.\n"
            "Do not stop after planning or explanation.\n"
            "Prefer to limit changes to: server/hive/sandbox.\n"
            "Before finishing, make sure `git diff --name-only -- server/hive/sandbox` shows a reviewable change.\n\n"
            "Requested task:\n"
            "Summarize the repository changes."
        ),
    ]


def test_command_for_spec_uses_configured_codex_sandbox_mode_for_direct_cli(tmp_path: Path) -> None:
    task_spec = MagicMock(
        task_id="task_sandbox_mode_override",
        project_id="proj_1",
        backend="codex",
        network_mode="restricted",
        target_paths=["server/hive/sandbox"],
        workspace_path=str(tmp_path / "task_sandbox_mode_override" / "repo"),
        prompt="Summarize the repository changes.",
        source_workspace_path=None,
    )

    service = SandboxCommandService(
        session_factory=lambda: None,
        codex_sandbox_mode="danger-full-access",
    )
    command = service._command_for_spec(task_spec)

    assert command.command == [
        sys.executable,
        "-m",
        "hive.sandbox.codex_exec_wrapper",
        "--max-attempts",
        "3",
        "--retry-delay-sec",
        "2.0",
        "--",
        "codex",
        "exec",
        "--model",
        "qwen3-max",
        "--sandbox",
        "danger-full-access",
        "--cd",
        str(tmp_path / "task_sandbox_mode_override" / "repo"),
        (
            "You are running non-interactively inside the task workspace.\n"
            "Apply the requested change directly in the workspace and stop once the edit is done.\n"
            "Do not only describe the action.\n"
            "Use shell or patch-editing actions to change files now.\n"
            "Do not stop after planning or explanation.\n"
            "Prefer to limit changes to: server/hive/sandbox.\n"
            "Before finishing, make sure `git diff --name-only -- server/hive/sandbox` shows a reviewable change.\n\n"
            "Requested task:\n"
            "Summarize the repository changes."
        ),
    ]


def test_command_for_spec_uses_configured_codex_model_for_relay_helper(tmp_path: Path) -> None:
    task_spec = MagicMock(
        task_id="task_helper_model_override",
        project_id="proj_1",
        backend="codex",
        network_mode="restricted",
        target_paths=["server/hive/sandbox"],
        workspace_path=str(tmp_path / "task_helper_model_override" / "repo"),
        prompt="Summarize the repository changes.",
        source_workspace_path=None,
    )

    service = SandboxCommandService(
        session_factory=lambda: None,
        codex_execution_mode="relay_helper",
        codex_model="gpt-5.4",
    )
    command = service._command_for_spec(task_spec)

    assert command.command == [
        sys.executable,
        "-m",
        "hive.sandbox.relay_helper",
        "--model",
        "gpt-5.4",
        "--task-file",
        str(tmp_path / "task_helper_model_override" / "prompt.txt"),
        "--max-tokens",
        "4096",
        "--target-path",
        "server/hive/sandbox",
    ]
    assert command.prompt_text == (
        "You are running non-interactively inside the task workspace.\n"
        "Apply the requested change directly in the workspace and stop once the edit is done.\n"
        "Do not only describe the action.\n"
        "Use shell or patch-editing actions to change files now.\n"
        "Do not stop after planning or explanation.\n"
        "Prefer to limit changes to: server/hive/sandbox.\n"
        "Before finishing, make sure `git diff --name-only -- server/hive/sandbox` shows a reviewable change.\n\n"
        "Requested task:\n"
        "Summarize the repository changes."
    )
    assert command.relay is not None
    assert command.relay.allowed_models == ["gpt-5.4"]


def test_build_direct_cli_prompt_adds_explicit_command_for_exact_file_content_update() -> None:
    task_spec = MagicMock(
        target_paths=["tracked.txt"],
        acceptance_criteria=["tracked.txt content is exactly after followed by one trailing newline"],
        prompt="Edit tracked.txt so the complete file content is exactly: after\\nDo not change any other file.",
    )

    prompt = SandboxCommandService._build_direct_cli_prompt(task_spec)

    assert "Required action:" in prompt
    assert "Run `/bin/zsh -lc 'python3 -c " in prompt
    assert 'Path(\\"tracked.txt\\").write_bytes' in prompt
    assert "YWZ0ZXIK" in prompt
    assert "Do not only describe the action." in prompt


def test_command_for_spec_defaults_to_scrubbed_codex_auth_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-parent-secret")
    task_spec = MagicMock(
        task_id="task_scrubbed",
        project_id="proj_1",
        backend="codex",
        network_mode="restricted",
        target_paths=["server/hive/sandbox"],
        workspace_path=str(tmp_path / "task_scrubbed" / "repo"),
        prompt="Summarize the repository changes.",
        source_workspace_path=None,
    )

    service = SandboxCommandService(session_factory=lambda: None)
    command = service._command_for_spec(task_spec)

    assert "OPENAI_API_KEY" not in command.env
    assert command.env["HIVE_WORK_RUN_CHECKPOINT_URL"].endswith("/dev-tasks/task_scrubbed/checkpoints")
    assert command.env["HIVE_WORK_RUN_PROJECT_ID"] == "proj_1"
    assert command.secret_env_keys == []


def test_command_for_spec_passes_only_opt_in_codex_provider_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-runtime-secret")
    monkeypatch.setenv("QWEN_API_KEY", "")
    monkeypatch.setenv("HIVE_INTERNAL_SECRET", "must-not-pass")
    task_spec = MagicMock(
        task_id="task_env_auth",
        project_id="proj_1",
        backend="codex",
        network_mode="restricted",
        target_paths=["server/hive/sandbox"],
        workspace_path=str(tmp_path / "task_env_auth" / "repo"),
        prompt="Summarize the repository changes.",
        source_workspace_path=None,
    )

    service = SandboxCommandService(
        session_factory=lambda: None,
        codex_auth_mode="env",
        codex_auth_env_allowlist=("OPENAI_API_KEY", "QWEN_API_KEY", "HIVE_INTERNAL_SECRET"),
    )
    command = service._command_for_spec(task_spec)

    assert command.env == {
        "HIVE_WORK_RUN_CHECKPOINT_URL": "http://127.0.0.1:8091/dev-tasks/task_env_auth/checkpoints",
        "HIVE_WORK_RUN_PROJECT_ID": "proj_1",
        "OPENAI_API_KEY": "sk-runtime-secret",
    }
    assert command.secret_env_keys == ["OPENAI_API_KEY"]


def test_default_backends_attach_gateway_relay_client_when_helper_mode_enabled() -> None:
    service = SandboxCommandService(
        session_factory=lambda: None,
        codex_execution_mode="relay_helper",
    )

    backend = service._backend_for_name("codex")
    assert getattr(backend, "_relay_client", None) is not None


@pytest.mark.asyncio
async def test_poll_task_marks_stale_when_heartbeat_expires() -> None:
    session = AsyncMock()
    session.add = MagicMock()
    backend = AsyncMock()
    backend.get_task = AsyncMock(
        return_value=SandboxTask(
            task_id="task_4",
            backend="local",
            status="running",
            updated_at=datetime(2026, 4, 3, 12, 0, 5),
        )
    )
    service = SandboxCommandService(
        session_factory=_session_factory(session),
        backends={"codex": backend},
        config=SandboxServiceConfig(stale_after_seconds=30),
    )
    row = _sandbox_row("/tmp")
    row.last_heartbeat = datetime(2026, 4, 3, 11, 58, 0)

    with (
        patch("hive.sandbox.service.get_sandbox_run", AsyncMock(return_value=row)),
        patch("hive.sandbox.service.get_latest_sandbox_run_attempt", AsyncMock(return_value=None)),
        patch("hive.sandbox.service.update_sandbox_run", AsyncMock()) as update_run,
        patch("hive.sandbox.service.utc_now", return_value=datetime(2026, 4, 3, 12, 0, 0)),
    ):
        status = await service.poll_task("task_4")

    assert status is not None
    assert status.state == "stale"
    assert status.error == "heartbeat_expired"
    assert status.summary == "Sandbox heartbeat expired before the backend reported a terminal result."
    update_run.assert_awaited_once()
    assert update_run.await_args.kwargs["status"] == "stale"
    assert update_run.await_args.kwargs["last_heartbeat"] == datetime(2026, 4, 3, 12, 0, 5)


@pytest.mark.asyncio
async def test_refresh_heartbeat_persists_current_timestamp() -> None:
    session = AsyncMock()
    session.add = MagicMock()
    service = SandboxCommandService(session_factory=_session_factory(session), backends={"codex": AsyncMock()})
    row = _sandbox_row("/tmp")
    now = datetime(2026, 4, 3, 12, 1, 0)

    with (
        patch("hive.sandbox.service.get_sandbox_run", AsyncMock(return_value=row)),
        patch("hive.sandbox.service.get_latest_sandbox_run_attempt", AsyncMock(return_value=None)),
        patch("hive.sandbox.service.update_sandbox_run", AsyncMock()) as update_run,
        patch("hive.sandbox.service.utc_now", return_value=now),
    ):
        await service.refresh_heartbeat("task_5")

    update_run.assert_awaited_once_with(session, row, last_heartbeat=now)
