"""L6 — Runtime contract conformance tests.

Validates that:
- AgentRuntimeClient speaks the same HTTP contract as agent_entrypoint
- RemoteAgentHandle satisfies the ManagedAgent protocol
- RemoteMemoryHandle calls flush_memory on save_on_release
- AgentContainerRecord fields match healthz response schema
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.run_state import RunResumeRequest, RunResumeStatus
from hive.agent.scope import AgentScope
from hive.container.agent_entrypoint import create_app
from hive.governance.approval_results import ToolApprovalResult, ToolApprovalStatus
from hive.pool.base import AgentResumeRunResult
from hive.pool.container import (
    AgentContainerRecord,
    RemoteAgentHandle,
    RemoteMemoryHandle,
)

AUTH_HEADERS = {"X-Internal-Secret": "runtime-secret"}


def _config(agent_id: str = "keeper:test") -> AgentConfig:
    return AgentConfig(
        agent_id=agent_id,
        role="keeper",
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
            status=ToolApprovalStatus.REJECTED,
            model_visible_message="The operator rejected this tool call.",
        ),
    )


def _resume_payload() -> dict[str, object]:
    return {
        "request": _resume_request().model_dump(mode="json"),
        "session_id": "sess-1",
    }


class TestRemoteAgentHandleProtocol:
    """RemoteAgentHandle satisfies ManagedAgent protocol."""

    def test_has_run_method(self):
        client = AsyncMock()
        handle = RemoteAgentHandle(
            config=_config(),
            container_id="ctr-1",
            client=client,
        )
        assert callable(handle.run)

    def test_has_resume_method(self):
        client = AsyncMock()
        handle = RemoteAgentHandle(
            config=_config(),
            container_id="ctr-1",
            client=client,
        )
        assert callable(handle.resume_from_run_state)

    def test_has_memory_attribute(self):
        client = AsyncMock()
        handle = RemoteAgentHandle(
            config=_config(),
            container_id="ctr-1",
            client=client,
        )
        assert hasattr(handle.memory, "save_on_release")

    def test_has_config_attribute(self):
        client = AsyncMock()
        handle = RemoteAgentHandle(
            config=_config(),
            container_id="ctr-1",
            client=client,
        )
        assert handle.config.agent_id == "keeper:test"

    @pytest.mark.asyncio
    async def test_run_delegates_to_client(self):
        client = AsyncMock()
        client.run.return_value = "reply"
        handle = RemoteAgentHandle(
            config=_config(),
            container_id="ctr-1",
            client=client,
        )

        result = await handle.run("hello", sender="Alice")
        assert result == "reply"
        client.run.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_resume_delegates_to_client(self):
        client = AsyncMock()
        resume_result = AgentResumeRunResult(status=RunResumeStatus.RESUMED, reply="resumed")
        client.resume_run.return_value = resume_result
        handle = RemoteAgentHandle(
            config=_config(),
            container_id="ctr-1",
            client=client,
        )
        request = _resume_request()

        result = await handle.resume_from_run_state(request, session_id="sess-1")

        assert result == resume_result
        client.resume_run.assert_awaited_once_with(request=request, session_id="sess-1", delegation=None)


class TestRemoteMemoryHandle:
    """RemoteMemoryHandle calls flush on save_on_release."""

    @pytest.mark.asyncio
    async def test_save_on_release_calls_flush(self):
        client = AsyncMock()
        memory = RemoteMemoryHandle(client)

        await memory.save_on_release()

        client.flush_memory.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_save_on_release_ignores_recent_messages(self):
        """recent_messages parameter is ignored for remote handles."""
        client = AsyncMock()
        memory = RemoteMemoryHandle(client)

        await memory.save_on_release(recent_messages=[{"role": "user", "content": "hi"}])
        client.flush_memory.assert_awaited_once()


class TestAgentContainerRecordSchema:
    """AgentContainerRecord matches healthz response schema."""

    def test_record_has_required_fields(self):
        record = AgentContainerRecord(
            agent_id="keeper:test",
            container_id="ctr-1",
            base_url="http://agent.test",
            status="running",
        )
        assert record.agent_id == "keeper:test"
        assert record.container_id == "ctr-1"
        assert record.base_url == "http://agent.test"
        assert record.status == "running"
        assert record.owner_id is None  # optional

    def test_record_with_owner_id(self):
        record = AgentContainerRecord(
            agent_id="keeper:test",
            container_id="ctr-1",
            base_url="http://agent.test",
            status="running",
            owner_id="gateway-1",
        )
        assert record.owner_id == "gateway-1"


class TestEntrypointContractParity:
    """Agent entrypoint responses match the schema AgentRuntimeClient expects."""

    def test_healthz_returns_expected_keys(self):
        """healthz response must include status, role, workspace, runtime_ready."""
        runtime = MagicMock()
        runtime.run = AsyncMock(return_value="ok")
        runtime.memory = MagicMock()
        runtime.memory.save_on_release = AsyncMock()
        runtime.config = MagicMock()
        runtime.config.agent_id = "keeper:test"
        runtime.config.scope = MagicMock(project_id="proj_test")
        client = TestClient(create_app(agent_runtime=runtime))

        response = client.get("/healthz")
        body = response.json()

        assert "status" in body
        assert "role" in body
        assert "workspace" in body
        assert "runtime_ready" in body
        assert "agent_id" in body
        assert "project_id" in body
        assert "readiness_reason" in body

    def test_run_response_has_reply_key(self, monkeypatch):
        """POST /run response must have a 'reply' key."""
        monkeypatch.setenv("HIVE_INTERNAL_SECRET", "runtime-secret")
        runtime = MagicMock()
        runtime.run = AsyncMock(return_value="hello")
        runtime.memory = MagicMock()
        runtime.memory.save_on_release = AsyncMock()
        client = TestClient(create_app(agent_runtime=runtime))

        response = client.post("/run", json={"input_msg": "hi"}, headers=AUTH_HEADERS)
        body = response.json()

        assert "reply" in body
        assert isinstance(body["reply"], str)

    def test_resume_run_response_has_reply_key(self, monkeypatch):
        """POST /resume-run response must have a 'reply' key."""
        monkeypatch.setenv("HIVE_INTERNAL_SECRET", "runtime-secret")
        runtime = MagicMock()
        runtime.resume_from_run_state = AsyncMock(
            return_value=AgentResumeRunResult(status=RunResumeStatus.RESUMED, reply="resumed")
        )
        runtime.memory = MagicMock()
        runtime.memory.save_on_release = AsyncMock()
        client = TestClient(create_app(agent_runtime=runtime))

        response = client.post("/resume-run", json=_resume_payload(), headers=AUTH_HEADERS)
        body = response.json()

        assert "reply" in body
        assert body["reply"] == "resumed"
        assert body["resume_status"] == "resumed"

    def test_flush_memory_response_has_status_key(self, monkeypatch):
        """POST /flush-memory response must have a 'status' key."""
        monkeypatch.setenv("HIVE_INTERNAL_SECRET", "runtime-secret")
        runtime = MagicMock()
        runtime.run = AsyncMock(return_value="ok")
        runtime.memory = MagicMock()
        runtime.memory.save_on_release = AsyncMock()
        client = TestClient(create_app(agent_runtime=runtime))

        response = client.post("/flush-memory", headers=AUTH_HEADERS)
        body = response.json()

        assert body["status"] == "ok"
