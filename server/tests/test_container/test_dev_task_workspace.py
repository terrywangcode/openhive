"""Tests for sandbox dev-task workspace and artifact management."""

from __future__ import annotations

import base64
import json
import tarfile
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path

import pytest

from hive.container.dev_task_backends import BackendArtifact, DevTaskSpec
from hive.container.dev_task_workspace import (
    DevTaskWorkspaceManager,
    WorkspaceApplyBackMode,
    WorkspaceRepoPathClass,
)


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
        recipe_id=None,
        execution_profile_id=None,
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
    assert layout.scratch.exists()
    assert layout.meta_file.exists()


def test_prepare_persists_recipe_metadata(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path)
    layout = manager.prepare(
        DevTaskSpec(
            task_id="task_1",
            project_id="proj_1",
            requested_by="pm_user",
            requested_via_agent_id="keeper:proj_1",
            backend="codex",
            task_type="analysis",
            network_mode="disabled",
            workspace_path=None,
            recipe_id="recipe.tabular_analysis",
            execution_profile_id="profile.tabular_transform",
            target_paths=["workspace/input.csv"],
            prompt="Analyze the workbook.",
            acceptance_criteria=["Preview is readable"],
        )
    )

    meta_text = layout.meta_file.read_text(encoding="utf-8")
    assert '"recipe_id": "recipe.tabular_analysis"' in meta_text
    assert '"execution_profile_id": "profile.tabular_transform"' in meta_text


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
    old_dir = tmp_path / "task_old"
    old_dir.mkdir()
    recent_dir = tmp_path / "task_new"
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


def test_prepare_with_external_workspace_keeps_task_storage_local(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")
    persistent_repo = tmp_path / "persistent" / "repo"

    layout = manager.prepare(_task_spec(workspace_path=str(persistent_repo)))

    assert layout.root == (tmp_path / "tasks" / "task_1").resolve()
    assert layout.repo == persistent_repo.resolve()
    assert layout.artifacts.parent == layout.root
    assert layout.logs.parent == layout.root
    assert layout.scratch.parent == layout.root


def test_resolve_task_layout_uses_persisted_repo_path_for_external_workspace(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")
    persistent_repo = tmp_path / "persistent" / "repo"

    prepared = manager.prepare(_task_spec(workspace_path=str(persistent_repo)))
    resolved = manager.resolve_task_layout("task_1")

    assert prepared.repo == persistent_repo.resolve()
    assert resolved.repo == persistent_repo.resolve()
    assert resolved.artifacts == prepared.artifacts


def test_ensure_patch_path_within_artifacts_rejects_external_patch(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path)
    layout = manager.prepare(_task_spec())
    external_patch = tmp_path / "outside.patch"
    external_patch.write_text("diff --git a/a b/a\n", encoding="utf-8")

    with pytest.raises(ValueError, match="outside the task artifact storage"):
        manager.ensure_patch_path_within_artifacts(layout, str(external_patch))


def test_seed_repo_from_source_copies_external_workspace_and_persists_source_path(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")
    source_repo = tmp_path / "source"
    source_repo.mkdir()
    (source_repo / "tracked.txt").write_text("seeded\n", encoding="utf-8")
    layout = manager.prepare(_task_spec())

    manager.seed_repo_from_source(layout, str(source_repo))

    assert layout.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "seeded\n"
    assert manager.source_workspace_path_for_layout(layout) == str(source_repo.resolve())


def test_seed_repo_from_source_rejects_missing_source_workspace(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")
    layout = manager.prepare(_task_spec())

    with pytest.raises(FileNotFoundError, match="Source workspace path"):
        manager.seed_repo_from_source(layout, str(tmp_path / "missing"))


def test_seed_repo_from_archive_extracts_workspace_snapshot(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")
    source_repo = tmp_path / "source"
    source_repo.mkdir()
    (source_repo / "tracked.txt").write_text("seeded from archive\n", encoding="utf-8")
    archive_buffer = BytesIO()
    with tarfile.open(fileobj=archive_buffer, mode="w:gz") as archive:
        archive.add(source_repo, arcname=".")

    layout = manager.prepare(_task_spec())
    manager.seed_repo_from_archive(layout, base64.b64encode(archive_buffer.getvalue()).decode("ascii"))

    assert layout.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "seeded from archive\n"
    assert manager.source_workspace_path_for_layout(layout) is None
    assert manager.seed_mode_for_layout(layout) == "archive"


def test_seed_repo_from_archive_rejects_workspace_escape(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")
    archive_buffer = BytesIO()
    with tarfile.open(fileobj=archive_buffer, mode="w:gz") as archive:
        payload = b"nope\n"
        info = tarfile.TarInfo(name="../escape.txt")
        info.size = len(payload)
        archive.addfile(info, BytesIO(payload))

    layout = manager.prepare(_task_spec())

    with pytest.raises(ValueError, match="outside the task repo workspace"):
        manager.seed_repo_from_archive(layout, base64.b64encode(archive_buffer.getvalue()).decode("ascii"))


def test_workspace_manifest_describes_task_local_workspace(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")
    layout = manager.prepare(_task_spec())

    manifest = manager.build_workspace_manifest(layout, target_paths=["server/skills/demo"])

    assert manifest.repo_path_class is WorkspaceRepoPathClass.TASK_LOCAL
    assert manifest.apply_back_mode is WorkspaceApplyBackMode.TASK_WORKSPACE
    assert manifest.requested_workspace_path_present is False
    assert manifest.source_workspace_path_present is False
    assert manifest.to_payload()["artifact_manifest_path"] == str(layout.manifest_file)


def test_workspace_manifest_describes_archive_seeded_relay_apply_back(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")
    source_repo = tmp_path / "source"
    source_repo.mkdir()
    (source_repo / "tracked.txt").write_text("seeded from archive\n", encoding="utf-8")
    archive_buffer = BytesIO()
    with tarfile.open(fileobj=archive_buffer, mode="w:gz") as archive:
        archive.add(source_repo, arcname=".")
    requested_workspace = tmp_path / "requested"
    layout = manager.prepare(_task_spec())
    payload = json.loads(layout.meta_file.read_text(encoding="utf-8"))
    payload["requested_workspace_path"] = str(requested_workspace)
    layout.meta_file.write_text(json.dumps(payload), encoding="utf-8")
    manager.seed_repo_from_archive(layout, base64.b64encode(archive_buffer.getvalue()).decode("ascii"))

    manifest = manager.build_workspace_manifest(
        layout,
        target_paths=["server/skills/demo"],
        apply_relay_configured=True,
    )

    assert manifest.repo_path_class is WorkspaceRepoPathClass.ARCHIVE_SEEDED
    assert manifest.apply_back_mode is WorkspaceApplyBackMode.APPLY_RELAY
    assert manifest.requested_workspace_path_present is True
    assert manifest.source_workspace_path_present is False


def test_workspace_manifest_describes_source_workspace_apply_back(tmp_path: Path) -> None:
    manager = DevTaskWorkspaceManager(tasks_root=tmp_path / "tasks")
    source_repo = tmp_path / "source"
    source_repo.mkdir()
    (source_repo / "tracked.txt").write_text("seeded\n", encoding="utf-8")
    layout = manager.prepare(_task_spec())
    manager.seed_repo_from_source(layout, str(source_repo))

    manifest = manager.build_workspace_manifest(layout, target_paths=["server/skills/demo"])

    assert manifest.repo_path_class is WorkspaceRepoPathClass.TASK_LOCAL
    assert manifest.apply_back_mode is WorkspaceApplyBackMode.SOURCE_WORKSPACE
    assert manifest.source_workspace_path_present is True
