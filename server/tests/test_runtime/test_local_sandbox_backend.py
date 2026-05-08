"""Tests for the built-in LocalSandboxBackend."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.container.dev_task_workspace import DevTaskWorkspaceManager
from hive.sandbox.backends.local import LocalSandboxBackend
from hive.sandbox.service import SandboxCommandService
from hive.sandbox.types import CommandSpec, SandboxProfile, SandboxRelaySpec


def _run_git(repo: Path, *args: str) -> None:
    completed = subprocess.run(
        ["git", *args],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {completed.stderr}")


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _run_git(repo, "init", "-q")
    _run_git(repo, "config", "user.name", "OpenHive Tests")
    _run_git(repo, "config", "user.email", "openhive-tests@example.com")
    (repo / "tracked.txt").write_text("before\n", encoding="utf-8")
    _run_git(repo, "add", "tracked.txt")
    _run_git(repo, "commit", "-qm", "init")


@pytest.mark.asyncio
async def test_local_sandbox_backend_collects_result_and_artifacts(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
    )

    task = await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_1",
            command=["/bin/sh", "-lc", "printf 'after\\n' > tracked.txt && echo done"],
            cwd=str(repo),
            target_paths=["tracked.txt"],
            timeout_seconds=30,
        ),
    )

    for _ in range(60):
        task = await backend.get_task("task_1")
        if task.status != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("LocalSandboxBackend task never reached a terminal state.")

    assert task.status == "completed"
    assert task.backend == "local"
    assert task.summary == "Command completed successfully."

    result = await backend.get_result("task_1")
    assert result.exit_code == 0
    assert "done" in result.stdout

    artifacts = await backend.list_artifacts("task_1")
    artifact_kinds = {item.kind for item in artifacts}
    assert {"summary", "command_log", "changed_files", "patch"} <= artifact_kinds

    changed_files = next(item for item in artifacts if item.kind == "changed_files")
    assert changed_files.metadata["files"] == ["tracked.txt"]

    patch_artifact = next(item for item in artifacts if item.kind == "patch")
    patch_content = await backend.read_artifact(patch_artifact.artifact_id)
    assert b"tracked.txt" in patch_content
    assert patch_artifact.artifact_id in result.artifact_ids


@pytest.mark.asyncio
async def test_local_sandbox_backend_reports_noop_success_without_reviewable_patch(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_noop",
            command=["/bin/sh", "-lc", "echo done"],
            cwd=str(repo),
            target_paths=["tracked.txt"],
            timeout_seconds=30,
        ),
    )

    for _ in range(60):
        task = await backend.get_task("task_noop")
        if task.status != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("No-op LocalSandboxBackend task never reached a terminal state.")

    assert task.status == "completed"
    artifacts = await backend.list_artifacts("task_noop")
    summary_artifact = next(item for item in artifacts if item.kind == "summary")
    changed_files = next(item for item in artifacts if item.kind == "changed_files")

    assert summary_artifact.summary == "Command completed without generating a reviewable patch."
    assert changed_files.metadata["files"] == []
    assert not any(item.kind == "patch" for item in artifacts)


@pytest.mark.asyncio
async def test_local_sandbox_backend_reports_missing_target_artifact(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_missing_target",
            command=["/bin/sh", "-lc", "echo done"],
            cwd=str(repo),
            target_paths=["presentations/openclaw_research.pptx"],
            timeout_seconds=30,
        ),
    )

    for _ in range(60):
        task = await backend.get_task("task_missing_target")
        if task.status != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("Missing target task never reached a terminal state.")

    artifacts = await backend.list_artifacts("task_missing_target")
    summary_artifact = next(item for item in artifacts if item.kind == "summary")

    assert summary_artifact.summary == (
        "Command completed without generating target artifacts: presentations/openclaw_research.pptx"
    )


@pytest.mark.asyncio
async def test_local_sandbox_backend_reports_reviewable_patch_before_failure(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_reviewable_failure",
            command=["/bin/sh", "-lc", "printf 'after\\n' > tracked.txt && exit 1"],
            cwd=str(repo),
            target_paths=["tracked.txt"],
            timeout_seconds=30,
        ),
    )

    for _ in range(60):
        task = await backend.get_task("task_reviewable_failure")
        if task.status != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("Reviewable failure task never reached a terminal state.")

    assert task.status == "failed"
    artifacts = await backend.list_artifacts("task_reviewable_failure")
    summary_artifact = next(item for item in artifacts if item.kind == "summary")
    changed_files = next(item for item in artifacts if item.kind == "changed_files")

    assert summary_artifact.summary == "Reviewable patch generated, but the command exited with an error."
    assert changed_files.metadata["files"] == ["tracked.txt"]
    assert any(item.kind == "patch" for item in artifacts)


@pytest.mark.asyncio
async def test_local_sandbox_backend_promotes_structured_relay_timeout_summary(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_relay_timeout",
            command=[
                "/bin/sh",
                "-lc",
                (
                    "printf '%s\\n' "
                    "'relay_error_type=timeout' "
                    "'relay_error_summary=LLM relay did not return before the 30.0s request deadline.' "
                    "'relay_retryable=true' >&2; exit 1"
                ),
            ],
            cwd=str(repo),
            target_paths=["tracked.txt"],
            timeout_seconds=30,
        ),
    )

    for _ in range(60):
        task = await backend.get_task("task_relay_timeout")
        if task.status != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("Relay timeout task never reached a terminal state.")

    assert task.status == "failed"
    assert task.summary.startswith("Work Run timed out while waiting for the LLM relay.")
    assert task.error == "LLM relay did not return before the 30.0s request deadline."

    artifacts = await backend.list_artifacts("task_relay_timeout")
    summary_artifact = next(item for item in artifacts if item.kind == "summary")
    assert summary_artifact.summary == task.summary
    assert summary_artifact.metadata["relay_error_type"] == "timeout"
    assert summary_artifact.metadata["relay_retryable"] is True


@pytest.mark.asyncio
async def test_local_sandbox_backend_falls_back_to_target_baseline_diff_without_git_binary(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
        subprocess_runner=MagicMock(side_effect=FileNotFoundError("git")),
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_nogit",
            command=["/bin/sh", "-lc", "printf 'after\\n' > tracked.txt && echo done"],
            cwd=str(repo),
            target_paths=["tracked.txt"],
            timeout_seconds=30,
        ),
    )

    for _ in range(60):
        task = await backend.get_task("task_nogit")
        if task.status != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("Fallback diff task never reached a terminal state.")

    assert task.status == "completed"
    artifacts = await backend.list_artifacts("task_nogit")
    changed_files = next(item for item in artifacts if item.kind == "changed_files")
    assert changed_files.metadata["files"] == ["tracked.txt"]
    patch_artifact = next(item for item in artifacts if item.kind == "patch")
    patch_content = (await backend.read_artifact(patch_artifact.artifact_id)).decode("utf-8")
    assert "diff --git a/tracked.txt b/tracked.txt" in patch_content
    assert "+after" in patch_content


@pytest.mark.asyncio
async def test_local_sandbox_backend_marks_new_binary_target_as_reviewable(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_binary_target",
            command=[
                "/bin/sh",
                "-lc",
                (
                    "python3 - <<'PY'\n"
                    "from pathlib import Path\n"
                    "path = Path('deliverables/launch-review.pptx')\n"
                    "path.parent.mkdir(parents=True, exist_ok=True)\n"
                    "path.write_bytes(b'PK\\x03\\x04\\x00binary-pptx')\n"
                    "print('done')\n"
                    "PY"
                ),
            ],
            cwd=str(repo),
            target_paths=["deliverables/launch-review.pptx"],
            timeout_seconds=30,
        ),
    )

    for _ in range(60):
        task = await backend.get_task("task_binary_target")
        if task.status != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("Binary target task never reached a terminal state.")

    assert task.status == "completed"
    artifacts = await backend.list_artifacts("task_binary_target")
    changed_files = next(item for item in artifacts if item.kind == "changed_files")
    assert changed_files.metadata["files"] == ["deliverables/launch-review.pptx"]
    patch_artifact = next(item for item in artifacts if item.kind == "patch")
    patch_content = (await backend.read_artifact(patch_artifact.artifact_id)).decode("utf-8")
    assert "diff --git a/deliverables/launch-review.pptx b/deliverables/launch-review.pptx" in patch_content
    assert "Binary files /dev/null and b/deliverables/launch-review.pptx differ" in patch_content


@pytest.mark.asyncio
async def test_local_sandbox_backend_ignores_parent_git_worktree_when_task_repo_is_nested(tmp_path: Path):
    outer_repo = tmp_path / "outer"
    _init_repo(outer_repo)
    (outer_repo / "host.txt").write_text("dirty host change\n", encoding="utf-8")

    source_workspace = tmp_path / "source-workspace"
    source_workspace.mkdir(parents=True, exist_ok=True)
    (source_workspace / "tracked.txt").write_text("before\n", encoding="utf-8")

    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=outer_repo / ".runtime" / "sandbox" / "tasks"),
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_nested_repo",
            command=["/bin/sh", "-lc", "printf 'after\\n' > tracked.txt && echo done"],
            cwd=str(source_workspace),
            target_paths=["tracked.txt"],
            timeout_seconds=30,
        ),
    )

    for _ in range(60):
        task = await backend.get_task("task_nested_repo")
        if task.status != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("Nested task repo never reached a terminal state.")

    assert task.status == "completed"
    artifacts = await backend.list_artifacts("task_nested_repo")
    changed_files = next(item for item in artifacts if item.kind == "changed_files")
    assert changed_files.metadata["files"] == ["tracked.txt"]
    patch_artifact = next(item for item in artifacts if item.kind == "patch")
    patch_content = (await backend.read_artifact(patch_artifact.artifact_id)).decode("utf-8")
    assert "tracked.txt" in patch_content
    assert "host.txt" not in patch_content


@pytest.mark.asyncio
async def test_local_sandbox_backend_supports_cancellation(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_2",
            command=["/bin/sh", "-lc", "sleep 5"],
            cwd=str(repo),
            target_paths=["tracked.txt"],
            timeout_seconds=30,
        ),
    )

    await backend.cancel_task("task_2")

    for _ in range(30):
        task = await backend.get_task("task_2")
        if task.status != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("Cancelled LocalSandboxBackend task never reached a terminal state.")

    assert task.status == "cancelled"
    assert task.summary == "Command cancelled."

    result = await backend.get_result("task_2")
    assert result.interrupted is True


@pytest.mark.asyncio
async def test_local_sandbox_backend_recovers_persisted_task_state_after_restart(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    tasks_root = tmp_path / "tasks"
    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tasks_root),
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_3",
            command=["/bin/sh", "-lc", "printf 'after\\n' > tracked.txt && echo recovered"],
            cwd=str(repo),
            target_paths=["tracked.txt"],
            timeout_seconds=30,
        ),
    )

    restarted_backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tasks_root),
    )

    for _ in range(60):
        task = await restarted_backend.get_task("task_3")
        if task.status != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("Restarted LocalSandboxBackend task never reached a terminal state.")

    assert task.status == "completed"
    assert task.run_id == "task_3"

    result = await restarted_backend.get_result("task_3")
    assert result.exit_code == 0
    assert "recovered" in result.stdout


def test_sandbox_service_defaults_to_local_backend() -> None:
    service = SandboxCommandService(session_factory=lambda: None)
    backend = service._backend_for_name("codex")
    assert isinstance(backend, LocalSandboxBackend)


@pytest.mark.asyncio
async def test_local_sandbox_backend_scrubs_parent_secret_env_before_launch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    repo = tmp_path / "repo"
    _init_repo(repo)
    captured_kwargs: dict[str, object] = {}

    async def _create_command(**kwargs):
        captured_kwargs.update(kwargs)
        return SimpleNamespace(
            state="running",
            pid=123,
            exit_code=None,
            duration_ms=0,
            timed_out=False,
            interrupted=False,
            started_at=datetime.now(UTC).replace(tzinfo=None),
            updated_at=datetime.now(UTC).replace(tzinfo=None),
        )

    command_service = SimpleNamespace(
        create_command=AsyncMock(side_effect=_create_command),
    )
    monkeypatch.setenv("OPENAI_API_KEY", "sk-parent-secret")
    monkeypatch.setenv("HIVE_INTERNAL_SECRET", "internal-secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db/service")
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
        command_service=command_service,
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_scrub",
            command=["/bin/sh", "-lc", "echo done"],
            cwd=str(repo),
            target_paths=["tracked.txt"],
            env={"FEISHU_APP_SECRET": "should-not-pass", "TMPDIR": str(tmp_path / "tmp")},
            timeout_seconds=30,
        ),
    )

    env = captured_kwargs["env"]
    assert isinstance(env, dict)
    assert captured_kwargs["inherit_parent_env"] is False
    assert env["PATH"] == str(tmp_path / "bin")
    assert env["TMPDIR"] == str(tmp_path / "tmp")
    assert "OPENAI_API_KEY" not in env
    assert "HIVE_INTERNAL_SECRET" not in env
    assert "DATABASE_URL" not in env
    assert "FEISHU_APP_SECRET" not in env


@pytest.mark.asyncio
async def test_local_sandbox_backend_passes_explicit_secret_env_without_public_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    repo = tmp_path / "repo"
    _init_repo(repo)
    captured_kwargs: dict[str, object] = {}

    async def _create_command(**kwargs):
        captured_kwargs.update(kwargs)
        return SimpleNamespace(
            state="running",
            pid=123,
            exit_code=None,
            duration_ms=0,
            timed_out=False,
            interrupted=False,
            started_at=datetime.now(UTC).replace(tzinfo=None),
            updated_at=datetime.now(UTC).replace(tzinfo=None),
        )

    command_service = SimpleNamespace(
        create_command=AsyncMock(side_effect=_create_command),
    )
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
        command_service=command_service,
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_secret_env",
            command=["/bin/sh", "-lc", "echo done"],
            cwd=str(repo),
            target_paths=["tracked.txt"],
            env={
                "OPENAI_API_KEY": "sk-runtime-secret",
                "FEISHU_APP_SECRET": "should-not-pass",
                "TMPDIR": str(tmp_path / "tmp"),
            },
            secret_env_keys=["OPENAI_API_KEY"],
            timeout_seconds=30,
        ),
    )

    public_env = captured_kwargs["env"]
    secret_env = captured_kwargs["secret_env"]
    assert isinstance(public_env, dict)
    assert isinstance(secret_env, dict)
    assert public_env["PATH"] == str(tmp_path / "bin")
    assert public_env["TMPDIR"] == str(tmp_path / "tmp")
    assert "OPENAI_API_KEY" not in public_env
    assert "FEISHU_APP_SECRET" not in public_env
    assert secret_env == {"OPENAI_API_KEY": "sk-runtime-secret"}


@pytest.mark.asyncio
async def test_local_sandbox_backend_writes_relay_bootstrap_for_relay_command(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    captured_kwargs: dict[str, object] = {}

    async def _create_command(**kwargs):
        captured_kwargs.update(kwargs)
        return SimpleNamespace(
            state="running",
            pid=321,
            exit_code=None,
            duration_ms=0,
            timed_out=False,
            interrupted=False,
            started_at=datetime.now(UTC).replace(tzinfo=None),
            updated_at=datetime.now(UTC).replace(tzinfo=None),
        )

    command_service = SimpleNamespace(
        create_command=AsyncMock(side_effect=_create_command),
    )
    relay_client = MagicMock()
    relay_client.gateway_url = "http://gateway.test"
    relay_client.relay_chat_url = "http://gateway.test/api/internal/llm-relay/chat"
    relay_client.issue_task_token = AsyncMock(
        return_value={
            "token": "sandbox-relay-token",
            "expires_at": "2099-01-01T00:00:00",
        }
    )

    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
        command_service=command_service,
        relay_client=relay_client,
    )

    await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_relay",
            command=["/bin/sh", "-lc", "echo done"],
            cwd=str(repo),
            target_paths=["tracked.txt"],
            timeout_seconds=30,
            relay=SandboxRelaySpec(
                task_id="task_relay",
                project_id="proj_1",
                backend="sandbox-relay",
                allowed_models=["qwen3-max", "gpt-4.1-mini", "qwen3-max"],
                max_requests=17,
                max_input_tokens=1234,
                max_output_tokens=567,
                expires_in_seconds=321,
            ),
        ),
    )

    relay_client.issue_task_token.assert_awaited_once_with(
        {
            "task_id": "task_relay",
            "project_id": "proj_1",
            "backend": "sandbox-relay",
            "allowed_models": ["qwen3-max", "gpt-4.1-mini"],
            "max_requests": 17,
            "max_input_tokens": 1234,
            "max_output_tokens": 567,
            "expires_in_seconds": 321,
        }
    )
    env = captured_kwargs["env"]
    assert isinstance(env, dict)
    assert env["OPENHIVE_SANDBOX_RELAY_BACKEND"] == "sandbox-relay"
    assert env["OPENHIVE_SANDBOX_RELAY_TASK_ID"] == "task_relay"
    bootstrap_path = Path(env["OPENHIVE_SANDBOX_RELAY_BOOTSTRAP"])
    assert bootstrap_path.exists()
    payload = json.loads(bootstrap_path.read_text(encoding="utf-8"))
    assert payload == {
        "gateway_url": "http://gateway.test",
        "relay_chat_url": "http://gateway.test/api/internal/llm-relay/chat",
        "token": "sandbox-relay-token",
        "expires_at": "2099-01-01T00:00:00",
        "task_id": "task_relay",
        "project_id": "proj_1",
        "backend": "sandbox-relay",
        "allowed_models": ["qwen3-max", "gpt-4.1-mini"],
    }


@pytest.mark.asyncio
async def test_local_sandbox_backend_rejects_relay_command_without_relay_client(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks"),
    )

    with pytest.raises(ValueError, match="relay client"):
        await backend.create_task(
            project_id="proj_1",
            profile=SandboxProfile(backend="codex", network_mode="restricted"),
            command=CommandSpec(
                task_id="task_relay_missing_client",
                command=["/bin/sh", "-lc", "echo done"],
                cwd=str(repo),
                target_paths=["tracked.txt"],
                timeout_seconds=30,
                relay=SandboxRelaySpec(
                    task_id="task_relay_missing_client",
                    project_id="proj_1",
                    allowed_models=["qwen3-max"],
                ),
            ),
        )


@pytest.mark.asyncio
async def test_local_sandbox_backend_executes_relay_helper_end_to_end(tmp_path: Path):
    patch_root = tmp_path / "patch"
    patch_root.mkdir()
    capture_path = tmp_path / "captured-request.json"
    response_path = tmp_path / "relay-response.json"
    response_path.write_text(
        json.dumps(
            {
                "text": "relay-backed sandbox reply",
                "tool_calls": [],
                "usage": {"input_tokens": 6, "output_tokens": 8},
                "stop_reason": "stop",
                "raw": {"source": "gateway"},
            },
            ensure_ascii=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    (patch_root / "sitecustomize.py").write_text(
        """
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
        capture_path = Path(os.environ["OPENHIVE_TEST_RELAY_CAPTURE_PATH"])
        response_path = Path(os.environ["OPENHIVE_TEST_RELAY_RESPONSE_PATH"])
        capture_path.write_text(
            __import__("json").dumps(
                {"url": url, "headers": headers or {}, "payload": json},
                ensure_ascii=True,
                indent=2,
            ),
            encoding="utf-8",
        )
        return _FakeResponse(__import__("json").loads(response_path.read_text(encoding="utf-8")))


httpx.AsyncClient = _FakeAsyncClient
""",
        encoding="utf-8",
    )

    tasks_root = tmp_path / "tasks"
    workspace_repo = tasks_root / "task_relay_exec" / "repo"
    relay_client = MagicMock()
    relay_client.gateway_url = "http://gateway.test"
    relay_client.relay_chat_url = "http://gateway.test/api/internal/llm-relay/chat"
    relay_client.issue_task_token = AsyncMock(
        return_value={
            "token": "relay-task-token",
            "expires_at": "2099-01-01T00:00:00",
        }
    )
    backend = LocalSandboxBackend(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tasks_root),
        relay_client=relay_client,
    )

    task = await backend.create_task(
        project_id="proj_1",
        profile=SandboxProfile(backend="codex", network_mode="restricted"),
        command=CommandSpec(
            task_id="task_relay_exec",
            command=[
                sys.executable,
                "-m",
                "hive.sandbox.relay_helper",
                "--model",
                "qwen3-max",
                "--task-file",
                str(workspace_repo.parent / "prompt.txt"),
                "--max-tokens",
                "128",
            ],
            cwd=str(workspace_repo),
            target_paths=[],
            env={
                "PYTHONPATH": os.pathsep.join([str(patch_root), str(Path(__file__).resolve().parents[2])]),
                "OPENHIVE_TEST_RELAY_CAPTURE_PATH": str(capture_path),
                "OPENHIVE_TEST_RELAY_RESPONSE_PATH": str(response_path),
            },
            timeout_seconds=30,
            prompt_text="Explain the release delta.",
            relay=SandboxRelaySpec(
                task_id="task_relay_exec",
                project_id="proj_1",
                backend="sandbox-relay-helper",
                allowed_models=["qwen3-max"],
            ),
        ),
    )

    for _ in range(60):
        task = await backend.get_task("task_relay_exec")
        if task.status != "running":
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("Relay helper task never reached a terminal state.")

    assert task.status == "completed"
    result = await backend.get_result("task_relay_exec")
    assert result.exit_code == 0
    assert "relay-backed sandbox reply" in result.stdout
    captured = json.loads(capture_path.read_text(encoding="utf-8"))
    assert captured["url"] == "http://gateway.test/api/internal/llm-relay/chat"
    assert captured["headers"]["Authorization"] == "Bearer relay-task-token"
    assert captured["payload"] == {
        "model": "qwen3-max",
        "messages": [{"role": "user", "content": "Explain the release delta."}],
        "max_tokens": 128,
        "temperature": 0.3,
        "tools": None,
    }
