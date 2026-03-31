"""Tests for LocalAgentPool — create/release lifecycle and idle cleanup."""

import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.scope import AgentScope
from hive.errors import PoolError
from hive.pool.local import LocalAgentPool


def _config(agent_id: str = "keeper:test", role: str = "keeper") -> AgentConfig:
    return AgentConfig(
        agent_id=agent_id,
        role=role,
        system_prompt="test",
        scope=AgentScope(project_id="test", agent_id=agent_id),
        memory_config=MemoryConfig(path="/tmp/test_MEMORY.md"),
        llm=LLMConfig(model="claude-sonnet-4-6"),
        tools=[],
    )


@pytest.mark.asyncio
async def test_get_or_create_returns_agent():
    pool = LocalAgentPool()
    with patch("hive.pool.local.HiveAgent") as mock_agent:
        instance = MagicMock()
        instance.memory = MagicMock()
        instance.memory.save_on_release = AsyncMock()
        instance._last_active = time.time()
        mock_agent.return_value = instance

        agent = await pool.get_or_create(_config())
        assert agent is instance
        assert "keeper:test" in pool.active


@pytest.mark.asyncio
async def test_get_or_create_returns_existing():
    pool = LocalAgentPool()
    existing = MagicMock()
    existing.touch = MagicMock()
    pool.active["keeper:test"] = existing

    agent = await pool.get_or_create(_config())
    assert agent is existing
    existing.touch.assert_called_once()


@pytest.mark.asyncio
async def test_release_removes_agent_and_saves_memory():
    pool = LocalAgentPool()
    agent_mock = MagicMock()
    agent_mock.memory = MagicMock()
    agent_mock.memory.save_on_release = AsyncMock()
    pool.active["keeper:test"] = agent_mock

    await pool.release("keeper:test")

    agent_mock.memory.save_on_release.assert_called_once()
    assert "keeper:test" not in pool.active


@pytest.mark.asyncio
async def test_release_noop_for_unknown_agent():
    pool = LocalAgentPool()
    await pool.release("nonexistent")  # should not raise


@pytest.mark.asyncio
async def test_list_agents_returns_status():
    pool = LocalAgentPool()
    agent_mock = MagicMock()
    agent_mock.config = MagicMock()
    agent_mock.config.role = "keeper"
    agent_mock._last_active = time.time()
    agent_mock.is_idle = False
    pool.active["keeper:test"] = agent_mock

    result = await pool.list_agents()
    assert len(result) == 1
    assert result[0]["agent_id"] == "keeper:test"
    assert result[0]["role"] == "keeper"


@pytest.mark.asyncio
async def test_capacity_limit_raises_after_timeout():
    pool = LocalAgentPool()
    pool.MAX_ACTIVE = 1

    # Fill the pool
    agent_mock = MagicMock()
    agent_mock.touch = MagicMock()
    pool.active["keeper:existing"] = agent_mock

    # Monkey-patch _wait_for_slot to expire immediately
    async def _instant_fail():
        from hive.errors import PoolError
        raise PoolError("Agent pool at capacity (1 active agents). Try again later.")

    pool._wait_for_slot = _instant_fail

    with patch("hive.pool.local.HiveAgent"):
        with pytest.raises(PoolError, match="capacity"):
            await pool.get_or_create(_config("keeper:new"))


@pytest.mark.asyncio
async def test_get_or_create_threads_rate_limit_backend():
    backend = MagicMock()
    pool = LocalAgentPool(rate_limit_backend=backend)
    with patch("hive.pool.local.HiveAgent") as mock_agent:
        instance = MagicMock()
        instance.memory = MagicMock()
        instance.memory.save_on_release = AsyncMock()
        instance._last_active = time.time()
        mock_agent.return_value = instance

        await pool.get_or_create(_config())

    assert mock_agent.call_args.kwargs["rate_limit_backend"] is backend
