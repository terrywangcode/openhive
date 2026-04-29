"""Tests for the container-backed agent pool."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import httpx
import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.run_state import RunResumeRequest, RunResumeStatus
from hive.agent.scope import AgentScope
from hive.governance.approval_results import ToolApprovalResult, ToolApprovalStatus
from hive.pool.container import AgentContainerRecord, AgentRuntimeClient, ContainerAgentPool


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


def _resume_request() -> RunResumeRequest:
    return RunResumeRequest(
        run_id="run-123",
        approval_request_id="approval-123",
        tool_use_id="toolu-123",
        approval_result=ToolApprovalResult(
            tool_use_id="toolu-123",
            approval_request_id="approval-123",
            status=ToolApprovalStatus.APPROVED,
            model_visible_message="The operator approved this tool call.",
        ),
        actor_id="pm-1",
        audit_reason="Approved by PM.",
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
    client.wait_until_ready.return_value = {"status": "ready"}
    pool = ContainerAgentPool(
        runtime=runtime,
        client_factory=lambda base_url: client,
    )

    first = await pool.get_or_create(_config())
    second = await pool.get_or_create(_config())

    assert first is second
    runtime.ensure_agent.assert_awaited_once()
    client.wait_until_ready.assert_awaited_once()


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
    client.wait_until_ready.return_value = {"status": "ready"}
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
            owner_id="other-gateway",
        ),
    ]
    client = AsyncMock()
    client.wait_until_ready.return_value = {"status": "ready"}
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


@pytest.mark.asyncio
async def test_reconcile_orphaned_agents_cleans_stopped_foreign_owner() -> None:
    runtime = AsyncMock()
    runtime.list_agents.return_value = [
        AgentContainerRecord(
            agent_id="keeper:orphan",
            container_id="ctr-2",
            base_url="http://agent.orphan",
            status="exited",
            owner_id="old-gateway",
        )
    ]
    pool = ContainerAgentPool(runtime=runtime, controller_id="new-gateway")

    results = await pool.reconcile_orphaned_agents()

    runtime.stop_agent.assert_awaited_once_with(agent_id="keeper:orphan", container_id="ctr-2")
    assert results[0].action == "cleanup"
    assert results[0].reason == "orphaned_container"


@pytest.mark.asyncio
async def test_reconcile_orphaned_agents_skips_running_orphans_without_opt_in() -> None:
    runtime = AsyncMock()
    runtime.list_agents.return_value = [
        AgentContainerRecord(
            agent_id="keeper:orphan",
            container_id="ctr-2",
            base_url="http://agent.orphan",
            status="running",
            owner_id="old-gateway",
        )
    ]
    pool = ContainerAgentPool(runtime=runtime, controller_id="new-gateway")

    results = await pool.reconcile_orphaned_agents()

    runtime.stop_agent.assert_not_awaited()
    assert results[0].action == "skip"
    assert results[0].reason == "running_cleanup_requires_opt_in"


@pytest.mark.asyncio
async def test_reconcile_orphaned_agents_can_clean_running_orphans_with_opt_in() -> None:
    runtime = AsyncMock()
    runtime.list_agents.return_value = [
        AgentContainerRecord(
            agent_id="keeper:orphan",
            container_id="ctr-2",
            base_url="http://agent.orphan",
            status="running",
            owner_id="old-gateway",
        )
    ]
    pool = ContainerAgentPool(runtime=runtime, controller_id="new-gateway")

    results = await pool.reconcile_orphaned_agents(clean_running=True)

    runtime.stop_agent.assert_awaited_once_with(agent_id="keeper:orphan", container_id="ctr-2")
    assert results[0].action == "cleanup"


@pytest.mark.asyncio
async def test_reconcile_orphaned_agents_skips_pending_orphans_without_opt_in() -> None:
    runtime = AsyncMock()
    runtime.list_agents.return_value = [
        AgentContainerRecord(
            agent_id="keeper:orphan",
            container_id="ctr-2",
            base_url="http://agent.orphan",
            status="pending",
            owner_id="old-gateway",
        )
    ]
    pool = ContainerAgentPool(runtime=runtime, controller_id="new-gateway")

    results = await pool.reconcile_orphaned_agents()

    runtime.stop_agent.assert_not_awaited()
    assert results[0].action == "skip"
    assert results[0].reason == "running_cleanup_requires_opt_in"


@pytest.mark.asyncio
async def test_reconcile_orphaned_agents_skips_rows_owned_by_current_controller() -> None:
    runtime = AsyncMock()
    runtime.list_agents.return_value = [
        AgentContainerRecord(
            agent_id="keeper:local",
            container_id="ctr-1",
            base_url="http://agent.local",
            status="running",
            owner_id="gateway-1",
        )
    ]
    pool = ContainerAgentPool(runtime=runtime, controller_id="gateway-1")

    results = await pool.reconcile_orphaned_agents(clean_running=True)

    runtime.stop_agent.assert_not_awaited()
    assert results[0].action == "skip"
    assert results[0].reason == "owned_by_current_controller"


@pytest.mark.asyncio
async def test_container_pool_stop_releases_active_agents_and_closes_runtime() -> None:
    runtime = AsyncMock()
    runtime.ensure_agent.return_value = AgentContainerRecord(
        agent_id="keeper:test",
        container_id="ctr-1",
        base_url="http://agent.test",
        status="running",
    )
    runtime.close = AsyncMock()
    client = AsyncMock()
    client.wait_until_ready.return_value = {"status": "ready"}
    pool = ContainerAgentPool(
        runtime=runtime,
        client_factory=lambda base_url: client,
    )

    await pool.get_or_create(_config())
    await pool.stop()

    client.flush_memory.assert_awaited_once()
    runtime.stop_agent.assert_awaited_once_with(agent_id="keeper:test", container_id="ctr-1")
    runtime.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_container_pool_child_agent_lifecycle() -> None:
    runtime = AsyncMock()
    runtime.ensure_agent.side_effect = [
        AgentContainerRecord(
            agent_id="keeper:parent",
            container_id="ctr-parent",
            base_url="http://agent.parent",
            status="running",
        ),
        AgentContainerRecord(
            agent_id="worker:child",
            container_id="ctr-child",
            base_url="http://agent.child",
            status="running",
        ),
    ]
    parent_client = AsyncMock()
    parent_client.wait_until_ready.return_value = {"status": "ready"}
    child_client = AsyncMock()
    child_client.wait_until_ready.return_value = {"status": "ready"}
    child_client.run.side_effect = ["first", "second"]
    pool = ContainerAgentPool(
        runtime=runtime,
        client_factory=lambda base_url: parent_client if "parent" in base_url else child_client,
    )

    await pool.get_or_create(_config("keeper:parent"))
    child = await pool.spawn_child(
        parent_agent_id="keeper:parent",
        config=_config("worker:child", role="worker"),
        initial_input="hello",
    )

    first = await pool.wait_for_result(child.task_id, timeout_seconds=1)
    assert first.last_output == "first"

    await pool.send_input(child.task_id, "again")
    second = await pool.wait_for_result(child.task_id, timeout_seconds=1)
    assert second.last_output == "second"

    rows = await pool.list_child_tasks(parent_agent_id="keeper:parent")
    assert len(rows) == 1
    assert rows[0].child_agent_id == "worker:child"

    await pool.close_child(child.task_id)

    child_client.flush_memory.assert_awaited_once()
    runtime.stop_agent.assert_any_await(agent_id="worker:child", container_id="ctr-child")


@pytest.mark.asyncio
async def test_agent_runtime_client_wait_until_ready_retries_until_runtime_ready() -> None:
    responses = iter(
        [
            httpx.Response(503, json={"status": "starting", "runtime_ready": False}),
            httpx.Response(
                503,
                json={
                    "status": "error",
                    "runtime_ready": False,
                    "readiness_reason": "bootstrap config missing",
                },
            ),
            httpx.Response(200, json={"status": "ready", "runtime_ready": True}),
        ]
    )

    def handler(_: httpx.Request) -> httpx.Response:
        return next(responses)

    transport = httpx.MockTransport(handler)
    client = AgentRuntimeClient(base_url="http://agent.test", transport=transport)

    body = await client.wait_until_ready(timeout_seconds=1.0, interval_seconds=0.01)

    assert body["runtime_ready"] is True


@pytest.mark.asyncio
async def test_agent_runtime_client_wait_until_ready_surfaces_readiness_reason() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            503,
            json={
                "status": "error",
                "runtime_ready": False,
                "readiness_reason": "relay unavailable",
            },
        )

    transport = httpx.MockTransport(handler)
    client = AgentRuntimeClient(base_url="http://agent.test", transport=transport)

    with pytest.raises(RuntimeError, match="relay unavailable"):
        await client.wait_until_ready(timeout_seconds=0.05, interval_seconds=0.01)


@pytest.mark.asyncio
async def test_agent_runtime_client_posts_resume_run_contract() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"reply": "resumed", "resume_status": "resumed"})

    transport = httpx.MockTransport(handler)
    client = AgentRuntimeClient(base_url="http://agent.test", transport=transport, internal_secret="runtime-secret")

    result = await client.resume_run(request=_resume_request(), session_id="sess-1")

    assert result.reply == "resumed"
    assert result.status is RunResumeStatus.RESUMED
    assert len(requests) == 1
    assert requests[0].method == "POST"
    assert requests[0].url.path == "/run"
    assert requests[0].headers["X-Internal-Secret"] == "runtime-secret"
    body = json.loads(requests[0].content)
    assert body["session_id"] == "sess-1"
    assert body["resume_request"]["run_id"] == "run-123"
    assert body["resume_request"]["approval_result"]["status"] == "approved"
