"""Tests for agent state checkpoint — issue #31.

After each tool-execution cycle, agent saves conversation state to
agent_checkpoints table. On cold start (pool.get_or_create), existing
checkpoint is restored so agents survive process crashes.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.scope import AgentScope


def _config(tmp_path: Path, agent_id: str = "keeper:proj_cp") -> AgentConfig:
    (tmp_path / "MEMORY.md").write_text("# Memory\n", encoding="utf-8")
    return AgentConfig(
        agent_id=agent_id,
        role="keeper",
        system_prompt="test",
        scope=AgentScope(project_id="proj_cp", agent_id=agent_id),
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


# ---------------------------------------------------------------------------
# #31-a — AgentCheckpoint model exists in models.py
# ---------------------------------------------------------------------------


def test_agent_checkpoint_model_exists():
    """AgentCheckpoint ORM model must be defined in hive.db.models."""
    from hive.db.models import AgentCheckpoint

    assert hasattr(AgentCheckpoint, "__tablename__")
    assert AgentCheckpoint.__tablename__ == "agent_checkpoints"


def test_agent_checkpoint_has_required_columns():
    """AgentCheckpoint must have agent_id PK, conversation_jsonb, memory_md_snapshot, and session scratch."""
    from sqlalchemy import inspect

    from hive.db.models import AgentCheckpoint

    cols = {c.key for c in inspect(AgentCheckpoint).columns}
    assert "agent_id" in cols
    assert "conversation_jsonb" in cols
    assert "memory_md_snapshot" in cols
    assert "session_scratch_summary" in cols
    assert "saved_at" in cols


# ---------------------------------------------------------------------------
# #31-c — runtime saves checkpoint after tool execution cycles
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_runtime_saves_checkpoint_after_tool_cycle(tmp_path):
    """After a tool-execution turn, runtime upserts agent_checkpoints."""
    from hive.agent.runtime import HiveAgent

    config = _config(tmp_path)

    tool_call = MagicMock()
    tool_call.id = "tc_1"
    tool_call.name = "query_data"
    tool_call.arguments = {}

    resp_with_tool = MagicMock()
    resp_with_tool.text = ""
    resp_with_tool.tool_calls = [tool_call]
    resp_with_tool.usage = MagicMock(input_tokens=10, output_tokens=5)

    resp_final = MagicMock()
    resp_final.text = "Done"
    resp_final.tool_calls = []
    resp_final.usage = MagicMock(input_tokens=10, output_tokens=5)

    mock_tools = AsyncMock()
    mock_tools.schemas = MagicMock(return_value=[])
    mock_tools.execute_envelopes = AsyncMock(return_value=[])

    upsert_calls: list[dict] = []

    async def _fake_upsert(table: str, **kwargs):
        upsert_calls.append({"table": table, **kwargs})


    @asynccontextmanager
    async def fake_sf():
        session = AsyncMock()
        session.add = MagicMock()
        session.execute = AsyncMock(return_value=_empty_execute_result())
        session.commit = AsyncMock()
        session.flush = AsyncMock()
        yield session

    with patch("hive.agent.llm.create_provider", return_value=MagicMock(
        context_window=200_000,
        count_tokens=MagicMock(return_value=0),
        chat=AsyncMock(side_effect=[resp_with_tool, resp_final]),
    )):
        agent = HiveAgent(config, session_factory=fake_sf)
        agent.tools = mock_tools
        agent.db.upsert = _fake_upsert
        agent.db.update_one = AsyncMock(return_value=None)
        await agent.run("hello", sender="Test")

    checkpoint_upserts = [c for c in upsert_calls if c.get("table") == "agent_checkpoints"]
    assert checkpoint_upserts, (
        "Expected at least one upsert to agent_checkpoints after tool execution"
    )
    assert "session_scratch_summary" in checkpoint_upserts[0]


# ---------------------------------------------------------------------------
# #31-d — pool restores checkpoint on cold start
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pool_restores_checkpoint_on_cold_start(tmp_path):
    """If agent_checkpoints has a row for this agent_id, pool injects it into the new agent."""
    from hive.pool.local import LocalAgentPool

    pool = LocalAgentPool()

    config = _config(tmp_path)
    checkpoint_data = {
        "agent_id": config.agent_id,
        "conversation_jsonb": [{"role": "user", "content": "prior conversation"}],
        "memory_md_snapshot": "# Prior Memory\n- remembered fact\n",
        "session_scratch_summary": "- Active task: restore runtime state",
    }

    async def _fake_query_checkpoint(agent_id: str):
        if agent_id == config.agent_id:
            return checkpoint_data
        return None

    with (
        patch("hive.agent.llm.create_provider", return_value=MagicMock(
            context_window=200_000,
            count_tokens=MagicMock(return_value=0),
        )),
        patch.object(pool, "_load_checkpoint", _fake_query_checkpoint, create=True),
    ):
        agent = await pool.get_or_create(config)

    # Agent should have the checkpoint conversation restored
    assert hasattr(agent, "_checkpoint_messages"), (
        "Agent must have _checkpoint_messages attribute when checkpoint exists"
    )
    assert agent._checkpoint_messages == checkpoint_data["conversation_jsonb"]
    assert agent.memory.load_session_scratch() == checkpoint_data["session_scratch_summary"]
    assert "remembered fact" in agent.memory.path.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_runtime_reuses_restored_checkpoint_messages(tmp_path):
    """Restored checkpoint history must be threaded back into the next run."""
    from hive.agent.runtime import HiveAgent

    config = _config(tmp_path)

    with patch("hive.agent.llm.create_provider", return_value=MagicMock(
        context_window=200_000,
        count_tokens=MagicMock(return_value=0),
    )):
        agent = HiveAgent(config)

    agent._checkpoint_messages = [{"role": "assistant", "content": "restored summary"}]
    prompt_result = await agent.prompt_assembler.assemble(
        role_prompt=agent.config.system_prompt,
        memory_system=agent.memory,
        input_msg="continue",
        sender="Tester",
        restored_messages=agent._checkpoint_messages,
    )
    messages = prompt_result.messages

    assert messages[0]["content"] == "restored summary"
    assert messages[-1]["content"] == "[From: Tester] continue"


@pytest.mark.asyncio
async def test_runtime_saves_checkpoint_after_plain_text_turn(tmp_path):
    """A no-tool reply must still refresh the in-memory checkpoint for the next run."""
    from hive.agent.runtime import HiveAgent

    config = _config(tmp_path)

    @asynccontextmanager
    async def fake_sf():
        session = AsyncMock()
        session.add = MagicMock()
        session.execute = AsyncMock(return_value=_empty_execute_result())
        session.commit = AsyncMock()
        session.flush = AsyncMock()
        yield session

    responses = iter(
        [
            MagicMock(
                text="Got it, I will remember that.",
                tool_calls=[],
                usage=MagicMock(input_tokens=10, output_tokens=5),
                stop_reason="stop",
            ),
            MagicMock(
                text="Mira. hello!",
                tool_calls=[],
                usage=MagicMock(input_tokens=10, output_tokens=5),
                stop_reason="stop",
            ),
        ]
    )
    provider = MagicMock(
        context_window=200_000,
        count_tokens=MagicMock(return_value=0),
    )
    captured_upserts: list[dict] = []

    async def _fake_upsert(table: str, **kwargs):
        captured_upserts.append({"table": table, **kwargs})

    captured_second_run_messages: list[dict] = []

    async def _capture_chat(messages, tools=None, **kwargs):
        del tools, kwargs
        if len(captured_second_run_messages) == 0 and any(
            message.get("content") == "[From: Tester] Who owns the deployment?"
            for message in messages
        ):
            captured_second_run_messages.extend(dict(message) for message in messages)
        return next(responses)

    provider.chat = AsyncMock(side_effect=_capture_chat)

    with patch("hive.agent.llm.create_provider", return_value=provider):
        agent = HiveAgent(config, session_factory=fake_sf)
        agent.db.upsert = _fake_upsert
        agent.db.update_one = AsyncMock(return_value=None)
        await agent.run("Remember that the deployment owner is Mira.", sender="Tester")
        await agent.run("Who owns the deployment?", sender="Tester")

    checkpoint_upserts = [row for row in captured_upserts if row["table"] == "agent_checkpoints"]
    assert checkpoint_upserts, "Expected a checkpoint save for plain text turns."
    assert any(
        message["content"] == "[From: Tester] Remember that the deployment owner is Mira."
        for message in agent._checkpoint_messages
    )
    assert any(
        message["content"] == "Got it, I will remember that."
        for message in agent._checkpoint_messages
    )
    assert any(
        message["content"] == "[From: Tester] Remember that the deployment owner is Mira."
        for message in captured_second_run_messages
    )
    assert any(
        message["content"] == "Got it, I will remember that."
        for message in captured_second_run_messages
    )
