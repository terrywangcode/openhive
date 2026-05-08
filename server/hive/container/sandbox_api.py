"""Sandbox dev-task API for Keeper-driven coding tasks."""

from __future__ import annotations

import asyncio
import base64
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol, cast
from urllib.parse import urlparse

import httpx
import structlog
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, status
from packages.shared.api_types import (
    DevTaskArtifactReadyEventInfo,
    DevTaskArtifactReadyPayload,
    DevTaskLifecycleEventInfo,
    DevTaskLifecycleEventPayload,
    DevTaskLogEventPayload,
    DevTaskRuntimeEventInfo,
    DevTaskRuntimeEventPage,
    DevTaskStderrEventInfo,
    DevTaskStdoutEventInfo,
    FlatMap,
    FlatMapValue,
    JsonMap,
    JsonValue,
)
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from hive.container.dev_task_backends import BackendArtifact, BackendStatus, DevTaskSpec
from hive.container.dev_task_runtime import SandboxTaskRuntime
from hive.container.dev_task_workspace import DevTaskWorkspaceLayout, DevTaskWorkspaceManager
from hive.db.queries import (
    CapabilityBundleAssignmentRecord,
    ExtensionAssignmentRecord,
    create_dev_task,
    create_dev_task_event,
    get_dev_task,
    get_sandbox_run,
    list_dev_task_events,
    list_dev_tasks,
    list_effective_capability_bundle_assignments,
    list_effective_extension_assignments,
)
from hive.recipes import BUILTIN_RECIPE_REGISTRY, ResolvedRecipeSelection
from hive.sandbox.api import get_command_service
from hive.sandbox.api import router as sandbox_command_router
from hive.sandbox.local_command_service import SandboxLocalCommandService
from hive.sandbox.service import SandboxCodingBackendMode, SandboxCommandService
from hive.sandbox.types import ArtifactRef, RuntimeEvent
from hive.sandbox.workspace_files import (
    WorkspaceFileEntry,
    WorkspaceFileService,
    WorkspaceMutationError,
    WorkspacePatchResult,
    WorkspacePathError,
    WorkspaceSearchHit,
    WorkspaceWriteResult,
)
from hive.security.dev_task_network import load_allowlisted_domains

logger = structlog.get_logger("hive.container.sandbox_api")


class DevTaskCreateRequest(BaseModel):
    """Typed payload for creating one sandbox dev task."""

    project_id: str = Field(min_length=1, max_length=64)
    requested_by: str = Field(min_length=1, max_length=128)
    requested_via_agent_id: str = Field(min_length=1, max_length=128)
    backend: Literal["codex"]
    task_type: str = Field(min_length=1, max_length=32)
    network_mode: Literal["disabled", "allowlisted"] = "disabled"
    recipe_id: str | None = Field(default=None, max_length=120)
    execution_profile_id: str | None = Field(default=None, max_length=120)
    target_paths: list[str] = Field(default_factory=list)
    prompt: str = Field(min_length=1)
    acceptance_criteria: list[str] = Field(default_factory=list)
    execution_intent: JsonMap = Field(default_factory=dict)
    workspace_path: str | None = None
    workspace_archive_b64: str | None = None


class DevTaskEventInfo(BaseModel):
    """Typed response model for one lifecycle event."""

    id: int
    event_type: str
    payload: FlatMap = Field(default_factory=dict)
    created_at: datetime


class DevTaskRuntimeInfo(BaseModel):
    """Operator-facing runtime mapping for one sandbox task."""

    backend_run_id: str
    status: str
    execution_class: str
    pid: int | None = None
    workspace_path: str | None = None
    artifact_root: str | None = None
    log_root: str | None = None
    last_heartbeat: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


class DevTaskCheckpointRequest(BaseModel):
    """Typed payload for publishing a durable Work Run progress checkpoint."""

    phase: str = Field(min_length=1, max_length=64)
    phase_label: str = Field(min_length=1, max_length=160)
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    summary: str | None = Field(default=None, max_length=1000)
    payload: JsonMap = Field(default_factory=dict)


class DevTaskInfo(BaseModel):
    """Typed response model for one dev task."""

    id: str
    project_id: str
    requested_by: str
    requested_via_agent_id: str
    backend: str
    task_type: str
    status: str
    network_mode: str
    recipe_id: str | None = None
    execution_profile_id: str | None = None
    workspace_path: str | None = None
    target_paths: list[str] = Field(default_factory=list)
    prompt: str
    acceptance_criteria: list[str] = Field(default_factory=list)
    execution_intent: JsonMap = Field(default_factory=dict)
    result_summary: str | None = None
    patch_manifest: JsonMap | None = None
    test_summary: JsonMap | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    latest_event: DevTaskEventInfo | None = None
    runtime: DevTaskRuntimeInfo | None = None


class DevTaskApprovalRequest(BaseModel):
    """Typed payload for approving or rejecting one dev task patch."""

    approved: bool
    approved_by: str = Field(min_length=1, max_length=128)
    comment: str | None = Field(default=None, max_length=1000)


class DevTaskArtifactInfo(BaseModel):
    """Typed metadata for one task artifact."""

    artifact_id: str
    kind: str
    path: str
    size_bytes: int
    summary: str | None = None
    metadata: JsonMap = Field(default_factory=dict)


class DevTaskArtifactContent(BaseModel):
    """Typed response for one artifact payload."""

    artifact_id: str
    kind: str
    encoding: Literal["utf-8", "base64"]
    content: str
    size_bytes: int
    metadata: JsonMap = Field(default_factory=dict)


class WorkspaceReadRequest(BaseModel):
    """Typed request for one bounded workspace file read."""

    path: str = Field(min_length=1)
    start_line: int | None = Field(default=None, ge=1)
    end_line: int | None = Field(default=None, ge=1)
    max_bytes: int = Field(default=50_000, ge=1, le=200_000)


class WorkspaceReadResponse(BaseModel):
    """Bounded workspace file-read payload."""

    path: str
    content: str
    truncated: bool = False
    start_line: int
    end_line: int
    total_lines: int
    size_bytes: int


class WorkspaceListRequest(BaseModel):
    """Typed request for bounded workspace file listing."""

    base_path: str = "."
    recursive: bool = False
    limit: int = Field(default=200, ge=1, le=1000)


class WorkspaceFileEntryInfo(BaseModel):
    """One workspace file-system entry."""

    path: str
    is_dir: bool
    size_bytes: int


class WorkspaceListResponse(BaseModel):
    """Bounded workspace listing payload."""

    base_path: str
    items: list[WorkspaceFileEntryInfo] = Field(default_factory=list)
    truncated: bool = False


class WorkspaceSearchRequest(BaseModel):
    """Typed request for bounded workspace text search."""

    query: str = Field(min_length=1)
    base_path: str = "."
    limit: int = Field(default=100, ge=1, le=500)


class WorkspaceSearchHitInfo(BaseModel):
    """One structured workspace text-search hit."""

    path: str
    line_number: int
    line_text: str


class WorkspaceSearchResponse(BaseModel):
    """Bounded workspace search payload."""

    query: str
    items: list[WorkspaceSearchHitInfo] = Field(default_factory=list)
    truncated: bool = False


class WorkspaceWriteRequest(BaseModel):
    """Typed request for bounded workspace file writes."""

    path: str = Field(min_length=1)
    content: str
    overwrite: bool = False
    create_parents: bool = False


class WorkspaceWriteResponse(BaseModel):
    """Bounded workspace write payload."""

    path: str
    created: bool
    overwritten: bool
    size_bytes: int
    preview: str
    truncated_preview: bool = False


class WorkspacePatchRequest(BaseModel):
    """Typed request for deterministic workspace patching."""

    path: str = Field(min_length=1)
    search_text: str = Field(min_length=1)
    replace_text: str


class WorkspacePatchResponse(BaseModel):
    """Bounded workspace patch payload."""

    path: str
    replacements: int
    size_bytes: int
    diff_preview: str
    truncated_preview: bool = False


@dataclass(frozen=True)
class WorkspaceApplyRelayConfig:
    """Optional operator-local relay for applying approved patches to host workspaces."""

    url: str | None = None
    token: str | None = None

    @property
    def enabled(self) -> bool:
        return bool(self.normalized_url)

    @property
    def normalized_url(self) -> str | None:
        if self.url is None:
            return None
        normalized = self.url.strip()
        return normalized or None


@dataclass(frozen=True)
class _WorkspaceApplyTarget:
    mode: Literal["local", "relay"]
    workspace_path: str


router = APIRouter(tags=["sandbox-dev-tasks"], redirect_slashes=False)
_workspace_files = WorkspaceFileService()


class _DevTaskEventRow(Protocol):
    id: int
    event_type: str
    payload: Mapping[str, object] | None
    created_at: datetime


class _SandboxRunRow(Protocol):
    backend_run_id: str
    status: str
    execution_class: str
    pid: int | None
    workspace_path: str | None
    artifact_root: str | None
    log_root: str | None
    last_heartbeat: datetime | None
    started_at: datetime | None
    finished_at: datetime | None


class _DevTaskRow(Protocol):
    id: str
    project_id: str
    requested_by: str
    requested_via_agent_id: str
    backend: str
    task_type: str
    status: str
    network_mode: str
    recipe_id: str | None
    execution_profile_id: str | None
    workspace_path: str | None
    target_paths: list[str]
    prompt: str
    acceptance_criteria: list[str]
    execution_intent: JsonMap
    result_summary: str | None
    patch_manifest: JsonMap | None
    test_summary: JsonMap | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


def _as_event_row(row: object) -> _DevTaskEventRow:
    return cast(_DevTaskEventRow, row)


def _as_sandbox_run_row(row: object) -> _SandboxRunRow:
    return cast(_SandboxRunRow, row)


def _as_dev_task_row(row: object) -> _DevTaskRow:
    return cast(_DevTaskRow, row)


def _json_value(value: object) -> JsonValue:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    raise TypeError(f"Unsupported JSON value {value!r}.")


def _json_map(value: Mapping[str, object] | JsonMap | None) -> JsonMap:
    if value is None:
        return {}
    return {str(key): _json_value(item) for key, item in value.items()}


def _flat_map_value(value: object) -> FlatMapValue:
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, list):
        if not value:
            return cast(list[str], [])
        if all(isinstance(item, str) for item in value):
            return list(value)
        if all(isinstance(item, bool) for item in value):
            return list(value)
        if all(isinstance(item, int) and not isinstance(item, bool) for item in value):
            return [int(item) for item in value]
        if all(isinstance(item, float) and not isinstance(item, bool) for item in value):
            return [float(item) for item in value]
    raise TypeError(f"Unsupported flat payload value {value!r}.")


def _flat_map(value: Mapping[str, object] | FlatMap | None) -> FlatMap:
    if value is None:
        return {}
    return {str(key): _flat_map_value(item) for key, item in value.items()}


async def get_db_session() -> AsyncSession:
    """Get database session."""
    raise NotImplementedError("Must be overridden by sandbox app wiring")


def get_task_runtime() -> SandboxTaskRuntime:
    """Get sandbox task runtime."""
    raise NotImplementedError("Must be overridden by sandbox app wiring")


def get_workspace_manager() -> DevTaskWorkspaceManager:
    """Get sandbox workspace manager."""
    raise NotImplementedError("Must be overridden by sandbox app wiring")


def get_workspace_apply_relay_config() -> WorkspaceApplyRelayConfig:
    """Get optional operator apply-relay settings."""
    raise NotImplementedError("Must be overridden by sandbox app wiring")


def _require_project_scope(x_project_id: str | None = Header(default=None)) -> str:
    """Require the caller to declare project scope explicitly."""
    if not x_project_id:
        raise HTTPException(status_code=400, detail="Missing X-Project-Id header")
    return x_project_id


def _serialize_event(row: object) -> DevTaskEventInfo:
    event = _as_event_row(row)
    return DevTaskEventInfo(
        id=int(event.id),
        event_type=str(event.event_type),
        payload=_flat_map(event.payload),
        created_at=event.created_at,
    )


def _serialize_runtime(row: object | None) -> DevTaskRuntimeInfo | None:
    if row is None:
        return None
    run = _as_sandbox_run_row(row)
    return DevTaskRuntimeInfo(
        backend_run_id=run.backend_run_id,
        status=run.status,
        execution_class=run.execution_class,
        pid=run.pid,
        workspace_path=run.workspace_path,
        artifact_root=run.artifact_root,
        log_root=run.log_root,
        last_heartbeat=run.last_heartbeat,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def _serialize_task(row: object, latest_event: object | None, *, runtime: object | None = None) -> DevTaskInfo:
    task = _as_dev_task_row(row)
    return DevTaskInfo(
        id=task.id,
        project_id=task.project_id,
        requested_by=task.requested_by,
        requested_via_agent_id=task.requested_via_agent_id,
        backend=task.backend,
        task_type=task.task_type,
        status=task.status,
        network_mode=task.network_mode,
        recipe_id=task.recipe_id,
        execution_profile_id=task.execution_profile_id,
        workspace_path=task.workspace_path,
        target_paths=list(task.target_paths),
        prompt=task.prompt,
        acceptance_criteria=list(task.acceptance_criteria),
        execution_intent=_json_map(getattr(task, "execution_intent", {}) or {}),
        result_summary=task.result_summary,
        patch_manifest=_json_map(task.patch_manifest) if task.patch_manifest is not None else None,
        test_summary=_json_map(task.test_summary) if task.test_summary is not None else None,
        created_at=task.created_at,
        started_at=task.started_at,
        finished_at=task.finished_at,
        latest_event=_serialize_event(latest_event) if latest_event is not None else None,
        runtime=_serialize_runtime(runtime),
    )


def _serialize_artifact(row: ArtifactRef) -> DevTaskArtifactInfo:
    return DevTaskArtifactInfo(
        artifact_id=row.artifact_id,
        kind=row.kind,
        path=row.path,
        size_bytes=row.size_bytes,
        summary=row.summary,
        metadata=_json_map(row.metadata),
    )


def _serialize_workspace_entry(item: WorkspaceFileEntry) -> WorkspaceFileEntryInfo:
    return WorkspaceFileEntryInfo(
        path=item.path,
        is_dir=item.is_dir,
        size_bytes=item.size_bytes,
    )


def _serialize_workspace_hit(item: WorkspaceSearchHit) -> WorkspaceSearchHitInfo:
    return WorkspaceSearchHitInfo(
        path=item.path,
        line_number=item.line_number,
        line_text=item.line_text,
    )


def _serialize_workspace_write(result: WorkspaceWriteResult) -> WorkspaceWriteResponse:
    return WorkspaceWriteResponse(**result.__dict__)


def _serialize_workspace_patch(result: WorkspacePatchResult) -> WorkspacePatchResponse:
    return WorkspacePatchResponse(**result.__dict__)


def _serialize_runtime_event(row: RuntimeEvent) -> DevTaskRuntimeEventInfo:
    event_kind = row.event_kind
    payload = _json_map(row.payload)

    if event_kind == "lifecycle":
        return DevTaskLifecycleEventInfo(
            sequence_no=row.sequence_no,
            event_kind="lifecycle",
            created_at=row.created_at,
            payload=cast(DevTaskLifecycleEventPayload, payload),
        )
    if event_kind == "stdout":
        return DevTaskStdoutEventInfo(
            sequence_no=row.sequence_no,
            event_kind="stdout",
            created_at=row.created_at,
            payload=cast(DevTaskLogEventPayload, payload),
        )
    if event_kind == "stderr":
        return DevTaskStderrEventInfo(
            sequence_no=row.sequence_no,
            event_kind="stderr",
            created_at=row.created_at,
            payload=cast(DevTaskLogEventPayload, payload),
        )
    if event_kind == "artifact_ready":
        return DevTaskArtifactReadyEventInfo(
            sequence_no=row.sequence_no,
            event_kind="artifact_ready",
            created_at=row.created_at,
            payload=cast(DevTaskArtifactReadyPayload, payload),
        )
    raise ValueError(f"Unsupported runtime event kind: {event_kind}")


def _default_workspace_repo_path(task_id: str) -> str:
    return f"/sandbox/tasks/{task_id}/repo"


def _naive_utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _artifact_payload(artifacts: list[BackendArtifact]) -> list[JsonMap]:
    return [
        {
            "kind": artifact.kind,
            "path": artifact.path,
            "summary": artifact.summary,
            "metadata": _json_map(artifact.metadata),
        }
        for artifact in artifacts
    ]


def _build_recipe_preview_artifact(task: _DevTaskRow, *, artifact_root: Path) -> BackendArtifact | None:
    recipe_id = task.recipe_id
    if not recipe_id:
        return None
    recipe_spec = BUILTIN_RECIPE_REGISTRY.get(recipe_id)
    if recipe_spec is None:
        return None

    preview = BUILTIN_RECIPE_REGISTRY.build_preview_artifact(
        recipe_id,
        objective=task.prompt,
        target_paths=list(task.target_paths),
        acceptance_criteria=list(task.acceptance_criteria),
    )
    preview_path = artifact_root / preview.relative_path
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    preview_path.write_text(preview.content, encoding="utf-8")
    return BackendArtifact(
        task_id=task.id,
        kind="summary",
        path=str(preview_path),
        summary=preview.summary,
        metadata={
            "recipe_id": recipe_id,
            "execution_profile_id": task.execution_profile_id,
            "preview": True,
        },
    )


def _build_artifact_lineage(
    task: _DevTaskRow,
    *,
    extension_assignments: list[ExtensionAssignmentRecord],
    capability_bundle_assignments: list[CapabilityBundleAssignmentRecord],
) -> JsonMap:
    recipe_id = task.recipe_id
    recipe_spec = BUILTIN_RECIPE_REGISTRY.get(recipe_id) if recipe_id else None
    capability_ids = list(recipe_spec.required_capability_ids) if recipe_spec is not None else []
    return _json_map(
        {
            "task": {
                "task_id": task.id,
                "project_id": task.project_id,
                "task_type": task.task_type,
                "requested_via_agent_id": task.requested_via_agent_id,
            },
            "recipe": {
                "recipe_id": recipe_id,
                "execution_profile_id": task.execution_profile_id,
                "capability_ids": capability_ids,
            },
            "extensions": [
                {
                    "extension_id": item.extension_id,
                    "version": item.version,
                    "assignment_type": item.assignment_type,
                    "agent_id": item.agent_id,
                    "enabled": item.enabled,
                }
                for item in extension_assignments
            ],
            "capability_bundles": [
                {
                    "bundle_id": item.bundle_id,
                    "assignment_type": item.assignment_type,
                    "agent_id": item.agent_id,
                }
                for item in capability_bundle_assignments
            ],
        }
    )


def _with_artifact_lineage(
    artifact: BackendArtifact,
    *,
    lineage: JsonMap,
) -> BackendArtifact:
    metadata = dict(artifact.metadata)
    metadata["lineage"] = lineage
    return BackendArtifact(
        task_id=artifact.task_id,
        kind=artifact.kind,
        path=artifact.path,
        summary=artifact.summary,
        metadata=_json_map(metadata),
    )


def _apply_runtime_status(task: _DevTaskRow, runtime_status: BackendStatus) -> None:
    task.status = runtime_status.state
    if runtime_status.state == "running" and task.started_at is None:
        task.started_at = runtime_status.updated_at
    if runtime_status.state in {"completed", "failed", "cancelled", "stale"}:
        if task.finished_at is None:
            task.finished_at = runtime_status.updated_at
        if runtime_status.summary:
            task.result_summary = runtime_status.summary


def _task_patch_path(task: _DevTaskRow) -> str | None:
    manifest = task.patch_manifest or {}
    patch_path = manifest.get("patch_path")
    return patch_path if isinstance(patch_path, str) and patch_path else None


def _task_has_reviewable_patch(task: _DevTaskRow) -> bool:
    return _task_patch_path(task) is not None and bool(_task_changed_files(task))


def _task_changed_files(task: _DevTaskRow) -> list[str]:
    manifest = task.patch_manifest or {}
    raw_changed_files = manifest.get("changed_files")
    if not isinstance(raw_changed_files, list):
        return []
    return [str(item) for item in raw_changed_files if isinstance(item, str)]


def _task_artifact_count(task: _DevTaskRow) -> int:
    manifest = task.patch_manifest or {}
    artifacts = manifest.get("artifacts")
    return len(artifacts) if isinstance(artifacts, list) else 0


def _task_artifact_files(metadata: JsonMap) -> list[str]:
    files = metadata.get("files")
    if not isinstance(files, list):
        return []
    return [item for item in files if isinstance(item, str)]


def _task_duration_ms(task: _DevTaskRow) -> int | None:
    if task.started_at is None or task.finished_at is None:
        return None
    return max(int((task.finished_at - task.started_at).total_seconds() * 1000), 0)


def _recovery_payload(*, status: str, backend_state: str | None, error: str | None) -> FlatMap:
    if status == "stale" or backend_state == "stale":
        return {
            "recovery_class": "worker_heartbeat_expired",
            "recoverable": True,
            "recommended_action": "resume_or_requeue",
            "recovery_reason": error or "heartbeat_expired",
        }
    if status == "failed":
        return {
            "recovery_class": "terminal_failure",
            "recoverable": True,
            "recommended_action": "inspect_artifacts_then_requeue",
            "recovery_reason": error or "backend_failed",
        }
    if status == "cancelled":
        return {
            "recovery_class": "operator_cancelled",
            "recoverable": False,
            "recommended_action": "start_new_run_if_needed",
            "recovery_reason": error or "cancelled",
        }
    return {}


def _build_event_payload(
    task: _DevTaskRow,
    *,
    status: str,
    backend_state: str | None = None,
    summary: str | None = None,
    error: str | None = None,
    approved: bool | None = None,
    approved_by: str | None = None,
    comment: str | None = None,
) -> FlatMap:
    payload: FlatMap = {
        "status": status,
        "backend": task.backend,
        "network_mode": task.network_mode,
        "workspace_path": task.workspace_path,
        "recipe_id": task.recipe_id,
        "execution_profile_id": task.execution_profile_id,
        "target_count": len(task.target_paths),
        "changed_file_count": len(_task_changed_files(task)),
        "artifact_count": _task_artifact_count(task),
        "patch_path": _task_patch_path(task),
    }
    if backend_state is not None:
        payload["backend_state"] = backend_state
    if summary:
        payload["summary"] = summary
    if task.result_summary:
        payload["result_summary"] = task.result_summary
    if error:
        payload["error_summary"] = error
    payload.update(_recovery_payload(status=status, backend_state=backend_state, error=error))
    duration_ms = _task_duration_ms(task)
    if duration_ms is not None:
        payload["duration_ms"] = duration_ms
    if approved is not None:
        payload["approved"] = approved
    if approved_by:
        payload["approved_by"] = approved_by
    if comment:
        payload["comment"] = comment
    return payload


async def _persist_runtime_artifacts(
    task: _DevTaskRow,
    task_runtime: SandboxTaskRuntime,
    session: AsyncSession,
) -> None:
    artifacts = await task_runtime.collect_artifacts(task.id)
    layout = _task_layout_for_task(task)
    preview_artifact = next((item for item in artifacts if item.metadata.get("preview") is True), None)
    if preview_artifact is None:
        synthesized_preview = _build_recipe_preview_artifact(task, artifact_root=layout.artifacts)
        if synthesized_preview is not None:
            artifacts = [*artifacts, synthesized_preview]

    if not artifacts:
        return

    extension_assignments = await list_effective_extension_assignments(
        session,
        project_id=task.project_id,
        agent_id=task.requested_via_agent_id,
    )
    capability_bundle_assignments = await list_effective_capability_bundle_assignments(
        session,
        project_id=task.project_id,
        agent_id=task.requested_via_agent_id,
    )
    lineage = _build_artifact_lineage(
        task,
        extension_assignments=extension_assignments,
        capability_bundle_assignments=capability_bundle_assignments,
    )
    artifacts = [_with_artifact_lineage(item, lineage=lineage) for item in artifacts]
    try:
        DevTaskWorkspaceManager().write_manifest(layout, artifacts)
    except OSError:
        # Keep task-level lineage available even if this environment does not expose sandbox storage.
        pass

    summary_artifact = next((item for item in artifacts if item.kind == "summary"), None)
    patch_artifact = next((item for item in artifacts if item.kind == "patch"), None)
    changed_files_artifact = next((item for item in artifacts if item.kind == "changed_files"), None)
    test_summary_artifact = next((item for item in artifacts if item.kind == "test_summary"), None)

    if summary_artifact is not None:
        task.result_summary = summary_artifact.summary

    changed_files = _task_artifact_files(changed_files_artifact.metadata) if changed_files_artifact is not None else []

    task.patch_manifest = _json_map(
        {
            "artifacts": _artifact_payload(artifacts),
            "patch_path": patch_artifact.path if patch_artifact is not None else None,
            "changed_files": changed_files,
            "artifact_count": len(artifacts),
            "changed_file_count": len(changed_files),
        }
    )

    if test_summary_artifact is not None:
        task.test_summary = {
            "path": test_summary_artifact.path,
            "summary": test_summary_artifact.summary,
            "metadata": _json_map(test_summary_artifact.metadata),
        }


async def _finalize_runtime_status(
    task: _DevTaskRow,
    runtime_status: BackendStatus,
    task_runtime: SandboxTaskRuntime,
    session: AsyncSession,
) -> tuple[str, str | None, str | None]:
    _apply_runtime_status(task, runtime_status)
    if runtime_status.state not in {"completed", "failed", "cancelled", "stale"}:
        return runtime_status.state, runtime_status.summary, runtime_status.error

    await _persist_runtime_artifacts(task, task_runtime, session)
    if runtime_status.state in {"completed", "failed"} and _task_has_reviewable_patch(task):
        task.status = "awaiting_approval"
        return "awaiting_approval", task.result_summary, runtime_status.error
    if runtime_status.state == "completed":
        task.status = "failed"
        if not task.result_summary:
            task.result_summary = "Command completed without generating a reviewable patch."
        return "failed", task.result_summary, task.result_summary
    return runtime_status.state, task.result_summary, runtime_status.error


async def _sync_task_status(
    *,
    task: _DevTaskRow,
    project_scope: str,
    session: AsyncSession,
    task_runtime: SandboxTaskRuntime,
) -> object | None:
    runtime_status = None
    if task.status in {"queued", "running"}:
        runtime_status = await task_runtime.poll_task(task.id)
    if runtime_status is not None and runtime_status.state != task.status:
        event_type, event_summary, event_error = await _finalize_runtime_status(
            task,
            runtime_status,
            task_runtime,
            session,
        )
        latest_event = await create_dev_task_event(
            session,
            task_id=task.id,
            project_id=project_scope,
            event_type=event_type,
            payload=_build_event_payload(
                task,
                status=event_type,
                backend_state=runtime_status.state,
                summary=event_summary,
                error=event_error,
            ),
        )
        await session.commit()
        return latest_event
    events = await list_dev_task_events(session, project_id=project_scope, task_id=task.id)
    return events[-1] if events else None


def _apply_patch_to_workspace(*, workspace_path: str, patch_path: str) -> None:
    repo_path = Path(workspace_path).resolve()
    patch_file = Path(patch_path).resolve()
    if not patch_file.exists():
        raise FileNotFoundError(f"Patch artifact {patch_path!r} does not exist.")
    if not repo_path.exists():
        raise FileNotFoundError(f"Workspace path {workspace_path!r} does not exist.")

    subprocess.run(
        ["git", "apply", "--check", str(patch_file)],
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=True,
    )
    subprocess.run(
        ["git", "apply", str(patch_file)],
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=True,
    )


def _workspace_already_matches_patch(*, workspace_path: str, patch_path: str) -> bool:
    repo_path = Path(workspace_path).resolve()
    patch_file = Path(patch_path).resolve()
    if not patch_file.exists() or not repo_path.exists():
        return False
    completed = subprocess.run(
        ["git", "apply", "--reverse", "--check", str(patch_file)],
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode == 0


def _task_layout_for_task(task: _DevTaskRow) -> DevTaskWorkspaceLayout:
    if task.workspace_path:
        repo_path = Path(task.workspace_path).resolve()
        if repo_path.name == "repo":
            return DevTaskWorkspaceManager(tasks_root=repo_path.parent.parent).resolve_task_layout(task.id)
    return DevTaskWorkspaceManager().resolve_task_layout(task.id)


def _task_workspace_root(task: _DevTaskRow) -> str:
    workspace_path = task.workspace_path
    if not workspace_path:
        raise HTTPException(status_code=409, detail="Dev task workspace is unavailable")
    return workspace_path


def _task_apply_target_workspace(
    task: _DevTaskRow,
    relay_config: WorkspaceApplyRelayConfig,
) -> _WorkspaceApplyTarget:
    layout = _task_layout_for_task(task)
    workspace_manager = DevTaskWorkspaceManager()
    requested_workspace_path = workspace_manager.requested_workspace_path_for_layout(layout)
    if requested_workspace_path and _workspace_path_exists(requested_workspace_path):
        return _WorkspaceApplyTarget(mode="local", workspace_path=requested_workspace_path)
    source_workspace_path = workspace_manager.source_workspace_path_for_layout(layout)
    if source_workspace_path and _workspace_path_exists(source_workspace_path):
        return _WorkspaceApplyTarget(mode="local", workspace_path=source_workspace_path)
    if (
        requested_workspace_path
        and task.workspace_path
        and Path(requested_workspace_path).resolve() != Path(task.workspace_path).resolve()
    ):
        if relay_config.enabled:
            return _WorkspaceApplyTarget(mode="relay", workspace_path=requested_workspace_path)
        raise HTTPException(
            status_code=409,
            detail="Original workspace path is unavailable for apply-back",
        )
    return _WorkspaceApplyTarget(mode="local", workspace_path=_task_workspace_root(task))


async def _apply_patch_via_workspace_relay(
    *,
    relay_config: WorkspaceApplyRelayConfig,
    workspace_path: str,
    patch_path: str,
) -> None:
    relay_url = relay_config.normalized_url
    if relay_url is None:
        raise RuntimeError("Workspace apply relay URL is not configured.")
    patch_file = Path(patch_path).resolve()
    if not patch_file.exists():
        raise FileNotFoundError(f"Patch artifact {patch_path!r} does not exist.")

    headers: dict[str, str] = {}
    if relay_config.token:
        headers["Authorization"] = f"Bearer {relay_config.token}"

    async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
        response = await client.post(
            relay_url,
            headers=headers,
            json={
                "workspace_path": workspace_path,
                "patch": patch_file.read_text(encoding="utf-8"),
            },
        )
        response.raise_for_status()


def _workspace_path_exists(workspace_path: str | None) -> bool:
    if not workspace_path:
        return False
    try:
        return Path(workspace_path).exists()
    except OSError:
        return False


def _task_writable_paths(task: _DevTaskRow) -> list[str]:
    if task.target_paths:
        return list(task.target_paths)
    return ["."]


def _validate_task_patch_storage(task: _DevTaskRow) -> str:
    layout = _task_layout_for_task(task)
    patch_path = _task_patch_path(task)
    if not patch_path:
        raise HTTPException(status_code=409, detail="Dev task does not have an approvable patch")
    try:
        resolved_patch = DevTaskWorkspaceManager().ensure_patch_path_within_artifacts(layout, patch_path)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return str(resolved_patch)


def _resolve_recipe_selection(request: DevTaskCreateRequest) -> ResolvedRecipeSelection | None:
    try:
        return BUILTIN_RECIPE_REGISTRY.resolve_for_task(
            task_type=request.task_type,
            recipe_id=request.recipe_id,
            execution_profile_id=request.execution_profile_id,
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@dataclass(frozen=True)
class _PreflightBlock:
    reason: str
    message: str
    required_user_choices: list[str]


def _normalize_domain_list(raw_value: object) -> list[str]:
    raw_items = raw_value if isinstance(raw_value, list) else [raw_value]
    domains: list[str] = []
    seen: set[str] = set()
    for raw_item in raw_items:
        if not isinstance(raw_item, str):
            continue
        candidate = raw_item.strip().lower()
        if not candidate:
            continue
        parsed = urlparse(candidate if "://" in candidate else f"https://{candidate}")
        hostname = (parsed.hostname or "").strip().lower().rstrip(".")
        if not hostname or hostname in seen:
            continue
        seen.add(hostname)
        domains.append(hostname)
    return domains


def _domain_is_allowlisted(domain: str, allowlisted_domains: list[str]) -> bool:
    return any(domain == allowed or domain.endswith(f".{allowed}") for allowed in allowlisted_domains)


def _requested_research_domains(execution_intent: JsonMap) -> list[str]:
    policy = execution_intent.get("research_policy")
    candidates: list[str] = []
    if isinstance(policy, Mapping):
        candidates.extend(_normalize_domain_list(policy.get("allowed_domains")))
        candidates.extend(_normalize_domain_list(policy.get("allowed_research_domains")))
    candidates.extend(_normalize_domain_list(execution_intent.get("allowed_research_domains")))
    deduped: list[str] = []
    seen: set[str] = set()
    for domain in candidates:
        if domain not in seen:
            seen.add(domain)
            deduped.append(domain)
    return deduped


def _normalize_research_policy(
    execution_intent: JsonMap,
    *,
    network_mode: str,
    source_workspace_path: str | None,
    workspace_archive_b64: str | None,
    platform_allowlisted_domains: tuple[str, ...],
) -> JsonMap | None:
    if execution_intent.get("requires_research") is not True:
        return None

    has_source_material = bool(source_workspace_path or workspace_archive_b64)
    platform_domains = _normalize_domain_list(list(platform_allowlisted_domains))
    requested_domains = _requested_research_domains(execution_intent)
    disallowed_domains = [
        domain for domain in requested_domains if not _domain_is_allowlisted(domain, platform_domains)
    ]
    base_policy: JsonMap = {
        "source_material_available": has_source_material,
        "fresh_external_data_required": execution_intent.get("requires_fresh_external_data") is True,
    }

    if str(execution_intent.get("user_confirmed_fallback") or "") == "model_background_only":
        return {
            **base_policy,
            "mode": "model_background_only",
            "allowed_domains": [],
            "citation_required": False,
        }

    if network_mode == "allowlisted":
        if disallowed_domains:
            return {
                **base_policy,
                "mode": "needs_input",
                "block_reason": "research_domains_not_allowlisted",
                "requested_domains": requested_domains,
                "disallowed_domains": disallowed_domains,
                "platform_allowlisted_domains": platform_domains,
                "allowed_domains": [],
                "citation_required": True,
            }
        allowed_domains = requested_domains or platform_domains
        if allowed_domains:
            return {
                **base_policy,
                "mode": "governed_web_research",
                "allowed_domains": allowed_domains,
                "citation_required": True,
            }
        return {
            **base_policy,
            "mode": "needs_input",
            "block_reason": "missing_research_allowlist",
            "allowed_domains": [],
            "citation_required": True,
        }

    if has_source_material:
        return {
            **base_policy,
            "mode": "provided_sources",
            "allowed_domains": [],
            "citation_required": True,
        }

    return {
        **base_policy,
        "mode": "needs_input",
        "block_reason": "missing_research_source",
        "allowed_domains": [],
        "citation_required": True,
    }


def _preflight_dev_task(
    execution_intent: JsonMap,
) -> _PreflightBlock | None:
    if execution_intent.get("requires_research") is not True:
        return None
    if str(execution_intent.get("user_confirmed_fallback") or "") == "model_background_only":
        return None
    research_policy = execution_intent.get("research_policy")
    if not isinstance(research_policy, Mapping):
        return None
    policy_mode = str(research_policy.get("mode") or "")
    if policy_mode in {"provided_sources", "governed_web_research", "model_background_only"}:
        return None
    block_reason = str(research_policy.get("block_reason") or "missing_research_source")
    if block_reason == "missing_research_allowlist":
        return _PreflightBlock(
            reason="missing_research_allowlist",
            message=(
                "This Work Run needs governed research, but no outbound research domains are allowlisted. "
                "Provide source material, configure a sandbox research allowlist, or ask the agent to continue "
                "with model-background knowledge only."
            ),
            required_user_choices=[
                "provide_sources",
                "configure_research_allowlist",
                "use_model_background_only",
            ],
        )
    if block_reason == "research_domains_not_allowlisted":
        return _PreflightBlock(
            reason="research_domains_not_allowlisted",
            message=(
                "This Work Run requested external research domains that are not in the sandbox allowlist. "
                "Provide source material, request an allowlist update, or ask the agent to continue with "
                "model-background knowledge only."
            ),
            required_user_choices=[
                "provide_sources",
                "request_allowlist_update",
                "use_model_background_only",
            ],
        )
    return _PreflightBlock(
        reason="missing_research_source",
        message=(
            "This Work Run needs research, but no source files or governed research capability are available. "
            "Provide source material, enable governed research, or ask the agent to continue with "
            "model-background knowledge only."
        ),
        required_user_choices=["provide_sources", "enable_governed_research", "use_model_background_only"],
    )


def _runtime_budget_seconds_from_intent(execution_intent: JsonMap) -> int | None:
    raw_value = execution_intent.get("runtime_budget_seconds", execution_intent.get("timeout_seconds"))
    if isinstance(raw_value, bool):
        return None
    if isinstance(raw_value, int):
        value = raw_value
    elif isinstance(raw_value, float) and raw_value.is_integer():
        value = int(raw_value)
    elif isinstance(raw_value, str) and raw_value.strip().isdigit():
        value = int(raw_value.strip())
    else:
        return None
    if value <= 0:
        return None
    return min(max(value, 60), 86_400)


def _normalize_phase_plan(raw_value: object) -> list[JsonMap]:
    if not isinstance(raw_value, list):
        return []
    phases: list[JsonMap] = []
    for item in raw_value[:12]:
        if not isinstance(item, Mapping):
            continue
        phase = str(item.get("phase") or "").strip()[:64]
        phase_label = str(item.get("phase_label") or item.get("label") or "").strip()[:160]
        if not phase or not phase_label:
            continue
        normalized: JsonMap = {
            "phase": phase,
            "phase_label": phase_label,
        }
        raw_progress = item.get("progress_percent")
        if not isinstance(raw_progress, bool) and isinstance(raw_progress, int | float) and 0 <= raw_progress <= 100:
            normalized["progress_percent"] = int(raw_progress)
        summary = str(item.get("summary") or "").strip()
        if summary:
            normalized["summary"] = summary[:500]
        phases.append(normalized)
    return phases


def _normalize_execution_intent_contract(
    execution_intent: Mapping[str, object] | JsonMap | None,
    *,
    network_mode: str,
    source_workspace_path: str | None,
    workspace_archive_b64: str | None,
    platform_allowlisted_domains: tuple[str, ...],
) -> JsonMap:
    normalized = _json_map(execution_intent)
    phase_plan = _normalize_phase_plan(normalized.get("phase_plan"))
    if phase_plan:
        normalized["phase_plan"] = phase_plan
    elif "phase_plan" in normalized:
        normalized.pop("phase_plan")
    research_policy = _normalize_research_policy(
        normalized,
        network_mode=network_mode,
        source_workspace_path=source_workspace_path,
        workspace_archive_b64=workspace_archive_b64,
        platform_allowlisted_domains=platform_allowlisted_domains,
    )
    if research_policy is not None:
        normalized["research_policy"] = research_policy
    elif "research_policy" in normalized:
        normalized.pop("research_policy")
    return normalized


@router.post(
    "/dev-tasks",
    response_model=DevTaskInfo,
    status_code=status.HTTP_201_CREATED,
)
async def post_dev_task(
    request: DevTaskCreateRequest,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    task_runtime: SandboxTaskRuntime = Depends(get_task_runtime),
    workspace_manager: DevTaskWorkspaceManager = Depends(get_workspace_manager),
) -> DevTaskInfo:
    """Create a queued dev task and its initial lifecycle event."""
    if request.project_id != project_scope:
        raise HTTPException(status_code=403, detail="Project scope mismatch")
    source_workspace_path = request.workspace_path if _workspace_path_exists(request.workspace_path) else None
    if request.workspace_path and source_workspace_path is None and request.workspace_archive_b64 is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "Workspace path is not accessible from the sandbox. "
                "Provide workspace_archive_b64 or use a sandbox-visible path."
            ),
        )
    execution_intent = _normalize_execution_intent_contract(
        request.execution_intent,
        network_mode=request.network_mode,
        source_workspace_path=source_workspace_path,
        workspace_archive_b64=request.workspace_archive_b64,
        platform_allowlisted_domains=load_allowlisted_domains(),
    )
    recipe_selection = _resolve_recipe_selection(request)

    task = await create_dev_task(
        session,
        project_id=request.project_id,
        requested_by=request.requested_by,
        requested_via_agent_id=request.requested_via_agent_id,
        backend=request.backend,
        task_type=request.task_type,
        network_mode=request.network_mode,
        recipe_id=recipe_selection.recipe.recipe_id if recipe_selection is not None else None,
        execution_profile_id=(recipe_selection.execution_profile_id if recipe_selection is not None else None),
        target_paths=request.target_paths,
        prompt=request.prompt,
        acceptance_criteria=request.acceptance_criteria,
        execution_intent=execution_intent,
        workspace_path=request.workspace_path,
    )
    task = _as_dev_task_row(task)
    task.workspace_path = str(workspace_manager.resolve_task_layout(task.id).repo)
    task.recipe_id = recipe_selection.recipe.recipe_id if recipe_selection is not None else None
    task.execution_profile_id = recipe_selection.execution_profile_id if recipe_selection is not None else None
    task_spec = DevTaskSpec(
        task_id=task.id,
        project_id=request.project_id,
        requested_by=request.requested_by,
        requested_via_agent_id=request.requested_via_agent_id,
        backend=request.backend,
        task_type=request.task_type,
        network_mode=request.network_mode,
        workspace_path=task.workspace_path,
        recipe_id=task.recipe_id,
        execution_profile_id=task.execution_profile_id,
        target_paths=request.target_paths,
        prompt=request.prompt,
        acceptance_criteria=request.acceptance_criteria,
        execution_intent=execution_intent,
        timeout_seconds=_runtime_budget_seconds_from_intent(execution_intent),
        source_workspace_path=source_workspace_path,
        requested_workspace_path=request.workspace_path,
    )
    if source_workspace_path is None and request.workspace_archive_b64:
        try:
            workspace_layout = workspace_manager.prepare(task_spec)
            workspace_manager.seed_repo_from_archive(workspace_layout, request.workspace_archive_b64)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    event = await create_dev_task_event(
        session,
        task_id=task.id,
        project_id=request.project_id,
        event_type="created",
        payload=_build_event_payload(task, status="queued"),
    )
    preflight_block = _preflight_dev_task(execution_intent)
    if preflight_block is not None:
        task.status = "failed"
        task.result_summary = preflight_block.message
        event = await create_dev_task_event(
            session,
            task_id=task.id,
            project_id=request.project_id,
            event_type="failed",
            payload={
                **_build_event_payload(task, status="failed", summary=preflight_block.message),
                "preflight_decision": "needs_input",
                "preflight_reason": preflight_block.reason,
                "required_user_choices": list(preflight_block.required_user_choices),
            },
        )
        await session.commit()
        return _serialize_task(task, event, runtime=None)
    await session.commit()

    try:
        runtime_status = await task_runtime.start_task(task_spec)
    except Exception as exc:
        runtime_status = BackendStatus(
            task_id=task.id,
            backend=request.backend,
            state="failed",
            summary="Sandbox task failed to start.",
            error=str(exc),
        )

    event_type = runtime_status.state
    if runtime_status.state != "queued":
        event_type, event_summary, event_error = await _finalize_runtime_status(
            task,
            runtime_status,
            task_runtime,
            session,
        )
        event = await create_dev_task_event(
            session,
            task_id=task.id,
            project_id=request.project_id,
            event_type=event_type,
            payload=_build_event_payload(
                task,
                status=event_type,
                backend_state=runtime_status.state,
                summary=event_summary,
                error=event_error,
            ),
        )
    else:
        task.status = "queued"
    await session.commit()
    sandbox_run = await get_sandbox_run(session, task_id=task.id)
    return _serialize_task(task, event, runtime=sandbox_run)


@router.get("/dev-tasks", response_model=list[DevTaskInfo])
async def fetch_dev_tasks(
    limit: int = Query(default=25, ge=1, le=200),
    status: str | None = None,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    task_runtime: SandboxTaskRuntime = Depends(get_task_runtime),
) -> list[DevTaskInfo]:
    """Return recent dev tasks within project scope."""
    tasks = await list_dev_tasks(
        session,
        project_id=project_scope,
        limit=limit,
        status=status,
    )

    items: list[DevTaskInfo] = []
    for task_row in tasks:
        task = _as_dev_task_row(task_row)
        latest_event = await _sync_task_status(
            task=task,
            project_scope=project_scope,
            session=session,
            task_runtime=task_runtime,
        )
        sandbox_run = await get_sandbox_run(session, task_id=task.id)
        items.append(_serialize_task(task, latest_event, runtime=sandbox_run))

    return items


@router.get("/dev-tasks/{task_id}", response_model=DevTaskInfo)
async def fetch_dev_task(
    task_id: str,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    task_runtime: SandboxTaskRuntime = Depends(get_task_runtime),
) -> DevTaskInfo:
    """Return one dev task and its latest lifecycle event within project scope."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)

    latest_event = await _sync_task_status(
        task=task,
        project_scope=project_scope,
        session=session,
        task_runtime=task_runtime,
    )
    sandbox_run = await get_sandbox_run(session, task_id=task_id)
    return _serialize_task(task, latest_event, runtime=sandbox_run)


@router.post("/dev-tasks/{task_id}/cancel", response_model=DevTaskInfo)
async def cancel_dev_task(
    task_id: str,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    task_runtime: SandboxTaskRuntime = Depends(get_task_runtime),
) -> DevTaskInfo:
    """Cancel one queued or running dev task within project scope."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)

    latest_event = await _sync_task_status(
        task=task,
        project_scope=project_scope,
        session=session,
        task_runtime=task_runtime,
    )
    if task.status == "cancelled":
        sandbox_run = await get_sandbox_run(session, task_id=task_id)
        return _serialize_task(task, latest_event, runtime=sandbox_run)
    if task.status not in {"queued", "running", "stale"}:
        raise HTTPException(status_code=409, detail="Only queued, running, or stale dev tasks can be cancelled")

    await task_runtime.cancel_task(task_id)
    cancelled_at = _naive_utc_now()
    task.status = "cancelled"
    task.finished_at = task.finished_at or cancelled_at
    task.result_summary = "Work Run cancelled by the operator."
    event = await create_dev_task_event(
        session,
        task_id=task.id,
        project_id=project_scope,
        event_type="cancelled",
        payload=_build_event_payload(
            task,
            status="cancelled",
            backend_state="cancelled",
            summary=task.result_summary,
        ),
    )
    await session.commit()
    sandbox_run = await get_sandbox_run(session, task_id=task_id)
    return _serialize_task(task, event, runtime=sandbox_run)


@router.post("/dev-tasks/{task_id}/requeue", response_model=DevTaskInfo, status_code=status.HTTP_201_CREATED)
async def requeue_dev_task(
    task_id: str,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    task_runtime: SandboxTaskRuntime = Depends(get_task_runtime),
    workspace_manager: DevTaskWorkspaceManager = Depends(get_workspace_manager),
) -> DevTaskInfo:
    """Create a new run from a stale or failed task's last sandbox workspace."""
    source_task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if source_task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    source_task = _as_dev_task_row(source_task)
    await _sync_task_status(
        task=source_task,
        project_scope=project_scope,
        session=session,
        task_runtime=task_runtime,
    )
    if source_task.status not in {"stale", "failed", "cancelled"}:
        raise HTTPException(status_code=409, detail="Only stale, failed, or cancelled dev tasks can be requeued")
    source_workspace_path = source_task.workspace_path if _workspace_path_exists(source_task.workspace_path) else None
    if source_workspace_path is None:
        raise HTTPException(status_code=409, detail="Original sandbox workspace is not available for requeue")

    execution_intent = _json_map(source_task.execution_intent or {})
    execution_intent["requeued_from_task_id"] = source_task.id
    execution_intent["requeue_reason"] = str(source_task.status)
    execution_intent = _normalize_execution_intent_contract(
        execution_intent,
        network_mode=source_task.network_mode,
        source_workspace_path=source_workspace_path,
        workspace_archive_b64=None,
        platform_allowlisted_domains=load_allowlisted_domains(),
    )
    task = await create_dev_task(
        session,
        project_id=source_task.project_id,
        requested_by=source_task.requested_by,
        requested_via_agent_id=source_task.requested_via_agent_id,
        backend=source_task.backend,
        task_type=source_task.task_type,
        network_mode=source_task.network_mode,
        recipe_id=source_task.recipe_id,
        execution_profile_id=source_task.execution_profile_id,
        target_paths=list(source_task.target_paths),
        prompt=source_task.prompt,
        acceptance_criteria=list(source_task.acceptance_criteria),
        execution_intent=execution_intent,
        workspace_path=source_workspace_path,
    )
    task = _as_dev_task_row(task)
    task.workspace_path = str(workspace_manager.resolve_task_layout(task.id).repo)
    task_spec = DevTaskSpec(
        task_id=task.id,
        project_id=task.project_id,
        requested_by=task.requested_by,
        requested_via_agent_id=task.requested_via_agent_id,
        backend=task.backend,
        task_type=task.task_type,
        network_mode=task.network_mode,
        workspace_path=task.workspace_path,
        recipe_id=task.recipe_id,
        execution_profile_id=task.execution_profile_id,
        target_paths=list(task.target_paths),
        prompt=task.prompt,
        acceptance_criteria=list(task.acceptance_criteria),
        execution_intent=execution_intent,
        timeout_seconds=_runtime_budget_seconds_from_intent(execution_intent),
        source_workspace_path=source_workspace_path,
        requested_workspace_path=source_workspace_path,
    )
    event = await create_dev_task_event(
        session,
        task_id=task.id,
        project_id=task.project_id,
        event_type="created",
        payload=_build_event_payload(task, status="queued", summary="Requeued from a previous Work Run."),
    )
    try:
        runtime_status = await task_runtime.start_task(task_spec)
    except RuntimeError as exc:
        task.status = "failed"
        task.result_summary = f"Failed to start sandbox runtime: {exc}"
        event = await create_dev_task_event(
            session,
            task_id=task.id,
            project_id=task.project_id,
            event_type="failed",
            payload=_build_event_payload(task, status="failed", summary=task.result_summary, error=str(exc)),
        )
        await session.commit()
        return _serialize_task(task, event, runtime=await get_sandbox_run(session, task_id=task.id))
    _apply_runtime_status(task, runtime_status)
    event = await create_dev_task_event(
        session,
        task_id=task.id,
        project_id=task.project_id,
        event_type=runtime_status.state,
        payload=_build_event_payload(
            task,
            status=runtime_status.state,
            backend_state=runtime_status.state,
            summary=runtime_status.summary,
            error=runtime_status.error,
        ),
    )
    await session.commit()
    return _serialize_task(task, event, runtime=await get_sandbox_run(session, task_id=task.id))


@router.post("/dev-tasks/{task_id}/resume", response_model=DevTaskInfo)
async def resume_dev_task(
    task_id: str,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    task_runtime: SandboxTaskRuntime = Depends(get_task_runtime),
) -> DevTaskInfo:
    """Resume a stale or failed dev task as a new attempt under the same task id."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    await _sync_task_status(
        task=task,
        project_scope=project_scope,
        session=session,
        task_runtime=task_runtime,
    )
    if task.status not in {"stale", "failed"}:
        raise HTTPException(status_code=409, detail="Only stale or failed dev tasks can be resumed")
    source_workspace_path = task.workspace_path if _workspace_path_exists(task.workspace_path) else None
    if source_workspace_path is None:
        raise HTTPException(status_code=409, detail="Current sandbox workspace is not available for resume")

    execution_intent = _json_map(task.execution_intent or {})
    execution_intent["resume_mode"] = "in_place"
    execution_intent["resume_reason"] = str(task.status)
    task.execution_intent = execution_intent
    task.status = "queued"
    task.started_at = None
    task.finished_at = None
    task.result_summary = "Resuming Work Run from the latest checkpoint."
    task.patch_manifest = None
    task.test_summary = None
    resumed_event = await create_dev_task_event(
        session,
        task_id=task.id,
        project_id=project_scope,
        event_type="resumed",
        payload=_build_event_payload(
            task,
            status="queued",
            summary="Resuming Work Run from the latest checkpoint.",
        ),
    )
    await session.commit()

    task_spec = DevTaskSpec(
        task_id=task.id,
        project_id=task.project_id,
        requested_by=task.requested_by,
        requested_via_agent_id=task.requested_via_agent_id,
        backend=task.backend,
        task_type=task.task_type,
        network_mode=task.network_mode,
        workspace_path=task.workspace_path,
        recipe_id=task.recipe_id,
        execution_profile_id=task.execution_profile_id,
        target_paths=list(task.target_paths),
        prompt=task.prompt,
        acceptance_criteria=list(task.acceptance_criteria),
        execution_intent=execution_intent,
        timeout_seconds=_runtime_budget_seconds_from_intent(execution_intent),
        source_workspace_path=source_workspace_path,
        requested_workspace_path=source_workspace_path,
    )
    try:
        runtime_status = await task_runtime.resume_task(task_spec)
    except Exception as exc:
        task.status = "failed"
        task.finished_at = _naive_utc_now()
        task.result_summary = f"Failed to resume sandbox runtime: {exc}"
        failed_event = await create_dev_task_event(
            session,
            task_id=task.id,
            project_id=project_scope,
            event_type="failed",
            payload=_build_event_payload(task, status="failed", summary=task.result_summary, error=str(exc)),
        )
        await session.commit()
        return _serialize_task(task, failed_event, runtime=await get_sandbox_run(session, task_id=task.id))

    _apply_runtime_status(task, runtime_status)
    event = await create_dev_task_event(
        session,
        task_id=task.id,
        project_id=project_scope,
        event_type=runtime_status.state,
        payload=_build_event_payload(
            task,
            status=runtime_status.state,
            backend_state=runtime_status.state,
            summary=runtime_status.summary,
            error=runtime_status.error,
        ),
    )
    await session.commit()
    return _serialize_task(task, event or resumed_event, runtime=await get_sandbox_run(session, task_id=task.id))


@router.get("/dev-tasks/{task_id}/artifacts", response_model=list[DevTaskArtifactInfo])
async def list_dev_task_artifacts(
    task_id: str,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    task_runtime: SandboxTaskRuntime = Depends(get_task_runtime),
) -> list[DevTaskArtifactInfo]:
    """Return first-class artifact metadata for one task."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    await _sync_task_status(
        task=task,
        project_scope=project_scope,
        session=session,
        task_runtime=task_runtime,
    )
    return [_serialize_artifact(item) for item in await task_runtime.list_artifacts(task_id)]


@router.get("/dev-tasks/{task_id}/artifacts/content", response_model=DevTaskArtifactContent)
async def read_dev_task_artifact(
    task_id: str,
    artifact_id: str,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    task_runtime: SandboxTaskRuntime = Depends(get_task_runtime),
) -> DevTaskArtifactContent:
    """Return one artifact payload for a task."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    if task.status in {"queued", "running"}:
        await _sync_task_status(
            task=task,
            project_scope=project_scope,
            session=session,
            task_runtime=task_runtime,
        )
    artifacts = await task_runtime.list_artifacts(task_id)
    artifact = next((item for item in artifacts if item.artifact_id == artifact_id), None)
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found")
    raw_content = await task_runtime.read_artifact(task_id, artifact_id)
    try:
        content = raw_content.decode("utf-8")
        encoding: Literal["utf-8", "base64"] = "utf-8"
    except UnicodeDecodeError:
        content = base64.b64encode(raw_content).decode("ascii")
        encoding = "base64"
    return DevTaskArtifactContent(
        artifact_id=artifact.artifact_id,
        kind=artifact.kind,
        encoding=encoding,
        content=content,
        size_bytes=artifact.size_bytes,
        metadata=_json_map(artifact.metadata),
    )


@router.get("/dev-tasks/{task_id}/runtime-events", response_model=DevTaskRuntimeEventPage)
async def list_dev_task_runtime_events(
    task_id: str,
    after: int = 0,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    task_runtime: SandboxTaskRuntime = Depends(get_task_runtime),
) -> DevTaskRuntimeEventPage:
    """Return incremental runtime events for one task."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    await _sync_task_status(
        task=task,
        project_scope=project_scope,
        session=session,
        task_runtime=task_runtime,
    )
    items = await task_runtime.list_runtime_events(task_id, after_sequence=after)
    serialized = [_serialize_runtime_event(item) for item in items]
    next_after = serialized[-1].sequence_no if serialized else after
    return DevTaskRuntimeEventPage(items=serialized, next_after=next_after)


@router.post("/dev-tasks/{task_id}/checkpoints", response_model=DevTaskRuntimeEventInfo)
async def record_dev_task_checkpoint(
    task_id: str,
    request: DevTaskCheckpointRequest,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    task_runtime: SandboxTaskRuntime = Depends(get_task_runtime),
) -> DevTaskRuntimeEventInfo:
    """Persist one durable progress checkpoint for a running Work Run."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    await _sync_task_status(
        task=task,
        project_scope=project_scope,
        session=session,
        task_runtime=task_runtime,
    )
    if task.status in {"completed", "applied", "rejected", "cancelled", "failed"}:
        raise HTTPException(status_code=409, detail="Only active dev tasks can record checkpoints")
    payload = dict(request.payload)
    if request.summary:
        payload.setdefault("summary", request.summary)
    event = await task_runtime.record_checkpoint(
        task_id,
        phase=request.phase,
        phase_label=request.phase_label,
        progress_percent=request.progress_percent,
        payload=payload,
    )
    if event is None:
        raise HTTPException(status_code=409, detail="Dev task runtime is not attached")
    return _serialize_runtime_event(event)


@router.post("/dev-tasks/{task_id}/workspace/read", response_model=WorkspaceReadResponse)
async def read_dev_task_workspace_file(
    task_id: str,
    request: WorkspaceReadRequest,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
) -> WorkspaceReadResponse:
    """Read one bounded workspace file for a dev task."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    try:
        result = _workspace_files.read_file(
            workspace_root=_task_workspace_root(task),
            path=request.path,
            start_line=request.start_line,
            end_line=request.end_line,
            max_bytes=request.max_bytes,
        )
    except WorkspacePathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return WorkspaceReadResponse(**result.__dict__)


@router.post("/dev-tasks/{task_id}/workspace/list", response_model=WorkspaceListResponse)
async def list_dev_task_workspace_files(
    task_id: str,
    request: WorkspaceListRequest,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
) -> WorkspaceListResponse:
    """List bounded workspace files for a dev task."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    try:
        items, truncated = _workspace_files.list_files(
            workspace_root=_task_workspace_root(task),
            base_path=request.base_path,
            recursive=request.recursive,
            limit=request.limit,
        )
    except WorkspacePathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return WorkspaceListResponse(
        base_path=request.base_path,
        items=[_serialize_workspace_entry(item) for item in items],
        truncated=truncated,
    )


@router.post("/dev-tasks/{task_id}/workspace/search", response_model=WorkspaceSearchResponse)
async def search_dev_task_workspace_files(
    task_id: str,
    request: WorkspaceSearchRequest,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
) -> WorkspaceSearchResponse:
    """Search text within bounded workspace files for a dev task."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    try:
        items, truncated = _workspace_files.search_files(
            workspace_root=_task_workspace_root(task),
            query=request.query,
            base_path=request.base_path,
            limit=request.limit,
        )
    except WorkspacePathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return WorkspaceSearchResponse(
        query=request.query,
        items=[_serialize_workspace_hit(item) for item in items],
        truncated=truncated,
    )


@router.post("/dev-tasks/{task_id}/workspace/write", response_model=WorkspaceWriteResponse)
async def write_dev_task_workspace_file(
    task_id: str,
    request: WorkspaceWriteRequest,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
) -> WorkspaceWriteResponse:
    """Write one bounded workspace file for a dev task."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    try:
        result = _workspace_files.write_file(
            workspace_root=_task_workspace_root(task),
            writable_paths=_task_writable_paths(task),
            path=request.path,
            content=request.content,
            overwrite=request.overwrite,
            create_parents=request.create_parents,
        )
    except (WorkspaceMutationError, WorkspacePathError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _serialize_workspace_write(result)


@router.post("/dev-tasks/{task_id}/workspace/patch", response_model=WorkspacePatchResponse)
async def patch_dev_task_workspace_file(
    task_id: str,
    request: WorkspacePatchRequest,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
) -> WorkspacePatchResponse:
    """Apply one deterministic bounded patch for a dev task."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    try:
        result = _workspace_files.patch_file(
            workspace_root=_task_workspace_root(task),
            writable_paths=_task_writable_paths(task),
            path=request.path,
            search_text=request.search_text,
            replace_text=request.replace_text,
        )
    except (WorkspaceMutationError, WorkspacePathError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _serialize_workspace_patch(result)


@router.get("/dev-tasks/{task_id}/runtime-events/stream")
async def stream_dev_task_runtime_events(
    task_id: str,
    after: int = 0,
    poll_interval_ms: int = 250,
    max_polls: int = 20,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    task_runtime: SandboxTaskRuntime = Depends(get_task_runtime),
) -> StreamingResponse:
    """Stream runtime events over Server-Sent Events."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    await _sync_task_status(
        task=task,
        project_scope=project_scope,
        session=session,
        task_runtime=task_runtime,
    )

    async def _event_stream():
        current_after = after
        polls = max(max_polls, 1)
        interval_seconds = max(poll_interval_ms, 0) / 1000
        for poll_index in range(polls):
            items = await task_runtime.list_runtime_events(task_id, after_sequence=current_after)
            if items:
                for item in items:
                    serialized = _serialize_runtime_event(item)
                    current_after = serialized.sequence_no
                    yield f"event: {serialized.event_kind}\ndata: {serialized.model_dump_json()}\n\n"
            else:
                yield f": keep-alive {poll_index}\n\n"
            if poll_index + 1 < polls and interval_seconds > 0:
                await asyncio.sleep(interval_seconds)

    return StreamingResponse(_event_stream(), media_type="text/event-stream")


@router.post("/dev-tasks/{task_id}/approval", response_model=DevTaskInfo)
async def apply_dev_task_patch(
    task_id: str,
    request: DevTaskApprovalRequest,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
    relay_config: WorkspaceApplyRelayConfig = Depends(get_workspace_apply_relay_config),
) -> DevTaskInfo:
    """Approve or reject one completed dev task patch."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    task = _as_dev_task_row(task)
    if task.status != "awaiting_approval":
        raise HTTPException(status_code=409, detail="Dev task is not awaiting approval")

    if request.approved:
        patch_path = _validate_task_patch_storage(task)
        target_workspace = _task_apply_target_workspace(task, relay_config)
        try:
            if target_workspace.mode == "relay":
                await _apply_patch_via_workspace_relay(
                    relay_config=relay_config,
                    workspace_path=target_workspace.workspace_path,
                    patch_path=patch_path,
                )
            else:
                _apply_patch_to_workspace(
                    workspace_path=target_workspace.workspace_path,
                    patch_path=patch_path,
                )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=409, detail=f"Workspace apply relay failed: {exc}") from exc
        except subprocess.CalledProcessError as exc:
            if target_workspace.mode == "local" and _workspace_already_matches_patch(
                workspace_path=target_workspace.workspace_path,
                patch_path=patch_path,
            ):
                logger.info(
                    "dev_task.patch_already_applied",
                    task_id=task_id,
                    project_id=project_scope,
                )
            else:
                raise HTTPException(status_code=409, detail=(exc.stderr or exc.stdout or str(exc))[:300]) from exc
        task.status = "applied"
        event_type = "applied"
    else:
        task.status = "rejected"
        event_type = "rejected"

    if task.finished_at is None:
        task.finished_at = _naive_utc_now()

    event = await create_dev_task_event(
        session,
        task_id=task_id,
        project_id=project_scope,
        event_type=event_type,
        payload=_build_event_payload(
            task,
            status=event_type,
            approved=request.approved,
            approved_by=request.approved_by,
            comment=request.comment,
        ),
    )
    await session.commit()
    sandbox_run = await get_sandbox_run(session, task_id=task_id)
    return _serialize_task(task, event, runtime=sandbox_run)


def create_app(
    *,
    session_factory,
    task_runtime: SandboxTaskRuntime | None = None,
    command_service: SandboxLocalCommandService | None = None,
    workspace_manager: DevTaskWorkspaceManager | None = None,
    sandbox_coding_backend: SandboxCodingBackendMode = "codex_cli",
    workspace_apply_relay_config: WorkspaceApplyRelayConfig | None = None,
) -> FastAPI:
    """Create the sandbox API app with injected DB session dependency."""
    app = FastAPI(title="OpenHive Sandbox", redirect_slashes=False)

    async def _get_db_session():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = _get_db_session
    effective_workspace_manager = workspace_manager or DevTaskWorkspaceManager()
    runtime = (
        task_runtime
        if task_runtime is not None
        else SandboxTaskRuntime(
            service=SandboxCommandService(
                session_factory=session_factory,
                codex_execution_mode=sandbox_coding_backend,
            )
        )
    )
    local_command_service = command_service or SandboxLocalCommandService()
    relay_config = workspace_apply_relay_config or WorkspaceApplyRelayConfig()
    app.dependency_overrides[get_task_runtime] = lambda: runtime
    app.dependency_overrides[get_workspace_manager] = lambda: effective_workspace_manager
    app.dependency_overrides[get_command_service] = lambda: local_command_service
    app.dependency_overrides[get_workspace_apply_relay_config] = lambda: relay_config
    app.include_router(sandbox_command_router)
    app.include_router(router)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {
            "status": "ok",
            "role": "sandbox",
        }

    return app
