"""Tests for the shared subprocess command runner."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from hive.runtime.command_runner import CommandRunner, CommandRunSpec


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
async def test_command_runner_cancel_marks_interrupted(tmp_path: Path):
    runner = CommandRunner()
    handle = await runner.start(
        CommandRunSpec(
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
