"""Tests for sandbox service tracing integration."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.sandbox.service import SandboxCommandService
from hive.sandbox.types import SandboxTask
from hive.tracing import set_trace_id


def _session_factory(session: AsyncMock) -> MagicMock:
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    return MagicMock(return_value=session)


def _sandbox_row(log_root: str) -> MagicMock:
    row = MagicMock()
    row.project_id = "proj_1"
    row.backend = "codex"
    row.status = "running"
    row.log_root = log_root
    return row


@pytest.mark.asyncio
async def test_list_runtime_events_flushes_execution_spans(tmp_path: Path):
    stdout_path = tmp_path / "command.stdout.log"
    stdout_path.write_text("line one\nline two\n", encoding="utf-8")

    backend = AsyncMock()
    backend.get_task = AsyncMock(
        return_value=SandboxTask(
            task_id="task_1",
            backend="local",
            status="running",
            created_at=datetime(2026, 4, 3, 12, 0, 0),
            updated_at=datetime(2026, 4, 3, 12, 0, 5),
        )
    )
    backend.list_artifacts = AsyncMock(return_value=[])

    session = AsyncMock()
    service = SandboxCommandService(
        session_factory=_session_factory(session),
        backends={"codex": backend},
    )

    set_trace_id("trace_runtime_events")

    with (
        patch("hive.sandbox.service.get_sandbox_run", AsyncMock(return_value=_sandbox_row(str(tmp_path)))),
        patch("hive.sandbox.service.flush_spans", AsyncMock()) as flush_spans,
    ):
        events = await service.list_runtime_events("task_1", after_sequence=0)

    assert [event.event_kind for event in events] == ["lifecycle", "stdout", "stdout"]
    flush_spans.assert_awaited_once()

    spans = flush_spans.await_args.args[0]
    assert [item.operation for item in spans] == ["sandbox.task.list_runtime_events"]
    assert spans[0].project_id == "proj_1"
    assert spans[0].agent_id == "sandbox:task_1"
    assert spans[0].run_id == "task_1"
    assert spans[0].trace_id == "trace_runtime_events"
    assert spans[0].attributes["after_sequence"] == 0
