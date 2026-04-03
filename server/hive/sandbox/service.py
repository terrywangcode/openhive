"""Sandbox runtime service over provider-neutral backends."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from hive.container.dev_task_backends import BackendArtifact, BackendStatus, DevTaskSpec
from hive.db.queries import create_sandbox_run, get_sandbox_run, update_sandbox_run
from hive.sandbox.backends.local import LocalSandboxBackend
from hive.sandbox.types import ArtifactRef, CommandSpec, SandboxProfile, utc_now


@dataclass(frozen=True)
class SandboxServiceConfig:
    stale_after_seconds: int = 90


class SandboxCommandService:
    """Persisted sandbox runtime service for dev-task execution."""

    def __init__(
        self,
        *,
        session_factory,
        backends: dict[str, LocalSandboxBackend] | None = None,
        config: SandboxServiceConfig | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._backends = backends or {"codex": LocalSandboxBackend()}
        self._config = config or SandboxServiceConfig()

    async def start_task(self, task_spec: DevTaskSpec) -> BackendStatus:
        backend = self._backend_for_name(task_spec.backend)
        command = self._command_for_spec(task_spec)
        sandbox_task = await backend.create_task(
            project_id=task_spec.project_id,
            profile=SandboxProfile(backend=task_spec.backend, network_mode=task_spec.network_mode),
            command=command,
        )
        async with self._session_factory() as session:
            await create_sandbox_run(
                session,
                task_id=task_spec.task_id,
                project_id=task_spec.project_id,
                backend=task_spec.backend,
                backend_run_id=sandbox_task.run_id or task_spec.task_id,
                status=sandbox_task.status,
                workspace_path=sandbox_task.workspace_path,
                scratch_path=sandbox_task.scratch_path,
                artifact_root=sandbox_task.artifact_root,
                log_root=sandbox_task.log_root,
                execution_class="sandbox_local",
                pid=sandbox_task.pid,
                command_argv=command.command,
                result_path=self._layout_result_path(task_spec.task_id),
                pid_path=self._layout_pid_path(task_spec.task_id),
                cancel_path=self._layout_cancel_path(task_spec.task_id),
                last_heartbeat=sandbox_task.updated_at,
                started_at=sandbox_task.created_at,
            )
            await session.commit()
        return self._status_from_task(task_spec.task_id, task_spec.backend, sandbox_task)

    async def poll_task(self, task_id: str) -> BackendStatus | None:
        async with self._session_factory() as session:
            row = await get_sandbox_run(session, task_id=task_id)
            if row is None:
                return None
            backend = self._backend_for_name(str(row.backend))
            sandbox_task = await backend.get_task(task_id)
            effective_state = sandbox_task.status
            if effective_state == "running" and row.last_heartbeat is not None:
                cutoff = utc_now() - timedelta(seconds=self._config.stale_after_seconds)
                if row.last_heartbeat < cutoff:
                    effective_state = "stale"
            await update_sandbox_run(
                session,
                row,
                status=effective_state,
                pid=sandbox_task.pid,
                last_heartbeat=sandbox_task.updated_at,
                finished_at=(
                    sandbox_task.updated_at
                    if effective_state in {"completed", "failed", "cancelled"}
                    else None
                ),
            )
            await session.commit()
            return BackendStatus(
                task_id=task_id,
                backend=str(row.backend),
                state=effective_state,
                summary=sandbox_task.summary,
                error=sandbox_task.error,
                updated_at=sandbox_task.updated_at,
            )

    async def collect_artifacts(self, task_id: str) -> list[BackendArtifact]:
        async with self._session_factory() as session:
            row = await get_sandbox_run(session, task_id=task_id)
            if row is None:
                return []
            backend = self._backend_for_name(str(row.backend))
            artifacts = await backend.list_artifacts(task_id)
            return [
                BackendArtifact(
                    task_id=item.task_id,
                    kind=item.kind,
                    path=item.path,
                    summary=item.summary or "",
                    metadata=item.metadata,
                )
                for item in artifacts
            ]

    async def list_artifacts(self, task_id: str) -> list[ArtifactRef]:
        async with self._session_factory() as session:
            row = await get_sandbox_run(session, task_id=task_id)
            if row is None:
                return []
            backend = self._backend_for_name(str(row.backend))
            return await backend.list_artifacts(task_id)

    async def read_artifact(self, task_id: str, artifact_id: str) -> bytes:
        async with self._session_factory() as session:
            row = await get_sandbox_run(session, task_id=task_id)
            if row is None:
                raise FileNotFoundError(f"Sandbox task {task_id!r} not found.")
            backend = self._backend_for_name(str(row.backend))
            artifacts = await backend.list_artifacts(task_id)
            if not any(item.artifact_id == artifact_id for item in artifacts):
                raise FileNotFoundError(f"Artifact {artifact_id!r} not found for task {task_id!r}.")
            return await backend.read_artifact(artifact_id)

    async def cancel_task(self, task_id: str) -> None:
        async with self._session_factory() as session:
            row = await get_sandbox_run(session, task_id=task_id)
            if row is None:
                return
            backend = self._backend_for_name(str(row.backend))
            await backend.cancel_task(task_id)
            await update_sandbox_run(session, row, status="cancelled", finished_at=utc_now())
            await session.commit()

    async def refresh_heartbeat(self, task_id: str) -> None:
        async with self._session_factory() as session:
            row = await get_sandbox_run(session, task_id=task_id)
            if row is None:
                return
            await update_sandbox_run(session, row, last_heartbeat=utc_now())
            await session.commit()

    def _backend_for_name(self, backend_name: str) -> LocalSandboxBackend:
        backend = self._backends.get(backend_name)
        if backend is None:
            raise ValueError(f"Unsupported sandbox backend {backend_name!r}.")
        return backend

    @staticmethod
    def _command_for_spec(task_spec: DevTaskSpec) -> CommandSpec:
        if task_spec.backend != "codex":
            raise ValueError(f"Unsupported sandbox backend {task_spec.backend!r}.")
        if not task_spec.workspace_path:
            raise ValueError("Sandbox task requires a workspace path.")
        workspace_path = Path(task_spec.workspace_path)
        prompt_path = workspace_path.parent / "prompt.txt"
        return CommandSpec(
            task_id=task_spec.task_id,
            command=[
                "codex",
                "exec",
                "--model",
                "qwen3-max",
                "--cwd",
                task_spec.workspace_path,
                "--task-file",
                str(prompt_path),
            ],
            cwd=task_spec.workspace_path,
            target_paths=list(task_spec.target_paths),
            timeout_seconds=1800,
        )

    @staticmethod
    def _status_from_task(task_id: str, backend: str, sandbox_task) -> BackendStatus:
        return BackendStatus(
            task_id=task_id,
            backend=backend,
            state=sandbox_task.status,
            summary=sandbox_task.summary,
            error=sandbox_task.error,
            updated_at=sandbox_task.updated_at,
        )

    @staticmethod
    def _layout_result_path(task_id: str) -> str:
        return f"/sandbox/tasks/{task_id}/logs/command.result.json"

    @staticmethod
    def _layout_pid_path(task_id: str) -> str:
        return f"/sandbox/tasks/{task_id}/logs/command.pid"

    @staticmethod
    def _layout_cancel_path(task_id: str) -> str:
        return f"/sandbox/tasks/{task_id}/logs/command.cancelled"
