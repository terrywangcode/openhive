"""Reusable sandbox-local command execution service."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

from hive.runtime.command_output import CommandOutputSummary, summarize_command_output
from hive.runtime.command_runner import CommandRunHandle, CommandRunner, CommandRunSpec
from hive.security.command_executor import CommandExecutionError, ControlledCommandExecutor

CommandState = Literal["running", "completed", "failed", "cancelled"]
_COMMAND_STATES: tuple[CommandState, ...] = ("running", "completed", "failed", "cancelled")


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _coerce_command_state(state: str) -> CommandState:
    if state not in _COMMAND_STATES:
        raise ValueError(f"Unsupported sandbox command state {state!r}.")
    return cast(CommandState, state)


@dataclass(frozen=True)
class SandboxCommandLayout:
    """Filesystem layout for one reusable sandbox command."""

    command_id: str
    root: Path
    meta_file: Path
    stdout_file: Path
    stderr_file: Path
    result_file: Path
    pid_file: Path
    cancel_file: Path
    timeout_file: Path


@dataclass(frozen=True)
class SandboxCommandStatus:
    """Current status snapshot for one sandbox-local command."""

    command_id: str
    project_id: str
    backend: str
    network_mode: str
    command: list[str]
    cwd: str
    pid: int | None
    state: CommandState
    exit_code: int | None
    duration_ms: int
    timed_out: bool
    interrupted: bool
    started_at: datetime
    updated_at: datetime
    output_summary: CommandOutputSummary


@dataclass(frozen=True)
class SandboxCommandLogs:
    """Captured stdout/stderr for one sandbox-local command."""

    command_id: str
    stdout: str
    stderr: str
    updated_at: datetime


@dataclass(frozen=True)
class _CommandMetadata:
    command_id: str
    project_id: str
    backend: str
    network_mode: str
    command: list[str]
    cwd: str
    env: dict[str, str] = field(default_factory=dict)
    inherit_parent_env: bool = True
    timeout_seconds: int | None = None
    created_at: datetime = field(default_factory=_utc_now)


class SandboxLocalCommandService:
    """Create, poll, cancel, and read logs for sandbox-local commands."""

    def __init__(
        self,
        *,
        commands_root: Path | None = None,
        command_runner: CommandRunner | None = None,
    ) -> None:
        self._commands_root = (commands_root or Path("/sandbox/commands")).resolve()
        self._command_runner = command_runner or CommandRunner()
        self._handles: dict[str, CommandRunHandle] = {}

    async def create_command(
        self,
        *,
        project_id: str,
        command: list[str],
        cwd: str,
        env: dict[str, str] | None = None,
        secret_env: dict[str, str] | None = None,
        inherit_parent_env: bool = True,
        timeout_seconds: int | None = None,
        network_mode: str = "disabled",
        command_id: str | None = None,
        layout: SandboxCommandLayout | None = None,
        validate_governed_surface: bool = False,
    ) -> SandboxCommandStatus:
        sanitized_env = {str(key): str(value) for key, value in dict(env or {}).items()}
        launch_secret_env = {str(key): str(value) for key, value in dict(secret_env or {}).items()}
        if validate_governed_surface:
            self._validate_request(
                command=command,
                cwd=cwd,
                env={**sanitized_env, **launch_secret_env},
                timeout_seconds=timeout_seconds,
                network_mode=network_mode,
            )
        effective_command_id = command_id or uuid.uuid4().hex
        effective_layout = layout or self._layout_for_command(effective_command_id)
        metadata = _CommandMetadata(
            command_id=effective_command_id,
            project_id=project_id,
            backend="local",
            network_mode=network_mode,
            command=[str(item) for item in command],
            cwd=str(cwd),
            env=sanitized_env,
            inherit_parent_env=inherit_parent_env,
            timeout_seconds=timeout_seconds,
        )
        self._write_metadata(effective_layout, metadata)
        raw_handle = await self._command_runner.start(
            CommandRunSpec(
                command=metadata.command,
                cwd=metadata.cwd,
                stdout_path=str(effective_layout.stdout_file),
                stderr_path=str(effective_layout.stderr_file),
                result_path=str(effective_layout.result_file),
                pid_path=str(effective_layout.pid_file),
                cancel_path=str(effective_layout.cancel_file),
                timeout_path=str(effective_layout.timeout_file),
                env=metadata.env,
                secret_env=launch_secret_env,
                allowed_env_names=frozenset(launch_secret_env),
                inherit_parent_env=metadata.inherit_parent_env,
                timeout_seconds=metadata.timeout_seconds,
            )
        )
        stable_handle = CommandRunHandle(
            run_id=effective_command_id,
            pid=raw_handle.pid,
            command=raw_handle.command,
            cwd=raw_handle.cwd,
            stdout_path=raw_handle.stdout_path,
            stderr_path=raw_handle.stderr_path,
            result_path=raw_handle.result_path,
            pid_path=raw_handle.pid_path,
            cancel_path=raw_handle.cancel_path,
            timeout_path=raw_handle.timeout_path,
            started_at=metadata.created_at,
            env_policy=raw_handle.env_policy,
        )
        self._handles[effective_command_id] = stable_handle
        return SandboxCommandStatus(
            command_id=metadata.command_id,
            project_id=metadata.project_id,
            backend=metadata.backend,
            network_mode=metadata.network_mode,
            command=list(metadata.command),
            cwd=metadata.cwd,
            pid=stable_handle.pid,
            state="running",
            exit_code=None,
            duration_ms=0,
            timed_out=False,
            interrupted=False,
            started_at=metadata.created_at,
            updated_at=metadata.created_at,
            output_summary=summarize_command_output(
                run_id=metadata.command_id,
                state="running",
                exit_code=None,
                stdout="",
                stderr="",
            ),
        )

    async def get_command(
        self,
        command_id: str,
        *,
        layout: SandboxCommandLayout | None = None,
    ) -> SandboxCommandStatus | None:
        effective_layout = layout or self._layout_for_command(command_id)
        metadata = self._read_metadata(effective_layout)
        if metadata is None:
            return None
        handle = self._handle_for_command(metadata, effective_layout)
        snapshot = await self._command_runner.snapshot(handle, started_at=metadata.created_at)
        return SandboxCommandStatus(
            command_id=metadata.command_id,
            project_id=metadata.project_id,
            backend=metadata.backend,
            network_mode=metadata.network_mode,
            command=list(metadata.command),
            cwd=metadata.cwd,
            pid=snapshot.pid,
            state=_coerce_command_state(snapshot.state),
            exit_code=snapshot.exit_code,
            duration_ms=snapshot.duration_ms,
            timed_out=snapshot.timed_out,
            interrupted=snapshot.interrupted,
            started_at=snapshot.started_at,
            updated_at=snapshot.updated_at,
            output_summary=summarize_command_output(
                run_id=metadata.command_id,
                state=snapshot.state,
                exit_code=snapshot.exit_code,
                stdout=snapshot.stdout,
                stderr=snapshot.stderr,
            ),
        )

    async def list_commands(self, *, project_id: str | None = None) -> list[SandboxCommandStatus]:
        """List known sandbox-local command sessions, optionally scoped by project."""
        if not self._commands_root.exists():
            return []
        statuses: list[SandboxCommandStatus] = []
        for command_root in sorted(self._commands_root.iterdir(), key=lambda path: path.name):
            if not command_root.is_dir():
                continue
            layout = self._layout_for_command(command_root.name)
            metadata = self._read_metadata(layout)
            if metadata is None:
                continue
            if project_id is not None and metadata.project_id != project_id:
                continue
            status = await self.get_command(metadata.command_id, layout=layout)
            if status is not None:
                statuses.append(status)
        return statuses

    async def cancel_command(
        self,
        command_id: str,
        *,
        layout: SandboxCommandLayout | None = None,
    ) -> SandboxCommandStatus | None:
        effective_layout = layout or self._layout_for_command(command_id)
        metadata = self._read_metadata(effective_layout)
        if metadata is None:
            return None
        handle = self._handle_for_command(metadata, effective_layout)
        await self._command_runner.cancel(handle)
        return await self.get_command(command_id, layout=effective_layout)

    async def get_logs(
        self,
        command_id: str,
        *,
        layout: SandboxCommandLayout | None = None,
    ) -> SandboxCommandLogs | None:
        effective_layout = layout or self._layout_for_command(command_id)
        metadata = self._read_metadata(effective_layout)
        if metadata is None:
            return None
        return SandboxCommandLogs(
            command_id=command_id,
            stdout=self._read_text(effective_layout.stdout_file),
            stderr=self._read_text(effective_layout.stderr_file),
            updated_at=_utc_now(),
        )

    def _layout_for_command(self, command_id: str) -> SandboxCommandLayout:
        root = (self._commands_root / command_id).resolve()
        return SandboxCommandLayout(
            command_id=command_id,
            root=root,
            meta_file=(root / "meta.json").resolve(),
            stdout_file=(root / "stdout.log").resolve(),
            stderr_file=(root / "stderr.log").resolve(),
            result_file=(root / "result.json").resolve(),
            pid_file=(root / "command.pid").resolve(),
            cancel_file=(root / "command.cancelled").resolve(),
            timeout_file=(root / "command.timeout").resolve(),
        )

    def _write_metadata(self, layout: SandboxCommandLayout, metadata: _CommandMetadata) -> None:
        layout.root.mkdir(parents=True, exist_ok=True)
        layout.meta_file.write_text(
            json.dumps(
                {
                    "command_id": metadata.command_id,
                    "project_id": metadata.project_id,
                    "backend": metadata.backend,
                    "network_mode": metadata.network_mode,
                    "command": metadata.command,
                    "cwd": metadata.cwd,
                    "env": metadata.env,
                    "inherit_parent_env": metadata.inherit_parent_env,
                    "timeout_seconds": metadata.timeout_seconds,
                    "created_at": metadata.created_at.isoformat(),
                },
                ensure_ascii=True,
                indent=2,
            ),
            encoding="utf-8",
        )

    @staticmethod
    def _read_metadata(layout: SandboxCommandLayout) -> _CommandMetadata | None:
        if not layout.meta_file.exists():
            return None
        try:
            payload = json.loads(layout.meta_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        created_at = payload.get("created_at")
        if not isinstance(created_at, str):
            return None
        try:
            parsed_created_at = datetime.fromisoformat(created_at)
        except ValueError:
            return None
        command = payload.get("command")
        env = payload.get("env")
        if not isinstance(command, list):
            return None
        return _CommandMetadata(
            command_id=str(payload.get("command_id") or layout.command_id),
            project_id=str(payload.get("project_id") or ""),
            backend=str(payload.get("backend") or "local"),
            network_mode=str(payload.get("network_mode") or "disabled"),
            command=[str(item) for item in command],
            cwd=str(payload.get("cwd") or ""),
            env={str(key): str(value) for key, value in dict(env or {}).items()},
            inherit_parent_env=bool(payload.get("inherit_parent_env", True)),
            timeout_seconds=(
                int(payload["timeout_seconds"]) if isinstance(payload.get("timeout_seconds"), int) else None
            ),
            created_at=parsed_created_at,
        )

    def _handle_for_command(
        self,
        metadata: _CommandMetadata,
        layout: SandboxCommandLayout,
    ) -> CommandRunHandle:
        cached = self._handles.get(metadata.command_id)
        if cached is not None:
            return cached
        handle = CommandRunHandle(
            run_id=metadata.command_id,
            pid=self._read_pid(layout.pid_file),
            command=list(metadata.command),
            cwd=metadata.cwd,
            stdout_path=str(layout.stdout_file),
            stderr_path=str(layout.stderr_file),
            result_path=str(layout.result_file),
            pid_path=str(layout.pid_file),
            cancel_path=str(layout.cancel_file),
            timeout_path=str(layout.timeout_file),
            started_at=metadata.created_at,
        )
        self._handles[metadata.command_id] = handle
        return handle

    @staticmethod
    def _read_pid(path: Path) -> int | None:
        if not path.exists():
            return None
        try:
            return int(path.read_text(encoding="utf-8").strip())
        except ValueError:
            return None

    @staticmethod
    def _read_text(path: Path) -> str:
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    @staticmethod
    def _validate_request(
        *,
        command: list[str],
        cwd: str,
        env: dict[str, str],
        timeout_seconds: int | None,
        network_mode: str,
    ) -> None:
        if env:
            raise CommandExecutionError("Environment overrides are not supported by the governed sandbox command API.")
        executor = ControlledCommandExecutor(
            project_root=Path(cwd),
            network_mode=network_mode,
        )
        executor.validate(
            command=str(command[0]),
            args=[str(item) for item in command[1:]],
            workdir=".",
            timeout_seconds=timeout_seconds or 60,
        )
