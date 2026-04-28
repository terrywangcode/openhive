"""Tests for conservative ToolRegistry orchestration."""

from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.orchestration import PreparedToolCall, partition_tool_calls
from hive.agent.tools.registry import ToolRegistry


def _scope() -> AgentScope:
    return AgentScope(project_id="proj_orch", agent_id="keeper:proj_orch")


class _SafeTool:
    description = "safe"

    @classmethod
    def is_concurrency_safe(cls, arguments: dict) -> bool:
        return True

    @classmethod
    def interrupt_behavior(cls) -> str:
        return "block"

    async def execute(self, **params) -> str:
        await asyncio.sleep(params.get("delay", 0.05))
        return params["value"]


class _UnsafeTool(_SafeTool):
    @classmethod
    def is_concurrency_safe(cls, arguments: dict) -> bool:
        return False


class _RecordingUnsafeTool(_UnsafeTool):
    def __init__(self) -> None:
        self.last_params: dict[str, object] | None = None

    async def execute(self, **params) -> str:
        self.last_params = params
        return params["value"]


def _call(name: str, call_id: str, **arguments):
    call = MagicMock()
    call.name = name
    call.id = call_id
    call.arguments = arguments
    return call


def test_partition_tool_calls_splits_concurrent_and_exclusive_batches():
    safe_1 = PreparedToolCall(call=_call("safe", "1"), tool=_SafeTool())
    safe_2 = PreparedToolCall(call=_call("safe", "2"), tool=_SafeTool())
    unsafe = PreparedToolCall(call=_call("unsafe", "3"), tool=_UnsafeTool())
    safe_3 = PreparedToolCall(call=_call("safe", "4"), tool=_SafeTool())

    batches = partition_tool_calls([safe_1, safe_2, unsafe, safe_3])

    assert [batch.mode for batch in batches] == ["concurrent", "exclusive", "concurrent"]
    assert [len(batch.calls) for batch in batches] == [2, 1, 1]


@pytest.mark.asyncio
async def test_execute_envelopes_runs_safe_batch_concurrently_and_preserves_order():
    registry = ToolRegistry(tool_names=[], scope=_scope())
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)
    registry._tools = {
        "safe": _SafeTool(),
        "unsafe": _UnsafeTool(),
    }

    calls = [
        _call("safe", "1", value="first", delay=0.08),
        _call("safe", "2", value="second", delay=0.08),
        _call("unsafe", "3", value="third", delay=0.01),
    ]

    started = time.monotonic()
    results = await registry.execute_envelopes(calls)
    elapsed = time.monotonic() - started

    assert [result.content for result in results] == ["first", "second", "third"]
    assert elapsed < 0.16
    assert registry._after_tool_call.await_count == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("tool_name", ["run_skill", "run_keeper_skill"])
async def test_execute_envelopes_marks_skill_run_tools_as_skill_execution(tool_name: str):
    registry = ToolRegistry(tool_names=[], scope=_scope())
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)
    recording_tool = _RecordingUnsafeTool()
    registry._tools = {tool_name: recording_tool}
    progress_events = []
    registry._emit_progress = progress_events.append

    results = await registry.execute_envelopes(
        [_call(tool_name, "skill_1", value='{"ok": true}', skill_name="intent-classifier")]
    )

    assert len(results) == 1
    assert recording_tool.last_params is not None
    assert recording_tool.last_params["tool_use_id"] == "skill_1"
    assert results[0].metadata["execution_context"] == "skill"
    assert results[0].metadata["execution_name"] == "intent-classifier"
    assert results[0].metadata["skill_name"] == "intent-classifier"
    assert [event.stage for event in progress_events] == ["queued", "running", "completed"]
    for event in progress_events:
        subprocess_metadata = event.metadata["subprocess"]
        assert subprocess_metadata["tool_use_id"] == "skill_1"
        assert subprocess_metadata["env_policy_mode"] == "skill_subprocess_minimal"
        assert "argv" not in subprocess_metadata


@pytest.mark.asyncio
async def test_execute_envelopes_emits_skill_policy_rejection_event():
    runtime_event_sink = AsyncMock()
    registry = ToolRegistry(tool_names=[], scope=_scope(), runtime_event_sink=runtime_event_sink)
    registry._validator.validate = MagicMock(return_value=(False, "policy denied"))
    registry._tools = {"run_skill": _UnsafeTool()}

    results = await registry.execute_envelopes(
        [_call("run_skill", "skill_blocked", value="ignored", skill_name="intent-classifier")]
    )

    assert len(results) == 1
    assert results[0].is_error is True
    runtime_event_sink.assert_awaited_once_with(
        "skill_policy_rejected",
        {
            "tool_use_id": "skill_blocked",
            "skill_name": "intent-classifier",
            "reason": "policy denied",
        },
    )
