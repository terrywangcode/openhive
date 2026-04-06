"""Regression: runtime.py must pass memory_system to compact_if_needed.

Without this, the pre-compaction flush added in #44 never fires during
real agent loops because compact_if_needed receives memory_system=None.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig, RateLimitConfig
from hive.agent.runtime import HiveAgent
from hive.agent.scope import AgentScope
from hive.agent.tools.orchestration import ToolExecutionEnvelope


def _make_config(tmp_path: Path) -> AgentConfig:
    (tmp_path / "MEMORY.md").write_text("# Memory\n", encoding="utf-8")
    return AgentConfig(
        agent_id="keeper:wiring_test",
        role="keeper",
        system_prompt="Test keeper",
        scope=AgentScope(project_id="proj_wiring", agent_id="keeper:wiring_test"),
        memory_config=MemoryConfig(path=str(tmp_path / "MEMORY.md")),
        llm=LLMConfig(model="qwen3-max"),
        tools=[],
    )


def _empty_execute_result() -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    result.scalars.return_value.all.return_value = []
    result.scalars.return_value.first.return_value = None
    return result


def _session_factory(session: AsyncMock) -> MagicMock:
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session.add = MagicMock()
    session.execute = AsyncMock(return_value=_empty_execute_result())
    session.commit = AsyncMock()
    session.flush = AsyncMock()
    return MagicMock(return_value=session)


@pytest.mark.asyncio
async def test_runtime_passes_memory_system_to_compact_if_needed(tmp_path):
    """HiveAgent.run() must pass memory_system=self.memory to compact_if_needed."""
    config = _make_config(tmp_path)

    # First turn: LLM returns a tool call so the loop continues past the early break
    tool_call = MagicMock()
    tool_call.id = "tc_1"
    tool_call.name = "query_data"
    tool_call.arguments = {"query_type": "feedback_count"}

    resp_with_tool = MagicMock()
    resp_with_tool.text = ""
    resp_with_tool.tool_calls = [tool_call]
    resp_with_tool.usage = MagicMock(input_tokens=10, output_tokens=5)

    resp_final = MagicMock()
    resp_final.text = "Done"
    resp_final.tool_calls = []
    resp_final.usage = MagicMock(input_tokens=10, output_tokens=5)

    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[resp_with_tool, resp_final])
    mock_llm.context_window = 200_000
    mock_llm.count_tokens = MagicMock(return_value=10)

    compact_kwargs: list[dict] = []

    async def _fake_compact(system_prompt, messages, threshold=0.75, memory_system=None):
        compact_kwargs.append({"memory_system": memory_system})
        return messages

    mock_tools = MagicMock()
    mock_tools.schemas = MagicMock(return_value=[])
    mock_tools.execute_envelopes = AsyncMock(
        return_value=[
            ToolExecutionEnvelope(
                tool_use_id="tc_1",
                tool_name="query_data",
                content="2 items",
            )
        ]
    )

    with patch("hive.agent.llm.create_provider", return_value=mock_llm):
        agent = HiveAgent(config)
        agent.tools = mock_tools
        agent.context_mgr.compact_if_needed = _fake_compact
        await agent.run("hello", sender="Test")

    assert compact_kwargs, "compact_if_needed was not called"
    assert compact_kwargs[0]["memory_system"] is not None, (
        "compact_if_needed called without memory_system — pre-compaction flush (#44) will never fire"
    )
    assert compact_kwargs[0]["memory_system"] is agent.memory, (
        "memory_system must be the agent's own MemorySystem instance"
    )


@pytest.mark.asyncio
async def test_runtime_refreshes_session_scratch_after_tool_round(tmp_path):
    """HiveAgent.run() must refresh session scratch independently of durable saves."""
    config = _make_config(tmp_path)

    tool_call = MagicMock()
    tool_call.id = "tc_1"
    tool_call.name = "query_data"
    tool_call.arguments = {"query_type": "feedback_count"}

    resp_with_tool = MagicMock()
    resp_with_tool.text = ""
    resp_with_tool.tool_calls = [tool_call]
    resp_with_tool.usage = MagicMock(input_tokens=10, output_tokens=5)

    resp_final = MagicMock()
    resp_final.text = "Done"
    resp_final.tool_calls = []
    resp_final.usage = MagicMock(input_tokens=10, output_tokens=5)

    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[resp_with_tool, resp_final])
    mock_llm.context_window = 200_000
    mock_llm.count_tokens = MagicMock(return_value=10)

    mock_tools = MagicMock()
    mock_tools.schemas = MagicMock(return_value=[])
    mock_tools.execute_envelopes = AsyncMock(return_value=[])

    with patch("hive.agent.llm.create_provider", return_value=mock_llm):
        agent = HiveAgent(config)
        agent.tools = mock_tools
        agent.context_mgr.compact_if_needed = AsyncMock(side_effect=lambda *args, **kwargs: args[1])
        agent.memory.refresh_session_scratch = AsyncMock(return_value=True)
        await agent.run("hello", sender="Test")

    agent.memory.refresh_session_scratch.assert_awaited()


def test_runtime_threads_rate_limit_backend_and_config(tmp_path):
    """HiveAgent must thread project rate limits into LLMClient."""
    config = _make_config(tmp_path)
    config.rate_limits = RateLimitConfig(
        default_rpm=25,
        default_tph=5000,
        per_model={"qwen3-max": {"requests_per_minute": 7, "tokens_per_hour": 700}},
    )
    backend = MagicMock()

    mock_provider = MagicMock()
    mock_provider.context_window = 200_000
    mock_provider.count_tokens = MagicMock(return_value=10)

    with patch("hive.agent.llm.create_provider", return_value=mock_provider):
        agent = HiveAgent(config, rate_limit_backend=backend)

    assert agent.llm._rate_backend is backend
    assert agent.llm._rate_key_prefix == "proj_wiring"
    assert agent.llm._rate_config is not None
    assert agent.llm._rate_config.default.requests_per_minute == 25
    assert agent.llm._rate_config.default.tokens_per_hour == 5000
    assert agent.llm._rate_config.policy_for("qwen3-max").requests_per_minute == 7


def test_runtime_threads_shared_policy_into_memory_context_and_tools(tmp_path):
    config = _make_config(tmp_path)

    mock_provider = MagicMock()
    mock_provider.context_window = 200_000
    mock_provider.count_tokens = MagicMock(return_value=10)

    with patch("hive.agent.llm.create_provider", return_value=mock_provider):
        agent = HiveAgent(config)

    assert agent.memory.runtime_policy is agent.runtime_policy
    assert agent.context_mgr.runtime_policy is agent.runtime_policy
    assert agent.context_mgr.policy is agent.runtime_policy.context


@pytest.mark.asyncio
async def test_runtime_hydrates_persisted_session_summary_from_db(tmp_path):
    config = _make_config(tmp_path)
    session = AsyncMock()

    mock_provider = MagicMock()
    mock_provider.context_window = 200_000
    mock_provider.count_tokens = MagicMock(return_value=10)

    row = MagicMock(summary_text="- Continue from the persisted session summary")

    with (
        patch("hive.agent.llm.create_provider", return_value=mock_provider),
        patch("hive.agent.runtime.get_agent_session_summary", AsyncMock(return_value=row)),
    ):
        agent = HiveAgent(config, session_factory=_session_factory(session))
        agent._active_session_id = "sess_1"
        await agent._hydrate_session_summary()

    assert "persisted session summary" in agent.memory._persisted_session_summary.lower()


@pytest.mark.asyncio
async def test_runtime_persists_session_scratch_into_agent_session_summaries(tmp_path):
    config = _make_config(tmp_path)
    session = AsyncMock()

    mock_provider = MagicMock()
    mock_provider.context_window = 200_000
    mock_provider.count_tokens = MagicMock(return_value=10)

    with (
        patch("hive.agent.llm.create_provider", return_value=mock_provider),
        patch("hive.agent.runtime.upsert_agent_session_summary", AsyncMock()) as upsert_summary,
    ):
        agent = HiveAgent(config, session_factory=_session_factory(session))
        agent._active_run_id = "run_1"
        agent._active_session_id = "sess_1"
        agent._checkpoint_messages = [{"role": "user", "content": "hello"}] * 6
        agent.memory.restore_session_scratch("- Active task: continue the current thread")
        agent._record_run_event = AsyncMock()

        await agent._persist_session_summary()

    upsert_summary.assert_awaited_once()
    assert upsert_summary.await_args.kwargs["session_id"] == "sess_1"
    assert "continue the current thread" in upsert_summary.await_args.kwargs["summary_text"]
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_runtime_tracks_session_message_provenance_for_release_memory(tmp_path):
    config = _make_config(tmp_path)

    mock_provider = MagicMock()
    mock_provider.context_window = 200_000
    mock_provider.count_tokens = MagicMock(return_value=10)
    mock_provider.chat = AsyncMock(
        return_value=MagicMock(
            text="Done",
            tool_calls=[],
            usage=MagicMock(input_tokens=10, output_tokens=5),
            stop_reason="stop",
        )
    )

    with patch("hive.agent.llm.create_provider", return_value=mock_provider):
        agent = HiveAgent(config)
        await agent.run("hello", sender="PM", session_id="sess_1")

    assert agent._session_messages, "run() should retain recent messages for save_on_release()"
    assert all(message.get("_run_id") for message in agent._session_messages)
    assert all("_trace_id" in message for message in agent._session_messages)
    assert all(message.get("_session_id") == "sess_1" for message in agent._session_messages)
