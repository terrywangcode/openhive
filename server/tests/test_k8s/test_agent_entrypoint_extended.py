"""L4 — Extended agent container entrypoint tests.

Tests beyond the basic 3 in test_container/test_agent_entrypoint.py:
- Agent run with delegation payload
- Agent healthz with runtime_ready=true
- Run endpoint returns 503 when no runtime configured
- Flush-memory returns 503 when no runtime configured
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from hive.container.agent_entrypoint import create_app


def _mock_runtime(reply: str = "ok") -> MagicMock:
    runtime = MagicMock()
    runtime.run = AsyncMock(return_value=reply)
    runtime.memory = MagicMock()
    runtime.memory.save_on_release = AsyncMock()
    return runtime


class TestAgentHealthzExtended:
    """Extended healthz tests."""

    def test_healthz_runtime_ready_true_when_agent_injected(self):
        runtime = _mock_runtime()
        runtime.config = MagicMock()
        runtime.config.agent_id = "keeper:test"
        runtime.config.scope = MagicMock(project_id="proj_test")
        client = TestClient(create_app(agent_runtime=runtime))

        response = client.get("/healthz")

        assert response.status_code == 200
        body = response.json()
        assert body["runtime_ready"] is True
        assert body["role"] == "agent"
        assert body["agent_id"] == "keeper:test"
        assert body["project_id"] == "proj_test"
        assert body["readiness_reason"] is None

    def test_healthz_includes_workspace_from_env(self, monkeypatch):
        monkeypatch.setenv("HIVE_WORKSPACE", "/data/config")
        client = TestClient(create_app())

        response = client.get("/healthz")

        assert response.status_code == 200
        assert response.json()["workspace"] == "/data/config"
        assert response.json()["readiness_reason"] == "health_only_baseline"

    def test_healthz_reports_starting_when_runtime_config_present_but_not_initialized(self, monkeypatch):
        monkeypatch.setenv(
            "HIVE_AGENT_CONFIG_JSON",
            (
                '{"agent_id":"keeper:test","role":"keeper","system_prompt":"x",'
                '"scope":{"project_id":"proj_test","agent_id":"keeper:test"},'
                '"memory_config":{"path":"projects/proj_test/MEMORY.md"},'
                '"llm":{"model":"qwen3-max","retry_config":{}},'
                '"tools":[],"skills":[],"delegation":{}}'
            ),
        )
        with patch(
            "hive.container.agent_runtime_bootstrap.build_agent_runtime_from_env",
            return_value=(None, None),
        ):
            client = TestClient(create_app())

        response = client.get("/healthz")

        assert response.status_code == 503
        body = response.json()
        assert body["status"] == "starting"
        assert body["runtime_ready"] is False
        assert body["readiness_reason"] == "agent_runtime_not_initialized"

    def test_healthz_reports_bootstrap_error_metadata(self, monkeypatch):
        monkeypatch.setenv(
            "HIVE_AGENT_CONFIG_JSON",
            (
                '{"agent_id":"keeper:test","role":"keeper","system_prompt":"x",'
                '"scope":{"project_id":"proj_test","agent_id":"keeper:test"},'
                '"memory_config":{"path":"projects/proj_test/MEMORY.md"},'
                '"llm":{"model":"qwen3-max","retry_config":{}},'
                '"tools":[],"skills":[],"delegation":{}}'
            ),
        )
        with patch(
            "hive.container.agent_runtime_bootstrap.build_agent_runtime_from_env",
            side_effect=RuntimeError("relay unavailable"),
        ):
            client = TestClient(create_app())

        response = client.get("/healthz")

        assert response.status_code == 503
        body = response.json()
        assert body["status"] == "error"
        assert body["agent_id"] == "keeper:test"
        assert body["project_id"] == "proj_test"
        assert "relay unavailable" in body["readiness_reason"]


class TestAgentRunExtended:
    """Extended run endpoint tests."""

    def test_run_with_delegation_payload(self, monkeypatch):
        monkeypatch.setenv("HIVE_INTERNAL_SECRET", "runtime-secret")
        runtime = _mock_runtime("delegated result")
        client = TestClient(create_app(agent_runtime=runtime))

        response = client.post(
            "/run",
            headers={"X-Internal-Secret": "runtime-secret"},
            json={
                "input_msg": "hello",
                "sender": "keeper:test",
                "session_id": "sess-1",
                "delegation": {
                    "parent_agent_id": "keeper:test",
                    "parent_run_id": "run-abc",
                    "child_task_id": "task-123",
                    "target_kind": "worker_profile",
                    "target_ref": "general_worker",
                },
            },
        )

        assert response.status_code == 200
        assert response.json()["reply"] == "delegated result"
        # Verify delegation was passed to runtime.run
        call_kwargs = runtime.run.call_args
        delegation = call_kwargs.kwargs.get("delegation")
        assert delegation is not None
        assert delegation.parent_agent_id == "keeper:test"
        assert delegation.child_task_id == "task-123"

    def test_run_returns_503_when_no_runtime(self, monkeypatch):
        monkeypatch.setenv("HIVE_INTERNAL_SECRET", "runtime-secret")
        client = TestClient(create_app())

        response = client.post(
            "/run",
            headers={"X-Internal-Secret": "runtime-secret"},
            json={
                "input_msg": "hello",
            },
        )

        assert response.status_code == 503

    def test_flush_memory_returns_503_when_no_runtime(self, monkeypatch):
        monkeypatch.setenv("HIVE_INTERNAL_SECRET", "runtime-secret")
        client = TestClient(create_app())

        response = client.post("/flush-memory", headers={"X-Internal-Secret": "runtime-secret"})

        assert response.status_code == 503
