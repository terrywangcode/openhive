"""Shared subprocess execution runtime for sandbox-capable commands."""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import signal
import subprocess
import threading
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

from hive.runtime.subprocess_env import (
    SubprocessEnvBuildResult,
    SubprocessEnvMetadata,
    SubprocessEnvPolicy,
    build_subprocess_env,
)
from hive.tracing import span


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


@dataclass(frozen=True)
class CommandRunHandle:
    """Filesystem-backed handle for one background command execution."""

    run_id: str
    pid: int | None
    command: list[str]
    cwd: str
    stdout_path: str
    stderr_path: str
    result_path: str
    pid_path: str
    cancel_path: str
    timeout_path: str
    started_at: datetime = field(default_factory=_utc_now)
    env_policy: SubprocessEnvMetadata = field(default_factory=SubprocessEnvMetadata)


@dataclass(frozen=True)
class CommandRunSpec:
    """Execution request for one subprocess-capable command."""

    command: list[str]
    cwd: str
    stdout_path: str
    stderr_path: str
    result_path: str
    pid_path: str
    cancel_path: str
    timeout_path: str
    stdin_path: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    secret_env: dict[str, str] = field(default_factory=dict)
    allowed_env_names: frozenset[str] = field(default_factory=frozenset)
    inherit_parent_env: bool = True
    env_policy: SubprocessEnvPolicy | None = None
    timeout_seconds: int | None = None
    task_id: str | None = None


@dataclass(frozen=True)
class CommandRunSnapshot:
    """Current state for one command execution."""

    run_id: str
    pid: int | None
    exit_code: int | None
    state: str
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool
    interrupted: bool
    started_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class CommandRunLogs:
    """Persisted stdout/stderr payloads for one command task."""

    run_id: str
    stdout: str
    stderr: str
    updated_at: datetime


type CommandCompletionCallback = Callable[[CommandRunSnapshot], Awaitable[None] | None]


class CommandRunner:
    """Start, inspect, and cancel subprocess executions via sidecar files."""

    def __init__(self, *, shell_bin: str = "/bin/sh") -> None:
        self._shell_bin = shell_bin
        self._active_processes: dict[str, subprocess.Popen[str]] = {}
        self._task_handles: dict[str, CommandRunHandle] = {}
        self._monitor_tasks: dict[str, threading.Thread] = {}
        self._stdio_handles: dict[str, tuple[TextIO | None, TextIO, TextIO]] = {}

    async def start(
        self,
        spec: CommandRunSpec,
        *,
        on_complete: CommandCompletionCallback | None = None,
    ) -> CommandRunHandle:
        command = self._normalize_command(spec.command)
        run_id = spec.task_id or uuid.uuid4().hex
        async with span(
            "sandbox.command.start",
            run_id=run_id,
            cwd=spec.cwd,
            argv=command,
            execution_mode="background",
            output_mode="filesystem",
            persisted_output=True,
            stdin_path_provided=spec.stdin_path is not None,
            timeout_seconds=spec.timeout_seconds or 0,
        ):
            env_result = self._build_env(spec)
            self._prepare_paths(spec)
            stdin_handle = open(spec.stdin_path, encoding="utf-8") if spec.stdin_path else None
            stdin_stream: TextIO | int = stdin_handle if stdin_handle is not None else subprocess.DEVNULL
            stdout_handle = open(spec.stdout_path, "w", encoding="utf-8")
            stderr_handle = open(spec.stderr_path, "w", encoding="utf-8")
            process = subprocess.Popen(
                command,
                cwd=spec.cwd,
                stdin=stdin_stream,
                stdout=stdout_handle,
                stderr=stderr_handle,
                start_new_session=True,
                text=True,
                env=env_result.env,
            )
            self._active_processes[run_id] = process
            self._stdio_handles[run_id] = (stdin_handle, stdout_handle, stderr_handle)
            pid = process.pid
            Path(spec.pid_path).write_text(f"{pid}\n", encoding="utf-8")
            handle = CommandRunHandle(
                run_id=run_id,
                pid=pid,
                command=command,
                cwd=spec.cwd,
                stdout_path=spec.stdout_path,
                stderr_path=spec.stderr_path,
                result_path=spec.result_path,
                pid_path=spec.pid_path,
                cancel_path=spec.cancel_path,
                timeout_path=spec.timeout_path,
                env_policy=env_result.metadata,
            )
            self._task_handles[run_id] = handle
            self._start_monitor(run_id=run_id, handle=handle, spec=spec, on_complete=on_complete)
            return handle

    async def get_task(self, task_id: str) -> CommandRunSnapshot | None:
        handle = self._task_handles.get(task_id)
        if handle is None:
            return None
        return await self.snapshot(handle, started_at=handle.started_at)

    async def get_logs(self, task_id: str) -> CommandRunLogs | None:
        handle = self._task_handles.get(task_id)
        if handle is None:
            return None
        return CommandRunLogs(
            run_id=task_id,
            stdout=self._read_text(Path(handle.stdout_path)),
            stderr=self._read_text(Path(handle.stderr_path)),
            updated_at=_utc_now(),
        )

    async def cancel_task(self, task_id: str) -> CommandRunSnapshot | None:
        handle = self._task_handles.get(task_id)
        if handle is None:
            return None
        await self.cancel(handle)
        return await self.snapshot(handle, started_at=handle.started_at)

    async def wait_for_task(
        self,
        task_id: str,
        *,
        poll_interval_ms: int = 50,
        timeout_seconds: float | None = None,
    ) -> CommandRunSnapshot | None:
        handle = self._task_handles.get(task_id)
        if handle is None:
            return None
        deadline = None
        if timeout_seconds is not None:
            deadline = asyncio.get_running_loop().time() + timeout_seconds
        while True:
            snapshot = await self.snapshot(handle, started_at=handle.started_at)
            if snapshot.state != "running":
                return snapshot
            if deadline is not None and asyncio.get_running_loop().time() >= deadline:
                return snapshot
            await asyncio.sleep(max(poll_interval_ms, 0) / 1000)

    async def run_foreground(
        self,
        spec: CommandRunSpec,
        *,
        poll_interval_ms: int = 50,
        timeout_seconds: float | None = None,
    ) -> CommandRunSnapshot:
        handle = await self.start(spec)
        snapshot = await self.wait_for_task(
            handle.run_id,
            poll_interval_ms=poll_interval_ms,
            timeout_seconds=timeout_seconds,
        )
        if snapshot is None:
            raise FileNotFoundError(f"Command task {handle.run_id!r} not found.")
        return snapshot

    async def snapshot(
        self,
        handle: CommandRunHandle,
        *,
        started_at: datetime | None = None,
    ) -> CommandRunSnapshot:
        pid = self._read_pid(Path(handle.pid_path))
        result_payload = self._read_result_payload(Path(handle.result_path))
        now = _utc_now()
        stdout = Path(handle.stdout_path).read_text(encoding="utf-8") if Path(handle.stdout_path).exists() else ""
        stderr = Path(handle.stderr_path).read_text(encoding="utf-8") if Path(handle.stderr_path).exists() else ""
        effective_started_at = started_at or handle.started_at

        if result_payload is not None:
            self._reap_process(handle.run_id)
            exit_code = self._as_int(result_payload.get("exit_code"))
            timed_out = bool(result_payload.get("timed_out", False))
            interrupted = bool(result_payload.get("interrupted", False))
            duration_ms = self._as_int(result_payload.get("duration_ms")) or 0
            state = self._terminal_state(exit_code=exit_code, timed_out=timed_out, interrupted=interrupted)
            snapshot = CommandRunSnapshot(
                run_id=handle.run_id,
                pid=pid,
                exit_code=exit_code,
                state=state,
                stdout=stdout,
                stderr=stderr,
                duration_ms=duration_ms,
                timed_out=timed_out,
                interrupted=interrupted,
                started_at=effective_started_at,
                updated_at=now,
            )
        else:
            elapsed_ms = max(int((now - effective_started_at).total_seconds() * 1000), 0)
            is_running = pid is not None and self._pid_exists(pid)
            monitor = self._monitor_tasks.get(handle.run_id)
            if monitor is not None and monitor.is_alive():
                is_running = True
            if not is_running and elapsed_ms < 2000 and not Path(handle.cancel_path).exists():
                is_running = True
            snapshot = CommandRunSnapshot(
                run_id=handle.run_id,
                pid=pid,
                exit_code=None,
                state="running" if is_running else "failed",
                stdout=stdout,
                stderr=stderr,
                duration_ms=elapsed_ms,
                timed_out=Path(handle.timeout_path).exists(),
                interrupted=Path(handle.cancel_path).exists(),
                started_at=effective_started_at,
                updated_at=now,
            )

        async with span(
            "sandbox.command.snapshot",
            run_id=handle.run_id,
            cwd=handle.cwd,
            state=snapshot.state,
            exit_code=snapshot.exit_code,
            duration_ms=snapshot.duration_ms,
            timed_out=snapshot.timed_out,
            interrupted=snapshot.interrupted,
            stdout_bytes=self._text_bytes(stdout),
            stderr_bytes=self._text_bytes(stderr),
            persisted_output=True,
        ):
            return snapshot

    async def cancel(self, handle: CommandRunHandle) -> None:
        pid = self._read_pid(Path(handle.pid_path))
        async with span(
            "sandbox.command.cancel",
            run_id=handle.run_id,
            cwd=handle.cwd,
            known_pid=pid or handle.pid,
            cancel_marker_path=handle.cancel_path,
            persisted_output=True,
        ):
            Path(handle.cancel_path).write_text("1\n", encoding="utf-8")
            candidate_pids = [handle.pid, pid]
            for pid in candidate_pids:
                if pid is None or not self._pid_exists(pid):
                    continue
                try:
                    os.killpg(os.getpgid(pid), signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except ProcessLookupError:
                        continue
            monitor = self._monitor_tasks.get(handle.run_id)
            if monitor is None and not Path(handle.result_path).exists():
                Path(handle.result_path).write_text(
                    '{"exit_code":null,"duration_ms":0,"timed_out":false,"interrupted":true}',
                    encoding="utf-8",
                )
                self._reap_process(handle.run_id)
            elif monitor is not None:
                deadline = time.monotonic() + 2
                while not Path(handle.result_path).exists() and monitor.is_alive() and time.monotonic() < deadline:
                    await asyncio.sleep(0.05)

    @staticmethod
    def _normalize_command(command: list[str]) -> list[str]:
        if not command:
            raise ValueError("CommandRunner requires a non-empty command.")
        return [str(item) for item in command]

    @staticmethod
    def _prepare_paths(spec: CommandRunSpec) -> None:
        for raw_path in [
            spec.stdin_path,
            spec.stdout_path,
            spec.stderr_path,
            spec.result_path,
            spec.pid_path,
            spec.cancel_path,
            spec.timeout_path,
        ]:
            if raw_path is None:
                continue
            Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
        Path(spec.stdout_path).write_text("", encoding="utf-8")
        Path(spec.stderr_path).write_text("", encoding="utf-8")
        for raw_path in [spec.result_path, spec.cancel_path, spec.timeout_path]:
            path = Path(raw_path)
            if path.exists():
                path.unlink()

    @staticmethod
    def _text_bytes(text: str) -> int:
        return len(text.encode("utf-8"))

    @staticmethod
    def _read_text(path: Path) -> str:
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    def _reap_process(self, run_id: str) -> None:
        process = self._active_processes.get(run_id)
        if process is None:
            return
        try:
            process.wait(timeout=0)
        except subprocess.TimeoutExpired:
            # The child process is still unwinding; keep the handle so a later
            # snapshot or cancel can reap it without leaking a ResourceWarning.
            return
        self._active_processes.pop(run_id, None)

    def _start_monitor(
        self,
        *,
        run_id: str,
        handle: CommandRunHandle,
        spec: CommandRunSpec,
        on_complete: CommandCompletionCallback | None,
    ) -> None:
        existing = self._monitor_tasks.get(run_id)
        if existing is not None and existing.is_alive():
            return

        def _watch_process() -> None:
            process = self._active_processes.get(run_id)
            if process is None:
                return
            finished_at = handle.started_at
            timed_out = False
            exit_code: int | None = None
            try:
                exit_code, finished_at, timed_out = self._wait_for_process(
                    process,
                    handle,
                    spec.timeout_seconds,
                )
            finally:
                self._close_stdio_handles(run_id)
                interrupted = Path(handle.cancel_path).exists()
                if timed_out:
                    Path(handle.timeout_path).write_text("1\n", encoding="utf-8")
                duration_ms = max(int((finished_at - handle.started_at).total_seconds() * 1000), 0)
                if not Path(handle.result_path).exists():
                    Path(handle.result_path).write_text(
                        json.dumps(
                            {
                                "exit_code": exit_code,
                                "duration_ms": duration_ms,
                                "timed_out": timed_out,
                                "interrupted": interrupted,
                            },
                            ensure_ascii=True,
                        ),
                        encoding="utf-8",
                    )
                self._reap_process(run_id)
                self._monitor_tasks.pop(run_id, None)

            if on_complete is None:
                return
            snapshot = asyncio.run(self.snapshot(handle, started_at=handle.started_at))
            maybe_awaitable = on_complete(snapshot)
            if inspect.isawaitable(maybe_awaitable):

                async def _await_callback() -> None:
                    await maybe_awaitable

                asyncio.run(_await_callback())

        watcher = threading.Thread(target=_watch_process, name=f"command-runner-{run_id}", daemon=True)
        watcher.start()
        self._monitor_tasks[run_id] = watcher

    @staticmethod
    def _read_pid(path: Path) -> int | None:
        if not path.exists():
            return None
        try:
            return int(path.read_text(encoding="utf-8").strip())
        except ValueError:
            return None

    @staticmethod
    def _read_result_payload(path: Path) -> dict[str, object] | None:
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

    @staticmethod
    def _pid_exists(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    @staticmethod
    def _as_int(value: object) -> int | None:
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, int):
            return value
        return None

    @staticmethod
    def _terminal_state(*, exit_code: int | None, timed_out: bool, interrupted: bool) -> str:
        if timed_out:
            return "failed"
        if interrupted:
            return "cancelled"
        if exit_code == 0:
            return "completed"
        return "failed"

    @staticmethod
    def _build_env(spec: CommandRunSpec) -> SubprocessEnvBuildResult:
        policy = spec.env_policy or SubprocessEnvPolicy(
            inherit_parent_env=spec.inherit_parent_env,
            explicit_env=spec.env,
            secret_env=spec.secret_env,
            allowed_env_names=spec.allowed_env_names,
        )
        return build_subprocess_env(policy)

    def _close_stdio_handles(self, run_id: str) -> None:
        handles = self._stdio_handles.pop(run_id, None)
        if handles is None:
            return
        for handle in handles:
            if handle is None:
                continue
            handle.close()

    def _wait_for_process(
        self,
        process: subprocess.Popen[str],
        handle: CommandRunHandle,
        timeout_seconds: int | None,
    ) -> tuple[int | None, datetime, bool]:
        timeout = max(int(timeout_seconds or 0), 0)
        timed_out = False
        try:
            if timeout > 0:
                exit_code = process.wait(timeout=timeout)
            else:
                exit_code = process.wait()
        except subprocess.TimeoutExpired:
            timed_out = True
            self._terminate_process(process.pid)
            try:
                exit_code = process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._kill_process(process.pid)
                exit_code = process.wait()
        return exit_code, _utc_now(), timed_out

    @staticmethod
    def _terminate_process(pid: int | None) -> None:
        if pid is None:
            return
        try:
            os.killpg(os.getpgid(pid), signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                return

    @staticmethod
    def _kill_process(pid: int | None) -> None:
        if pid is None:
            return
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                return
