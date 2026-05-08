"""Sandbox runtime service over provider-neutral backends."""

from __future__ import annotations

import base64
import os
import sys
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, Protocol, cast

from packages.shared.api_types import JsonMap, JsonValue

from hive.container.dev_task_backends import BackendArtifact, BackendStatus, DevTaskSpec
from hive.container.gateway_relay_client import GatewayRelayClient
from hive.db.queries import (
    create_dev_task_checkpoint,
    create_sandbox_run,
    create_sandbox_run_attempt,
    get_latest_sandbox_run_attempt,
    get_sandbox_run,
    list_dev_task_checkpoints,
    update_sandbox_run,
    update_sandbox_run_attempt,
    update_sandbox_run_current_metadata,
)
from hive.sandbox.backends.base import SandboxBackend
from hive.sandbox.backends.local import LocalSandboxBackend
from hive.sandbox.policy_adapter import PolicySandboxAdapter
from hive.sandbox.types import ArtifactRef, CommandSpec, RuntimeEvent, RuntimeEventKind, SandboxRelaySpec, utc_now
from hive.tracing import (
    clear_run_id,
    drain_span_collector,
    flush_spans,
    get_run_id,
    has_span_collector,
    init_span_collector,
    set_run_id,
    span,
)

SandboxCodingBackendMode = Literal["codex_cli", "relay_helper", "deterministic_proof"]
SandboxCodexAuthMode = Literal["scrubbed", "env"]
SandboxCodexSandboxMode = Literal["read-only", "workspace-write", "danger-full-access"]
_SUPPORTED_CODEX_PROVIDER_ENV_KEYS = frozenset(
    {
        "ANTHROPIC_API_KEY",
        "DEEPSEEK_API_KEY",
        "OPENAI_API_KEY",
        "QWEN_API_KEY",
    }
)
_CODEX_RETRY_ATTEMPTS = 3
_CODEX_RETRY_DELAY_SEC = 2.0


@dataclass(frozen=True)
class SandboxCodexAuthConfig:
    """Explicit auth material for sandbox `codex_cli` launches.

    The command builder stays provider-neutral: today it can expose an explicit
    opt-in env-key path, while future relay/token flows can plug into the same
    resolution point without changing callers.
    """

    mode: SandboxCodexAuthMode = "scrubbed"
    env_allowlist: tuple[str, ...] = field(default_factory=tuple)

    def resolve_env(self) -> tuple[dict[str, str], list[str]]:
        if self.mode != "env":
            return {}, []
        resolved_env: dict[str, str] = {}
        resolved_secret_keys: list[str] = []
        for raw_key in self.env_allowlist:
            key = str(raw_key).strip().upper()
            if not key or key not in _SUPPORTED_CODEX_PROVIDER_ENV_KEYS:
                continue
            value = os.getenv(key, "")
            if not value:
                continue
            resolved_env[key] = value
            resolved_secret_keys.append(key)
        return resolved_env, resolved_secret_keys


@dataclass(frozen=True)
class SandboxServiceConfig:
    stale_after_seconds: int = 90


class _SandboxRunRow(Protocol):
    project_id: str
    backend: str
    status: str
    log_root: str | None
    last_heartbeat: object


class _DevTaskCheckpointRow(Protocol):
    sequence_no: int
    phase: str
    phase_label: str
    progress_percent: int | None
    payload: Mapping[str, object]
    created_at: datetime | None


def _as_sandbox_run_row(row: object) -> _SandboxRunRow:
    return cast(_SandboxRunRow, row)


def _as_dev_task_checkpoint_row(row: object) -> _DevTaskCheckpointRow:
    return cast(_DevTaskCheckpointRow, row)


def _json_value(value: object) -> JsonValue:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    raise TypeError(f"Unsupported JSON value {value!r}.")


def _json_map(value: Mapping[str, object]) -> JsonMap:
    return {str(key): _json_value(item) for key, item in value.items()}


class SandboxCommandService:
    """Persisted sandbox runtime service for dev-task execution."""

    def __init__(
        self,
        *,
        session_factory,
        backends: Mapping[str, SandboxBackend] | None = None,
        policy_adapter: PolicySandboxAdapter | None = None,
        config: SandboxServiceConfig | None = None,
        codex_execution_mode: SandboxCodingBackendMode = "codex_cli",
        codex_auth_mode: SandboxCodexAuthMode = "scrubbed",
        codex_auth_env_allowlist: tuple[str, ...] = (),
        codex_model: str = "qwen3-max",
        codex_sandbox_mode: SandboxCodexSandboxMode = "workspace-write",
    ) -> None:
        self._session_factory = session_factory
        self._codex_execution_mode = codex_execution_mode
        self._codex_model = codex_model
        self._codex_sandbox_mode = codex_sandbox_mode
        self._codex_auth = SandboxCodexAuthConfig(
            mode=codex_auth_mode,
            env_allowlist=tuple(str(item) for item in codex_auth_env_allowlist),
        )
        self._backends: dict[str, SandboxBackend] = dict(
            backends or _default_backends(codex_execution_mode=codex_execution_mode)
        )
        self._policy_adapter = policy_adapter or PolicySandboxAdapter.from_env()
        self._config = config or SandboxServiceConfig()

    async def start_task(self, task_spec: DevTaskSpec) -> BackendStatus:
        backend = self._backend_for_name(task_spec.backend)
        command = self._command_for_spec(task_spec)
        profile = self._policy_adapter.profile_for_task(task_spec, command)
        async with self._trace_scope(
            operation="sandbox.task.start",
            task_id=task_spec.task_id,
            project_id=task_spec.project_id,
            backend=task_spec.backend,
            network_mode=task_spec.network_mode,
            execution_class=profile.execution_class,
            persisted_output=True,
            target_count=len(task_spec.target_paths),
        ):
            sandbox_task = await backend.create_task(
                project_id=task_spec.project_id,
                profile=profile,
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
                    execution_class=profile.execution_class,
                    pid=sandbox_task.pid,
                    command_argv=command.command,
                    result_path=self._layout_result_path(task_spec.task_id),
                    pid_path=self._layout_pid_path(task_spec.task_id),
                    cancel_path=self._layout_cancel_path(task_spec.task_id),
                    last_heartbeat=sandbox_task.updated_at,
                    started_at=sandbox_task.created_at,
                )
                await create_sandbox_run_attempt(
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
                    execution_class=profile.execution_class,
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

    async def resume_task(self, task_spec: DevTaskSpec) -> BackendStatus:
        """Start a new runtime attempt for an existing logical dev task."""
        async with self._session_factory() as session:
            row = await get_sandbox_run(session, task_id=task_spec.task_id)
            if row is None:
                raise ValueError(f"Sandbox task {task_spec.task_id!r} does not exist.")
            checkpoints = await list_dev_task_checkpoints(
                session,
                project_id=str(row.project_id),
                task_id=task_spec.task_id,
            )

        resume_spec = replace(
            task_spec,
            prompt=self._build_resume_prompt(task_spec=task_spec, checkpoints=checkpoints),
        )
        backend = self._backend_for_name(resume_spec.backend)
        command = self._command_for_spec(resume_spec)
        profile = self._policy_adapter.profile_for_task(resume_spec, command)
        async with self._trace_scope(
            operation="sandbox.task.resume",
            task_id=resume_spec.task_id,
            project_id=resume_spec.project_id,
            backend=resume_spec.backend,
            network_mode=resume_spec.network_mode,
            execution_class=profile.execution_class,
            persisted_output=True,
            target_count=len(resume_spec.target_paths),
        ):
            sandbox_task = await backend.create_task(
                project_id=resume_spec.project_id,
                profile=profile,
                command=command,
            )
            async with self._session_factory() as session:
                row = await get_sandbox_run(session, task_id=resume_spec.task_id)
                if row is None:
                    raise ValueError(f"Sandbox task {resume_spec.task_id!r} does not exist.")
                await update_sandbox_run_current_metadata(
                    session,
                    row,
                    backend=resume_spec.backend,
                    backend_run_id=sandbox_task.run_id or resume_spec.task_id,
                    status=sandbox_task.status,
                    workspace_path=sandbox_task.workspace_path,
                    scratch_path=sandbox_task.scratch_path,
                    artifact_root=sandbox_task.artifact_root,
                    log_root=sandbox_task.log_root,
                    execution_class=profile.execution_class,
                    pid=sandbox_task.pid,
                    command_argv=command.command,
                    result_path=self._layout_result_path(resume_spec.task_id),
                    pid_path=self._layout_pid_path(resume_spec.task_id),
                    cancel_path=self._layout_cancel_path(resume_spec.task_id),
                    last_heartbeat=sandbox_task.updated_at,
                    started_at=sandbox_task.created_at,
                    finished_at=None,
                )
                await create_sandbox_run_attempt(
                    session,
                    task_id=resume_spec.task_id,
                    project_id=resume_spec.project_id,
                    backend=resume_spec.backend,
                    backend_run_id=sandbox_task.run_id or resume_spec.task_id,
                    status=sandbox_task.status,
                    workspace_path=sandbox_task.workspace_path,
                    scratch_path=sandbox_task.scratch_path,
                    artifact_root=sandbox_task.artifact_root,
                    log_root=sandbox_task.log_root,
                    execution_class=profile.execution_class,
                    pid=sandbox_task.pid,
                    command_argv=command.command,
                    result_path=self._layout_result_path(resume_spec.task_id),
                    pid_path=self._layout_pid_path(resume_spec.task_id),
                    cancel_path=self._layout_cancel_path(resume_spec.task_id),
                    last_heartbeat=sandbox_task.updated_at,
                    started_at=sandbox_task.created_at,
                )
                await session.commit()
            return self._status_from_task(resume_spec.task_id, resume_spec.backend, sandbox_task)

    async def poll_task(self, task_id: str) -> BackendStatus | None:
        async with self._trace_scope(operation="sandbox.task.poll", task_id=task_id):
            async with self._session_factory() as session:
                row = await get_sandbox_run(session, task_id=task_id)
                if row is None:
                    return None
                row_data = _as_sandbox_run_row(row)
                backend = self._backend_for_name(str(row_data.backend))
                sandbox_task = await backend.get_task(task_id)
                effective_state = sandbox_task.status
                recovery_error = sandbox_task.error
                recovery_summary = sandbox_task.summary
                if effective_state == "running" and row_data.last_heartbeat is not None:
                    cutoff = utc_now() - timedelta(seconds=self._config.stale_after_seconds)
                    last_heartbeat = cast("datetime", row_data.last_heartbeat)
                    if last_heartbeat < cutoff:
                        effective_state = "stale"
                        recovery_error = recovery_error or "heartbeat_expired"
                        recovery_summary = recovery_summary or (
                            "Sandbox heartbeat expired before the backend reported a terminal result."
                        )
                await update_sandbox_run(
                    session,
                    row,
                    status=effective_state,
                    pid=sandbox_task.pid,
                    last_heartbeat=sandbox_task.updated_at,
                    finished_at=(
                        sandbox_task.updated_at if effective_state in {"completed", "failed", "cancelled"} else None
                    ),
                )
                attempt = await get_latest_sandbox_run_attempt(session, task_id=task_id)
                if attempt is not None:
                    await update_sandbox_run_attempt(
                        session,
                        attempt,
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
                    backend=str(row_data.backend),
                    state=effective_state,
                    summary=recovery_summary,
                    error=recovery_error,
                    updated_at=sandbox_task.updated_at,
                )

    async def collect_artifacts(self, task_id: str) -> list[BackendArtifact]:
        async with self._trace_scope(operation="sandbox.task.collect_artifacts", task_id=task_id):
            async with self._session_factory() as session:
                row = await get_sandbox_run(session, task_id=task_id)
                if row is None:
                    return []
                row_data = _as_sandbox_run_row(row)
                backend = self._backend_for_name(str(row_data.backend))
                artifacts = await backend.list_artifacts(task_id)
                return [
                    BackendArtifact(
                        task_id=item.task_id,
                        kind=item.kind,
                        path=item.path,
                        summary=item.summary or "",
                        metadata=_json_map(item.metadata),
                    )
                    for item in artifacts
                ]

    async def list_artifacts(self, task_id: str) -> list[ArtifactRef]:
        async with self._trace_scope(operation="sandbox.task.list_artifacts", task_id=task_id):
            async with self._session_factory() as session:
                row = await get_sandbox_run(session, task_id=task_id)
                if row is None:
                    return []
                backend = self._backend_for_name(str(row.backend))
                return await backend.list_artifacts(task_id)

    async def read_artifact(self, task_id: str, artifact_id: str) -> bytes:
        async with self._trace_scope(
            operation="sandbox.task.read_artifact",
            task_id=task_id,
            artifact_id=artifact_id,
        ):
            async with self._session_factory() as session:
                row = await get_sandbox_run(session, task_id=task_id)
                if row is None:
                    raise FileNotFoundError(f"Sandbox task {task_id!r} not found.")
                backend = self._backend_for_name(str(row.backend))
                artifacts = await backend.list_artifacts(task_id)
                if not any(item.artifact_id == artifact_id for item in artifacts):
                    raise FileNotFoundError(f"Artifact {artifact_id!r} not found for task {task_id!r}.")
                return await backend.read_artifact(artifact_id)

    async def list_runtime_events(self, task_id: str, *, after_sequence: int = 0) -> list[RuntimeEvent]:
        async with self._trace_scope(
            operation="sandbox.task.list_runtime_events",
            task_id=task_id,
            after_sequence=after_sequence,
        ):
            async with self._session_factory() as session:
                row = await get_sandbox_run(session, task_id=task_id)
                if row is None:
                    return []
                backend = self._backend_for_name(str(row.backend))
                task = await backend.get_task(task_id)
                artifacts = await backend.list_artifacts(task_id)
                checkpoints = await list_dev_task_checkpoints(
                    session,
                    project_id=str(row.project_id),
                    task_id=task_id,
                )
                events = self._build_runtime_events(
                    row=row,
                    task=task,
                    artifacts=artifacts,
                    checkpoints=checkpoints,
                )
                return [event for event in events if event.sequence_no > after_sequence]

    async def record_checkpoint(
        self,
        task_id: str,
        *,
        phase: str,
        phase_label: str,
        progress_percent: int | None = None,
        payload: Mapping[str, object] | None = None,
    ) -> RuntimeEvent | None:
        """Persist one durable progress checkpoint for a running sandbox task."""
        async with self._trace_scope(
            operation="sandbox.task.record_checkpoint",
            task_id=task_id,
            phase=phase,
            progress_percent=progress_percent,
        ):
            async with self._session_factory() as session:
                row = await get_sandbox_run(session, task_id=task_id)
                if row is None:
                    return None
                checkpoint = await create_dev_task_checkpoint(
                    session,
                    task_id=task_id,
                    project_id=str(row.project_id),
                    phase=phase,
                    phase_label=phase_label,
                    progress_percent=progress_percent,
                    payload=dict(payload or {}),
                )
                await session.commit()
                events = self._checkpoint_events(row=row, checkpoints=[checkpoint], updated_at=utc_now())
                return events[0] if events else None

    async def cancel_task(self, task_id: str) -> None:
        async with self._trace_scope(operation="sandbox.task.cancel", task_id=task_id):
            async with self._session_factory() as session:
                row = await get_sandbox_run(session, task_id=task_id)
                if row is None:
                    return
                backend = self._backend_for_name(str(row.backend))
                await backend.cancel_task(task_id)
                await update_sandbox_run(session, row, status="cancelled", finished_at=utc_now())
                attempt = await get_latest_sandbox_run_attempt(session, task_id=task_id)
                if attempt is not None:
                    await update_sandbox_run_attempt(session, attempt, status="cancelled", finished_at=utc_now())
                await session.commit()

    async def refresh_heartbeat(self, task_id: str) -> None:
        async with self._trace_scope(operation="sandbox.task.heartbeat", task_id=task_id):
            async with self._session_factory() as session:
                row = await get_sandbox_run(session, task_id=task_id)
                if row is None:
                    return
                await update_sandbox_run(session, row, last_heartbeat=utc_now())
                attempt = await get_latest_sandbox_run_attempt(session, task_id=task_id)
                if attempt is not None:
                    await update_sandbox_run_attempt(session, attempt, last_heartbeat=utc_now())
                await session.commit()

    @asynccontextmanager
    async def _trace_scope(
        self,
        *,
        operation: str,
        task_id: str,
        project_id: str = "",
        **attrs: object,
    ) -> AsyncIterator[None]:
        started_collector = False
        started_run_context = False
        if not has_span_collector():
            init_span_collector()
            started_collector = True
        if not get_run_id():
            set_run_id(task_id)
            started_run_context = True
        effective_project_id = project_id
        if not effective_project_id:
            async with self._session_factory() as session:
                row = await get_sandbox_run(session, task_id=task_id)
                if row is not None:
                    effective_project_id = str(row.project_id)
        try:
            async with span(
                operation,
                project_id=effective_project_id,
                agent_id=f"sandbox:{task_id}",
                task_id=task_id,
                **attrs,
            ):
                yield
        finally:
            if started_collector:
                collected = drain_span_collector()
                await flush_spans(collected, self._session_factory)
            if started_run_context:
                clear_run_id()

    def _backend_for_name(self, backend_name: str) -> SandboxBackend:
        backend = self._backends.get(backend_name)
        if backend is None:
            raise ValueError(f"Unsupported sandbox backend {backend_name!r}.")
        return backend

    def _command_for_spec(self, task_spec: DevTaskSpec) -> CommandSpec:
        if task_spec.backend != "codex":
            raise ValueError(f"Unsupported sandbox backend {task_spec.backend!r}.")
        if not task_spec.workspace_path:
            raise ValueError("Sandbox task requires a workspace path.")
        timeout_seconds = self._timeout_seconds_for_task(task_spec)
        workspace_path = Path(task_spec.workspace_path)
        prompt_path = workspace_path.parent / "prompt.txt"
        direct_cli_prompt = self._build_direct_cli_prompt(task_spec)
        if self._codex_execution_mode == "deterministic_proof":
            return self._deterministic_proof_command_for_spec(
                task_spec=task_spec,
                timeout_seconds=timeout_seconds,
                prompt_text=direct_cli_prompt,
            )
        if self._codex_execution_mode == "relay_helper":
            relay_command = [
                sys.executable,
                "-m",
                "hive.sandbox.relay_helper",
                "--model",
                self._codex_model,
                "--task-file",
                str(prompt_path),
                "--max-tokens",
                "4096",
            ]
            for target_path in task_spec.target_paths:
                relay_command.extend(["--target-path", target_path])
            relay_python_path = os.pathsep.join(
                [
                    str(Path(__file__).resolve().parents[2]),
                    os.getenv("PYTHONPATH", ""),
                ]
            ).strip(os.pathsep)
            command_env = self._checkpoint_env_for_task(task_spec)
            if relay_python_path:
                command_env["PYTHONPATH"] = relay_python_path
            return CommandSpec(
                task_id=task_spec.task_id,
                command=relay_command,
                cwd=task_spec.workspace_path,
                target_paths=list(task_spec.target_paths),
                env=command_env,
                timeout_seconds=timeout_seconds,
                source_workspace_path=task_spec.source_workspace_path,
                requested_workspace_path=task_spec.requested_workspace_path,
                prompt_text=direct_cli_prompt,
                relay=SandboxRelaySpec(
                    task_id=task_spec.task_id,
                    project_id=task_spec.project_id,
                    backend="sandbox-relay-helper",
                    allowed_models=[self._codex_model],
                    expires_in_seconds=timeout_seconds,
                ),
            )
        auth_env, secret_env_keys = self._codex_auth.resolve_env()
        command_env = {
            **self._checkpoint_env_for_task(task_spec),
            **auth_env,
        }
        direct_command = [
            "codex",
            "exec",
            "--model",
            self._codex_model,
        ]
        if self._codex_sandbox_mode == "workspace-write":
            direct_command.append("--full-auto")
        else:
            direct_command.extend(
                [
                    "--sandbox",
                    self._codex_sandbox_mode,
                ]
            )
        direct_command.extend(
            [
                "--cd",
                task_spec.workspace_path,
                direct_cli_prompt,
            ]
        )
        command = [
            sys.executable,
            "-m",
            "hive.sandbox.codex_exec_wrapper",
            "--max-attempts",
            str(_CODEX_RETRY_ATTEMPTS),
            "--retry-delay-sec",
            str(_CODEX_RETRY_DELAY_SEC),
            "--",
            *direct_command,
        ]
        return CommandSpec(
            task_id=task_spec.task_id,
            command=command,
            cwd=task_spec.workspace_path,
            target_paths=list(task_spec.target_paths),
            env=command_env,
            secret_env_keys=secret_env_keys,
            timeout_seconds=timeout_seconds,
            source_workspace_path=task_spec.source_workspace_path,
            requested_workspace_path=task_spec.requested_workspace_path,
            prompt_text=direct_cli_prompt,
        )

    @staticmethod
    def _deterministic_proof_command_for_spec(
        *,
        task_spec: DevTaskSpec,
        timeout_seconds: int,
        prompt_text: str,
    ) -> CommandSpec:
        target_path = task_spec.target_paths[0] if task_spec.target_paths else "tracked.txt"
        script = "\n".join(
            [
                "import sys",
                "from pathlib import Path",
                "workspace = Path.cwd()",
                "scratch = workspace.parent / 'scratch'",
                "scratch.mkdir(parents=True, exist_ok=True)",
                "marker = scratch / 'deterministic-proof-attempt.txt'",
                "attempt = int(marker.read_text(encoding='utf-8')) + 1 if marker.exists() else 1",
                "marker.write_text(str(attempt), encoding='utf-8')",
                f"target = workspace / {target_path!r}",
                "target.parent.mkdir(parents=True, exist_ok=True)",
                "target.write_text(f'deterministic proof attempt {attempt}\\n', encoding='utf-8')",
                "sys.stdout.write("
                "f'deterministic proof attempt {attempt}: wrote {target.relative_to(workspace).as_posix()}\\n'"
                ")",
            ]
        )
        return CommandSpec(
            task_id=task_spec.task_id,
            command=[sys.executable, "-c", script],
            cwd=str(task_spec.workspace_path),
            target_paths=list(task_spec.target_paths),
            env=SandboxCommandService._checkpoint_env_for_task(task_spec),
            timeout_seconds=timeout_seconds,
            source_workspace_path=task_spec.source_workspace_path,
            requested_workspace_path=task_spec.requested_workspace_path,
            prompt_text=prompt_text,
        )

    @staticmethod
    def _timeout_seconds_for_task(task_spec: DevTaskSpec) -> int:
        timeout_seconds = getattr(task_spec, "timeout_seconds", None)
        if isinstance(timeout_seconds, int) and timeout_seconds > 0:
            return timeout_seconds
        return 1800

    @staticmethod
    def _checkpoint_env_for_task(task_spec: DevTaskSpec) -> dict[str, str]:
        sandbox_base_url = os.getenv("HIVE_SANDBOX_URL", "http://127.0.0.1:8091").rstrip("/")
        return {
            "HIVE_WORK_RUN_CHECKPOINT_URL": f"{sandbox_base_url}/dev-tasks/{task_spec.task_id}/checkpoints",
            "HIVE_WORK_RUN_PROJECT_ID": str(task_spec.project_id),
        }

    @staticmethod
    def _build_direct_cli_prompt(task_spec: DevTaskSpec) -> str:
        lines = [
            "You are running non-interactively inside the task workspace.",
            "Apply the requested change directly in the workspace and stop once the edit is done.",
            "Do not only describe the action.",
            "Use shell or patch-editing actions to change files now.",
            "Do not stop after planning or explanation.",
        ]
        target_paths = [
            str(path)
            for path in task_spec.target_paths
            if isinstance(path, str) and path.strip()
        ]
        if target_paths:
            lines.append(f"Prefer to limit changes to: {', '.join(target_paths)}.")
            lines.append(
                "Before finishing, make sure `git diff --name-only -- "
                + " ".join(target_paths)
                + "` shows a reviewable change."
            )
        else:
            lines.append("Before finishing, make sure `git diff --name-only` shows a reviewable change.")
        acceptance_criteria = [
            str(criterion)
            for criterion in getattr(task_spec, "acceptance_criteria", [])
            if isinstance(criterion, str) and criterion.strip()
        ]
        if acceptance_criteria:
            lines.append("Acceptance criteria:")
            lines.extend(f"- {criterion}" for criterion in acceptance_criteria)
        checkpoint_lines = SandboxCommandService._checkpoint_prompt_lines(task_spec)
        if checkpoint_lines:
            lines.extend(["", "Progress checkpoints:", *checkpoint_lines])
        research_lines = SandboxCommandService._research_governance_prompt_lines(task_spec)
        if research_lines:
            lines.extend(["", "Research governance:", *research_lines])
        lines.extend(
            [
                "",
                "Requested task:",
                str(task_spec.prompt),
            ]
        )
        exact_write_prompt = SandboxCommandService._build_exact_file_write_prompt(task_spec)
        if exact_write_prompt is not None:
            lines.extend(["", "Required action:", exact_write_prompt])
        return "\n".join(lines)

    @staticmethod
    def _build_resume_prompt(*, task_spec: DevTaskSpec, checkpoints: list[object]) -> str:
        lines = [
            "Resume this existing Work Run in place.",
            "Inspect the current workspace before editing and continue from the files already present.",
            "Do not restart from scratch or discard previous work unless the current files are unusable.",
        ]
        if checkpoints:
            latest = _as_dev_task_checkpoint_row(checkpoints[-1])
            payload = _json_map(latest.payload or {})
            summary = payload.get("summary")
            lines.extend(
                [
                    "",
                    "Latest durable checkpoint:",
                    f"- phase: {latest.phase}",
                    f"- phase_label: {latest.phase_label}",
                ]
            )
            if latest.progress_percent is not None:
                lines.append(f"- progress_percent: {latest.progress_percent}")
            if isinstance(summary, str) and summary.strip():
                lines.append(f"- summary: {summary.strip()}")
        else:
            lines.extend(
                [
                    "",
                    "No durable checkpoint was published before recovery; infer the best continuation point "
                    "from the workspace diff, logs, and artifacts.",
                ]
            )
        lines.extend(["", "Original request:", str(task_spec.prompt)])
        return "\n".join(lines)

    @staticmethod
    def _checkpoint_prompt_lines(task_spec: DevTaskSpec) -> list[str]:
        execution_intent = getattr(task_spec, "execution_intent", {})
        if not isinstance(execution_intent, Mapping):
            return []
        raw_interval = execution_intent.get("checkpoint_interval_seconds")
        if isinstance(raw_interval, bool) or not isinstance(raw_interval, int | float) or raw_interval <= 0:
            return []
        return [
            f"For long work, publish a progress checkpoint about every {int(raw_interval)} seconds.",
            "POST JSON to $HIVE_WORK_RUN_CHECKPOINT_URL with header X-Project-Id: $HIVE_WORK_RUN_PROJECT_ID.",
            "Use fields phase, phase_label, progress_percent, summary, and optional payload.",
        ]

    @staticmethod
    def _research_governance_prompt_lines(task_spec: DevTaskSpec) -> list[str]:
        execution_intent = getattr(task_spec, "execution_intent", {})
        if not isinstance(execution_intent, Mapping):
            return []
        research_policy = execution_intent.get("research_policy")
        if not isinstance(research_policy, Mapping):
            return []
        mode = str(research_policy.get("mode") or "").strip()
        raw_domains = research_policy.get("allowed_domains")
        allowed_domains: list[str] = []
        if isinstance(raw_domains, list):
            allowed_domains = [
                str(domain).strip().lower()
                for domain in raw_domains
                if isinstance(domain, str) and domain.strip()
            ]
        if mode == "governed_web_research":
            lines = [
                "Fresh external research is allowed only through governed sandbox networking.",
                "Do not call model vendor APIs directly; use the task's configured LLM path only.",
                "Cite the sources used in the generated artifact or review notes.",
            ]
            if allowed_domains:
                lines.append(f"Allowed research domains: {', '.join(allowed_domains)}.")
            else:
                lines.append("No research domains are available; stop and report the policy gap.")
            return lines
        if mode == "provided_sources":
            return [
                "Use the source material available in the workspace as the research basis.",
                "Do not claim fresh external facts that are not supported by provided sources.",
                "Cite local source files or notes in the generated artifact or review notes.",
            ]
        if mode == "model_background_only":
            return [
                "The user accepted model-background knowledge only.",
                "Do not present claims as freshly researched or current unless they are "
                "supported by workspace sources.",
            ]
        return []

    @staticmethod
    def _build_exact_file_write_prompt(task_spec: DevTaskSpec) -> str | None:
        target_paths = [
            str(path)
            for path in task_spec.target_paths
            if isinstance(path, str) and path.strip()
        ]
        if len(target_paths) != 1:
            return None
        prompt_text = str(task_spec.prompt)
        target_path = target_paths[0]
        suffixes = [
            "Do not change any other file.",
            "Do not change any other file",
        ]
        raw_content = None
        for requested_path in (target_path, Path(target_path).name):
            prefix = f"Edit {requested_path} so the complete file content is exactly: "
            if not prompt_text.startswith(prefix):
                continue
            for suffix in suffixes:
                if not prompt_text.endswith(suffix):
                    continue
                raw_content = prompt_text[len(prefix) : -len(suffix)]
                break
            if raw_content is not None:
                break
        if raw_content is None:
            return None
        try:
            decoded_content = raw_content.encode("utf-8").decode("unicode_escape")
        except UnicodeDecodeError:
            return None
        payload_b64 = base64.b64encode(decoded_content.encode("utf-8")).decode("ascii")
        python_command = (
            "python3 -c "
            '"from pathlib import Path; import base64; '
            f'Path(\\"{target_path}\\").write_bytes(base64.b64decode(\\"{payload_b64}\\"))"'
        )
        return (
            f"Run `/bin/zsh -lc '{python_command}'` in the workspace and then stop. "
            "Do not only describe the action."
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

    @staticmethod
    def _build_runtime_events(
        *,
        row,
        task,
        artifacts: list[ArtifactRef],
        checkpoints: list[object] | None = None,
    ) -> list[RuntimeEvent]:
        row_data = _as_sandbox_run_row(row)
        created_at = task.created_at
        updated_at = task.updated_at
        events: list[RuntimeEvent] = [
            RuntimeEvent(
                sequence_no=10,
                event_kind="lifecycle",
                created_at=created_at,
                payload={
                    "status": str(row_data.status),
                    "backend": str(row_data.backend),
                    "phase": "started",
                    "phase_label": "Task accepted",
                    "progress_percent": 5,
                    "summary": task.summary,
                    "error": task.error,
                },
            )
        ]
        events.append(
            RuntimeEvent(
                sequence_no=20,
                event_kind="lifecycle",
                created_at=created_at,
                payload={
                    "status": "running",
                    "backend": str(row_data.backend),
                    "phase": "workspace_prepared",
                    "phase_label": "Workspace prepared",
                    "progress_percent": 15,
                    "summary": "Sandbox workspace prepared.",
                },
            )
        )
        if str(getattr(row_data, "command_argv", "") or "").find("hive.sandbox.relay_helper") >= 0:
            events.append(
                RuntimeEvent(
                    sequence_no=30,
                    event_kind="lifecycle",
                    created_at=created_at,
                    payload={
                        "status": "running",
                        "backend": str(row_data.backend),
                        "phase": "relay_request_started",
                        "phase_label": "LLM relay request started",
                        "progress_percent": 35,
                        "summary": "LLM relay request started.",
                    },
                )
            )

        events.extend(
            SandboxCommandService._checkpoint_events(
                row=row,
                checkpoints=checkpoints or [],
                updated_at=updated_at,
            )
        )

        stdout_path = Path(str(row_data.log_root or "")) / "command.stdout.log"
        stderr_path = Path(str(row_data.log_root or "")) / "command.stderr.log"
        events.extend(
            SandboxCommandService._log_events_for_file(
                path=stdout_path,
                start_sequence=1000,
                event_kind="stdout",
                created_at=updated_at,
            )
        )
        events.extend(
            SandboxCommandService._log_events_for_file(
                path=stderr_path,
                start_sequence=2000,
                event_kind="stderr",
                created_at=updated_at,
            )
        )
        for index, artifact in enumerate(artifacts, start=1):
            events.append(
                RuntimeEvent(
                    sequence_no=3000 + index,
                    event_kind="artifact_ready",
                    created_at=updated_at,
                    payload={
                        "artifact_id": artifact.artifact_id,
                        "kind": artifact.kind,
                        "path": artifact.path,
                        "size_bytes": artifact.size_bytes,
                        "summary": artifact.summary,
                    },
                )
            )
        if str(row_data.status) in {"completed", "failed", "cancelled", "stale"}:
            events.append(
                RuntimeEvent(
                    sequence_no=4000,
                    event_kind="lifecycle",
                    created_at=updated_at,
                    payload={
                        "status": str(row_data.status),
                        "backend": str(row_data.backend),
                        "phase": "finished",
                        "phase_label": "Run finished",
                        "progress_percent": 100,
                        "summary": task.summary,
                        "error": task.error,
                        "terminal": True,
                    },
                )
            )
        return events

    @staticmethod
    def _checkpoint_events(*, row, checkpoints: list[object], updated_at: datetime) -> list[RuntimeEvent]:
        row_data = _as_sandbox_run_row(row)
        events: list[RuntimeEvent] = []
        for checkpoint in checkpoints:
            checkpoint_data = _as_dev_task_checkpoint_row(checkpoint)
            checkpoint_payload = _json_map(checkpoint_data.payload or {})
            payload = dict(checkpoint_payload)
            payload.update(
                {
                    "status": str(row_data.status),
                    "backend": str(row_data.backend),
                    "phase": str(checkpoint_data.phase),
                    "phase_label": str(checkpoint_data.phase_label),
                    "progress_percent": checkpoint_data.progress_percent,
                    "checkpoint_sequence_no": int(checkpoint_data.sequence_no),
                    "durable": True,
                    "checkpoint_payload": checkpoint_payload,
                }
            )
            events.append(
                RuntimeEvent(
                    sequence_no=100 + int(checkpoint_data.sequence_no),
                    event_kind="lifecycle",
                    created_at=checkpoint_data.created_at or updated_at,
                    payload=payload,
                )
            )
        return events

    @staticmethod
    def _log_events_for_file(
        *,
        path: Path,
        start_sequence: int,
        event_kind: RuntimeEventKind,
        created_at,
    ) -> list[RuntimeEvent]:
        if not path.exists():
            return []
        lines = path.read_text(encoding="utf-8").splitlines()
        return [
            RuntimeEvent(
                sequence_no=start_sequence + index,
                event_kind=event_kind,
                created_at=created_at,
                payload={"line": line, "line_no": index},
            )
            for index, line in enumerate(lines, start=1)
        ]


def _default_backends(*, codex_execution_mode: SandboxCodingBackendMode) -> dict[str, SandboxBackend]:
    """Return the built-in sandbox backend registry."""
    relay_client = GatewayRelayClient() if codex_execution_mode == "relay_helper" else None
    return {"codex": LocalSandboxBackend(relay_client=relay_client)}
