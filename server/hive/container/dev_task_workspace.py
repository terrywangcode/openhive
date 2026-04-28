"""Workspace and artifact management for sandbox dev tasks."""

from __future__ import annotations

import base64
import json
import shutil
import tarfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from hive.container.dev_task_backends import DevTaskSpec


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _optional_string_attr(obj: object, name: str) -> str | None:
    value = getattr(obj, name, None)
    if isinstance(value, str) and value:
        return value
    return None


@dataclass(frozen=True)
class DevTaskWorkspaceLayout:
    """Resolved filesystem layout for one task-local sandbox workspace."""

    task_id: str
    root: Path
    repo: Path
    artifacts: Path
    logs: Path
    scratch: Path
    meta_file: Path
    prompt_file: Path
    manifest_file: Path
    command_stdout_file: Path
    command_stderr_file: Path
    command_result_file: Path
    command_pid_file: Path
    command_cancel_file: Path
    command_timeout_file: Path
    source_workspace_path: str | None = None
    requested_workspace_path: str | None = None


class WorkspaceRepoPathClass(StrEnum):
    TASK_LOCAL = "task_local"
    EXTERNAL_LOCAL = "external_local"
    ARCHIVE_SEEDED = "archive_seeded"


class WorkspaceApplyBackMode(StrEnum):
    TASK_WORKSPACE = "task_workspace"
    SOURCE_WORKSPACE = "source_workspace"
    REQUESTED_WORKSPACE = "requested_workspace"
    APPLY_RELAY = "apply_relay"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class WorkspaceManifest:
    """Bounded resume/audit manifest for one dev-task workspace."""

    task_id: str
    repo_path_class: WorkspaceRepoPathClass
    apply_back_mode: WorkspaceApplyBackMode
    task_root: str
    repo_path: str
    artifact_manifest_path: str
    target_paths: tuple[str, ...]
    requested_workspace_path_present: bool
    source_workspace_path_present: bool
    apply_relay_configured: bool

    def to_payload(self) -> dict[str, object]:
        return {
            "task_id": self.task_id,
            "repo_path_class": self.repo_path_class.value,
            "apply_back_mode": self.apply_back_mode.value,
            "task_root": self.task_root,
            "repo_path": self.repo_path,
            "artifact_manifest_path": self.artifact_manifest_path,
            "target_paths": list(self.target_paths),
            "requested_workspace_path_present": self.requested_workspace_path_present,
            "source_workspace_path_present": self.source_workspace_path_present,
            "apply_relay_configured": self.apply_relay_configured,
        }


class DevTaskWorkspaceManager:
    """Create, validate, collect, and clean task-local filesystem state."""

    def __init__(self, *, tasks_root: Path | None = None, retention_hours: int = 24) -> None:
        self._tasks_root = (tasks_root or Path("/sandbox/tasks")).resolve()
        self._retention = timedelta(hours=retention_hours)

    def prepare(self, task_spec: DevTaskSpec) -> DevTaskWorkspaceLayout:
        layout = self.resolve_layout(task_spec)
        layout.repo.mkdir(parents=True, exist_ok=True)
        layout.artifacts.mkdir(parents=True, exist_ok=True)
        layout.logs.mkdir(parents=True, exist_ok=True)
        layout.scratch.mkdir(parents=True, exist_ok=True)
        layout.prompt_file.write_text(task_spec.prompt, encoding="utf-8")
        layout.meta_file.write_text(
            json.dumps(
                {
                    "task_id": task_spec.task_id,
                    "project_id": task_spec.project_id,
                    "backend": task_spec.backend,
                    "task_type": task_spec.task_type,
                    "network_mode": task_spec.network_mode,
                    "recipe_id": task_spec.recipe_id,
                    "execution_profile_id": task_spec.execution_profile_id,
                    "workspace_root": str(layout.root),
                    "repo_path": str(layout.repo),
                    "scratch_path": str(layout.scratch),
                    "artifact_root": str(layout.artifacts),
                    "log_root": str(layout.logs),
                    "target_paths": task_spec.target_paths,
                    "acceptance_criteria": task_spec.acceptance_criteria,
                    "requested_workspace_path": _optional_string_attr(task_spec, "requested_workspace_path"),
                    "prepared_at": _utc_now().isoformat(),
                },
                ensure_ascii=True,
                indent=2,
            ),
            encoding="utf-8",
        )
        if not layout.manifest_file.exists():
            layout.manifest_file.write_text("[]\n", encoding="utf-8")
        return layout

    def resolve_layout(self, task_spec: DevTaskSpec) -> DevTaskWorkspaceLayout:
        root = (self._tasks_root / task_spec.task_id).resolve()
        if task_spec.workspace_path:
            repo = Path(task_spec.workspace_path).resolve()
        else:
            repo = (root / "repo").resolve()
        return DevTaskWorkspaceLayout(
            task_id=task_spec.task_id,
            root=root,
            repo=repo,
            artifacts=(root / "artifacts").resolve(),
            logs=(root / "logs").resolve(),
            scratch=(root / "scratch").resolve(),
            meta_file=(root / "meta.json").resolve(),
            prompt_file=(root / "prompt.txt").resolve(),
            manifest_file=(root / "artifacts" / "manifest.json").resolve(),
            command_stdout_file=(root / "logs" / "command.stdout.log").resolve(),
            command_stderr_file=(root / "logs" / "command.stderr.log").resolve(),
            command_result_file=(root / "logs" / "command.result.json").resolve(),
            command_pid_file=(root / "logs" / "command.pid").resolve(),
            command_cancel_file=(root / "logs" / "command.cancelled").resolve(),
            command_timeout_file=(root / "logs" / "command.timeout").resolve(),
            source_workspace_path=_optional_string_attr(task_spec, "source_workspace_path"),
            requested_workspace_path=_optional_string_attr(task_spec, "requested_workspace_path"),
        )

    def resolve_task_layout(self, task_id: str) -> DevTaskWorkspaceLayout:
        @dataclass(frozen=True)
        class _TaskLayoutSpec:
            task_id: str
            project_id: str
            requested_by: str
            requested_via_agent_id: str
            backend: str
            task_type: str
            network_mode: str
            workspace_path: str | None
            recipe_id: str | None
            execution_profile_id: str | None
            target_paths: list[str]
            prompt: str
            acceptance_criteria: list[str]
            source_workspace_path: str | None = None
            requested_workspace_path: str | None = None

        root = self._tasks_root / task_id
        meta_file = root / "meta.json"
        repo_path = root / "repo"
        if meta_file.exists():
            try:
                payload = json.loads(meta_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                payload = {}
            stored_repo_path = payload.get("repo_path")
            if isinstance(stored_repo_path, str) and stored_repo_path:
                repo_path = Path(stored_repo_path)
        return self.resolve_layout(
            cast(
                "DevTaskSpec",
                _TaskLayoutSpec(
                    task_id=task_id,
                    project_id="unknown",
                    requested_by="sandbox-runtime",
                    requested_via_agent_id="sandbox-runtime",
                    backend="local",
                    task_type="command",
                    network_mode="disabled",
                    workspace_path=str(repo_path),
                    recipe_id=None,
                    execution_profile_id=None,
                    target_paths=[],
                    prompt="",
                    acceptance_criteria=[],
                    requested_workspace_path=None,
                ),
            )
        )

    def ensure_paths_within_repo(self, layout: DevTaskWorkspaceLayout, paths: list[str]) -> None:
        for item in paths:
            resolved = (layout.repo / item).resolve()
            if resolved != layout.repo and layout.repo not in resolved.parents:
                raise ValueError(f"Target path {item!r} resolves outside the task repo workspace.")

    def ensure_patch_path_within_artifacts(self, layout: DevTaskWorkspaceLayout, patch_path: str) -> Path:
        resolved = Path(patch_path).resolve()
        if resolved != layout.artifacts and layout.artifacts not in resolved.parents:
            raise ValueError(f"Patch path {patch_path!r} resolves outside the task artifact storage.")
        return resolved

    def ensure_workspace_is_not_task_storage(self, layout: DevTaskWorkspaceLayout) -> None:
        task_storage_roots = {layout.root, layout.artifacts, layout.logs, layout.scratch}
        if layout.repo in task_storage_roots:
            raise ValueError("Task workspace repo path must not alias task-local storage roots.")
        if any(root in layout.repo.parents for root in (layout.artifacts, layout.logs, layout.scratch)):
            raise ValueError("Task workspace repo path must not live under artifact, log, or scratch storage.")

    def seed_repo_from_source(self, layout: DevTaskWorkspaceLayout, source_workspace_path: str | None) -> None:
        payload = {}
        if layout.meta_file.exists():
            try:
                payload = json.loads(layout.meta_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                payload = {}

        normalized_source = None
        if source_workspace_path:
            resolved_source = Path(source_workspace_path).resolve()
            normalized_source = str(resolved_source)
            if resolved_source != layout.repo:
                if not resolved_source.exists():
                    raise FileNotFoundError(f"Source workspace path {source_workspace_path!r} does not exist.")
                if any(layout.repo.iterdir()):
                    shutil.rmtree(layout.repo)
                    layout.repo.mkdir(parents=True, exist_ok=True)
                shutil.copytree(resolved_source, layout.repo, dirs_exist_ok=True)

        payload["source_workspace_path"] = normalized_source
        payload["seed_mode"] = "source" if normalized_source else "task_local"
        layout.meta_file.write_text(
            json.dumps(payload, ensure_ascii=True, indent=2),
            encoding="utf-8",
        )

    def seed_repo_from_archive(self, layout: DevTaskWorkspaceLayout, workspace_archive_b64: str) -> None:
        payload = {}
        if layout.meta_file.exists():
            try:
                payload = json.loads(layout.meta_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                payload = {}

        try:
            raw_archive = base64.b64decode(workspace_archive_b64, validate=True)
        except ValueError as exc:
            raise ValueError("Workspace archive payload is not valid base64.") from exc

        if any(layout.repo.iterdir()):
            shutil.rmtree(layout.repo)
            layout.repo.mkdir(parents=True, exist_ok=True)

        try:
            with tarfile.open(fileobj=BytesIO(raw_archive), mode="r:gz") as archive:
                members = archive.getmembers()
                for member in members:
                    if member.issym() or member.islnk():
                        raise ValueError("Workspace archive must not contain symbolic links.")
                    resolved_target = (layout.repo / member.name).resolve()
                    if resolved_target != layout.repo and layout.repo not in resolved_target.parents:
                        raise ValueError("Workspace archive contains a path outside the task repo workspace.")
                archive.extractall(layout.repo, filter="data")
        except tarfile.TarError as exc:
            raise ValueError("Workspace archive payload is not a valid tar.gz archive.") from exc

        payload["source_workspace_path"] = None
        payload["seed_mode"] = "archive"
        layout.meta_file.write_text(
            json.dumps(payload, ensure_ascii=True, indent=2),
            encoding="utf-8",
        )

    def source_workspace_path_for_layout(self, layout: DevTaskWorkspaceLayout) -> str | None:
        if not layout.meta_file.exists():
            return layout.source_workspace_path
        try:
            payload = json.loads(layout.meta_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return layout.source_workspace_path
        raw_path = payload.get("source_workspace_path")
        if isinstance(raw_path, str) and raw_path:
            return raw_path
        return layout.source_workspace_path

    def requested_workspace_path_for_layout(self, layout: DevTaskWorkspaceLayout) -> str | None:
        if not layout.meta_file.exists():
            return layout.requested_workspace_path
        try:
            payload = json.loads(layout.meta_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return layout.requested_workspace_path
        raw_path = payload.get("requested_workspace_path")
        if isinstance(raw_path, str) and raw_path:
            return raw_path
        return layout.requested_workspace_path

    def write_manifest(self, layout: DevTaskWorkspaceLayout, artifacts: list[Any]) -> None:
        payload = [
            {
                "task_id": item.task_id,
                "kind": item.kind,
                "path": item.path,
                "summary": item.summary,
                "metadata": item.metadata,
            }
            for item in artifacts
        ]
        layout.manifest_file.parent.mkdir(parents=True, exist_ok=True)
        layout.manifest_file.write_text(
            json.dumps(payload, ensure_ascii=True, indent=2),
            encoding="utf-8",
        )

    def build_workspace_manifest(
        self,
        layout: DevTaskWorkspaceLayout,
        *,
        target_paths: list[str],
        apply_relay_configured: bool = False,
    ) -> WorkspaceManifest:
        """Build a bounded manifest pointer for resumable workspace governance."""
        source_workspace_path = self.source_workspace_path_for_layout(layout)
        requested_workspace_path = self.requested_workspace_path_for_layout(layout)
        repo_path_class = _repo_path_class(
            layout,
            seed_mode=self.seed_mode_for_layout(layout),
        )
        return WorkspaceManifest(
            task_id=layout.task_id,
            repo_path_class=repo_path_class,
            apply_back_mode=_apply_back_mode(
                layout,
                repo_path_class=repo_path_class,
                source_workspace_path=source_workspace_path,
                requested_workspace_path=requested_workspace_path,
                apply_relay_configured=apply_relay_configured,
            ),
            task_root=str(layout.root),
            repo_path=str(layout.repo),
            artifact_manifest_path=str(layout.manifest_file),
            target_paths=tuple(target_paths),
            requested_workspace_path_present=bool(requested_workspace_path),
            source_workspace_path_present=bool(source_workspace_path),
            apply_relay_configured=apply_relay_configured,
        )

    def cleanup_expired(self, *, now: datetime | None = None) -> list[Path]:
        cutoff = now or _utc_now()
        removed: list[Path] = []
        if not self._tasks_root.exists():
            return removed
        for child in self._tasks_root.iterdir():
            if not child.is_dir():
                continue
            age = cutoff - datetime.fromtimestamp(child.stat().st_mtime, tz=UTC).replace(tzinfo=None)
            if age >= self._retention:
                shutil.rmtree(child, ignore_errors=True)
                removed.append(child)
        return removed

    def seed_mode_for_layout(self, layout: DevTaskWorkspaceLayout) -> str:
        if not layout.meta_file.exists():
            return "task_local"
        try:
            payload = json.loads(layout.meta_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return "task_local"
        raw_mode = payload.get("seed_mode")
        return raw_mode if isinstance(raw_mode, str) and raw_mode else "task_local"


def _repo_path_class(
    layout: DevTaskWorkspaceLayout,
    *,
    seed_mode: str,
) -> WorkspaceRepoPathClass:
    if seed_mode == "archive":
        return WorkspaceRepoPathClass.ARCHIVE_SEEDED
    if layout.repo == (layout.root / "repo").resolve():
        return WorkspaceRepoPathClass.TASK_LOCAL
    return WorkspaceRepoPathClass.EXTERNAL_LOCAL


def _apply_back_mode(
    layout: DevTaskWorkspaceLayout,
    *,
    repo_path_class: WorkspaceRepoPathClass,
    source_workspace_path: str | None,
    requested_workspace_path: str | None,
    apply_relay_configured: bool,
) -> WorkspaceApplyBackMode:
    if requested_workspace_path and Path(requested_workspace_path).resolve() == layout.repo:
        return WorkspaceApplyBackMode.REQUESTED_WORKSPACE
    if source_workspace_path:
        return WorkspaceApplyBackMode.SOURCE_WORKSPACE
    if requested_workspace_path and apply_relay_configured:
        return WorkspaceApplyBackMode.APPLY_RELAY
    if requested_workspace_path and repo_path_class is WorkspaceRepoPathClass.ARCHIVE_SEEDED:
        return WorkspaceApplyBackMode.UNAVAILABLE
    return WorkspaceApplyBackMode.TASK_WORKSPACE
