"""Tests for HiveAgent — core loop with mocked LLM and tools."""

import asyncio
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.context import CompactionMetadata
from hive.agent.memory_search import MemorySearchResult
from hive.agent.providers.base import LLMResponse, TokenUsage
from hive.agent.runtime import HiveAgent
from hive.agent.scope import AgentScope
from hive.pool.base import DelegationContext


def _empty_execute_result() -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    result.scalars.return_value.all.return_value = []
    result.scalars.return_value.first.return_value = None
    return result


def _session_factory() -> MagicMock:
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session.add = MagicMock()
    session.execute = AsyncMock(return_value=_empty_execute_result())
    session.commit = AsyncMock()
    return MagicMock(return_value=session)


def _make_config(tmp_path: Path, tools: list[str] | None = None) -> AgentConfig:
    (tmp_path / "MEMORY.md").write_text("", encoding="utf-8")
    return AgentConfig(
        agent_id="keeper:test",
        role="keeper",
        system_prompt="You are a test keeper.",
        scope=AgentScope(project_id="test", agent_id="keeper:test"),
        memory_config=MemoryConfig(path=str(tmp_path / "MEMORY.md")),
        llm=LLMConfig(model="claude-sonnet-4-6"),
        tools=tools or [],
    )


def _llm_response(text: str, tool_calls=None) -> LLMResponse:
    return LLMResponse(
        text=text,
        tool_calls=tool_calls,
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        stop_reason="stop" if not tool_calls else "tool_use",
    )


@pytest.mark.asyncio
async def test_run_returns_llm_text(tmp_path):
    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_llm_response("Hello!"))):
        result = await agent.run("Hi there")

    assert result == "Hello!"


@pytest.mark.asyncio
async def test_skill_inventory_preload_failures_do_not_block_reply(tmp_path):
    config = _make_config(tmp_path, tools=["list_assigned_skills"])
    agent = HiveAgent(config)

    registry_mock = MagicMock()
    registry_mock.schemas.return_value = [
        {"name": "list_assigned_skills", "description": "skill inventory", "input_schema": {"type": "object"}}
    ]
    registry_mock.execute_envelopes = AsyncMock(side_effect=RuntimeError("db unavailable"))
    agent.tools = registry_mock

    captured_messages: list[dict] = []

    async def mock_chat(messages, tools=None):
        captured_messages.extend(messages)
        return _llm_response("I can still answer.")

    with patch.object(agent.llm, "chat", new=mock_chat):
        result = await agent.run("list your skills.")

    assert result == "I can still answer."
    registry_mock.execute_envelopes.assert_awaited_once()
    assert not any(msg["role"] == "tool" for msg in captured_messages)


@pytest.mark.asyncio
async def test_run_prepends_sender(tmp_path):
    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    captured_messages: list = []

    async def mock_chat(messages, tools=None):
        captured_messages.extend(messages)
        return _llm_response("ok")

    with patch.object(agent.llm, "chat", new=mock_chat):
        await agent.run("hello", sender="Alice")

    user_msg = next(m for m in captured_messages if m["role"] == "user")
    assert "Alice" in user_msg["content"]
    assert "hello" in user_msg["content"]


@pytest.mark.asyncio
async def test_run_logs_full_prompt_when_debug_prompt_enabled(tmp_path):
    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    with (
        patch.dict(os.environ, {"DEBUG_PROMPT": "1"}, clear=False),
        patch.object(agent.llm, "chat", new=AsyncMock(return_value=_llm_response("ok"))),
        patch("hive.agent.runtime.logger.info") as mock_info,
    ):
        await agent.run("hello", sender="Alice")

    prompt_calls = [call for call in mock_info.call_args_list if call.args and call.args[0] == "agent.full_prompt"]
    assert len(prompt_calls) == 1

    payload = prompt_calls[0].kwargs
    assert payload["turn"] == 0
    assert payload["model"] == config.llm.model
    assert payload["messages"][0]["role"] == "system"
    assert "You are a test keeper." in payload["messages"][0]["content"]
    assert "## Runtime Context" in payload["messages"][0]["content"]
    assert "Sender: Alice" in payload["messages"][0]["content"]
    assert payload["messages"][-1] == {"role": "user", "content": "[From: Alice] hello"}
    assert payload["tools"] == []


@pytest.mark.asyncio
async def test_run_does_not_log_full_prompt_by_default(tmp_path):
    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    with (
        patch.dict(os.environ, {}, clear=True),
        patch.object(agent.llm, "chat", new=AsyncMock(return_value=_llm_response("ok"))),
        patch("hive.agent.runtime.logger.info") as mock_info,
    ):
        await agent.run("hello")

    prompt_calls = [call for call in mock_info.call_args_list if call.args and call.args[0] == "agent.full_prompt"]
    assert prompt_calls == []


@pytest.mark.asyncio
async def test_run_updates_last_active(tmp_path):

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    before = agent._last_active

    with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_llm_response("ok"))):
        await agent.run("ping")

    assert agent._last_active >= before


@pytest.mark.asyncio
async def test_run_stops_after_max_turns_and_raises(tmp_path):
    """Agent loop must raise HiveError after MAX_TURNS with no final text response."""
    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.registry import ToolRegistry
    from hive.errors import HiveError

    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    # Give the agent a registry so it can 'execute' tools (returns empty results)
    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(return_value=[])
    agent.tools = registry_mock

    call_count = 0

    async def mock_chat(messages, tools=None):
        nonlocal call_count
        call_count += 1
        # Always return tool calls so the loop never terminates naturally
        return _llm_response("", tool_calls=[ToolCall(id=f"id_{call_count}", name="noop", arguments={})])

    with patch.object(agent.llm, "chat", new=mock_chat):
        with pytest.raises(HiveError, match="no response"):
            await agent.run("run forever")


@pytest.mark.asyncio
async def test_memory_saved_even_when_run_raises_hive_error(tmp_path):
    """maybe_save must be called even when the agent loop raises HiveError (MAX_TURNS)."""
    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.registry import ToolRegistry
    from hive.errors import HiveError

    config = _make_config(tmp_path)
    config = AgentConfig(
        agent_id="keeper:test",
        role="keeper",
        system_prompt="Test keeper",
        scope=AgentScope(project_id="test", agent_id="keeper:test"),
        memory_config=MemoryConfig(
            path=str(tmp_path / "MEMORY.md"),
            compact_enabled=True,
        ),
        llm=LLMConfig(model="qwen3-max"),
        tools=[],
    )
    agent = HiveAgent(config)

    maybe_save_called = False
    original_maybe_save = agent.memory.maybe_save

    async def spy_maybe_save(*args, **kwargs):
        nonlocal maybe_save_called
        maybe_save_called = True
        return await original_maybe_save(*args, **kwargs)

    agent.memory.maybe_save = spy_maybe_save

    # Stub the registry so the loop never ends naturally (always returns tool calls)
    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(return_value=[])
    agent.tools = registry_mock

    call_count = 0

    async def mock_chat(messages, tools=None):
        nonlocal call_count
        call_count += 1
        return _llm_response("partial", tool_calls=[ToolCall(id=f"id_{call_count}", name="noop", arguments={})])

    with patch.object(agent.llm, "chat", new=mock_chat):
        with pytest.raises(HiveError):
            await agent.run("run forever")

    assert maybe_save_called, "maybe_save must be called even when run() raises HiveError"


@pytest.mark.asyncio
async def test_run_writes_session_metrics_to_db(tmp_path):
    """agent.run() records session metrics (tokens, llm_calls, tool_calls, duration_ms)."""
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock as _AsyncMock

    (tmp_path / "MEMORY.md").write_text("", encoding="utf-8")
    config = AgentConfig(
        agent_id="keeper:metrics_test",
        role="keeper",
        system_prompt="Test keeper",
        scope=AgentScope(project_id="metrics_test", agent_id="keeper:metrics_test"),
        memory_config=MemoryConfig(path=str(tmp_path / "MEMORY.md")),
        llm=LLMConfig(model="qwen3-max"),
        tools=[],
    )

    mock_session = _AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = _AsyncMock()
    mock_session.execute = _AsyncMock(return_value=_empty_execute_result())
    mock_session.flush = _AsyncMock()

    @asynccontextmanager
    async def fake_factory():
        yield mock_session

    agent = HiveAgent(config, session_factory=fake_factory)
    agent.db.insert = _AsyncMock(return_value={})
    agent.db.update_one = _AsyncMock(return_value=None)

    with patch.object(agent.llm, "chat", new=_AsyncMock(return_value=_llm_response("Done!"))):
        await agent.run("hello")

    insert_calls = agent.db.insert.await_args_list
    metric_calls = [call for call in insert_calls if call.args[0] == "agent_metrics"]
    assert metric_calls, "Expected a session-level agent_metrics write"
    call = metric_calls[-1]
    assert call.kwargs["metric_type"] == "session"
    value = call.kwargs["value"]
    assert "session_total_tokens" in value
    assert "session_llm_calls" in value
    assert value["session_llm_calls"] == 1
    assert "session_tool_calls" in value
    assert value["session_tool_calls"] == 0
    assert "session_duration_ms" in value
    assert value["session_duration_ms"] >= 0


@pytest.mark.asyncio
async def test_run_writes_agent_run_and_events(tmp_path):
    """agent.run() should create a run spine with ordered runtime events."""
    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    inserts: list[tuple[str, dict]] = []
    updates: list[tuple[str, object, dict]] = []

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        return kwargs

    async def fake_update(table: str, row_id, **kwargs):
        updates.append((table, row_id, kwargs))

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = fake_update  # type: ignore[method-assign]

    with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_llm_response("done"))):
        result = await agent.run("hello", sender="Alice")

    assert result == "done"
    run_rows = [kwargs for table, kwargs in inserts if table == "agent_runs"]
    event_rows = [kwargs for table, kwargs in inserts if table == "agent_run_events"]
    assert len(run_rows) == 1
    assert run_rows[0]["sender_name"] == "Alice"
    assert run_rows[0]["invocation_source"] == "human"
    assert event_rows
    assert [row["sequence_no"] for row in event_rows] == list(range(1, len(event_rows) + 1))
    assert any(row["event_type"] == "prompt_assembled" for row in event_rows)
    assert any(row["event_type"] == "llm_call_completed" for row in event_rows)
    assert updates[-1][0] == "agent_runs"


@pytest.mark.asyncio
async def test_runtime_persists_run_state_snapshots_and_completed_tool_ledger(tmp_path):
    """HiveAgent should keep RunState aligned with live tool execution."""
    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.agent.tools.registry import ToolRegistry

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[ToolExecutionEnvelope(tool_use_id="call_1", tool_name="noop", content="tool done")]
    )
    agent.tools = registry_mock

    inserts: list[tuple[str, dict]] = []
    updates: list[tuple[str, object, dict]] = []
    run_state_rows: dict[str, dict] = {}

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        if table == "agent_run_states":
            run_state_rows[str(kwargs["run_id"])] = {**kwargs, "project_id": agent.scope.project_id}
        return kwargs

    async def fake_update(table: str, row_id, **kwargs):
        updates.append((table, row_id, kwargs))
        if table == "agent_run_states":
            run_state_rows[str(row_id)].update(kwargs)

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = fake_update  # type: ignore[method-assign]

    responses = [
        _llm_response("", tool_calls=[ToolCall(id="call_1", name="noop", arguments={"value": "safe"})]),
        _llm_response("done"),
    ]

    with patch.object(agent.llm, "chat", new=AsyncMock(side_effect=responses)):
        result = await agent.run("use a tool")

    assert result == "done"
    run_id = next(kwargs["id"] for table, kwargs in inserts if table == "agent_runs")
    final_state = run_state_rows[run_id]["state_jsonb"]
    assert final_state["status"] == "completed"
    assert final_state["completed_tool_call_ids"] == ["call_1"]
    assert final_state["completed_tool_calls"][0]["tool_name"] == "noop"
    assert final_state["last_model_response"]["text_preview"] == "done"
    assert [message["role"] for message in final_state["messages"][-3:]] == ["assistant", "tool", "assistant"]

    event_rows = [kwargs for table, kwargs in inserts if table == "agent_run_events"]
    assert [row["sequence_no"] for row in event_rows] == list(range(1, len(event_rows) + 1))
    assert any(row["event_type"] == "run_state_created" for row in event_rows)
    assert any(row["event_type"] == "run_state_completed_tool_call_recorded" for row in event_rows)
    assert any(row["event_type"] == "run_state_completed" for row in event_rows)
    assert updates[-1][0] == "agent_runs"


@pytest.mark.asyncio
async def test_runtime_records_approval_required_tool_event_without_completed_ledger(tmp_path):
    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.orchestration import (
        PlannedToolCall,
        PlannedToolStatus,
        ToolApprovalRequest,
        ToolExecutionDecision,
        ToolExecutionPlan,
    )
    from hive.agent.tools.registry import ToolRegistry

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    plan = ToolExecutionPlan(
        run_id="",
        turn=0,
        calls=(
            PlannedToolCall(
                run_id="",
                turn=0,
                tool_use_id="call_approval",
                tool_name="apply_dev_task_patch",
                capability_ids=("capability.dev_task.patch",),
                arguments_preview='{"task_id":"task_1"}',
                arguments_sha256="args_hash",
                idempotency_key="idem_approval",
                decision=ToolExecutionDecision(
                    status=PlannedToolStatus.REQUIRES_APPROVAL,
                    reason="operator approval required by policy",
                    model_visible_message="This tool call is waiting for operator approval.",
                ),
                requires_approval=True,
                approval_policy="operator_required",
                approval_request=ToolApprovalRequest(
                    tool_use_id="call_approval",
                    tool_name="apply_dev_task_patch",
                    approval_policy="operator_required",
                    reason="operator approval required by policy",
                    capability_ids=("capability.dev_task.patch",),
                ),
            ),
        ),
    )
    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.plan_execution.return_value = plan
    registry_mock.execute_envelopes = AsyncMock()
    agent.tools = registry_mock

    inserts: list[tuple[str, dict]] = []
    run_state_rows: dict[str, dict] = {}
    agent_run_updates: list[dict] = []

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        if table == "agent_run_states":
            run_state_rows[str(kwargs["run_id"])] = {**kwargs, "project_id": agent.scope.project_id}
        return kwargs

    async def fake_update(table: str, row_id, **kwargs):
        if table == "agent_run_states":
            run_state_rows[str(row_id)].update(kwargs)
        if table == "agent_runs":
            agent_run_updates.append({"row_id": row_id, **kwargs})

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = fake_update  # type: ignore[method-assign]
    llm = AsyncMock(
        return_value=_llm_response(
            "",
            tool_calls=[ToolCall(id="call_approval", name="apply_dev_task_patch", arguments={"task_id": "task_1"})],
        )
    )

    with patch.object(agent.llm, "chat", new=llm):
        result = await agent.run("apply patch")

    assert "awaiting operator approval" in result
    llm.assert_awaited_once()
    registry_mock.execute_envelopes.assert_not_awaited()
    run_id = next(kwargs["id"] for table, kwargs in inserts if table == "agent_runs")
    final_state = run_state_rows[run_id]["state_jsonb"]
    assert final_state["status"] == "awaiting_approval"
    assert final_state["completed_tool_call_ids"] == []
    assert final_state["pending_tool_calls"][0]["tool_use_id"] == "call_approval"
    assert final_state["pending_tool_calls"][0]["tool_name"] == "apply_dev_task_patch"
    assert final_state["pending_tool_calls"][0]["approval_request_id"]
    assert final_state["pending_approvals"][0]["tool_use_id"] == "call_approval"
    assert (
        final_state["pending_approvals"][0]["approval_request_id"]
        == final_state["pending_tool_calls"][0]["approval_request_id"]
    )
    assert [message["role"] for message in final_state["messages"][-2:]] == ["user", "assistant"]
    event_rows = [kwargs for table, kwargs in inserts if table == "agent_run_events"]
    approval_event = next(row for row in event_rows if row["event_type"] == "tool_call_requires_approval")
    assert approval_event["category"] == "approval"
    assert approval_event["payload"]["tool_use_ids"] == ["call_approval"]
    assert any(row["event_type"] == "run_state_interrupted" for row in event_rows)
    assert any(update["status"] == "awaiting_approval" for update in agent_run_updates)


@pytest.mark.asyncio
async def test_runtime_policy_holds_high_impact_tool_without_manual_plan(tmp_path):
    from hive.agent.providers.base import ToolCall

    config = _make_config(tmp_path, tools=["apply_dev_task_patch"])
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()
    assert agent.tools is not None
    agent.tools._tools["apply_dev_task_patch"].execute = AsyncMock(  # type: ignore[method-assign]
        side_effect=AssertionError("approval-gated tool executed before approval")
    )

    inserts: list[tuple[str, dict]] = []
    run_state_rows: dict[str, dict] = {}

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        if table == "agent_run_states":
            run_state_rows[str(kwargs["run_id"])] = {**kwargs, "project_id": agent.scope.project_id}
        return kwargs

    async def fake_update(table: str, row_id, **kwargs):
        if table == "agent_run_states":
            run_state_rows[str(row_id)].update(kwargs)

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = fake_update  # type: ignore[method-assign]
    llm = AsyncMock(
        return_value=_llm_response(
            "",
            tool_calls=[
                ToolCall(
                    id="call_policy_approval",
                    name="apply_dev_task_patch",
                    arguments={"task_id": "task_1", "approved": True},
                )
            ],
        )
    )

    with patch.object(agent.llm, "chat", new=llm):
        result = await agent.run("apply the approved patch")

    assert "awaiting operator approval" in result
    llm.assert_awaited_once()
    run_id = next(kwargs["id"] for table, kwargs in inserts if table == "agent_runs")
    final_state = run_state_rows[run_id]["state_jsonb"]
    assert final_state["status"] == "awaiting_approval"
    assert final_state["pending_tool_calls"][0]["tool_name"] == "apply_dev_task_patch"
    plan_event = next(
        row for table, row in inserts if table == "agent_run_events" and row["event_type"] == "tool_plan_created"
    )
    assert plan_event["payload"]["approval_required_count"] == 1


@pytest.mark.asyncio
async def test_resume_rejected_approval_appends_tool_result_and_continues_loop(tmp_path):
    from hive.agent.run_state import (
        PendingApprovalRef,
        RunResumeRequest,
        RunStateStore,
        build_pending_tool_call,
    )
    from hive.governance.approval_results import rejected_tool_approval_result

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()
    registry_mock = MagicMock()
    registry_mock.schemas.return_value = []
    agent.tools = registry_mock

    inserts: list[tuple[str, dict]] = []
    run_state_rows: dict[str, dict] = {}
    updates: list[tuple[str, object, dict]] = []

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        if table == "agent_run_states":
            run_state_rows[str(kwargs["run_id"])] = {**kwargs, "project_id": agent.scope.project_id}
        return kwargs

    async def fake_query(table: str, **kwargs):
        assert table == "agent_run_states"
        row = run_state_rows.get(str(kwargs["run_id"]))
        return [row] if row is not None else []

    async def fake_update(table: str, row_id, **kwargs):
        updates.append((table, row_id, kwargs))
        if table == "agent_run_states":
            run_state_rows[str(row_id)].update(kwargs)

    async def fake_compare_and_update(table: str, row_id, *, expected, data):
        assert table == "agent_run_states"
        row = run_state_rows[str(row_id)]
        if any(row.get(key) != value for key, value in expected.items()):
            return False
        await fake_update(table, row_id, **data)
        return True

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.query = fake_query  # type: ignore[method-assign]
    agent.db.update_one = fake_update  # type: ignore[method-assign]
    agent.db.compare_and_update_one = fake_compare_and_update  # type: ignore[method-assign]
    store = RunStateStore(agent.db)  # type: ignore[arg-type]
    state = await store.create(
        run_id="run_resume_reject",
        agent_id=config.agent_id,
        trace_id="trace_resume_reject",
        original_input="apply patch",
        current_turn=0,
        messages=[
            {"role": "user", "content": "apply patch"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tool_patch",
                        "type": "function",
                        "function": {"name": "apply_dev_task_patch", "arguments": '{"task_id":"task_1"}'},
                    }
                ],
            },
        ],
    )
    pending_call = build_pending_tool_call(
        run_id=state.run_id,
        turn=0,
        tool_use_id="tool_patch",
        tool_name="apply_dev_task_patch",
        arguments={"task_id": "task_1"},
        approval_request_id="approval_patch",
    )
    await store.interrupt(
        state,
        pending_tool_calls=(pending_call,),
        pending_approvals=(
            PendingApprovalRef(
                approval_request_id="approval_patch",
                tool_use_id="tool_patch",
                approval_surface="dev_task_patch",
                reason="operator approval required",
            ),
        ),
        messages=state.messages,
        awaiting_approval=True,
    )

    captured_messages: list[dict] = []

    async def mock_chat(messages, tools=None):
        captured_messages.extend(messages)
        return _llm_response("I will choose a safer path.")

    request = RunResumeRequest(
        run_id="run_resume_reject",
        approval_request_id="approval_patch",
        tool_use_id="tool_patch",
        approval_result=rejected_tool_approval_result(
            tool_use_id="tool_patch",
            approval_request_id="approval_patch",
        ),
    )

    with patch.object(agent.llm, "chat", new=mock_chat):
        result = await agent.resume_from_run_state(request)

    assert result.reply == "I will choose a safer path."
    roles = [message["role"] for message in captured_messages]
    assert roles[-3:] == ["user", "assistant", "tool"]
    assert captured_messages[-1]["tool_use_id"] == "tool_patch"
    assert "rejected" in str(captured_messages[-1]["content"])
    assert not any(
        message["role"] == "user" and "approved" in str(message["content"]).lower() for message in captured_messages
    )
    final_state = run_state_rows["run_resume_reject"]["state_jsonb"]
    assert final_state["status"] == "completed"
    assert final_state["pending_approvals"] == []
    assert final_state["pending_tool_calls"] == []
    assert final_state["completed_tool_call_ids"] == []
    assert any(
        row["event_type"] == "run_state_approval_result_recorded"
        for table, row in inserts
        if table == "agent_run_events"
    )
    assert any(update[0] == "agent_runs" and update[2].get("status") == "completed" for update in updates)


@pytest.mark.asyncio
async def test_resume_approved_approval_executes_pending_tool_once(tmp_path):
    from hive.agent.run_state import (
        PendingApprovalRef,
        RunResumeRequest,
        RunStateStore,
        build_pending_tool_call,
    )
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.governance.approval_results import ToolApprovalResult, ToolApprovalStatus

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()
    registry_mock = MagicMock()
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[
            ToolExecutionEnvelope(
                tool_use_id="tool_patch",
                tool_name="apply_dev_task_patch",
                content="patch applied",
            )
        ]
    )
    agent.tools = registry_mock

    inserts: list[tuple[str, dict]] = []
    run_state_rows: dict[str, dict] = {}

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        if table == "agent_run_states":
            run_state_rows[str(kwargs["run_id"])] = {**kwargs, "project_id": agent.scope.project_id}
        return kwargs

    async def fake_query(table: str, **kwargs):
        assert table == "agent_run_states"
        row = run_state_rows.get(str(kwargs["run_id"]))
        return [row] if row is not None else []

    async def fake_update(table: str, row_id, **kwargs):
        if table == "agent_run_states":
            run_state_rows[str(row_id)].update(kwargs)

    async def fake_compare_and_update(table: str, row_id, *, expected, data):
        assert table == "agent_run_states"
        row = run_state_rows[str(row_id)]
        if any(row.get(key) != value for key, value in expected.items()):
            return False
        await fake_update(table, row_id, **data)
        return True

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.query = fake_query  # type: ignore[method-assign]
    agent.db.update_one = fake_update  # type: ignore[method-assign]
    agent.db.compare_and_update_one = fake_compare_and_update  # type: ignore[method-assign]
    store = RunStateStore(agent.db)  # type: ignore[arg-type]
    state = await store.create(
        run_id="run_resume_approve",
        agent_id=config.agent_id,
        trace_id="trace_resume_approve",
        original_input="apply patch",
        current_turn=0,
        messages=[
            {"role": "user", "content": "apply patch"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tool_patch",
                        "type": "function",
                        "function": {"name": "apply_dev_task_patch", "arguments": '{"task_id":"task_1"}'},
                    }
                ],
            },
        ],
    )
    pending_call = build_pending_tool_call(
        run_id=state.run_id,
        turn=0,
        tool_use_id="tool_patch",
        tool_name="apply_dev_task_patch",
        arguments={"task_id": "task_1"},
        approval_request_id="approval_patch",
    )
    await store.interrupt(
        state,
        pending_tool_calls=(pending_call,),
        pending_approvals=(
            PendingApprovalRef(
                approval_request_id="approval_patch",
                tool_use_id="tool_patch",
                approval_surface="dev_task_patch",
                reason="operator approval required",
            ),
        ),
        messages=state.messages,
        awaiting_approval=True,
    )
    captured_messages: list[dict] = []

    async def mock_chat(messages, tools=None):
        captured_messages.extend(messages)
        return _llm_response("Patch is applied.")

    request = RunResumeRequest(
        run_id="run_resume_approve",
        approval_request_id="approval_patch",
        tool_use_id="tool_patch",
        approval_result=ToolApprovalResult(
            tool_use_id="tool_patch",
            approval_request_id="approval_patch",
            status=ToolApprovalStatus.APPROVED,
            model_visible_message="Approved.",
        ),
    )

    with patch.object(agent.llm, "chat", new=mock_chat):
        result = await agent.resume_from_run_state(request)

    assert result.reply == "Patch is applied."
    registry_mock.execute_envelopes.assert_awaited_once()
    executed_call = registry_mock.execute_envelopes.await_args.args[0][0]
    assert executed_call.id == "tool_patch"
    assert executed_call.name == "apply_dev_task_patch"
    assert executed_call.arguments == {"task_id": "task_1"}
    assert [message["role"] for message in captured_messages][-3:] == ["user", "assistant", "tool"]
    assert captured_messages[-1]["tool_use_id"] == "tool_patch"
    assert captured_messages[-1]["content"] == "patch applied"
    final_state = run_state_rows["run_resume_approve"]["state_jsonb"]
    assert final_state["status"] == "completed"
    assert final_state["completed_tool_call_ids"] == ["tool_patch"]
    assert final_state["approval_results"][0]["status"] == "approved"
    assert final_state["messages"][-2]["role"] == "tool"
    assert final_state["messages"][-2]["content"] == "patch applied"

    registry_mock.execute_envelopes.reset_mock()
    duplicate = await agent.resume_from_run_state(request)

    assert duplicate.reply == "approval decision was already recorded"
    registry_mock.execute_envelopes.assert_not_awaited()


@pytest.mark.asyncio
async def test_resume_multiple_pending_approvals_waits_until_all_tool_results_exist(tmp_path):
    from hive.agent.run_state import (
        PendingApprovalRef,
        RunResumeRequest,
        RunStateStore,
        build_pending_tool_call,
    )
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.governance.approval_results import ToolApprovalResult, ToolApprovalStatus, rejected_tool_approval_result

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()
    registry_mock = MagicMock()
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[
            ToolExecutionEnvelope(
                tool_use_id="tool_patch",
                tool_name="apply_dev_task_patch",
                content="patch applied",
            )
        ]
    )
    agent.tools = registry_mock

    inserts: list[tuple[str, dict]] = []
    run_state_rows: dict[str, dict] = {}

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        if table == "agent_run_states":
            run_state_rows[str(kwargs["run_id"])] = {**kwargs, "project_id": agent.scope.project_id}
        return kwargs

    async def fake_query(table: str, **kwargs):
        assert table == "agent_run_states"
        row = run_state_rows.get(str(kwargs["run_id"]))
        return [row] if row is not None else []

    async def fake_update(table: str, row_id, **kwargs):
        if table == "agent_run_states":
            run_state_rows[str(row_id)].update(kwargs)

    async def fake_compare_and_update(table: str, row_id, *, expected, data):
        assert table == "agent_run_states"
        row = run_state_rows[str(row_id)]
        if any(row.get(key) != value for key, value in expected.items()):
            return False
        await fake_update(table, row_id, **data)
        return True

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.query = fake_query  # type: ignore[method-assign]
    agent.db.update_one = fake_update  # type: ignore[method-assign]
    agent.db.compare_and_update_one = fake_compare_and_update  # type: ignore[method-assign]
    store = RunStateStore(agent.db)  # type: ignore[arg-type]
    state = await store.create(
        run_id="run_resume_multi_approval",
        agent_id=config.agent_id,
        trace_id="trace_resume_multi_approval",
        original_input="apply patch and run command",
        current_turn=0,
        messages=[
            {"role": "user", "content": "apply patch and run command"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tool_patch",
                        "type": "function",
                        "function": {"name": "apply_dev_task_patch", "arguments": '{"task_id":"task_1"}'},
                    },
                    {
                        "id": "tool_command",
                        "type": "function",
                        "function": {"name": "run_project_command", "arguments": '{"command":"date"}'},
                    },
                ],
            },
        ],
    )
    pending_patch = build_pending_tool_call(
        run_id=state.run_id,
        turn=0,
        tool_use_id="tool_patch",
        tool_name="apply_dev_task_patch",
        arguments={"task_id": "task_1"},
        approval_request_id="approval_patch",
    )
    pending_command = build_pending_tool_call(
        run_id=state.run_id,
        turn=0,
        tool_use_id="tool_command",
        tool_name="run_project_command",
        arguments={"command": "date"},
        approval_request_id="approval_command",
    )
    await store.interrupt(
        state,
        pending_tool_calls=(pending_patch, pending_command),
        pending_approvals=(
            PendingApprovalRef(
                approval_request_id="approval_patch",
                tool_use_id="tool_patch",
                approval_surface="operator_required",
                reason="operator approval required",
            ),
            PendingApprovalRef(
                approval_request_id="approval_command",
                tool_use_id="tool_command",
                approval_surface="operator_required",
                reason="operator approval required",
            ),
        ),
        messages=state.messages,
        awaiting_approval=True,
    )

    first_request = RunResumeRequest(
        run_id="run_resume_multi_approval",
        approval_request_id="approval_patch",
        tool_use_id="tool_patch",
        approval_result=ToolApprovalResult(
            tool_use_id="tool_patch",
            approval_request_id="approval_patch",
            status=ToolApprovalStatus.APPROVED,
            model_visible_message="Approved.",
        ),
    )
    llm = AsyncMock(return_value=_llm_response("All approval decisions are handled."))

    with patch.object(agent.llm, "chat", new=llm):
        first_result = await agent.resume_from_run_state(first_request)

    assert "still awaiting operator approval" in first_result.reply
    registry_mock.execute_envelopes.assert_awaited_once()
    llm.assert_not_awaited()
    after_first = run_state_rows["run_resume_multi_approval"]["state_jsonb"]
    assert after_first["status"] == "awaiting_approval"
    assert [call["tool_use_id"] for call in after_first["pending_tool_calls"]] == ["tool_command"]
    assert after_first["messages"][-1]["tool_use_id"] == "tool_patch"
    assert after_first["messages"][-1]["content"] == "patch applied"

    second_request = RunResumeRequest(
        run_id="run_resume_multi_approval",
        approval_request_id="approval_command",
        tool_use_id="tool_command",
        approval_result=rejected_tool_approval_result(
            tool_use_id="tool_command",
            approval_request_id="approval_command",
        ),
    )
    captured_messages: list[dict] = []

    async def mock_chat(messages, tools=None):
        captured_messages.extend(messages)
        return _llm_response("All approval decisions are handled.")

    registry_mock.execute_envelopes.reset_mock()
    with patch.object(agent.llm, "chat", new=mock_chat):
        second_result = await agent.resume_from_run_state(second_request)

    assert second_result.reply == "All approval decisions are handled."
    registry_mock.execute_envelopes.assert_not_awaited()
    assert [message["role"] for message in captured_messages[-4:]] == ["user", "assistant", "tool", "tool"]
    assert captured_messages[-2]["tool_use_id"] == "tool_patch"
    assert captured_messages[-1]["tool_use_id"] == "tool_command"
    final_state = run_state_rows["run_resume_multi_approval"]["state_jsonb"]
    assert final_state["status"] == "completed"
    assert final_state["pending_approvals"] == []
    assert final_state["pending_tool_calls"] == []


@pytest.mark.asyncio
async def test_approval_required_tool_with_unreplayable_args_is_rejected_before_interrupt(tmp_path):
    from hive.agent.providers.base import ToolCall

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    registry_mock = MagicMock()
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock()
    agent.tools = registry_mock

    long_value = "x" * 1_300
    tool_call = ToolCall(
        id="tool_large",
        name="apply_dev_task_patch",
        arguments={"patch": long_value},
    )
    registry_mock.plan_execution.return_value = SimpleNamespace(
        to_summary=lambda: {"approval_required_count": 1},
        approval_required_calls=(
            SimpleNamespace(
                tool_use_id="tool_large",
                approval_policy="operator_required",
                approval_request=SimpleNamespace(reason="operator approval required"),
            ),
        ),
    )
    captured_messages: list[dict] = []

    async def mock_chat(messages, tools=None):
        captured_messages.append({"messages": [dict(message) for message in messages]})
        if len(captured_messages) == 1:
            return _llm_response("", tool_calls=[tool_call])
        return _llm_response("Replanned safely.")

    with patch.object(agent.llm, "chat", new=mock_chat):
        result = await agent.run("apply the large patch")

    assert result == "Replanned safely."
    registry_mock.execute_envelopes.assert_not_awaited()
    second_turn_messages = captured_messages[-1]["messages"]
    rejected_tool_message = second_turn_messages[-1]
    assert rejected_tool_message["role"] == "tool"
    assert rejected_tool_message["tool_use_id"] == "tool_large"
    assert rejected_tool_message["is_error"] is True
    assert "rejected before operator approval" in str(rejected_tool_message["content"])


@pytest.mark.asyncio
async def test_resume_invalid_approval_does_not_fail_original_run(tmp_path):
    from hive.agent.run_state import (
        PendingApprovalRef,
        RunResumeRequest,
        RunStateError,
        RunStateStore,
        build_pending_tool_call,
    )
    from hive.governance.approval_results import rejected_tool_approval_result

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()
    run_state_rows: dict[str, dict] = {}
    updates: list[tuple[str, object, dict]] = []

    async def fake_insert(table: str, **kwargs):
        if table == "agent_run_states":
            run_state_rows[str(kwargs["run_id"])] = {**kwargs, "project_id": agent.scope.project_id}
        return kwargs

    async def fake_query(table: str, **kwargs):
        assert table == "agent_run_states"
        row = run_state_rows.get(str(kwargs["run_id"]))
        return [row] if row is not None else []

    async def fake_update(table: str, row_id, **kwargs):
        updates.append((table, row_id, kwargs))
        if table == "agent_run_states":
            run_state_rows[str(row_id)].update(kwargs)

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.query = fake_query  # type: ignore[method-assign]
    agent.db.update_one = fake_update  # type: ignore[method-assign]
    store = RunStateStore(agent.db)  # type: ignore[arg-type]
    state = await store.create(
        run_id="run_invalid_resume",
        agent_id=config.agent_id,
        trace_id="trace_invalid_resume",
        original_input="apply patch",
    )
    pending_call = build_pending_tool_call(
        run_id=state.run_id,
        turn=0,
        tool_use_id="tool_patch",
        tool_name="apply_dev_task_patch",
        arguments={"task_id": "task_1"},
        approval_request_id="approval_patch",
    )
    await store.interrupt(
        state,
        pending_tool_calls=(pending_call,),
        pending_approvals=(
            PendingApprovalRef(
                approval_request_id="approval_patch",
                tool_use_id="tool_patch",
                approval_surface="dev_task_patch",
                reason="operator approval required",
            ),
        ),
        awaiting_approval=True,
    )
    updates.clear()

    request = RunResumeRequest(
        run_id="run_invalid_resume",
        approval_request_id="approval_missing",
        tool_use_id="tool_patch",
        approval_result=rejected_tool_approval_result(
            tool_use_id="tool_patch",
            approval_request_id="approval_missing",
        ),
    )

    with pytest.raises(RunStateError, match="does not match"):
        await agent.resume_from_run_state(request)

    assert run_state_rows["run_invalid_resume"]["state_jsonb"]["status"] == "awaiting_approval"
    assert not any(update[0] == "agent_runs" and update[2].get("status") == "failed" for update in updates)


@pytest.mark.asyncio
async def test_concurrent_duplicate_approval_resume_is_serialized(tmp_path):
    from hive.agent.run_state import (
        PendingApprovalRef,
        RunResumeRequest,
        RunStateStore,
        build_pending_tool_call,
    )
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.governance.approval_results import ToolApprovalResult, ToolApprovalStatus

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()
    registry_mock = MagicMock()
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[
            ToolExecutionEnvelope(
                tool_use_id="tool_patch",
                tool_name="apply_dev_task_patch",
                content="patch applied",
            )
        ]
    )
    agent.tools = registry_mock

    run_state_rows: dict[str, dict] = {}
    first_approval_update_started = asyncio.Event()
    allow_first_approval_update = asyncio.Event()
    approval_update_count = 0

    async def fake_insert(table: str, **kwargs):
        if table == "agent_run_states":
            run_state_rows[str(kwargs["run_id"])] = {**kwargs, "project_id": agent.scope.project_id}
        return kwargs

    async def fake_query(table: str, **kwargs):
        assert table == "agent_run_states"
        row = run_state_rows.get(str(kwargs["run_id"]))
        return [row] if row is not None else []

    async def fake_update(table: str, row_id, **kwargs):
        nonlocal approval_update_count
        if table == "agent_run_states":
            run_state_rows[str(row_id)].update(kwargs)

    async def fake_compare_and_update(table: str, row_id, *, expected, data):
        nonlocal approval_update_count
        assert table == "agent_run_states"
        row = run_state_rows[str(row_id)]
        if any(row.get(key) != value for key, value in expected.items()):
            return False
        if data.get("status") == "running" and data.get("state_jsonb", {}).get("approval_results"):
            approval_update_count += 1
            first_approval_update_started.set()
            await allow_first_approval_update.wait()
        await fake_update(table, row_id, **data)
        return True

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.query = fake_query  # type: ignore[method-assign]
    agent.db.update_one = fake_update  # type: ignore[method-assign]
    agent.db.compare_and_update_one = fake_compare_and_update  # type: ignore[method-assign]
    store = RunStateStore(agent.db)  # type: ignore[arg-type]
    state = await store.create(
        run_id="run_concurrent_resume",
        agent_id=config.agent_id,
        trace_id="trace_concurrent_resume",
        original_input="apply patch",
        current_turn=0,
        messages=[
            {"role": "user", "content": "apply patch"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tool_patch",
                        "type": "function",
                        "function": {"name": "apply_dev_task_patch", "arguments": '{"task_id":"task_1"}'},
                    }
                ],
            },
        ],
    )
    pending_call = build_pending_tool_call(
        run_id=state.run_id,
        turn=0,
        tool_use_id="tool_patch",
        tool_name="apply_dev_task_patch",
        arguments={"task_id": "task_1"},
        approval_request_id="approval_patch",
    )
    await store.interrupt(
        state,
        pending_tool_calls=(pending_call,),
        pending_approvals=(
            PendingApprovalRef(
                approval_request_id="approval_patch",
                tool_use_id="tool_patch",
                approval_surface="dev_task_patch",
                reason="operator approval required",
            ),
        ),
        messages=state.messages,
        awaiting_approval=True,
    )

    async def mock_chat(messages, tools=None):
        return _llm_response("Patch is applied.")

    request = RunResumeRequest(
        run_id="run_concurrent_resume",
        approval_request_id="approval_patch",
        tool_use_id="tool_patch",
        approval_result=ToolApprovalResult(
            tool_use_id="tool_patch",
            approval_request_id="approval_patch",
            status=ToolApprovalStatus.APPROVED,
            model_visible_message="Approved.",
        ),
    )

    with patch.object(agent.llm, "chat", new=mock_chat):
        first = asyncio.create_task(agent.resume_from_run_state(request))
        await asyncio.wait_for(first_approval_update_started.wait(), timeout=1)
        second = asyncio.create_task(agent.resume_from_run_state(request))
        await asyncio.sleep(0.01)
        assert approval_update_count == 1
        allow_first_approval_update.set()
        first_result, second_result = await asyncio.gather(first, second)

    assert first_result.reply == "Patch is applied."
    assert second_result.reply == "approval decision was already recorded"
    registry_mock.execute_envelopes.assert_awaited_once()


@pytest.mark.asyncio
async def test_cross_runtime_duplicate_approval_resume_uses_db_claim_before_tool_execution(tmp_path):
    from hive.agent.run_state import (
        PendingApprovalRef,
        RunResumeRequest,
        RunResumeStatus,
        RunStateStore,
        build_pending_tool_call,
    )
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.governance.approval_results import ToolApprovalResult, ToolApprovalStatus

    config = _make_config(tmp_path)
    first_agent = HiveAgent(config)
    second_agent = HiveAgent(config)
    first_agent.db._session_factory = _session_factory()
    second_agent.db._session_factory = _session_factory()
    registry_mock = MagicMock()
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[
            ToolExecutionEnvelope(
                tool_use_id="tool_patch",
                tool_name="apply_dev_task_patch",
                content="patch applied",
            )
        ]
    )
    first_agent.tools = registry_mock
    second_agent.tools = registry_mock

    run_state_rows: dict[str, dict] = {}
    inserts: list[tuple[str, dict]] = []
    compare_lock = asyncio.Lock()

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        if table == "agent_run_states":
            run_state_rows[str(kwargs["run_id"])] = {**kwargs, "project_id": first_agent.scope.project_id}
        return kwargs

    async def fake_query(table: str, **kwargs):
        assert table == "agent_run_states"
        row = run_state_rows.get(str(kwargs["run_id"]))
        return [row] if row is not None else []

    async def fake_update(table: str, row_id, **kwargs):
        if table == "agent_run_states":
            run_state_rows[str(row_id)].update(kwargs)

    async def fake_compare_and_update(table: str, row_id, *, expected, data):
        assert table == "agent_run_states"
        async with compare_lock:
            row = run_state_rows[str(row_id)]
            if any(row.get(key) != value for key, value in expected.items()):
                return False
            row.update(data)
            return True

    for agent in (first_agent, second_agent):
        agent.db.insert = fake_insert  # type: ignore[method-assign]
        agent.db.query = fake_query  # type: ignore[method-assign]
        agent.db.update_one = fake_update  # type: ignore[method-assign]
        agent.db.compare_and_update_one = fake_compare_and_update  # type: ignore[method-assign]

    store = RunStateStore(first_agent.db)  # type: ignore[arg-type]
    state = await store.create(
        run_id="run_cross_runtime_resume",
        agent_id=config.agent_id,
        trace_id="trace_cross_runtime_resume",
        original_input="apply patch",
        current_turn=0,
        messages=[
            {"role": "user", "content": "apply patch"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tool_patch",
                        "type": "function",
                        "function": {"name": "apply_dev_task_patch", "arguments": '{"task_id":"task_1"}'},
                    }
                ],
            },
        ],
    )
    pending_call = build_pending_tool_call(
        run_id=state.run_id,
        turn=0,
        tool_use_id="tool_patch",
        tool_name="apply_dev_task_patch",
        arguments={"task_id": "task_1"},
        approval_request_id="approval_patch",
    )
    await store.interrupt(
        state,
        pending_tool_calls=(pending_call,),
        pending_approvals=(
            PendingApprovalRef(
                approval_request_id="approval_patch",
                tool_use_id="tool_patch",
                approval_surface="dev_task_patch",
                reason="operator approval required",
            ),
        ),
        messages=state.messages,
        awaiting_approval=True,
    )
    request = RunResumeRequest(
        run_id="run_cross_runtime_resume",
        approval_request_id="approval_patch",
        tool_use_id="tool_patch",
        approval_result=ToolApprovalResult(
            tool_use_id="tool_patch",
            approval_request_id="approval_patch",
            status=ToolApprovalStatus.APPROVED,
            model_visible_message="Approved.",
        ),
    )

    with (
        patch.object(first_agent.llm, "chat", new=AsyncMock(return_value=_llm_response("Patch is applied."))),
        patch.object(second_agent.llm, "chat", new=AsyncMock(return_value=_llm_response("Patch is applied."))),
    ):
        first_result, second_result = await asyncio.gather(
            first_agent.resume_from_run_state(request),
            second_agent.resume_from_run_state(request),
        )

    assert {first_result.status, second_result.status} == {
        RunResumeStatus.RESUMED,
        RunResumeStatus.ALREADY_RECORDED,
    }
    assert registry_mock.execute_envelopes.await_count == 1
    approval_events = [
        row
        for table, row in inserts
        if table == "agent_run_events" and row["event_type"] == "run_state_approval_result_recorded"
    ]
    assert len(approval_events) == 1


@pytest.mark.asyncio
async def test_run_marks_scheduler_invocation_source(tmp_path):
    """Scheduler-triggered runs must get a separate runtime-context channel marker."""
    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    captured_runs: list[dict] = []

    async def fake_insert(table: str, **kwargs):
        if table == "agent_runs":
            captured_runs.append(kwargs)
        return kwargs

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock()  # type: ignore[method-assign]

    with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_llm_response("done"))):
        await agent.run("scheduled task", sender="Scheduler")

    assert captured_runs[0]["invocation_source"] == "scheduler"


@pytest.mark.asyncio
async def test_run_records_auto_recall_metadata_in_prompt_event(tmp_path):
    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    inserts: list[tuple[str, dict]] = []

    async def fake_insert(table: str, **kwargs):
        if table == "post_run_review_candidates":
            kwargs.setdefault("project_id", agent.scope.project_id)
        inserts.append((table, kwargs))
        return kwargs

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock()  # type: ignore[method-assign]
    agent.memory.search_relevant_memory = AsyncMock(
        return_value=[
            MemorySearchResult(
                source_file="memory/2026-04-14.md",
                chunk_text="Issue #342 already triaged and linked to the skill-path fix.",
                score=0.91,
            )
        ]
    )

    with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_llm_response("done"))):
        await agent.run("Issue #342 status?", sender="Alice")

    event_rows = [kwargs for table, kwargs in inserts if table == "agent_run_events"]
    prompt_event = next(row for row in event_rows if row["event_type"] == "prompt_assembled")
    assert prompt_event["payload"]["auto_recall_fired"] is True
    assert prompt_event["payload"]["auto_recall_sources"] == ["memory/2026-04-14.md"]
    assert prompt_event["payload"]["auto_recall_query"] == "Issue #342 status?"


@pytest.mark.asyncio
async def test_run_records_context_compaction_strategy_metadata(tmp_path):
    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.agent.tools.registry import ToolRegistry

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    inserts: list[tuple[str, dict]] = []

    async def fake_insert(table: str, **kwargs):
        if table == "post_run_review_candidates":
            kwargs.setdefault("project_id", agent.scope.project_id)
        inserts.append((table, kwargs))
        return kwargs

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock()  # type: ignore[method-assign]

    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[ToolExecutionEnvelope(tool_use_id="call_1", tool_name="noop", content="done")]
    )
    agent.tools = registry_mock

    async def fake_compact(system_prompt, messages, threshold=0.75, memory_system=None):
        agent.context_mgr.last_compaction_metadata = CompactionMetadata(
            triggered=True,
            usage_ratio=0.91,
            split_strategy="chunked_dialogue",
            chunk_count=3,
            fallback_used=True,
            fallback_chunk_count=1,
            old_message_count=4,
            recent_message_count=len(messages),
            old_dialogue_count=3,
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
        await agent.run("compact this", sender="Alice")

    event_rows = [kwargs for table, kwargs in inserts if table == "agent_run_events"]
    compaction_event = next(row for row in event_rows if row["event_type"] == "context_compaction")

    assert compaction_event["payload"]["split_strategy"] == "chunked_dialogue"
    assert compaction_event["payload"]["chunk_count"] == 3
    assert compaction_event["payload"]["fallback_used"] is True
    assert compaction_event["payload"]["fallback_chunk_count"] == 1
    assert compaction_event["payload"]["usage_ratio"] == 0.91


@pytest.mark.asyncio
async def test_run_records_delegation_lineage_on_child_run(tmp_path):
    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    inserts: list[tuple[str, dict]] = []

    async def fake_insert(table: str, **kwargs):
        if table == "post_run_review_candidates":
            kwargs.setdefault("project_id", agent.scope.project_id)
        inserts.append((table, kwargs))
        return kwargs

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock()  # type: ignore[method-assign]

    delegation = DelegationContext(
        parent_agent_id="keeper:test",
        parent_run_id="run_parent",
        child_task_id="child_task_1",
        target_kind="worker_profile",
        target_ref="explorer",
        parent_tool_use_id="tool_123",
        profile_name="explorer",
    )

    with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_llm_response("done"))):
        await agent.run("delegated task", sender="keeper:test", delegation=delegation)

    run_row = next(kwargs for table, kwargs in inserts if table == "agent_runs")
    run_started = next(
        kwargs for table, kwargs in inserts if table == "agent_run_events" and kwargs["event_type"] == "run_started"
    )

    assert run_row["invocation_source"] == "delegated"
    assert run_started["payload"]["delegation"] == delegation.to_payload()


@pytest.mark.asyncio
async def test_run_emits_post_run_review_candidates_after_run_finished(tmp_path):
    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    inserts: list[tuple[str, dict]] = []

    async def fake_insert(table: str, **kwargs):
        if table == "post_run_review_candidates":
            kwargs.setdefault("project_id", agent.scope.project_id)
        inserts.append((table, kwargs))
        return kwargs

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock()  # type: ignore[method-assign]

    reply = "Next steps: follow up after the PM confirms the Friday digest preference."
    with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_llm_response(reply))):
        result = await agent.run("Remember that the PM prefers the Friday digest.", sender="Alice")

    assert result == reply

    candidate_rows = [kwargs for table, kwargs in inserts if table == "post_run_review_candidates"]
    assert [row["candidate_type"] for row in candidate_rows] == ["durable_fact", "continuity_note"]

    event_rows = [kwargs for table, kwargs in inserts if table == "agent_run_events"]
    run_finished = next(row for row in event_rows if row["event_type"] == "run_finished")
    review_event = next(row for row in event_rows if row["event_type"] == "post_run_review_completed")

    assert run_finished["sequence_no"] < review_event["sequence_no"]
    assert review_event["payload"]["emitted_count"] == 2
    assert review_event["payload"]["candidate_types"] == ["durable_fact", "continuity_note"]
    assert review_event["payload"]["deferred_candidate_types"] == ["installed_skill_patch"]


@pytest.mark.asyncio
async def test_post_run_review_failures_do_not_block_user_reply(tmp_path):
    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    inserts: list[tuple[str, dict]] = []

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        return kwargs

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock()  # type: ignore[method-assign]
    agent._post_run_review.emit_for_completed_run = AsyncMock(side_effect=RuntimeError("review exploded"))  # type: ignore[method-assign]

    with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_llm_response("done"))):
        result = await agent.run("hello", sender="Alice")

    assert result == "done"
    event_rows = [kwargs for table, kwargs in inserts if table == "agent_run_events"]
    failure_event = next(row for row in event_rows if row["event_type"] == "post_run_review_failed")
    assert failure_event["payload"]["reason"] == "exception"
    assert failure_event["payload"]["error_type"] == "RuntimeError"


@pytest.mark.asyncio
async def test_tool_calls_use_openai_wire_format(tmp_path):
    """Assistant tool-call messages must use OpenAI wire format: {id, type, function:{name, arguments}}."""
    import json as _json

    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.agent.tools.registry import ToolRegistry

    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[ToolExecutionEnvelope(tool_use_id="call_1", tool_name="some_tool", content="done")]
    )
    agent.tools = registry_mock

    all_messages: list[list] = []
    call_count = 0

    async def mock_chat(messages, tools=None):
        nonlocal call_count
        all_messages.append(list(messages))
        call_count += 1
        if call_count == 1:
            return _llm_response(
                "",
                tool_calls=[ToolCall(id="call_1", name="some_tool", arguments={"key": "val"})],
            )
        return _llm_response("done")

    with patch.object(agent.llm, "chat", new=mock_chat):
        await agent.run("do something")

    # Second LLM call should include the assistant message with correct tool_calls format
    second_call_msgs = all_messages[1]
    assistant_msg = next(m for m in second_call_msgs if m["role"] == "assistant")
    assert "tool_calls" in assistant_msg
    tc = assistant_msg["tool_calls"][0]
    assert tc["type"] == "function"
    assert "function" in tc
    assert tc["function"]["name"] == "some_tool"
    assert _json.loads(tc["function"]["arguments"]) == {"key": "val"}


@pytest.mark.asyncio
async def test_runtime_short_circuits_duplicate_notify_pm_loop(tmp_path):
    """Consecutive identical notify_pm calls should stop after the first side effect."""
    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.agent.tools.registry import ToolRegistry

    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[
            ToolExecutionEnvelope(
                tool_use_id="call_1",
                tool_name="notify_pm",
                content="[PM notification logged — no plugin configured]: alert",
            )
        ]
    )
    agent.tools = registry_mock

    call_count = 0

    async def mock_chat(messages, tools=None):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return _llm_response(
                "Checklist completed.",
                tool_calls=[ToolCall(id="call_1", name="notify_pm", arguments={"message": "alert"})],
            )
        return _llm_response(
            "Checklist completed.",
            tool_calls=[ToolCall(id="call_2", name="notify_pm", arguments={"message": "alert"})],
        )

    with patch.object(agent.llm, "chat", new=mock_chat):
        result = await agent.run("heartbeat")

    assert result == "Checklist completed."
    registry_mock.execute_envelopes.assert_awaited_once()


@pytest.mark.asyncio
async def test_runtime_short_circuits_repeated_notify_pm_when_reply_text_changes(tmp_path):
    """Repeated notify_pm calls with the same payload should stop even if wording drifts."""
    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.agent.tools.registry import ToolRegistry

    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[
            ToolExecutionEnvelope(
                tool_use_id="call_1",
                tool_name="notify_pm",
                content=(
                    "[PM notification logged -- no plugin configured]: "
                    "Keeper Checklist Alert: pipeline monitoring remains unavailable."
                ),
            )
        ]
    )
    agent.tools = registry_mock

    call_count = 0

    async def mock_chat(messages, tools=None):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return _llm_response(
                "Keeper Checklist completed. Issue persists (478 consecutive alerts).",
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="notify_pm",
                        arguments={
                            "message": (
                                "Keeper Checklist Alert: pipeline monitoring remains unavailable "
                                "due to missing deployment plugin."
                            )
                        },
                    )
                ],
            )
        return _llm_response(
            "Keeper Checklist completed. PM notification rate limit reached; monitoring continues.",
            tool_calls=[
                ToolCall(
                    id="call_2",
                    name="notify_pm",
                    arguments={
                        "message": (
                            "Keeper Checklist Alert: pipeline monitoring remains unavailable "
                            "due to missing deployment plugin."
                        )
                    },
                )
            ],
        )

    with patch.object(agent.llm, "chat", new=mock_chat):
        result = await agent.run("heartbeat")

    assert result == "Keeper Checklist completed. PM notification rate limit reached; monitoring continues."
    registry_mock.execute_envelopes.assert_awaited_once()


@pytest.mark.asyncio
async def test_runtime_does_not_short_circuit_distinct_notify_pm_calls(tmp_path):
    """Consecutive notify_pm calls with different payloads should both execute."""
    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.agent.tools.registry import ToolRegistry

    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        side_effect=[
            [
                ToolExecutionEnvelope(
                    tool_use_id="call_1",
                    tool_name="notify_pm",
                    content="[PM notification logged — no plugin configured]: first alert",
                )
            ],
            [
                ToolExecutionEnvelope(
                    tool_use_id="call_2",
                    tool_name="notify_pm",
                    content="[PM notification logged — no plugin configured]: second alert",
                )
            ],
        ]
    )
    agent.tools = registry_mock

    call_count = 0

    async def mock_chat(messages, tools=None):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return _llm_response(
                "Need to alert PM twice.",
                tool_calls=[ToolCall(id="call_1", name="notify_pm", arguments={"message": "first alert"})],
            )
        if call_count == 2:
            return _llm_response(
                "Need to alert PM twice.",
                tool_calls=[ToolCall(id="call_2", name="notify_pm", arguments={"message": "second alert"})],
            )
        return _llm_response("Both notifications sent.")

    with patch.object(agent.llm, "chat", new=mock_chat):
        result = await agent.run("heartbeat")

    assert result == "Both notifications sent."
    assert registry_mock.execute_envelopes.await_count == 2


@pytest.mark.asyncio
async def test_runtime_microcompacts_large_tool_output_before_next_llm_call(tmp_path):
    """Large tool outputs should be shrunk before the next LLM round."""
    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.orchestration import ToolExecutionEnvelope
    from hive.agent.tools.registry import ToolRegistry

    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[
            ToolExecutionEnvelope(
                tool_use_id="call_1",
                tool_name="query_data",
                content="\n".join(
                    ["/tmp/result.txt", "https://example.com/data"] + [f"line {idx}" for idx in range(120)]
                ),
            )
        ]
    )
    agent.tools = registry_mock

    all_messages: list[list] = []
    call_count = 0

    async def mock_chat(messages, tools=None):
        nonlocal call_count
        all_messages.append(list(messages))
        call_count += 1
        if call_count == 1:
            return _llm_response(
                "",
                tool_calls=[ToolCall(id="call_1", name="query_data", arguments={"query_type": "recent_changes"})],
            )
        return _llm_response("done")

    with patch.object(agent.llm, "chat", new=mock_chat):
        await agent.run("show me changes")

    second_call_msgs = all_messages[1]
    tool_msg = next(m for m in second_call_msgs if m["role"] == "tool")
    assert "[Tool output compacted" in tool_msg["content"]
    assert "/tmp/result.txt" in tool_msg["content"]


@pytest.mark.asyncio
async def test_runtime_persists_oversized_tool_artifact_and_records_events(tmp_path):
    """Compacted tool outputs should keep a stable persisted artifact reference."""
    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.orchestration import ToolArtifactClass, ToolExecutionEnvelope
    from hive.agent.tools.registry import ToolRegistry

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(
        return_value=[
            ToolExecutionEnvelope(
                tool_use_id="call_1",
                tool_name="run_skill",
                content="\n".join(["/tmp/skill-output.json"] + [f"line {idx}" for idx in range(100)]),
                artifact_class=ToolArtifactClass.TEXT_BLOB,
                raw_size_chars=2400,
                metadata={
                    "execution_context": "skill",
                    "execution_name": "intent-classifier",
                    "skill_name": "intent-classifier",
                    "concurrency_safe": False,
                    "interrupt_behavior": "block",
                },
            )
        ]
    )
    agent.tools = registry_mock

    inserts: list[tuple[str, dict]] = []

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        return kwargs

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock()  # type: ignore[method-assign]

    all_messages: list[list] = []
    call_count = 0

    async def mock_chat(messages, tools=None):
        nonlocal call_count
        all_messages.append(list(messages))
        call_count += 1
        if call_count == 1:
            return _llm_response(
                "",
                tool_calls=[ToolCall(id="call_1", name="run_skill", arguments={"skill_name": "intent-classifier"})],
            )
        return _llm_response("done")

    with patch.object(agent.llm, "chat", new=mock_chat):
        await agent.run("classify the message")

    artifact_rows = [kwargs for table, kwargs in inserts if table == "tool_artifacts"]
    assert len(artifact_rows) == 1
    assert artifact_rows[0]["tool_name"] == "run_skill"
    assert artifact_rows[0]["execution_context"] == "skill"
    assert artifact_rows[0]["execution_name"] == "intent-classifier"
    assert artifact_rows[0]["full_content"].startswith("/tmp/skill-output.json")

    event_rows = [kwargs for table, kwargs in inserts if table == "agent_run_events"]
    assert any(row["event_type"] == "tool_artifact_persisted" for row in event_rows)
    batch_event = next(row for row in event_rows if row["event_type"] == "tool_batch_completed")
    assert batch_event["payload"]["persisted_artifact_count"] == 1
    assert batch_event["payload"]["artifact_ids"] == [artifact_rows[0]["id"]]
    assert batch_event["payload"]["truncated_tool_use_ids"] == ["call_1"]

    tool_msg = next(m for m in all_messages[1] if m["role"] == "tool")
    assert "Full output persisted as artifact" in tool_msg["content"]


@pytest.mark.asyncio
async def test_runtime_records_skill_lifecycle_events_in_run_spine(tmp_path):
    """Structured skill subprocess events should land in the active run spine."""
    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.registry import ToolRegistry
    from hive.agent.tools.scout_tools import RunSkillTool

    class FakeSkillPipeline:
        def __init__(self) -> None:
            self.event_sink = None

        def bind_event_sink(self, event_sink) -> None:
            self.event_sink = event_sink

        async def run_skill(
            self,
            skill_name: str,
            input_data: dict,
            scope=None,
            tool_use_id: str | None = None,
            version: str = "latest",
            provenance: str = "builtin",
        ):
            assert self.event_sink is not None
            await self.event_sink(
                "skill_scheduled",
                {
                    "skill_name": skill_name,
                    "tool_use_id": tool_use_id,
                    "version": version,
                    "provenance": provenance,
                },
            )
            await self.event_sink(
                "skill_subprocess_completed",
                {
                    "skill_name": skill_name,
                    "tool_use_id": tool_use_id,
                    "subprocess_run_id": "cmd_skill_1",
                },
            )
            return {"reply": "ok", "error": None}

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    fake_pipeline = FakeSkillPipeline()
    registry = ToolRegistry(
        tool_names=[],
        scope=config.scope,
        session_factory=agent.db._session_factory,
        runtime_event_sink=agent._record_skill_runtime_event,
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)
    registry._tools = {
        "run_skill": RunSkillTool(
            scope=config.scope,
            pipeline=fake_pipeline,
            runtime_event_sink=agent._record_skill_runtime_event,
            installed_skills=[{"name": "intent-classifier", "version": "1.0.0"}],
        )
    }
    agent.tools = registry

    inserts: list[tuple[str, dict]] = []

    async def fake_insert(table: str, **kwargs):
        inserts.append((table, kwargs))
        return kwargs

    agent.db.insert = fake_insert  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock()  # type: ignore[method-assign]

    call_count = 0

    async def mock_chat(messages, tools=None):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return _llm_response(
                "",
                tool_calls=[
                    ToolCall(
                        id="call_skill_1",
                        name="run_skill",
                        arguments={"skill_name": "intent-classifier", "input_data": {"message": "hello"}},
                    )
                ],
            )
        return _llm_response("done")

    with patch.object(agent.llm, "chat", new=mock_chat):
        await agent.run("classify this")

    skill_events = [
        kwargs for table, kwargs in inserts if table == "agent_run_events" and kwargs.get("category") == "skill"
    ]
    assert [event["event_type"] for event in skill_events] == [
        "skill_scheduled",
        "skill_subprocess_completed",
    ]
    assert skill_events[0]["payload"]["tool_use_id"] == "call_skill_1"
    assert skill_events[1]["payload"]["subprocess_run_id"] == "cmd_skill_1"


def test_is_idle_false_initially(tmp_path):
    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    assert agent.is_idle is False


def test_touch_resets_idle_timer(tmp_path):
    import time

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent._last_active = time.time() - 1000  # simulate idle
    assert agent.is_idle is True
    agent.touch()
    assert agent.is_idle is False
