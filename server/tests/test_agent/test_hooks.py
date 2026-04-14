"""Tests for the runtime-wide hook bus."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.context import CompactionMetadata
from hive.agent.hooks import (
    HookContext,
    HookDispatchError,
    HookManager,
    PromptHookPayload,
    ToolHookPayload,
)
from hive.agent.providers.base import LLMResponse, TokenUsage, ToolCall
from hive.agent.runtime import HiveAgent
from hive.agent.scope import AgentScope
from hive.agent.tools.registry import ToolRegistry


def _make_config(tmp_path: Path) -> AgentConfig:
    (tmp_path / "MEMORY.md").write_text("", encoding="utf-8")
    return AgentConfig(
        agent_id="keeper:test",
        role="keeper",
        system_prompt="You are a test keeper.",
        scope=AgentScope(project_id="test", agent_id="keeper:test"),
        memory_config=MemoryConfig(path=str(tmp_path / "MEMORY.md")),
        llm=LLMConfig(model="claude-sonnet-4-6"),
        tools=[],
    )


def _session_factory() -> MagicMock:
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session.add = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    return MagicMock(return_value=session)


def _llm_response(text: str, tool_calls=None) -> LLMResponse:
    return LLMResponse(
        text=text,
        tool_calls=tool_calls,
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        stop_reason="stop" if not tool_calls else "tool_use",
    )


@pytest.mark.asyncio
async def test_hook_manager_fail_open_continues_after_callback_error():
    manager = HookManager()
    calls: list[str] = []

    def broken(_payload):
        raise RuntimeError("boom")

    def healthy(_payload):
        calls.append("healthy")

    manager.register("before_prompt_assemble", broken, failure_mode="fail_open", name="broken")
    manager.register("before_prompt_assemble", healthy, failure_mode="fail_open", name="healthy")

    result = await manager.emit(
        "before_prompt_assemble",
        PromptHookPayload(
            context=HookContext(project_id="p", agent_id="a", trace_id="t", run_id="r"),
            input_preview="hello",
            sender=None,
            role="keeper",
        ),
    )

    assert result.callback_count == 2
    assert result.failure_count == 1
    assert calls == ["healthy"]


@pytest.mark.asyncio
async def test_hook_manager_fail_closed_raises_dispatch_error():
    manager = HookManager()

    def broken(_payload):
        raise RuntimeError("boom")

    manager.register("before_response_emit", broken, failure_mode="fail_closed", name="broken")

    with pytest.raises(HookDispatchError):
        await manager.emit(
            "before_response_emit",
            PromptHookPayload(
                context=HookContext(project_id="p", agent_id="a", trace_id="t", run_id="r"),
                input_preview="hello",
                sender=None,
                role="keeper",
            ),
        )


@pytest.mark.asyncio
async def test_tool_registry_emits_before_and_after_tool_hook_payloads():
    manager = HookManager()
    before_payloads: list[ToolHookPayload] = []
    after_payloads: list[ToolHookPayload] = []

    manager.register("before_tool_call", before_payloads.append)
    manager.register("after_tool_call", after_payloads.append)

    registry = ToolRegistry(
        tool_names=[],
        scope=AgentScope(project_id="test", agent_id="keeper:test"),
        hook_manager=manager,
        hook_context_provider=lambda: HookContext(
            project_id="test",
            agent_id="keeper:test",
            trace_id="trace-1",
            run_id="run-1",
        ),
    )

    call = ToolCall(id="tool-1", name="notify_pm", arguments={"message": "hello"})

    await registry._before_tool_call(call)
    await registry._after_tool_call(call, {"content": "ok", "is_error": False}, duration_ms=12)

    assert before_payloads[0].tool_use_id == "tool-1"
    assert before_payloads[0].context.run_id == "run-1"
    assert after_payloads[0].duration_ms == 12
    assert after_payloads[0].result_preview == "ok"


@pytest.mark.asyncio
async def test_runtime_emits_prompt_compaction_response_hooks_and_records_dispatch_events(tmp_path):
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.agent.tools.registry import ToolRegistry

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    inserts: list[tuple[str, dict]] = []

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        return kwargs

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock()  # type: ignore[method-assign]

    seen_phases: list[str] = []
    for phase in (
        "before_prompt_assemble",
        "after_prompt_assemble",
        "before_context_compaction",
        "after_context_compaction",
        "before_response_emit",
    ):
        agent.hooks.register(phase, lambda _payload, phase=phase: seen_phases.append(phase))

    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[ToolExecutionEnvelope(tool_use_id="call_1", tool_name="noop", content="done")]
    )
    agent.tools = registry_mock

    async def fake_compact(system_prompt, messages, threshold=0.75, memory_system=None):
        agent.context_mgr.last_compaction_metadata = CompactionMetadata(
            triggered=True,
            usage_ratio=0.88,
            split_strategy="chunked_dialogue",
            chunk_count=2,
            fallback_used=False,
            fallback_chunk_count=0,
            old_message_count=3,
            recent_message_count=len(messages),
            old_dialogue_count=2,
            old_tool_result_count=1,
        )
        return messages

    llm_responses = [
        _llm_response("", tool_calls=[ToolCall(id="call_1", name="noop", arguments={})]),
        _llm_response("done"),
    ]

    with (
        patch.object(agent.llm, "chat", new=AsyncMock(side_effect=llm_responses)),
        patch.object(agent.context_mgr, "compact_if_needed", side_effect=fake_compact),
    ):
        await agent.run("hook test", sender="Alice")

    assert seen_phases == [
        "before_prompt_assemble",
        "after_prompt_assemble",
        "before_context_compaction",
        "after_context_compaction",
        "before_response_emit",
    ]

    hook_events = [
        kwargs for table, kwargs in inserts if table == "agent_run_events" and kwargs["event_type"] == "hook_dispatch"
    ]
    recorded_phases = [row["payload"]["phase"] for row in hook_events]
    assert recorded_phases == seen_phases
