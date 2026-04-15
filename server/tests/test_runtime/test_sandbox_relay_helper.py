"""Tests for the experimental sandbox relay helper."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def test_sandbox_relay_helper_reads_bootstrap_and_calls_gateway(tmp_path: Path) -> None:
    patch_root = tmp_path / "patch"
    patch_root.mkdir()
    capture_path = tmp_path / "captured-request.json"
    response_path = tmp_path / "relay-response.json"
    response_path.write_text(
        json.dumps(
            {
                "text": "relay helper reply",
                "tool_calls": [],
                "usage": {"input_tokens": 5, "output_tokens": 7},
                "stop_reason": "stop",
                "raw": {"source": "test-gateway"},
            },
            ensure_ascii=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    (patch_root / "sitecustomize.py").write_text(
        """
import json
import os
from pathlib import Path

import httpx


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class _FakeAsyncClient:
    def __init__(self, *args, **kwargs):
        del args, kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, url, *, headers=None, json=None):
        capture_path = Path(os.environ[\"OPENHIVE_TEST_RELAY_CAPTURE_PATH\"])
        response_path = Path(os.environ[\"OPENHIVE_TEST_RELAY_RESPONSE_PATH\"])
        capture_path.write_text(
            __import__(\"json\").dumps(
                {\"url\": url, \"headers\": headers or {}, \"payload\": json},
                ensure_ascii=True,
                indent=2,
            ),
            encoding=\"utf-8\",
        )
        return _FakeResponse(__import__(\"json\").loads(response_path.read_text(encoding=\"utf-8\")))


httpx.AsyncClient = _FakeAsyncClient
""",
        encoding="utf-8",
    )
    prompt_path = tmp_path / "prompt.txt"
    prompt_path.write_text("Explain the release delta.", encoding="utf-8")
    bootstrap_path = tmp_path / "relay-bootstrap.json"
    bootstrap_path.write_text(
        json.dumps(
            {
                "gateway_url": "http://gateway.test",
                "relay_chat_url": "http://gateway.test/api/internal/llm-relay/chat",
                "token": "sandbox-token",
                "expires_at": "2099-01-01T00:00:00",
                "task_id": "task_helper",
                "project_id": "proj_1",
                "backend": "sandbox-relay-helper",
                "allowed_models": ["qwen3-max"],
            },
            ensure_ascii=True,
            indent=2,
        ),
        encoding="utf-8",
    )

    env = {
        "PATH": str(Path(sys.executable).parent),
        "HOME": str(tmp_path),
        "TMPDIR": str(tmp_path),
        "OPENHIVE_SANDBOX_RELAY_BOOTSTRAP": str(bootstrap_path),
        "OPENHIVE_TEST_RELAY_CAPTURE_PATH": str(capture_path),
        "OPENHIVE_TEST_RELAY_RESPONSE_PATH": str(response_path),
        "PYTHONPATH": str(patch_root),
    }
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "hive.sandbox.relay_helper",
            "--model",
            "qwen3-max",
            "--task-file",
            str(prompt_path),
            "--max-tokens",
            "128",
        ],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )

    captured = json.loads(capture_path.read_text(encoding="utf-8"))
    assert result.stdout.strip() == "relay helper reply"
    assert captured["url"] == "http://gateway.test/api/internal/llm-relay/chat"
    assert captured["headers"]["Authorization"] == "Bearer sandbox-token"
    assert captured["payload"] == {
        "model": "qwen3-max",
        "messages": [{"role": "user", "content": "Explain the release delta."}],
        "max_tokens": 128,
        "temperature": 0.3,
        "tools": None,
    }
