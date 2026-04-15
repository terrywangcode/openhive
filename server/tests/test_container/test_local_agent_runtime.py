"""Tests for the local separated-process agent runtime backend."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import deque
from pathlib import Path
from textwrap import dedent
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.scope import AgentScope
from hive.container.agent_runtime_bootstrap import encode_agent_config
from hive.container.local_agent_runtime import LocalSubprocessAgentRuntime


def _config(*, role: str = "keeper") -> AgentConfig:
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


@pytest.mark.asyncio
async def test_local_subprocess_runtime_builds_agent_env_and_returns_record(tmp_path: Path) -> None:
    process = MagicMock(spec=subprocess.Popen)
    process.pid = 43210
    process.poll.return_value = None
    runtime = LocalSubprocessAgentRuntime(
        gateway_url="http://gateway.test",
        internal_secret="internal-secret",
        workspace_root=tmp_path,
        repo_root=Path(__file__).resolve().parents[3],
        python_executable=sys.executable,
        base_env={
            "PATH": os.environ.get("PATH", ""),
            "OPENAI_API_KEY": "sk-parent-should-be-scrubbed",
            "FEISHU_APP_SECRET": "fs-parent-should-be-scrubbed",
        },
    )

    with (
        patch("hive.container.local_agent_runtime.subprocess.Popen", return_value=process) as popen,
        patch("hive.container.local_agent_runtime._find_free_port", return_value=18090),
        patch.object(runtime, "_wait_until_ready", new=AsyncMock()) as wait_until_ready,
    ):
        record = await runtime.ensure_agent(_config())

    assert record.agent_id == "keeper:test"
    assert record.container_id == "proc-43210"
    assert record.owner_id == "gateway"
    popen_env = popen.call_args.kwargs["env"]
    assert popen_env["HIVE_GATEWAY_URL"] == "http://gateway.test"
    assert popen_env["HIVE_INTERNAL_SECRET"] == "internal-secret"
    assert popen_env["HIVE_WORKSPACE"] == str(tmp_path)
    assert json.loads(popen_env["HIVE_AGENT_CONFIG_JSON"])["agent_id"] == "keeper:test"
    assert "OPENAI_API_KEY" not in popen_env
    assert "FEISHU_APP_SECRET" not in popen_env
    wait_until_ready.assert_awaited_once_with(record.base_url)


@pytest.mark.asyncio
async def test_local_subprocess_runtime_close_stops_running_processes(tmp_path: Path) -> None:
    process = MagicMock(spec=subprocess.Popen)
    process.pid = 43210
    process.poll.side_effect = [None, 0]
    process.wait.return_value = 0
    runtime = LocalSubprocessAgentRuntime(
        gateway_url="http://gateway.test",
        internal_secret="internal-secret",
        workspace_root=tmp_path,
        repo_root=Path(__file__).resolve().parents[3],
        python_executable=sys.executable,
        base_env={"PATH": os.environ.get("PATH", "")},
    )

    with (
        patch("hive.container.local_agent_runtime.subprocess.Popen", return_value=process),
        patch("hive.container.local_agent_runtime._find_free_port", return_value=18091),
        patch.object(runtime, "_wait_until_ready", new=AsyncMock()),
    ):
        record = await runtime.ensure_agent(_config())

    await runtime.close()

    process.terminate.assert_called_once()
    assert record.container_id == "proc-43210"


def test_local_subprocess_runtime_scrubs_sensitive_parent_env_by_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-parent-should-not-pass")
    monkeypatch.setenv("FEISHU_APP_SECRET", "fs-parent-should-not-pass")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://hive:hive@127.0.0.1:5432/hive")

    runtime = LocalSubprocessAgentRuntime(
        gateway_url="http://gateway.test",
        internal_secret="internal-secret",
        workspace_root=tmp_path,
        repo_root=Path(__file__).resolve().parents[3],
        python_executable=sys.executable,
    )

    env = runtime._build_env(_config())

    assert env["DATABASE_URL"] == "postgresql+asyncpg://hive:hive@127.0.0.1:5432/hive"
    assert "OPENAI_API_KEY" not in env
    assert "FEISHU_APP_SECRET" not in env


@pytest.mark.parametrize("role", ["keeper", "scout"])
def test_isolated_agent_runtime_smoke_runs_in_subprocess_without_vendor_env(
    tmp_path: Path,
    role: str,
) -> None:
    script = tmp_path / "isolated_runtime_smoke.py"
    script.write_text(
        dedent(
            """
            import asyncio
            import json
            import os
            from unittest.mock import AsyncMock, patch

            from hive.container.agent_runtime_bootstrap import build_agent_runtime_from_env


            async def main() -> None:
                gateway_client = AsyncMock()
                gateway_client.issue_task_token.return_value = {
                    "token": "issued-token",
                    "task_id": "keeper:test",
                    "project_id": "proj_test",
                    "backend": "agent-runtime",
                    "allowed_models": ["qwen3-max"],
                    "max_requests": 200,
                    "max_input_tokens": 400000,
                    "max_output_tokens": 100000,
                    "expires_at": "2099-01-01T00:00:00",
                }
                gateway_client.chat.return_value = {
                    "text": "isolated runtime reply",
                    "tool_calls": [],
                    "usage": {"input_tokens": 3, "output_tokens": 4},
                    "stop_reason": "stop",
                    "raw": {"source": "mock-gateway"},
                }
                with (
                    patch("hive.container.agent_runtime_bootstrap.GatewayRelayClient", return_value=gateway_client),
                    patch("hive.agent.llm.create_provider", side_effect=RuntimeError("direct provider forbidden")),
                ):
                    runtime, engine = build_agent_runtime_from_env()
                    reply = await runtime.run("hello from smoke")
                    if engine is not None:
                        await engine.dispose()
                payload = {
                    "reply": reply,
                    "issue_task_token_calls": gateway_client.issue_task_token.await_count,
                    "chat_calls": gateway_client.chat.await_count,
                    "vendor_env_present": any(
                        os.getenv(key)
                        for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "QWEN_API_KEY")
                    ),
                    "sensitive_env_present": any(
                        os.getenv(key)
                        for key in ("FEISHU_APP_SECRET", "DASHBOARD_SESSION_SECRET", "TELEGRAM_BOT_TOKEN")
                    ),
                }
                print(json.dumps(payload))


            asyncio.run(main())
            """
        ),
        encoding="utf-8",
    )

    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", ""),
        "TMPDIR": os.environ.get("TMPDIR", "/tmp"),
    }
    env["HIVE_AGENT_CONFIG_JSON"] = encode_agent_config(_config(role=role))
    env["HIVE_WORKSPACE"] = str(tmp_path)
    env["HIVE_GATEWAY_URL"] = "http://gateway.test"
    env["HIVE_INTERNAL_SECRET"] = "internal-secret"
    env["HIVE_DEPLOYMENT_BACKEND"] = "none"
    env["PYTHONPATH"] = os.pathsep.join(
        [
            str(Path(__file__).resolve().parents[3]),
            str(Path(__file__).resolve().parents[3] / "server"),
            env.get("PYTHONPATH", ""),
        ]
    ).strip(os.pathsep)

    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )

    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["reply"] == "isolated runtime reply"
    assert payload["issue_task_token_calls"] == 1
    assert payload["chat_calls"] == 1
    assert payload["vendor_env_present"] is False
    assert payload["sensitive_env_present"] is False


class _FakeAsyncClient:
    def __init__(self, responses: list[httpx.Response]) -> None:
        self._responses = deque(responses)

    async def __aenter__(self) -> _FakeAsyncClient:
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None

    async def get(self, _url: str) -> httpx.Response:
        if not self._responses:
            raise AssertionError("No fake responses left for readiness check.")
        return self._responses.popleft()


@pytest.mark.asyncio
async def test_wait_until_ready_surfaces_structured_readiness_reason(tmp_path: Path) -> None:
    runtime = LocalSubprocessAgentRuntime(
        gateway_url="http://gateway.test",
        internal_secret="internal-secret",
        workspace_root=tmp_path,
        repo_root=Path(__file__).resolve().parents[3],
        python_executable=sys.executable,
        base_env={"PATH": os.environ.get("PATH", "")},
        timeout_seconds=0.05,
    )
    fake_client = _FakeAsyncClient(
        [
            httpx.Response(
                503,
                json={
                    "status": "error",
                    "runtime_ready": False,
                    "readiness_reason": "gateway relay unavailable",
                },
            )
        ]
    )

    with patch("hive.container.local_agent_runtime.httpx.AsyncClient", return_value=fake_client):
        with pytest.raises(RuntimeError, match="gateway relay unavailable"):
            await runtime._wait_until_ready("http://agent.test")


@pytest.mark.asyncio
async def test_wait_until_ready_accepts_ready_payload_after_retry(tmp_path: Path) -> None:
    runtime = LocalSubprocessAgentRuntime(
        gateway_url="http://gateway.test",
        internal_secret="internal-secret",
        workspace_root=tmp_path,
        repo_root=Path(__file__).resolve().parents[3],
        python_executable=sys.executable,
        base_env={"PATH": os.environ.get("PATH", "")},
        timeout_seconds=0.5,
    )
    fake_client = _FakeAsyncClient(
        [
            httpx.Response(503, json={"status": "starting", "runtime_ready": False}),
            httpx.Response(200, json={"status": "ready", "runtime_ready": True}),
        ]
    )

    with patch("hive.container.local_agent_runtime.httpx.AsyncClient", return_value=fake_client):
        await runtime._wait_until_ready("http://agent.test")
