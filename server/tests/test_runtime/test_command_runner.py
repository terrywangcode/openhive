"""Tests for the shared subprocess command runner."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from hive.runtime.command_runner import CommandRunner, CommandRunSpec
from hive.tracing import drain_span_collector, init_span_collector, set_run_id, set_trace_id


@pytest.mark.asyncio
async def test_command_runner_completes_and_captures_output(tmp_path: Path):
    runner = CommandRunner()
    handle = await runner.start(
        CommandRunSpec(
            command=["/bin/sh", "-lc", "echo hello"],
            cwd=str(tmp_path),
            stdout_path=str(tmp_path / "stdout.log"),
            stderr_path=str(tmp_path / "stderr.log"),
            result_path=str(tmp_path / "result.json"),
            pid_path=str(tmp_path / "pid"),
            cancel_path=str(tmp_path / "cancel"),
            timeout_path=str(tmp_path / "timeout"),
        )
    )

    for _ in range(50):
        snapshot = await runner.snapshot(handle)
        if snapshot.state != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("CommandRunner never reached a terminal state.")

    assert snapshot.state == "completed"
    assert "hello" in snapshot.stdout
    assert snapshot.exit_code == 0


@pytest.mark.asyncio
async def test_command_runner_passes_stdin_from_file(tmp_path: Path):
    runner = CommandRunner()
    stdin_path = tmp_path / "stdin.json"
    stdin_path.write_text('{"message":"hello"}', encoding="utf-8")
    handle = await runner.start(
        CommandRunSpec(
            task_id="stdin_task",
            command=["/bin/sh", "-lc", "cat"],
            cwd=str(tmp_path),
            stdin_path=str(stdin_path),
            stdout_path=str(tmp_path / "stdout.log"),
            stderr_path=str(tmp_path / "stderr.log"),
            result_path=str(tmp_path / "result.json"),
            pid_path=str(tmp_path / "pid"),
            cancel_path=str(tmp_path / "cancel"),
            timeout_path=str(tmp_path / "timeout"),
        )
    )

    for _ in range(50):
        snapshot = await runner.snapshot(handle)
        if snapshot.state != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("CommandRunner never reached a terminal state.")

    assert snapshot.state == "completed"
    assert snapshot.stdout.strip() == '{"message":"hello"}'
    by_id = await runner.get_task("stdin_task")
    assert by_id is not None
    assert by_id.run_id == "stdin_task"
    logs = await runner.get_logs("stdin_task")
    assert logs is not None
    assert logs.stdout.strip() == '{"message":"hello"}'


@pytest.mark.asyncio
async def test_command_runner_cancel_marks_interrupted(tmp_path: Path):
    runner = CommandRunner()
    handle = await runner.start(
        CommandRunSpec(
            task_id="cancel_task",
            command=["/bin/sh", "-lc", "sleep 5"],
            cwd=str(tmp_path),
            stdout_path=str(tmp_path / "stdout.log"),
            stderr_path=str(tmp_path / "stderr.log"),
            result_path=str(tmp_path / "result.json"),
            pid_path=str(tmp_path / "pid"),
            cancel_path=str(tmp_path / "cancel"),
            timeout_path=str(tmp_path / "timeout"),
        )
    )

    await runner.cancel(handle)
    for _ in range(50):
        snapshot = await runner.snapshot(handle)
        if snapshot.state != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("Cancelled command never reached a terminal state.")

    assert snapshot.state == "cancelled"
    assert snapshot.interrupted is True
    cancelled = await runner.cancel_task("cancel_task")
    assert cancelled is not None
    assert cancelled.state == "cancelled"


@pytest.mark.asyncio
async def test_command_runner_run_foreground_waits_for_terminal_state(tmp_path: Path):
    runner = CommandRunner()
    snapshot = await runner.run_foreground(
        CommandRunSpec(
            task_id="foreground_task",
            command=["/bin/sh", "-lc", "echo foreground"],
            cwd=str(tmp_path),
            stdout_path=str(tmp_path / "stdout.log"),
            stderr_path=str(tmp_path / "stderr.log"),
            result_path=str(tmp_path / "result.json"),
            pid_path=str(tmp_path / "pid"),
            cancel_path=str(tmp_path / "cancel"),
            timeout_path=str(tmp_path / "timeout"),
        )
    )

    assert snapshot.run_id == "foreground_task"
    assert snapshot.state == "completed"
    assert snapshot.stdout.strip() == "foreground"


@pytest.mark.asyncio
async def test_command_runner_completion_hook_receives_terminal_snapshot(tmp_path: Path):
    runner = CommandRunner()
    completed: list[tuple[str, str]] = []
    event = asyncio.Event()

    async def _on_complete(snapshot):
        completed.append((snapshot.run_id, snapshot.state))
        event.set()

    await runner.start(
        CommandRunSpec(
            task_id="hook_task",
            command=["/bin/sh", "-lc", "echo hook"],
            cwd=str(tmp_path),
            stdout_path=str(tmp_path / "stdout.log"),
            stderr_path=str(tmp_path / "stderr.log"),
            result_path=str(tmp_path / "result.json"),
            pid_path=str(tmp_path / "pid"),
            cancel_path=str(tmp_path / "cancel"),
            timeout_path=str(tmp_path / "timeout"),
        ),
        on_complete=_on_complete,
    )

    await asyncio.wait_for(event.wait(), timeout=5)
    assert completed == [("hook_task", "completed")]


@pytest.mark.asyncio
async def test_command_runner_emits_spans_when_collector_is_active(tmp_path: Path):
    init_span_collector()
    set_trace_id("trace_sandbox_command")
    set_run_id("task_123")

    runner = CommandRunner()
    handle = await runner.start(
        CommandRunSpec(
            command=["/bin/sh", "-lc", "echo traced"],
            cwd=str(tmp_path),
            stdout_path=str(tmp_path / "stdout.log"),
            stderr_path=str(tmp_path / "stderr.log"),
            result_path=str(tmp_path / "result.json"),
            pid_path=str(tmp_path / "pid"),
            cancel_path=str(tmp_path / "cancel"),
            timeout_path=str(tmp_path / "timeout"),
        )
    )

    for _ in range(50):
        snapshot = await runner.snapshot(handle)
        if snapshot.state != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("CommandRunner never reached a terminal state.")

    spans = drain_span_collector()
    operations = {item.operation: item for item in spans}

    assert "sandbox.command.start" in operations
    assert "sandbox.command.snapshot" in operations
    assert all(item.trace_id == "trace_sandbox_command" for item in spans)
    assert all(item.run_id == "task_123" for item in spans)
    assert operations["sandbox.command.start"].attributes["execution_mode"] == "background"
    assert operations["sandbox.command.start"].attributes["persisted_output"] is True
    assert operations["sandbox.command.start"].attributes["stdin_path_provided"] is False
    assert operations["sandbox.command.snapshot"].attributes["state"] == "completed"
    assert operations["sandbox.command.snapshot"].attributes["exit_code"] == 0
    assert operations["sandbox.command.snapshot"].attributes["stdout_bytes"] >= len("traced")
    assert operations["sandbox.command.snapshot"].attributes["stderr_bytes"] == 0
    assert operations["sandbox.command.snapshot"].attributes["persisted_output"] is True


@pytest.mark.asyncio
async def test_command_runner_spawns_direct_argv_without_shell_wrapper(tmp_path: Path):
    runner = CommandRunner()

    class _FakeProcess:
        def __init__(self) -> None:
            self.pid = 12345

        def wait(self, timeout=None) -> int:
            return 0

    with patch("hive.runtime.command_runner.subprocess.Popen", return_value=_FakeProcess()) as mock_popen:
        handle = await runner.start(
            CommandRunSpec(
                task_id="argv_task",
                command=["python3", "--version"],
                cwd=str(tmp_path),
                stdout_path=str(tmp_path / "stdout.log"),
                stderr_path=str(tmp_path / "stderr.log"),
                result_path=str(tmp_path / "result.json"),
                pid_path=str(tmp_path / "pid"),
                cancel_path=str(tmp_path / "cancel"),
                timeout_path=str(tmp_path / "timeout"),
            )
        )

    assert handle.run_id == "argv_task"
    assert mock_popen.call_args.args[0] == ["python3", "--version"]


@pytest.mark.asyncio
async def test_command_runner_can_disable_parent_env_inheritance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    runner = CommandRunner()
    monkeypatch.setenv("OPENAI_API_KEY", "sk-parent-secret")

    class _FakeProcess:
        def __init__(self) -> None:
            self.pid = 12345

        def wait(self, timeout=None) -> int:
            return 0

    with patch("hive.runtime.command_runner.subprocess.Popen", return_value=_FakeProcess()) as mock_popen:
        await runner.start(
            CommandRunSpec(
                task_id="env_task",
                command=["python3", "--version"],
                cwd=str(tmp_path),
                stdout_path=str(tmp_path / "stdout.log"),
                stderr_path=str(tmp_path / "stderr.log"),
                result_path=str(tmp_path / "result.json"),
                pid_path=str(tmp_path / "pid"),
                cancel_path=str(tmp_path / "cancel"),
                timeout_path=str(tmp_path / "timeout"),
                env={"PATH": str(tmp_path / "bin")},
                inherit_parent_env=False,
            )
        )

    popen_env = mock_popen.call_args.kwargs["env"]
    assert popen_env["PATH"] == str(tmp_path / "bin")
    assert "OPENAI_API_KEY" not in popen_env


@pytest.mark.asyncio
async def test_command_runner_uses_devnull_when_no_stdin_path(tmp_path: Path):
    runner = CommandRunner()

    class _FakeProcess:
        def __init__(self) -> None:
            self.pid = 12345

        def wait(self, timeout=None) -> int:
            return 0

    with patch("hive.runtime.command_runner.subprocess.Popen", return_value=_FakeProcess()) as mock_popen:
        await runner.start(
            CommandRunSpec(
                task_id="devnull_stdin_task",
                command=["python3", "--version"],
                cwd=str(tmp_path),
                stdout_path=str(tmp_path / "stdout.log"),
                stderr_path=str(tmp_path / "stderr.log"),
                result_path=str(tmp_path / "result.json"),
                pid_path=str(tmp_path / "pid"),
                cancel_path=str(tmp_path / "cancel"),
                timeout_path=str(tmp_path / "timeout"),
            )
        )

    assert mock_popen.call_args.kwargs["stdin"] == subprocess.DEVNULL
