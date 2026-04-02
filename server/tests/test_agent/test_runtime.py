"""Tests for HiveAgent — core loop with mocked LLM and tools."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.providers.base import LLMResponse, TokenUsage
from hive.agent.runtime import HiveAgent
from hive.agent.scope import AgentScope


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
    registry_mock.execute = AsyncMock(return_value=[])
    agent.tools = registry_mock

    call_count = 0

    async def mock_chat(messages, tools=None):
        nonlocal call_count
        call_count += 1
        # Always return tool calls so the loop never terminates naturally
        return _llm_response(
            "", tool_calls=[ToolCall(id=f"id_{call_count}", name="noop", arguments={})]
        )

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
    registry_mock.execute = AsyncMock(return_value=[])
    agent.tools = registry_mock

    call_count = 0

    async def mock_chat(messages, tools=None):
        nonlocal call_count
        call_count += 1
        return _llm_response(
            "partial", tool_calls=[ToolCall(id=f"id_{call_count}", name="noop", arguments={})]
        )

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

    @asynccontextmanager
    async def fake_factory():
        yield mock_session

    agent = HiveAgent(config, session_factory=fake_factory)
    agent.db.insert = _AsyncMock(return_value={})

    with patch.object(agent.llm, "chat", new=_AsyncMock(return_value=_llm_response("Done!"))):
        await agent.run("hello")

    # insert is called twice: once for llm_usage (per LLM call) and once for agent_metrics (end of run)
    assert agent.db.insert.await_count == 2
    # The last call must be the session-level agent_metrics write
    call = agent.db.insert.call_args
    assert call.args[0] == "agent_metrics"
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
async def test_tool_calls_use_openai_wire_format(tmp_path):
    """Assistant tool-call messages must use OpenAI wire format: {id, type, function:{name, arguments}}."""
    import json as _json

    from hive.agent.providers.base import ToolCall
    from hive.agent.tools.registry import ToolRegistry

    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    registry_mock = MagicMock(spec=ToolRegistry)
    registry_mock.schemas.return_value = []
    registry_mock.execute = AsyncMock(
        return_value=[{"role": "tool", "tool_use_id": "call_1", "content": "done"}]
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
                    ["/tmp/result.txt", "https://example.com/data"]
                    + [f"line {idx}" for idx in range(120)]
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
                tool_calls=[
                    ToolCall(id="call_1", name="query_data", arguments={"query_type": "recent_changes"})
                ],
            )
        return _llm_response("done")

    with patch.object(agent.llm, "chat", new=mock_chat):
        await agent.run("show me changes")

    second_call_msgs = all_messages[1]
    tool_msg = next(m for m in second_call_msgs if m["role"] == "tool")
    assert "[Tool output compacted" in tool_msg["content"]
    assert "/tmp/result.txt" in tool_msg["content"]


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
