"""Tests for Keeper's restricted project command tool."""

from __future__ import annotations

from pathlib import Path

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import RunProjectCommandTool
from hive.security.command_executor import CommandExecutionResult


class _FakeExecutor:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str], str | None, int]] = []

    def execute(
        self,
        *,
        command: str,
        args: list[str],
        workdir: str | None,
        timeout_seconds: int,
    ) -> CommandExecutionResult:
        self.calls.append((command, args, workdir, timeout_seconds))
        return CommandExecutionResult(
            argv=[command, *args],
            cwd=Path("/tmp/project"),
            exit_code=0,
            stdout="ok",
            stderr="",
            duration_ms=12,
            network_required=False,
        )


def _scope(project_id: str = "test_proj") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


@pytest.mark.asyncio
async def test_run_project_command_uses_executor(tmp_path: Path) -> None:
    fake_executor = _FakeExecutor()
    tool = RunProjectCommandTool(scope=_scope(), workspace=tmp_path, executor=fake_executor)

    result = await tool.execute(
        command="date",
        args=[],
        workdir=".",
        timeout_seconds=10,
    )

    assert fake_executor.calls == [("date", [], ".", 10)]
    assert "Command succeeded" in result
    assert "`date`" in result


@pytest.mark.asyncio
async def test_run_project_command_formats_failure_output(tmp_path: Path) -> None:
    class _FailingExecutor:
        def execute(self, **kwargs) -> CommandExecutionResult:
            return CommandExecutionResult(
                argv=["pytest"],
                cwd=Path("/tmp/project"),
                exit_code=2,
                stdout="",
                stderr="test failures",
                duration_ms=20,
                network_required=False,
            )

    tool = RunProjectCommandTool(scope=_scope(), workspace=tmp_path, executor=_FailingExecutor())

    result = await tool.execute(command="pytest", args=["tests/"], timeout_seconds=15)

    assert "Command failed" in result
    assert "test failures" in result
