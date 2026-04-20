"""Acceptance proofs for relay-backed secret isolation boundaries.

These tests intentionally cover the two isolated execution paths that now rely
on the gateway relay:

- sandbox ``relay_helper`` tasks receive only a short-lived relay bootstrap and
  do not inherit parent credentials
- isolated agent runtime processes proxy model traffic through the gateway
  relay and do not receive vendor/app integration credentials
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from textwrap import dedent
from unittest.mock import patch

import httpx
import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import GetDevTaskStatusTool, StartDevTaskTool
from hive.container.local_agent_runtime import LocalSubprocessAgentRuntime
from tests.sandbox_harness import real_sandbox_harness

_VENDOR_ENV_KEYS = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "QWEN_API_KEY")
_APP_SECRET_ENV_KEYS = ("FEISHU_APP_SECRET", "DASHBOARD_SESSION_SECRET", "TELEGRAM_BOT_TOKEN")
_SANDBOX_ONLY_FORBIDDEN_ENV_KEYS = ("DATABASE_URL", "DB_PASSWORD", "PGPASSWORD")


def _scope(project_id: str = "test_proj") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


def _agent_config(*, role: str = "keeper") -> AgentConfig:
    if role == "scout":
        agent_id = "scout:proj_test:group-1"
        scope = AgentScope(project_id="proj_test", group_id="group-1", agent_id=agent_id)
        memory_path = "projects/proj_test/groups/group-1/MEMORY.md"
    else:
        agent_id = "keeper:test"
        scope = AgentScope(project_id="proj_test", agent_id=agent_id)
        memory_path = "projects/proj_test/MEMORY.md"
    return AgentConfig(
        agent_id=agent_id,
        role=role,
        system_prompt="Reply with the gateway relay result.",
        scope=scope,
        memory_config=MemoryConfig(path=memory_path),
        llm=LLMConfig(model="qwen3-max"),
        tools=[],
    )


def _seed_parent_secrets(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))
    monkeypatch.setenv("HOME", os.environ.get("HOME", str(tmp_path)))
    monkeypatch.setenv("TMPDIR", os.environ.get("TMPDIR", str(tmp_path)))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-parent-should-not-pass")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-parent-should-not-pass")
    monkeypatch.setenv("QWEN_API_KEY", "sk-qwen-parent-should-not-pass")
    monkeypatch.setenv("FEISHU_APP_SECRET", "fs-parent-should-not-pass")
    monkeypatch.setenv("DASHBOARD_SESSION_SECRET", "dashboard-parent-should-not-pass")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "telegram-parent-should-not-pass")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://hive:hive@127.0.0.1:5432/hive")
    monkeypatch.setenv("DB_PASSWORD", "db-parent-should-not-pass")
    monkeypatch.setenv("PGPASSWORD", "pg-parent-should-not-pass")


async def _start_and_wait_for_relay_helper_task(
    *,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, object]:
    scope = _scope()
    start_tool = StartDevTaskTool(scope=scope)
    status_tool = GetDevTaskStatusTool(scope=scope)

    with real_sandbox_harness(tmp_path, coding_backend_mode="relay_helper") as harness:
        transport = httpx.ASGITransport(app=harness.app)
        real_async_client = httpx.AsyncClient

        def _client_factory(*args, **kwargs):
            timeout = kwargs.get("timeout", 10.0)
            return real_async_client(
                transport=transport,
                base_url="http://sandbox.test",
                timeout=timeout,
            )

        monkeypatch.setenv("HIVE_SANDBOX_URL", "http://sandbox.test")
        with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", side_effect=_client_factory):
            start_result = await start_tool.execute(
                requested_by="auto-keeper",
                prompt="Explain the release delta.",
                target_paths=[],
                acceptance_criteria=["Relay helper returns a gateway reply"],
                backend="codex",
                network_mode="disabled",
                workspace_path=str(harness.repo),
            )
            assert "Dev task task_1 is running" in start_result

            final_status = ""
            for _ in range(80):
                final_status = await status_tool.execute(task_id="task_1")
                if " is completed " in final_status or " is failed " in final_status:
                    break
                await asyncio.sleep(0.05)
            else:
                raise AssertionError(f"Relay helper dev task never completed: {final_status}")

        if harness.relay_capture_path is None:
            raise AssertionError("Relay helper harness did not expose a capture path.")
        layout = harness.workspace_manager.resolve_task_layout("task_1")
        return {
            "final_status": final_status,
            "capture_path": harness.relay_capture_path,
            "command_meta_path": layout.logs / "command.meta.json",
        }


@pytest.mark.asyncio
async def test_sandbox_relay_helper_uses_short_lived_relay_bootstrap_without_parent_secrets(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_parent_secrets(monkeypatch, tmp_path)

    payload = await _start_and_wait_for_relay_helper_task(tmp_path=tmp_path, monkeypatch=monkeypatch)
    assert "failed" in str(payload["final_status"])

    captured = json.loads(Path(payload["capture_path"]).read_text(encoding="utf-8"))
    assert captured["url"] == "http://gateway.test/api/internal/llm-relay/chat"
    assert captured["headers"]["Authorization"] == "Bearer relay-task-token"
    assert captured["payload"]["model"] == "qwen3-max"
    assert captured["payload"]["max_tokens"] == 4096
    assert captured["payload"]["temperature"] == 0.3
    assert captured["payload"]["tools"] is None
    assert captured["payload"]["messages"] == [
        {
            "role": "user",
            "content": (
                "You are running non-interactively inside the task workspace.\n"
                "Apply the requested change directly in the workspace and stop once the edit is done.\n"
                "Do not only describe the action.\n"
                "Use shell or patch-editing actions to change files now.\n"
                "Do not stop after planning or explanation.\n"
                "Before finishing, make sure `git diff --name-only` shows a reviewable change.\n"
                "Acceptance criteria:\n"
                "- Relay helper returns a gateway reply\n\n"
                "Requested task:\n"
                "Explain the release delta."
            ),
        }
    ]

    command_meta = json.loads(Path(payload["command_meta_path"]).read_text(encoding="utf-8"))
    assert command_meta["inherit_parent_env"] is False
    command_env = command_meta["env"]
    assert command_env["OPENHIVE_SANDBOX_RELAY_BACKEND"] == "sandbox-relay-helper"
    assert command_env["OPENHIVE_SANDBOX_RELAY_TASK_ID"] == "task_1"
    for key in (*_VENDOR_ENV_KEYS, *_APP_SECRET_ENV_KEYS, *_SANDBOX_ONLY_FORBIDDEN_ENV_KEYS):
        assert key not in command_env

    bootstrap_path = Path(command_env["OPENHIVE_SANDBOX_RELAY_BOOTSTRAP"])
    bootstrap = json.loads(bootstrap_path.read_text(encoding="utf-8"))
    assert bootstrap == {
        "gateway_url": "http://gateway.test",
        "relay_chat_url": "http://gateway.test/api/internal/llm-relay/chat",
        "token": "relay-task-token",
        "expires_at": "2099-01-01T00:00:00",
        "task_id": "task_1",
        "project_id": "test_proj",
        "backend": "sandbox-relay-helper",
        "allowed_models": ["qwen3-max"],
    }
    assert "internal-secret" not in json.dumps(bootstrap)


@pytest.mark.parametrize("role", ["keeper", "scout"])
def test_isolated_agent_runtime_uses_gateway_relay_without_vendor_or_app_secrets(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    role: str,
) -> None:
    _seed_parent_secrets(monkeypatch, tmp_path)
    script = tmp_path / "isolated_runtime_secret_boundary.py"
    vendor_keys = json.dumps(_VENDOR_ENV_KEYS)
    app_secret_keys = json.dumps(_APP_SECRET_ENV_KEYS)
    script.write_text(
        dedent(
            """
            import asyncio
            import json
            import os
            from unittest.mock import patch

            from hive.container.agent_runtime_bootstrap import build_agent_runtime_from_env


            class _FakeGatewayRelayClient:
                def __init__(self):
                    self.issue_task_token_payloads = []
                    self.chat_payloads = []

                async def issue_task_token(self, payload):
                    self.issue_task_token_payloads.append(payload)
                    return {
                        "token": "issued-token",
                        "expires_at": "2099-01-01T00:00:00",
                    }

                async def chat(self, *, token, payload):
                    self.chat_payloads.append({"token": token, "payload": payload})
                    return {
                        "text": "isolated runtime reply",
                        "tool_calls": [],
                        "usage": {"input_tokens": 3, "output_tokens": 4},
                        "stop_reason": "stop",
                        "raw": {"source": "mock-gateway"},
                    }


            async def main() -> None:
                gateway_client = _FakeGatewayRelayClient()
                with (
                    patch("hive.container.agent_runtime_bootstrap.GatewayRelayClient", return_value=gateway_client),
                    patch("hive.agent.llm.create_provider", side_effect=RuntimeError("direct provider forbidden")),
                ):
                    runtime, engine = build_agent_runtime_from_env()
                    reply = await runtime.run("hello from secret boundary")
                    if engine is not None:
                        await engine.dispose()
                payload = {
                    "reply": reply,
                    "issue_task_token_payloads": gateway_client.issue_task_token_payloads,
                    "chat_payloads": gateway_client.chat_payloads,
                    "vendor_env_present": any(os.getenv(key) for key in __VENDOR_KEYS__),
                    "app_secret_env_present": any(os.getenv(key) for key in __APP_SECRET_KEYS__),
                }
                print(json.dumps(payload))


            asyncio.run(main())
            """
        )
        .replace("__VENDOR_KEYS__", vendor_keys)
        .replace("__APP_SECRET_KEYS__", app_secret_keys),
        encoding="utf-8",
    )

    runtime = LocalSubprocessAgentRuntime(
        gateway_url="http://gateway.test",
        internal_secret="internal-secret",
        workspace_root=tmp_path,
        repo_root=Path(__file__).resolve().parents[3],
        python_executable=sys.executable,
    )
    env = runtime._build_env(_agent_config(role=role))
    for key in (*_VENDOR_ENV_KEYS, *_APP_SECRET_ENV_KEYS, "DB_PASSWORD", "PGPASSWORD"):
        assert key not in env

    # DATABASE_URL is orthogonal to relay-based model access and would trigger a
    # real DB connect attempt in this hermetic subprocess probe.
    subprocess_env = dict(env)
    subprocess_env.pop("DATABASE_URL", None)

    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        check=True,
        env=subprocess_env,
    )

    payload = json.loads(result.stdout.strip().splitlines()[-1])
    expected_task_id = "keeper:test" if role == "keeper" else "scout:proj_test:group-1"
    assert payload["reply"] == "isolated runtime reply"
    assert payload["vendor_env_present"] is False
    assert payload["app_secret_env_present"] is False
    assert payload["issue_task_token_payloads"] == [
        {
            "task_id": expected_task_id,
            "project_id": "proj_test",
            "backend": "agent-runtime",
            "allowed_models": ["qwen3-max"],
            "max_requests": 200,
            "max_input_tokens": 400000,
            "max_output_tokens": 100000,
            "expires_in_seconds": 900,
        }
    ]
    assert len(payload["chat_payloads"]) == 1
    chat_payload = payload["chat_payloads"][0]
    assert chat_payload["token"] == "issued-token"
    assert chat_payload["payload"]["model"] == "qwen3-max"
    assert chat_payload["payload"]["max_tokens"] == 4096
    assert chat_payload["payload"]["temperature"] == 0.3
    assert chat_payload["payload"]["tools"] is None
    assert chat_payload["payload"]["messages"][-1] == {
        "role": "user",
        "content": "hello from secret boundary",
    }
