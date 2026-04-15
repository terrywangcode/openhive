"""Shared test harness for real sandbox lifecycle coverage."""

from __future__ import annotations

import subprocess
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from hive.container.dev_task_runtime import SandboxTaskRuntime
from hive.container.dev_task_workspace import DevTaskWorkspaceManager
from hive.container.sandbox_api import create_app
from hive.sandbox.backends.local import LocalSandboxBackend
from hive.sandbox.local_command_service import SandboxLocalCommandService
from hive.sandbox.service import SandboxCommandService
from hive.sandbox.types import CommandSpec


def _naive_utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _run_git(repo: Path, *args: str) -> None:
    completed = subprocess.run(
        ["git", *args],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {completed.stderr}")


def init_git_repo(repo: Path, *, tracked_file: str = "tracked.txt", content: str = "before\n") -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _run_git(repo, "init", "-q")
    _run_git(repo, "config", "user.name", "OpenHive Tests")
    _run_git(repo, "config", "user.email", "openhive-tests@example.com")
    tracked_path = repo / tracked_file
    tracked_path.parent.mkdir(parents=True, exist_ok=True)
    tracked_path.write_text(content, encoding="utf-8")
    _run_git(repo, "add", tracked_file)
    _run_git(repo, "commit", "-qm", "init")


def _async_context_session() -> AsyncMock:
    session = AsyncMock()
    session.commit = AsyncMock()
    scalar_result = MagicMock()
    scalar_result.first.return_value = None
    execute_result = MagicMock()
    execute_result.scalars.return_value = scalar_result
    session.execute = AsyncMock(return_value=execute_result)
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    return session


@dataclass
class InMemorySandboxStore:
    """Small in-memory persistence shim for sandbox API integration tests."""

    task_counter: int = 0
    event_counter: int = 0
    tasks: dict[str, SimpleNamespace] | None = None
    events: dict[str, list[SimpleNamespace]] | None = None
    sandbox_runs: dict[str, SimpleNamespace] | None = None

    def __post_init__(self) -> None:
        self.tasks = {}
        self.events = {}
        self.sandbox_runs = {}

    async def create_dev_task(
        self,
        _session,
        *,
        project_id: str,
        requested_by: str,
        requested_via_agent_id: str,
        backend: str,
        task_type: str,
        network_mode: str,
        recipe_id: str | None,
        execution_profile_id: str | None,
        target_paths: list[str],
        prompt: str,
        acceptance_criteria: list[str],
        workspace_path: str | None = None,
    ) -> SimpleNamespace:
        self.task_counter += 1
        task_id = f"task_{self.task_counter}"
        now = _naive_utc_now()
        row = SimpleNamespace(
            id=task_id,
            project_id=project_id,
            requested_by=requested_by,
            requested_via_agent_id=requested_via_agent_id,
            backend=backend,
            task_type=task_type,
            status="queued",
            network_mode=network_mode,
            recipe_id=recipe_id,
            execution_profile_id=execution_profile_id,
            workspace_path=workspace_path,
            target_paths=list(target_paths),
            prompt=prompt,
            acceptance_criteria=list(acceptance_criteria),
            result_summary=None,
            patch_manifest=None,
            test_summary=None,
            created_at=now,
            started_at=None,
            finished_at=None,
        )
        self.tasks[task_id] = row
        return row

    async def create_dev_task_event(
        self,
        _session,
        *,
        task_id: str,
        project_id: str,
        event_type: str,
        payload=None,
    ) -> SimpleNamespace:
        self.event_counter += 1
        event = SimpleNamespace(
            id=self.event_counter,
            task_id=task_id,
            project_id=project_id,
            event_type=event_type,
            payload=dict(payload or {}),
            created_at=_naive_utc_now(),
        )
        self.events.setdefault(task_id, []).append(event)
        return event

    async def get_dev_task(self, _session, *, project_id: str, task_id: str) -> SimpleNamespace | None:
        task = self.tasks.get(task_id)
        if task is None or task.project_id != project_id:
            return None
        return task

    async def list_dev_task_events(self, _session, *, project_id: str, task_id: str) -> list[SimpleNamespace]:
        task = self.tasks.get(task_id)
        if task is None or task.project_id != project_id:
            return []
        return list(self.events.get(task_id, []))

    async def create_sandbox_run(
        self,
        _session,
        *,
        task_id: str,
        project_id: str,
        backend: str,
        backend_run_id: str,
        status: str,
        execution_class: str,
        command_argv: list[str],
        workspace_path: str | None = None,
        scratch_path: str | None = None,
        artifact_root: str | None = None,
        log_root: str | None = None,
        pid: int | None = None,
        result_path: str | None = None,
        pid_path: str | None = None,
        cancel_path: str | None = None,
        last_heartbeat: datetime | None = None,
        started_at: datetime | None = None,
    ) -> SimpleNamespace:
        row = SimpleNamespace(
            task_id=task_id,
            project_id=project_id,
            backend=backend,
            backend_run_id=backend_run_id,
            status=status,
            execution_class=execution_class,
            workspace_path=workspace_path,
            scratch_path=scratch_path,
            artifact_root=artifact_root,
            log_root=log_root,
            pid=pid,
            command_argv=list(command_argv),
            result_path=result_path,
            pid_path=pid_path,
            cancel_path=cancel_path,
            last_heartbeat=last_heartbeat,
            started_at=started_at,
            finished_at=None,
            created_at=_naive_utc_now(),
        )
        self.sandbox_runs[task_id] = row
        return row

    async def get_sandbox_run(self, _session, *, task_id: str) -> SimpleNamespace | None:
        return self.sandbox_runs.get(task_id)

    async def update_sandbox_run(
        self,
        _session,
        row: SimpleNamespace,
        *,
        status: str | None = None,
        pid: int | None = None,
        last_heartbeat: datetime | None = None,
        finished_at: datetime | None = None,
    ) -> SimpleNamespace:
        if status is not None:
            row.status = status
        if pid is not None:
            row.pid = pid
        if last_heartbeat is not None:
            row.last_heartbeat = last_heartbeat
        if finished_at is not None:
            row.finished_at = finished_at
        return row


def _command_spec_for_task(*, task_spec, updated_text: str) -> CommandSpec:
    target_path = task_spec.target_paths[0] if task_spec.target_paths else "tracked.txt"
    script = "\n".join(
        [
            "from pathlib import Path",
            f"path = Path({target_path!r})",
            "path.parent.mkdir(parents=True, exist_ok=True)",
            f"path.write_text({updated_text!r}, encoding='utf-8')",
            "print(f'updated {path.as_posix()}')",
        ]
    )
    return CommandSpec(
        task_id=task_spec.task_id,
        command=["python3", "-c", script],
        cwd=str(task_spec.workspace_path),
        target_paths=list(task_spec.target_paths),
        timeout_seconds=30,
        source_workspace_path=task_spec.source_workspace_path,
    )


@dataclass
class SandboxHarness:
    """Resolved app/runtime fixture for real sandbox lifecycle tests."""

    app: object
    repo: Path
    session: AsyncMock
    store: InMemorySandboxStore
    workspace_manager: DevTaskWorkspaceManager
    command_service: SandboxLocalCommandService
    _stack: ExitStack

    def close(self) -> None:
        self._stack.close()


@contextmanager
def real_sandbox_harness(
    tmp_path: Path,
    *,
    tracked_file: str = "tracked.txt",
    initial_text: str = "before\n",
    updated_text: str = "after\n",
) -> SandboxHarness:
    repo = tmp_path / "repo"
    init_git_repo(repo, tracked_file=tracked_file, content=initial_text)
    session = _async_context_session()
    session_factory = MagicMock(return_value=session)
    store = InMemorySandboxStore()
    workspace_manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")
    command_service = SandboxLocalCommandService(commands_root=tmp_path / "commands")
    backend = LocalSandboxBackend(
        workspace_manager=workspace_manager,
        command_service=command_service,
    )
    runtime = SandboxTaskRuntime(
        service=SandboxCommandService(
            session_factory=session_factory,
            backends={"codex": backend},
        )
    )
    app = create_app(
        session_factory=session_factory,
        task_runtime=runtime,
        command_service=command_service,
    )

    stack = ExitStack()
    stack.enter_context(patch("hive.container.sandbox_api.create_dev_task", store.create_dev_task))
    stack.enter_context(patch("hive.container.sandbox_api.create_dev_task_event", store.create_dev_task_event))
    stack.enter_context(patch("hive.container.sandbox_api.get_dev_task", store.get_dev_task))
    stack.enter_context(patch("hive.container.sandbox_api.list_dev_task_events", store.list_dev_task_events))
    stack.enter_context(
        patch(
            "hive.container.sandbox_api._default_workspace_repo_path",
            side_effect=lambda task_id: str((tmp_path / "tasks" / task_id / "repo").resolve()),
        )
    )
    stack.enter_context(
        patch(
            "hive.container.sandbox_api._task_layout_for_task",
            side_effect=lambda task: workspace_manager.resolve_task_layout(str(task.id)),
        )
    )
    stack.enter_context(patch("hive.sandbox.service.create_sandbox_run", store.create_sandbox_run))
    stack.enter_context(patch("hive.sandbox.service.get_sandbox_run", store.get_sandbox_run))
    stack.enter_context(patch("hive.sandbox.service.update_sandbox_run", store.update_sandbox_run))
    stack.enter_context(patch("hive.sandbox.service.flush_spans", AsyncMock()))
    stack.enter_context(
        patch(
            "hive.sandbox.service.SandboxCommandService._command_for_spec",
            new=staticmethod(lambda task_spec: _command_spec_for_task(task_spec=task_spec, updated_text=updated_text)),
        )
    )

    try:
        yield SandboxHarness(
            app=app,
            repo=repo,
            session=session,
            store=store,
            workspace_manager=workspace_manager,
            command_service=command_service,
            _stack=stack,
        )
    finally:
        stack.close()
