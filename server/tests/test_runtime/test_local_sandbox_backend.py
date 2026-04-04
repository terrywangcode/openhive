"""Tests for the built-in LocalSandboxBackend."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import pytest

from hive.container.dev_task_workspace import DevTaskWorkspaceManager
from hive.sandbox.backends.local import LocalSandboxBackend
from hive.sandbox.service import SandboxCommandService
from hive.sandbox.types import CommandSpec, SandboxProfile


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
