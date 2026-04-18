"""Tests for the reusable sandbox-local command service."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from hive.sandbox.local_command_service import SandboxLocalCommandService


@pytest.mark.asyncio
async def test_local_command_service_creates_polls_and_reads_logs(tmp_path: Path):
    service = SandboxLocalCommandService(commands_root=tmp_path / "commands")

    command = await service.create_command(
        project_id="proj_1",
        command=["/bin/sh", "-lc", "echo hello"],
        cwd=str(tmp_path),
    )

    for _ in range(50):
        command = await service.get_command(command.command_id)
        if command is not None and command.state != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("SandboxLocalCommandService command never reached a terminal state.")

    assert command is not None
    assert command.project_id == "proj_1"
    assert command.state == "completed"

    logs = await service.get_logs(command.command_id)
    assert logs is not None
    assert logs.stdout.strip() == "hello"
    assert logs.stderr == ""


@pytest.mark.asyncio
async def test_local_command_service_supports_cancellation(tmp_path: Path):
    service = SandboxLocalCommandService(commands_root=tmp_path / "commands")

    command = await service.create_command(
        project_id="proj_1",
        command=["/bin/sh", "-lc", "sleep 5"],
        cwd=str(tmp_path),
    )

    cancelled = await service.cancel_command(command.command_id)
    assert cancelled is not None

    for _ in range(50):
        cancelled = await service.get_command(command.command_id)
        if cancelled is not None and cancelled.state != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("Cancelled sandbox command never reached a terminal state.")

    assert cancelled is not None
    assert cancelled.state == "cancelled"
    assert cancelled.interrupted is True


@pytest.mark.asyncio
async def test_local_command_service_keeps_secret_env_out_of_metadata(tmp_path: Path):
    service = SandboxLocalCommandService(commands_root=tmp_path / "commands")

    command = await service.create_command(
        project_id="proj_1",
        command=["/bin/sh", "-lc", "printf '%s' \"$OPENAI_API_KEY\""],
        cwd=str(tmp_path),
        env={"TMPDIR": str(tmp_path / "tmp")},
        secret_env={"OPENAI_API_KEY": "sk-runtime-secret"},
        inherit_parent_env=False,
    )

    for _ in range(50):
        command = await service.get_command(command.command_id)
        if command is not None and command.state != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("SandboxLocalCommandService secret-env command never reached a terminal state.")

    assert command is not None
    assert command.state == "completed"

    logs = await service.get_logs(command.command_id)
    assert logs is not None
    assert logs.stdout == "sk-runtime-secret"

    meta_path = tmp_path / "commands" / command.command_id / "meta.json"
    payload = json.loads(meta_path.read_text(encoding="utf-8"))
    assert payload["env"] == {"TMPDIR": str(tmp_path / "tmp")}
    assert "secret_env" not in payload
    assert "sk-runtime-secret" not in meta_path.read_text(encoding="utf-8")
