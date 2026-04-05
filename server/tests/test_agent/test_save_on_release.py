"""Tests for save_on_release() — issue #46.

When an agent is evicted from LocalAgentPool after idle timeout, any durable
facts learned during the session must be saved before the agent is destroyed.

save_on_release(recent_messages) extracts facts via an LLM call and appends
them to memory/YYYY-MM-DD.md, similar to the pre-compaction flush.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import MemoryConfig
from hive.agent.memory import MemorySystem
from hive.agent.scope import AgentScope


def _make_memory(
    tmp_path: Path,
    *,
    scope: AgentScope | None = None,
    session_factory=None,
) -> MemorySystem:
    memory_path = tmp_path / "MEMORY.md"
    memory_path.write_text("# Memory\n", encoding="utf-8")
    return MemorySystem(
        MemoryConfig(path=str(memory_path), max_tokens=4000, compact_enabled=True),
        scope=scope,
        session_factory=session_factory,
    )


# ---------------------------------------------------------------------------
# #46-a — save_on_release(recent_messages) extracts facts
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_save_on_release_writes_to_daily_log(tmp_path):
    """save_on_release with messages writes extracted facts to today's date log."""
    mem = _make_memory(tmp_path)
    mock_resp = MagicMock()
    mock_resp.text = "- Customer prefers weekly summaries on Fridays"

    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock(return_value=mock_resp)
    mem._llm_client = mock_llm

    messages = [
        {"role": "user", "content": "Please send weekly summaries on Fridays"},
        {"role": "assistant", "content": "Understood, I will schedule weekly summaries for Fridays."},
        {"role": "user", "content": "Also keep them under 200 words"},
        {"role": "assistant", "content": "Will do."},
    ]

    await mem.save_on_release(recent_messages=messages)

    today_log = tmp_path / "memory" / f"{date.today().isoformat()}.md"
    assert today_log.exists(), f"Expected daily log at {today_log}"
    content = today_log.read_text(encoding="utf-8")
    assert "prefers" in content or "Friday" in content or len(content) > 5


@pytest.mark.asyncio
async def test_save_on_release_skips_when_few_messages(tmp_path):
    """save_on_release is a no-op when fewer than 3 messages are provided."""
    mem = _make_memory(tmp_path)
    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock()
    mem._llm_client = mock_llm

    await mem.save_on_release(recent_messages=[{"role": "user", "content": "hi"}])

    mock_llm.chat.assert_not_called()


@pytest.mark.asyncio
async def test_save_on_release_skips_when_no_llm(tmp_path):
    """save_on_release is a no-op when no LLM client is configured."""
    mem = _make_memory(tmp_path)
    mem._llm_client = None

    messages = [{"role": "user", "content": "msg"} for _ in range(5)]
    # Should not raise
    await mem.save_on_release(recent_messages=messages)


@pytest.mark.asyncio
async def test_save_on_release_skips_on_none_response(tmp_path):
    """save_on_release is a no-op when LLM replies 'NONE'."""
    mem = _make_memory(tmp_path)
    mock_resp = MagicMock()
    mock_resp.text = "NONE"

    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock(return_value=mock_resp)
    mem._llm_client = mock_llm

    messages = [{"role": "user", "content": "hi"} for _ in range(5)]
    await mem.save_on_release(recent_messages=messages)

    log = tmp_path / "memory" / f"{date.today().isoformat()}.md"
    assert not log.exists() or log.read_text().strip() == "", "No log should be written for NONE response"


@pytest.mark.asyncio
async def test_save_on_release_no_messages_is_noop(tmp_path):
    """save_on_release() with no argument is backward-compatible (no-op)."""
    mem = _make_memory(tmp_path)
    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock()
    mem._llm_client = mock_llm

    await mem.save_on_release()  # no recent_messages arg

    mock_llm.chat.assert_not_called()


@pytest.mark.asyncio
async def test_save_on_release_persists_agent_memory_entries_with_provenance(tmp_path):
    scope = AgentScope(project_id="proj_mem", agent_id="keeper:proj_mem")
    mem = _make_memory(tmp_path, scope=scope, session_factory=MagicMock())
    mock_resp = MagicMock()
    mock_resp.text = "- Customer prefers Friday summaries\n- Keep reports under 200 words"

    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock(return_value=mock_resp)
    mem._llm_client = mock_llm

    recent_messages = [
        {"role": "user", "content": "Please send summaries on Friday", "_run_id": "run_1", "_trace_id": "trace_1"},
        {"role": "assistant", "content": "Got it", "_run_id": "run_1", "_trace_id": "trace_1"},
        {
            "role": "user",
            "content": "Keep them short",
            "_run_id": "run_2",
            "_trace_id": "trace_2",
            "_session_id": "sess_1",
        },
    ]

    with patch("hive.agent.memory.ScopedDB") as scoped_db_cls:
        db = AsyncMock()
        scoped_db_cls.return_value = db

        await mem.save_on_release(recent_messages=recent_messages)

    assert db.insert.await_count == 2
    first_insert = db.insert.await_args_list[0].kwargs
    assert first_insert["agent_id"] == "keeper:proj_mem"
    assert first_insert["run_id"] == "run_2"
    assert first_insert["session_id"] == "sess_1"
    assert first_insert["trace_id"] == "trace_2"
    assert first_insert["source_event"] == "save_on_release"
    assert first_insert["content_text"] == "Customer prefers Friday summaries"
    assert first_insert["extra"]["source_run_ids"] == ["run_1", "run_2"]


# ---------------------------------------------------------------------------
# #46-b/#46-c — runtime tracks messages; pool threads them through release()
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pool_release_calls_save_on_release_with_messages(tmp_path):
    """LocalAgentPool.release() must call memory.save_on_release(recent_messages)."""
    from hive.agent.config import AgentConfig, LLMConfig
    from hive.agent.scope import AgentScope
    from hive.pool.local import LocalAgentPool

    (tmp_path / "MEMORY.md").write_text("", encoding="utf-8")
    config = AgentConfig(
        agent_id="keeper:release_test",
        role="keeper",
        system_prompt="test",
        scope=AgentScope(project_id="proj_rel", agent_id="keeper:release_test"),
        memory_config=MemoryConfig(path=str(tmp_path / "MEMORY.md")),
        llm=LLMConfig(model="qwen3-max"),
        tools=[],
    )

    pool = LocalAgentPool()

    save_calls: list = []

    async def _fake_save(recent_messages=None):
        save_calls.append(recent_messages)

    from unittest.mock import patch
    with patch("hive.agent.llm.create_provider", return_value=MagicMock(
        context_window=200_000,
        count_tokens=MagicMock(return_value=0),
    )):
        agent = await pool.get_or_create(config)

    agent.memory.save_on_release = _fake_save
    # Simulate the agent having run some messages
    agent._session_messages = [{"role": "user", "content": "x"} for _ in range(5)]

    await pool.release("keeper:release_test")

    assert save_calls, "save_on_release was not called during pool.release()"
    assert save_calls[0] is not None, "save_on_release must receive recent_messages"
