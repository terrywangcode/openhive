"""Tests for the experimental sandbox relay helper."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from hive.sandbox.relay_helper import _materialize_allowed_file_edits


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


def test_sandbox_relay_helper_reports_timeout_as_structured_error(tmp_path: Path) -> None:
    patch_root = tmp_path / "patch"
    patch_root.mkdir()
    (patch_root / "sitecustomize.py").write_text(
        """
import httpx


class _FakeAsyncClient:
    def __init__(self, *args, **kwargs):
        del args, kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, *args, **kwargs):
        del args, kwargs
        raise httpx.TimeoutException("timed out")


httpx.AsyncClient = _FakeAsyncClient
""",
        encoding="utf-8",
    )
    prompt_path = tmp_path / "prompt.txt"
    prompt_path.write_text("Create a presentation.", encoding="utf-8")
    bootstrap_path = tmp_path / "relay-bootstrap.json"
    bootstrap_path.write_text(
        json.dumps(
            {
                "gateway_url": "http://gateway.test",
                "relay_chat_url": "http://gateway.test/api/internal/llm-relay/chat",
                "token": "sandbox-token",
                "expires_at": "2099-01-01T00:00:00",
                "task_id": "task_timeout",
                "project_id": "proj_1",
                "backend": "sandbox-relay-helper",
                "allowed_models": ["qwen3-max"],
            },
            ensure_ascii=True,
            indent=2,
        ),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "hive.sandbox.relay_helper",
            "--model",
            "qwen3-max",
            "--task-file",
            str(prompt_path),
            "--timeout-seconds",
            "12",
        ],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=False,
        env={
            "PATH": str(Path(sys.executable).parent),
            "HOME": str(tmp_path),
            "TMPDIR": str(tmp_path),
            "OPENHIVE_SANDBOX_RELAY_BOOTSTRAP": str(bootstrap_path),
            "PYTHONPATH": str(patch_root),
        },
    )

    assert result.returncode == 1
    assert "relay_error_type=timeout" in result.stderr
    assert "relay_error_summary=LLM relay did not return before the 12.0s request deadline." in result.stderr
    assert "relay_retryable=true" in result.stderr


def test_sandbox_relay_helper_materializes_allowed_heredoc_target(tmp_path: Path) -> None:
    response_text = """```bash
cat > business_ops_work_run_proof.md << 'EOF'
# Business Operations Work Run Proof

This is a local sandbox Work Run artifact proof.
Generated for internal validation only.
No external services were contacted during creation.
EOF
```"""

    changed = _materialize_allowed_file_edits(
        response_text,
        cwd=tmp_path,
        target_paths=["business_ops_work_run_proof.md"],
    )

    assert changed == [tmp_path / "business_ops_work_run_proof.md"]
    assert (tmp_path / "business_ops_work_run_proof.md").read_text(encoding="utf-8") == (
        "# Business Operations Work Run Proof\n\n"
        "This is a local sandbox Work Run artifact proof.\n"
        "Generated for internal validation only.\n"
        "No external services were contacted during creation.\n"
    )


def test_sandbox_relay_helper_ignores_unallowed_heredoc_target(tmp_path: Path) -> None:
    response_text = """```bash
cat > ../outside.md << 'EOF'
do not write
EOF
```"""

    changed = _materialize_allowed_file_edits(
        response_text,
        cwd=tmp_path,
        target_paths=["business_ops_work_run_proof.md"],
    )

    assert changed == []
    assert not (tmp_path.parent / "outside.md").exists()
