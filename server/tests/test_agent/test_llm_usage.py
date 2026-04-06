"""Tests for per-call LLM token usage recording in HiveAgent (#54)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.providers.base import LLMResponse, TokenUsage
from hive.agent.runtime import HiveAgent
from hive.agent.scope import AgentScope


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


def _response(input_tokens: int = 10, output_tokens: int = 5) -> LLMResponse:
    return LLMResponse(
        text="ok",
        tool_calls=None,
        usage=TokenUsage(input_tokens=input_tokens, output_tokens=output_tokens),
        stop_reason="stop",
    )


@pytest.mark.asyncio
async def test_llm_usage_inserted_on_run(tmp_path):
    """Each LLM call in agent.run() should trigger a DB insert to llm_usage."""
    config = _make_config(tmp_path)
    agent = HiveAgent(config)

    inserted_rows: list[dict] = []

    async def fake_record_llm_usage(**kwargs):
        inserted_rows.append(kwargs)

    agent.db._session_factory = _session_factory()
    agent.db.record_llm_usage = fake_record_llm_usage  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock(return_value=None)

    with patch.object(agent.db, "upsert", new=AsyncMock()):
        with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_response(20, 8))):
            await agent.run("hi")

    assert len(inserted_rows) == 1
    row = inserted_rows[0]
    assert row["input_tokens"] == 20
    assert row["output_tokens"] == 8
    assert row["agent_id"] == "keeper:test"
    assert row["model"] == "claude-sonnet-4-6"
    assert "id" in row
    assert "run_id" in row
    assert row["cache_read_tokens"] == 0
    assert row["cache_write_tokens"] == 0


@pytest.mark.asyncio
async def test_llm_usage_skipped_without_session_factory(tmp_path):
    """No DB call made if session_factory is None (test mode without DB)."""
    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    # session_factory is None by default (no DB in unit tests)
    assert agent.db._session_factory is None

    insert_called = False

    async def spy_record_llm_usage(**kwargs):
        nonlocal insert_called
        insert_called = True

    agent.db.record_llm_usage = spy_record_llm_usage  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock(return_value=None)

    with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_response())):
        await agent.run("hi")

    assert not insert_called


@pytest.mark.asyncio
async def test_llm_usage_insert_failure_does_not_raise(tmp_path):
    """A DB write failure for llm_usage is logged as warning, not raised."""
    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    async def failing_record_llm_usage(**kwargs):
        raise RuntimeError("db error")

    agent.db.record_llm_usage = failing_record_llm_usage  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock(return_value=None)

    with patch.object(agent.db, "upsert", new=AsyncMock()):
        with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_response())):
            result = await agent.run("hi")  # must not raise

    assert result == "ok"


@pytest.mark.asyncio
async def test_llm_usage_trace_id_captured(tmp_path):
    """The current trace_id is recorded with each llm_usage row."""
    from hive.tracing import set_trace_id

    config = _make_config(tmp_path)
    agent = HiveAgent(config)
    agent.db._session_factory = _session_factory()

    captured: list[dict] = []

    async def capture_record_llm_usage(**kwargs):
        captured.append(kwargs)

    agent.db.record_llm_usage = capture_record_llm_usage  # type: ignore[method-assign]
    agent.db.update_one = AsyncMock(return_value=None)

    set_trace_id("abc123test")

    with patch.object(agent.db, "upsert", new=AsyncMock()):
        with patch.object(agent.llm, "chat", new=AsyncMock(return_value=_response())):
            await agent.run("hi")

    assert len(captured) == 1
    assert captured[0]["trace_id"] == "abc123test"
