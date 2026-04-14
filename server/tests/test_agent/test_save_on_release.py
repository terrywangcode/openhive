"""Tests for save_on_release() — issue #46.

When an agent is evicted from LocalAgentPool after idle timeout, any durable
facts learned during the session must be saved before the agent is destroyed.

save_on_release(recent_messages) extracts facts via an LLM call and appends
them to memory/YYYY-MM-DD.md, similar to the pre-compaction flush.
"""

from __future__ import annotations

import json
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


@pytest.mark.asyncio
async def test_scout_save_on_release_updates_group_memory_with_bounded_sections(tmp_path):
    group_dir = tmp_path / "groups" / "oc_github_001"
    group_dir.mkdir(parents=True)
    memory_path = group_dir / "MEMORY.md"
    memory_path.write_text(
        "# Group Memory\n\n"
        "Team prefers concise replies.\n\n"
        "<!-- scout-durable-memory:start -->\n"
        "## Scout Durable Memory\n"
        "> Runtime-managed durable facts promoted from prior Scout sessions.\n"
        "### Duplicate Guards\n"
        "- [issue-341] Issue #341 already triaged as medium priority.\n"
        "### Continuity Notes\n"
        "- [customer-acme] ACME asked for a Friday follow-up.\n"
        "<!-- scout-durable-memory:end -->\n",
        encoding="utf-8",
    )
    scope = AgentScope(
        project_id="proj_mem",
        group_id="oc_github_001",
        agent_id="scout:proj_mem:group_uuid_1",
    )
    mem = MemorySystem(
        MemoryConfig(path=str(memory_path), max_tokens=500, compact_enabled=False),
        scope=scope,
    )
    mock_resp = MagicMock()
    mock_resp.text = json.dumps(
        {
            "entries": [
                {
                    "bucket": "duplicate_guards",
                    "fact_key": "issue-342",
                    "summary": (
                        "Issue #342 is already triaged as a P1 skill-system bug; "
                        "avoid duplicate re-triage until status changes."
                    ),
                    "evidence": "Repeated GitHub maintainer report",
                },
                {
                    "bucket": "duplicate_guards",
                    "fact_key": "issue-343",
                    "summary": "Issue #343 already has an owner and does not need another triage pass today.",
                },
                {
                    "bucket": "duplicate_guards",
                    "fact_key": "issue-344",
                    "summary": "Issue #344 is linked to the same importer bug cluster and is already tracked.",
                },
                {
                    "bucket": "duplicate_guards",
                    "fact_key": "issue-345",
                    "summary": (
                        "Issue #345 is being investigated by Keeper and should not "
                        "create a second feedback item."
                    ),
                },
                {
                    "bucket": "duplicate_guards",
                    "fact_key": "issue-346",
                    "summary": "Issue #346 is a follow-up on the same outage and should not restart the incident flow.",
                },
                {
                    "bucket": "reusable_answers",
                    "fact_key": "slack-support",
                    "summary": "OpenHive supports Feishu natively; Slack support is still roadmap work.",
                },
                {
                    "bucket": "continuity_notes",
                    "fact_key": "gamma-risk",
                    "summary": (
                        "gamma-io remains a churn risk after a multi-week usage drop "
                        "and needs follow-up context next session."
                    ),
                },
            ]
        }
    )
    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock(return_value=mock_resp)
    mem._llm_client = mock_llm

    recent_messages = [
        {"role": "user", "content": "Issue #342 is still failing in the same way", "_run_id": "run_1"},
        {"role": "assistant", "content": "I will check whether it was already triaged", "_run_id": "run_1"},
        {"role": "user", "content": "Does OpenHive support Slack?", "_run_id": "run_2"},
        {"role": "assistant", "content": "I will answer with the current integration status", "_run_id": "run_2"},
    ]

    await mem.save_on_release(recent_messages=recent_messages)

    content = memory_path.read_text(encoding="utf-8")
    assert "Team prefers concise replies." in content
    assert "Issue #342 is already triaged as a P1 skill-system bug" in content
    assert "OpenHive supports Feishu natively" in content
    assert "gamma-io remains a churn risk" in content
    assert "issue-341" not in content
    duplicate_lines = [line for line in content.splitlines() if line.startswith("- [issue-34")]
    assert len(duplicate_lines) == 4

    today_log = group_dir / "memory" / f"{date.today().isoformat()}.md"
    assert today_log.exists()
    log_text = today_log.read_text(encoding="utf-8")
    assert "[duplicate_guards/issue-342]" in log_text
    assert "[reusable_answers/slack-support]" in log_text


@pytest.mark.asyncio
async def test_scout_save_on_release_survives_recreate_via_memory_md(tmp_path):
    group_dir = tmp_path / "groups" / "oc_support_001"
    group_dir.mkdir(parents=True)
    memory_path = group_dir / "MEMORY.md"
    memory_path.write_text("# Group Memory\n", encoding="utf-8")
    scope = AgentScope(
        project_id="proj_mem",
        group_id="oc_support_001",
        agent_id="scout:proj_mem:group_uuid_2",
    )
    mem = MemorySystem(
        MemoryConfig(path=str(memory_path), max_tokens=500, compact_enabled=False),
        scope=scope,
    )
    mock_resp = MagicMock()
    mock_resp.text = json.dumps(
        {
            "entries": [
                {
                    "bucket": "duplicate_guards",
                    "fact_key": "issue-342",
                    "summary": "Issue #342 already belongs to the active skill-path regression thread.",
                },
                {
                    "bucket": "reusable_answers",
                    "fact_key": "slack-support",
                    "summary": "OpenHive does not have native Slack support yet; answer with the roadmap status.",
                },
            ]
        }
    )
    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock(return_value=mock_resp)
    mem._llm_client = mock_llm

    await mem.save_on_release(
        recent_messages=[
            {"role": "user", "content": "Issue #342 is back"},
            {"role": "assistant", "content": "I will persist the continuity facts"},
            {"role": "user", "content": "What about Slack support?"},
        ]
    )

    rehydrated = MemorySystem(MemoryConfig(path=str(memory_path), max_tokens=500, compact_enabled=False))
    loaded = await rehydrated.load()

    assert "Issue #342 already belongs to the active skill-path regression thread." in loaded
    assert "OpenHive does not have native Slack support yet" in loaded


@pytest.mark.asyncio
async def test_scout_save_on_release_persists_bucket_metadata(tmp_path):
    group_dir = tmp_path / "groups" / "oc_customer_001"
    group_dir.mkdir(parents=True)
    memory_path = group_dir / "MEMORY.md"
    memory_path.write_text("# Group Memory\n", encoding="utf-8")
    scope = AgentScope(
        project_id="proj_mem",
        group_id="oc_customer_001",
        agent_id="scout:proj_mem:group_uuid_3",
    )
    mem = MemorySystem(
        MemoryConfig(path=str(memory_path), max_tokens=500, compact_enabled=False),
        scope=scope,
        session_factory=MagicMock(),
    )
    mock_resp = MagicMock()
    mock_resp.text = json.dumps(
        {
            "entries": [
                {
                    "bucket": "continuity_notes",
                    "fact_key": "gamma-risk",
                    "summary": "gamma-io needs a follow-up because weekly usage keeps declining.",
                    "evidence": "customer-success review",
                }
            ]
        }
    )
    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock(return_value=mock_resp)
    mem._llm_client = mock_llm

    recent_messages = [
        {"role": "user", "content": "gamma-io usage keeps dropping", "_run_id": "run_9", "_trace_id": "trace_9"},
        {
            "role": "assistant",
            "content": "I will keep this for the next session",
            "_run_id": "run_9",
            "_trace_id": "trace_9",
        },
        {"role": "user", "content": "Please follow up next week", "_run_id": "run_10", "_trace_id": "trace_10"},
    ]

    with patch("hive.agent.memory.ScopedDB") as scoped_db_cls:
        db = AsyncMock()
        scoped_db_cls.return_value = db

        await mem.save_on_release(recent_messages=recent_messages)

    assert db.insert.await_count == 1
    inserted = db.insert.await_args.kwargs
    assert inserted["source_event"] == "save_on_release"
    assert inserted["content_text"] == "gamma-io needs a follow-up because weekly usage keeps declining."
    assert inserted["extra"]["memory_bucket"] == "continuity_notes"
    assert inserted["extra"]["fact_key"] == "gamma-risk"
    assert inserted["extra"]["evidence"] == "customer-success review"
    assert inserted["extra"]["source_run_ids"] == ["run_9", "run_10"]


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
