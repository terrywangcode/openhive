"""Tests for the container-backed agent pool."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.scope import AgentScope
from hive.pool.container import AgentContainerRecord, ContainerAgentPool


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
async def test_container_pool_get_or_create_reuses_existing_handle() -> None:
    runtime = AsyncMock()
    runtime.ensure_agent.return_value = AgentContainerRecord(
        agent_id="keeper:test",
        container_id="ctr-1",
        base_url="http://agent.test",
        status="running",
    )
    client = AsyncMock()
    client.healthz.return_value = {"status": "ok"}
    pool = ContainerAgentPool(
        runtime=runtime,
        client_factory=lambda base_url: client,
    )

    first = await pool.get_or_create(_config())
    second = await pool.get_or_create(_config())

    assert first is second
    runtime.ensure_agent.assert_awaited_once()
    client.healthz.assert_awaited_once()


@pytest.mark.asyncio
async def test_container_pool_release_flushes_memory_then_stops_runtime() -> None:
    runtime = AsyncMock()
    runtime.ensure_agent.return_value = AgentContainerRecord(
        agent_id="keeper:test",
        container_id="ctr-1",
        base_url="http://agent.test",
        status="running",
    )
    client = AsyncMock()
    client.healthz.return_value = {"status": "ok"}
    pool = ContainerAgentPool(
        runtime=runtime,
        client_factory=lambda base_url: client,
    )

    await pool.get_or_create(_config())
    await pool.release("keeper:test")

    client.flush_memory.assert_awaited_once()
    runtime.stop_agent.assert_awaited_once_with(agent_id="keeper:test", container_id="ctr-1")


@pytest.mark.asyncio
async def test_container_pool_list_agents_merges_runtime_status() -> None:
    runtime = AsyncMock()
    runtime.ensure_agent.return_value = AgentContainerRecord(
        agent_id="keeper:test",
        container_id="ctr-1",
        base_url="http://agent.test",
        status="running",
    )
    runtime.list_agents.return_value = [
        AgentContainerRecord(
            agent_id="keeper:test",
            container_id="ctr-1",
            base_url="http://agent.test",
            status="running",
        ),
        AgentContainerRecord(
            agent_id="orphan:test",
            container_id="ctr-2",
            base_url="http://agent.orphan",
            status="unknown",
        ),
    ]
    client = AsyncMock()
    client.healthz.return_value = {"status": "ok"}
    pool = ContainerAgentPool(
        runtime=runtime,
        client_factory=lambda base_url: client,
    )

    await pool.get_or_create(_config())
    rows = await pool.list_agents()

    assert rows[0]["agent_id"] == "keeper:test"
    assert rows[0]["managed_by_pool"] is True
    assert rows[1]["agent_id"] == "orphan:test"
    assert rows[1]["managed_by_pool"] is False
