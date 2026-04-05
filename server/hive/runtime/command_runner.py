"""Shared subprocess execution runtime for sandbox-capable commands."""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import shlex
import signal
import subprocess
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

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
        self._completion_watchers: dict[str, asyncio.Task[None]] = {}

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
            self._prepare_paths(spec)
            script = self._build_script(spec, command)
            process = subprocess.Popen(
                [self._shell_bin, "-lc", script],
                cwd=spec.cwd,
                start_new_session=True,
                text=True,
            )
            self._active_processes[run_id] = process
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
            )
            self._task_handles[run_id] = handle
            if on_complete is not None:
                self._register_completion_hook(run_id, on_complete)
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
            if not Path(handle.result_path).exists():
                Path(handle.result_path).write_text(
                    '{"exit_code":null,"duration_ms":0,"timed_out":false,"interrupted":true}',
                    encoding="utf-8",
                )
            self._reap_process(handle.run_id)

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

    def _build_script(self, spec: CommandRunSpec, command: list[str]) -> str:
        env_exports = "\n".join(
            f"export {key}={shlex.quote(value)}"
            for key, value in sorted(spec.env.items())
        )
        timeout_seconds = max(int(spec.timeout_seconds or 0), 0)
        command_str = shlex.join(command)
        cwd_str = shlex.quote(spec.cwd)
        stdin_redirect = f" < {shlex.quote(spec.stdin_path)}" if spec.stdin_path else ""
        stdout_str = shlex.quote(spec.stdout_path)
        stderr_str = shlex.quote(spec.stderr_path)
        result_str = shlex.quote(spec.result_path)
        pid_str = shlex.quote(spec.pid_path)
        cancel_str = shlex.quote(spec.cancel_path)
        timeout_str = shlex.quote(spec.timeout_path)
        return f"""
set +e
cd {cwd_str}
{env_exports}
start_ts=$(date +%s)
{command_str}{stdin_redirect} > {stdout_str} 2> {stderr_str} &
child=$!
echo "$child" > {pid_str}
if [ {timeout_seconds} -gt 0 ]; then
  (
    sleep {timeout_seconds}
    if kill -0 "$child" 2>/dev/null; then
      echo "1" > {timeout_str}
      kill -TERM "$child" 2>/dev/null || true
      sleep 2
      kill -KILL "$child" 2>/dev/null || true
    fi
  ) &
  watchdog=$!
else
  watchdog=""
fi
wait "$child"
exit_code=$?
if [ -n "$watchdog" ]; then
  kill "$watchdog" 2>/dev/null || true
  wait "$watchdog" 2>/dev/null || true
fi
end_ts=$(date +%s)
timed_out=false
interrupted=false
if [ -f {timeout_str} ]; then
  timed_out=true
fi
if [ -f {cancel_str} ]; then
  interrupted=true
fi
cat > {result_str} <<EOF
{{"exit_code":$exit_code,"duration_ms":$(((end_ts-start_ts)*1000)),"timed_out":$timed_out,"interrupted":$interrupted}}
EOF
"""

    def _reap_process(self, run_id: str) -> None:
        process = self._active_processes.get(run_id)
        if process is None:
            return
        try:
            process.wait(timeout=0)
        except subprocess.TimeoutExpired:
            # The shell wrapper is still unwinding; keep the handle so a later
            # snapshot or cancel can reap it without leaking a ResourceWarning.
            return
        self._active_processes.pop(run_id, None)

    def _register_completion_hook(
        self,
        task_id: str,
        callback: CommandCompletionCallback,
    ) -> None:
        existing = self._completion_watchers.get(task_id)
        if existing is not None:
            existing.cancel()

        async def _watch() -> None:
            snapshot = await self.wait_for_task(task_id)
            if snapshot is None:
                return
            maybe_awaitable = callback(snapshot)
            if inspect.isawaitable(maybe_awaitable):
                await maybe_awaitable

        watcher = asyncio.create_task(_watch())
        watcher.add_done_callback(lambda _: self._completion_watchers.pop(task_id, None))
        self._completion_watchers[task_id] = watcher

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
