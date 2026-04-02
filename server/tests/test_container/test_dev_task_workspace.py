"""Tests for sandbox dev-task workspace and artifact management."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from hive.container.dev_task_backends import BackendArtifact, DevTaskSpec
from hive.container.dev_task_workspace import DevTaskWorkspaceManager


def _task_spec(task_id: str = "task_1", workspace_path: str | None = None) -> DevTaskSpec:
    return DevTaskSpec(
        task_id=task_id,
        project_id="proj_1",
        requested_by="pm_user",
        requested_via_agent_id="keeper:proj_1",
        backend="codex",
        task_type="modify_skill",
        network_mode="disabled",
        workspace_path=workspace_path,
        target_paths=["server/skills/demo"],
        prompt="Update the skill.",
        acceptance_criteria=["Tests pass"],
    )


def test_prepare_creates_workspace_layout(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path)

    layout = manager.prepare(_task_spec())

    assert layout.root == tmp_path / "task_1"
    assert layout.repo.exists()
    assert layout.artifacts.exists()
    assert layout.logs.exists()
    assert layout.meta_file.exists()


def test_ensure_paths_within_repo_rejects_escape(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path)
    layout = manager.prepare(_task_spec())

    with pytest.raises(ValueError, match="outside the task repo workspace"):
        manager.ensure_paths_within_repo(layout, ["../outside.txt"])


def test_write_manifest_persists_artifact_index(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path)
    layout = manager.prepare(_task_spec())
    artifacts = [
        BackendArtifact(
            task_id="task_1",
            kind="summary",
            path=str(layout.artifacts / "summary.txt"),
            summary="Done",
            metadata={"backend": "codex"},
        )
    ]

    manager.write_manifest(layout, artifacts)

    content = layout.manifest_file.read_text(encoding="utf-8")
    assert "summary" in content
    assert "codex" in content


def test_cleanup_expired_removes_old_task_dirs(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path, retention_hours=1)
    old_dir = (tmp_path / "task_old")
    old_dir.mkdir()
    recent_dir = (tmp_path / "task_new")
    recent_dir.mkdir()

    old_time = (datetime.now(UTC) - timedelta(hours=2)).timestamp()
    recent_time = datetime.now(UTC).timestamp()
    old_dir.touch()
    recent_dir.touch()
    import os
    os.utime(old_dir, (old_time, old_time))
    os.utime(recent_dir, (recent_time, recent_time))

    removed = manager.cleanup_expired(now=datetime.now(UTC).replace(tzinfo=None))

    assert old_dir in removed
    assert not old_dir.exists()
    assert recent_dir.exists()
