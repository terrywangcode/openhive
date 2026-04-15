"""L5 — ContainerAgentPool integration tests.

Exercises the full ensure → run → flush → stop lifecycle with an in-process
fake AgentContainerRuntime. No real K8s needed.

These tests go beyond the existing test_pool/test_container_pool.py unit tests
by validating end-to-end behavior through the full pool surface.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.scope import AgentScope
from hive.errors import PoolError
from hive.pool.container import AgentContainerRecord, ContainerAgentPool


def _config(
    agent_id: str = "keeper:test",
    role: str = "keeper",
    project_id: str = "test",
    group_id: str | None = None,
) -> AgentConfig:
    return AgentConfig(
        agent_id=agent_id,
        role=role,
        system_prompt="test",
        scope=AgentScope(project_id=project_id, group_id=group_id, agent_id=agent_id),
        memory_config=MemoryConfig(path="/tmp/test_MEMORY.md"),
        llm=LLMConfig(model="claude-sonnet-4-6"),
        tools=[],
    )


def _fake_runtime(records: dict[str, AgentContainerRecord] | None = None):
    """Create a fake runtime that returns pre-configured records."""
    runtime = AsyncMock()
    _records = records or {}

    async def ensure(config):
        if config.agent_id in _records:
            return _records[config.agent_id]
        rec = AgentContainerRecord(
            agent_id=config.agent_id,
            container_id=f"ctr-{config.agent_id}",
            base_url=f"http://{config.agent_id}.test",
            status="running",
        )
        _records[config.agent_id] = rec
        return rec

    runtime.ensure_agent = AsyncMock(side_effect=ensure)
    runtime.stop_agent = AsyncMock()
    runtime.list_agents = AsyncMock(return_value=list(_records.values()))
    return runtime


def _fake_client(replies: list[str] | None = None):
    client = AsyncMock()
    client.wait_until_ready.return_value = {"status": "ready"}
    if replies:
        client.run.side_effect = replies
    else:
        client.run.return_value = "ok"
    client.flush_memory = AsyncMock()
    return client


@pytest.mark.asyncio
class TestContainerPoolLifecycle:
    """Full agent lifecycle through ContainerAgentPool."""

    async def test_ensure_run_flush_stop_lifecycle(self):
        """Create agent → run → flush → release."""
        runtime = _fake_runtime()
        client = _fake_client(["hello back"])
        pool = ContainerAgentPool(
            runtime=runtime,
            client_factory=lambda url: client,
        )

        agent = await pool.get_or_create(_config())
        result = await agent.run("hello")
        assert result == "hello back"

        await pool.release("keeper:test")
        client.flush_memory.assert_awaited_once()
        runtime.stop_agent.assert_awaited_once()

    async def test_concurrent_get_or_create_returns_same_handle(self):
        """Multiple calls with same config return same handle."""
        runtime = _fake_runtime()
        client = _fake_client()
        pool = ContainerAgentPool(
            runtime=runtime,
            client_factory=lambda url: client,
        )

        handle1 = await pool.get_or_create(_config())
        handle2 = await pool.get_or_create(_config())
        assert handle1 is handle2
        # Runtime.ensure_agent only called once
        assert runtime.ensure_agent.await_count == 1

    async def test_release_removes_from_active(self):
        """After release, a new get_or_create creates a fresh handle."""
        runtime = _fake_runtime()
        client = _fake_client()
        pool = ContainerAgentPool(
            runtime=runtime,
            client_factory=lambda url: client,
        )

        handle1 = await pool.get_or_create(_config())
        await pool.release("keeper:test")
        handle2 = await pool.get_or_create(_config())
        assert handle1 is not handle2
        assert runtime.ensure_agent.await_count == 2

    async def test_child_scope_enforcement_rejects_cross_project(self):
        """Child agents must share parent's project_id."""
        runtime = _fake_runtime()
        client = _fake_client()
        pool = ContainerAgentPool(
            runtime=runtime,
            client_factory=lambda url: client,
        )

        await pool.get_or_create(_config("keeper:parent", project_id="proj_a"))

        with pytest.raises(PoolError, match="project scope"):
            await pool.spawn_child(
                parent_agent_id="keeper:parent",
                config=_config("worker:child", project_id="proj_b"),
                initial_input="task",
            )

    async def test_list_agents_after_multiple_creates(self):
        """list_agents returns all runtime-known agents with managed status."""
        runtime = _fake_runtime()
        client = _fake_client()
        pool = ContainerAgentPool(
            runtime=runtime,
            client_factory=lambda url: client,
        )

        await pool.get_or_create(_config("keeper:a"))
        await pool.get_or_create(_config("keeper:b"))

        # Update runtime.list_agents to return both
        runtime.list_agents.return_value = [
            AgentContainerRecord(agent_id="keeper:a", container_id="ctr-a", base_url="http://a", status="running"),
            AgentContainerRecord(agent_id="keeper:b", container_id="ctr-b", base_url="http://b", status="running"),
        ]
        rows = await pool.list_agents()
        assert len(rows) == 2
        assert all(r["managed_by_pool"] for r in rows)
