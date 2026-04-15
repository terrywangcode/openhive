"""Sandbox dev-task API for Keeper-driven coding tasks."""

from __future__ import annotations

import asyncio
import base64
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, status
from packages.shared.api_types import (
    DevTaskArtifactReadyEventInfo,
    DevTaskLifecycleEventInfo,
    DevTaskRuntimeEventInfo,
    DevTaskRuntimeEventPage,
    DevTaskStderrEventInfo,
    DevTaskStdoutEventInfo,
    FlatMap,
    JsonMap,
)
from pydantic import BaseModel, Field
from starlette.responses import StreamingResponse

from hive.container.dev_task_backends import BackendArtifact, BackendStatus, DevTaskSpec
from hive.container.dev_task_runtime import SandboxTaskRuntime
from hive.container.dev_task_workspace import DevTaskWorkspaceManager
from hive.db.queries import (
    CapabilityBundleAssignmentRecord,
    ExtensionAssignmentRecord,
    create_dev_task,
    create_dev_task_event,
    get_dev_task,
    get_sandbox_run,
    list_dev_task_events,
    list_effective_capability_bundle_assignments,
    list_effective_extension_assignments,
)
from hive.recipes import BUILTIN_RECIPE_REGISTRY, ResolvedRecipeSelection
from hive.sandbox.api import get_command_service
from hive.sandbox.api import router as sandbox_command_router
from hive.sandbox.local_command_service import SandboxLocalCommandService
from hive.sandbox.service import SandboxCodingBackendMode, SandboxCommandService
from hive.sandbox.workspace_files import (
    WorkspaceFileEntry,
    WorkspaceFileService,
    WorkspaceMutationError,
    WorkspacePatchResult,
    WorkspacePathError,
    WorkspaceSearchHit,
    WorkspaceWriteResult,
)

try:
    from sqlalchemy.ext.asyncio import AsyncSession
except ImportError:  # pragma: no cover
    AsyncSession = object  # type: ignore[assignment,misc]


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
    workspace_path: str | None = None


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


router = APIRouter(tags=["sandbox-dev-tasks"], redirect_slashes=False)
_workspace_files = WorkspaceFileService()


async def get_db_session() -> AsyncSession:
    """Get database session."""
    raise NotImplementedError("Must be overridden by sandbox app wiring")


def get_task_runtime() -> SandboxTaskRuntime:
    """Get sandbox task runtime."""
    raise NotImplementedError("Must be overridden by sandbox app wiring")


def _require_project_scope(x_project_id: str | None = Header(default=None)) -> str:
    """Require the caller to declare project scope explicitly."""
    if not x_project_id:
        raise HTTPException(status_code=400, detail="Missing X-Project-Id header")
    return x_project_id


def _serialize_event(row: object) -> DevTaskEventInfo:
    return DevTaskEventInfo(
        id=int(row.id),
        event_type=str(row.event_type),
        payload=dict(row.payload or {}),
        created_at=row.created_at,
    )


def _serialize_runtime(row: object | None) -> DevTaskRuntimeInfo | None:
    if row is None:
        return None
    backend_run_id = getattr(row, "backend_run_id", None)
    status = getattr(row, "status", None)
    execution_class = getattr(row, "execution_class", None)
    if not isinstance(backend_run_id, str) or not isinstance(status, str) or not isinstance(execution_class, str):
        return None
    return DevTaskRuntimeInfo(
        backend_run_id=backend_run_id,
        status=status,
        execution_class=execution_class,
        pid=getattr(row, "pid", None),
        workspace_path=getattr(row, "workspace_path", None),
        artifact_root=getattr(row, "artifact_root", None),
        log_root=getattr(row, "log_root", None),
        last_heartbeat=getattr(row, "last_heartbeat", None),
        started_at=getattr(row, "started_at", None),
        finished_at=getattr(row, "finished_at", None),
    )


def _serialize_task(row: object, latest_event: object | None, *, runtime: object | None = None) -> DevTaskInfo:
    return DevTaskInfo(
        id=str(row.id),
        project_id=str(row.project_id),
        requested_by=str(row.requested_by),
        requested_via_agent_id=str(row.requested_via_agent_id),
        backend=str(row.backend),
        task_type=str(row.task_type),
        status=str(row.status),
        network_mode=str(row.network_mode),
        recipe_id=str(row.recipe_id) if getattr(row, "recipe_id", None) else None,
        execution_profile_id=(str(row.execution_profile_id) if getattr(row, "execution_profile_id", None) else None),
        workspace_path=row.workspace_path,
        target_paths=list(row.target_paths or []),
        prompt=str(row.prompt),
        acceptance_criteria=list(row.acceptance_criteria or []),
        result_summary=row.result_summary,
        patch_manifest=dict(row.patch_manifest) if row.patch_manifest else None,
        test_summary=dict(row.test_summary) if row.test_summary else None,
        created_at=row.created_at,
        started_at=row.started_at,
        finished_at=row.finished_at,
        latest_event=_serialize_event(latest_event) if latest_event is not None else None,
        runtime=_serialize_runtime(runtime),
    )


def _serialize_artifact(row: object) -> DevTaskArtifactInfo:
    return DevTaskArtifactInfo(
        artifact_id=str(row.artifact_id),
        kind=str(row.kind),
        path=str(row.path),
        size_bytes=int(row.size_bytes),
        summary=str(row.summary) if row.summary is not None else None,
        metadata=dict(row.metadata or {}),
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


def _serialize_runtime_event(row: object) -> DevTaskRuntimeEventInfo:
    event_kind = str(row.event_kind)
    payload = dict(row.payload or {})

    if event_kind == "lifecycle":
        return DevTaskLifecycleEventInfo(
            sequence_no=int(row.sequence_no),
            event_kind="lifecycle",
            created_at=row.created_at,
            payload=payload,
        )
    if event_kind == "stdout":
        return DevTaskStdoutEventInfo(
            sequence_no=int(row.sequence_no),
            event_kind="stdout",
            created_at=row.created_at,
            payload=payload,
        )
    if event_kind == "stderr":
        return DevTaskStderrEventInfo(
            sequence_no=int(row.sequence_no),
            event_kind="stderr",
            created_at=row.created_at,
            payload=payload,
        )
    if event_kind == "artifact_ready":
        return DevTaskArtifactReadyEventInfo(
            sequence_no=int(row.sequence_no),
            event_kind="artifact_ready",
            created_at=row.created_at,
            payload=payload,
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
            "metadata": artifact.metadata,
        }
        for artifact in artifacts
    ]


def _build_recipe_preview_artifact(task: object, *, artifact_root: Path) -> BackendArtifact | None:
    recipe_id = getattr(task, "recipe_id", None)
    if not recipe_id:
        return None
    recipe_spec = BUILTIN_RECIPE_REGISTRY.get(str(recipe_id))
    if recipe_spec is None:
        return None

    preview = BUILTIN_RECIPE_REGISTRY.build_preview_artifact(
        str(recipe_id),
        objective=str(getattr(task, "prompt", "")),
        target_paths=[str(item) for item in list(getattr(task, "target_paths", []) or [])],
        acceptance_criteria=[str(item) for item in list(getattr(task, "acceptance_criteria", []) or [])],
    )
    preview_path = artifact_root / preview.relative_path
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    preview_path.write_text(preview.content, encoding="utf-8")
    return BackendArtifact(
        task_id=str(task.id),
        kind="summary",
        path=str(preview_path),
        summary=preview.summary,
        metadata={
            "recipe_id": str(recipe_id),
            "execution_profile_id": (
                str(task.execution_profile_id) if getattr(task, "execution_profile_id", None) else None
            ),
            "preview": True,
        },
    )


def _build_artifact_lineage(
    task: object,
    *,
    extension_assignments: list[ExtensionAssignmentRecord],
    capability_bundle_assignments: list[CapabilityBundleAssignmentRecord],
) -> JsonMap:
    recipe_id = getattr(task, "recipe_id", None)
    recipe_spec = BUILTIN_RECIPE_REGISTRY.get(str(recipe_id)) if recipe_id else None
    capability_ids = list(recipe_spec.required_capability_ids) if recipe_spec is not None else []
    return {
        "task": {
            "task_id": str(task.id),
            "project_id": str(task.project_id),
            "task_type": str(task.task_type),
            "requested_via_agent_id": str(task.requested_via_agent_id),
        },
        "recipe": {
            "recipe_id": str(recipe_id) if recipe_id else None,
            "execution_profile_id": (
                str(task.execution_profile_id) if getattr(task, "execution_profile_id", None) else None
            ),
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
        metadata=metadata,
    )


def _apply_runtime_status(task: object, runtime_status: BackendStatus) -> None:
    task.status = runtime_status.state
    if runtime_status.state == "running" and task.started_at is None:
        task.started_at = runtime_status.updated_at
    if runtime_status.state in {"completed", "failed", "cancelled", "stale"}:
        if task.finished_at is None:
            task.finished_at = runtime_status.updated_at
        if runtime_status.summary:
            task.result_summary = runtime_status.summary


def _task_patch_path(task: object) -> str | None:
    manifest = task.patch_manifest if isinstance(task.patch_manifest, dict) else {}
    patch_path = manifest.get("patch_path")
    return patch_path if isinstance(patch_path, str) and patch_path else None


def _task_changed_files(task: object) -> list[str]:
    manifest = task.patch_manifest if isinstance(task.patch_manifest, dict) else {}
    raw_changed_files = manifest.get("changed_files")
    if not isinstance(raw_changed_files, list):
        return []
    return [str(item) for item in raw_changed_files if isinstance(item, str)]


def _task_artifact_count(task: object) -> int:
    manifest = task.patch_manifest if isinstance(task.patch_manifest, dict) else {}
    artifacts = manifest.get("artifacts")
    return len(artifacts) if isinstance(artifacts, list) else 0


def _task_duration_ms(task: object) -> int | None:
    if task.started_at is None or task.finished_at is None:
        return None
    return max(int((task.finished_at - task.started_at).total_seconds() * 1000), 0)


def _build_event_payload(
    task: object,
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
        "backend": str(task.backend),
        "network_mode": str(task.network_mode),
        "workspace_path": str(task.workspace_path) if task.workspace_path else None,
        "recipe_id": str(task.recipe_id) if getattr(task, "recipe_id", None) else None,
        "execution_profile_id": (
            str(task.execution_profile_id) if getattr(task, "execution_profile_id", None) else None
        ),
        "target_count": len(list(task.target_paths or [])),
        "changed_file_count": len(_task_changed_files(task)),
        "artifact_count": _task_artifact_count(task),
        "patch_path": _task_patch_path(task),
    }
    if backend_state is not None:
        payload["backend_state"] = backend_state
    if summary:
        payload["summary"] = summary
    if task.result_summary:
        payload["result_summary"] = str(task.result_summary)
    if error:
        payload["error_summary"] = error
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
    task: object,
    task_runtime: SandboxTaskRuntime,
    session: AsyncSession,
) -> None:
    artifacts = await task_runtime.collect_artifacts(str(task.id))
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
        project_id=str(task.project_id),
        agent_id=str(task.requested_via_agent_id),
    )
    capability_bundle_assignments = await list_effective_capability_bundle_assignments(
        session,
        project_id=str(task.project_id),
        agent_id=str(task.requested_via_agent_id),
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

    task.patch_manifest = {
        "artifacts": _artifact_payload(artifacts),
        "patch_path": patch_artifact.path if patch_artifact is not None else None,
        "changed_files": list(changed_files_artifact.metadata.get("files", []))
        if changed_files_artifact is not None
        else [],
        "artifact_count": len(artifacts),
        "changed_file_count": len(list(changed_files_artifact.metadata.get("files", [])))
        if changed_files_artifact is not None
        else 0,
    }

    if test_summary_artifact is not None:
        task.test_summary = {
            "path": test_summary_artifact.path,
            "summary": test_summary_artifact.summary,
            "metadata": test_summary_artifact.metadata,
        }


async def _finalize_runtime_status(
    task: object,
    runtime_status: BackendStatus,
    task_runtime: SandboxTaskRuntime,
    session: AsyncSession,
) -> str:
    _apply_runtime_status(task, runtime_status)
    if runtime_status.state not in {"completed", "failed", "cancelled", "stale"}:
        return runtime_status.state

    await _persist_runtime_artifacts(task, task_runtime, session)
    if runtime_status.state == "completed" and _task_patch_path(task):
        task.status = "awaiting_approval"
        return "awaiting_approval"
    return runtime_status.state


async def _sync_task_status(
    *,
    task: object,
    project_scope: str,
    session: AsyncSession,
    task_runtime: SandboxTaskRuntime,
) -> object | None:
    runtime_status = None
    if task.status in {"queued", "running"}:
        runtime_status = await task_runtime.poll_task(str(task.id))
    if runtime_status is not None and runtime_status.state != task.status:
        event_type = await _finalize_runtime_status(task, runtime_status, task_runtime, session)
        latest_event = await create_dev_task_event(
            session,
            task_id=str(task.id),
            project_id=project_scope,
            event_type=event_type,
            payload=_build_event_payload(
                task,
                status=event_type,
                backend_state=runtime_status.state,
                summary=runtime_status.summary,
                error=runtime_status.error,
            ),
        )
        await session.commit()
        return latest_event
    events = await list_dev_task_events(session, project_id=project_scope, task_id=str(task.id))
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


def _task_layout_for_task(task: object):
    return DevTaskWorkspaceManager().resolve_task_layout(str(task.id))


def _task_workspace_root(task: object) -> str:
    workspace_path = getattr(task, "workspace_path", None)
    if not workspace_path:
        raise HTTPException(status_code=409, detail="Dev task workspace is unavailable")
    return str(workspace_path)


def _task_apply_target_workspace(task: object) -> str:
    layout = _task_layout_for_task(task)
    source_workspace_path = DevTaskWorkspaceManager().source_workspace_path_for_layout(layout)
    if source_workspace_path:
        return source_workspace_path
    return _task_workspace_root(task)


def _task_writable_paths(task: object) -> list[str]:
    target_paths = list(getattr(task, "target_paths", []) or [])
    if target_paths:
        return [str(item) for item in target_paths]
    return ["."]


def _validate_task_patch_storage(task: object) -> str:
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
) -> DevTaskInfo:
    """Create a queued dev task and its initial lifecycle event."""
    if request.project_id != project_scope:
        raise HTTPException(status_code=403, detail="Project scope mismatch")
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
        workspace_path=request.workspace_path,
    )
    task.workspace_path = _default_workspace_repo_path(task.id)
    task.recipe_id = recipe_selection.recipe.recipe_id if recipe_selection is not None else None
    task.execution_profile_id = recipe_selection.execution_profile_id if recipe_selection is not None else None
    event = await create_dev_task_event(
        session,
        task_id=task.id,
        project_id=request.project_id,
        event_type="created",
        payload=_build_event_payload(task, status="queued"),
    )

    try:
        runtime_status = await task_runtime.start_task(
            DevTaskSpec(
                task_id=task.id,
                project_id=request.project_id,
                requested_by=request.requested_by,
                requested_via_agent_id=request.requested_via_agent_id,
                backend=request.backend,
                task_type=request.task_type,
                network_mode=request.network_mode,
                workspace_path=str(task.workspace_path),
                recipe_id=task.recipe_id,
                execution_profile_id=task.execution_profile_id,
                target_paths=request.target_paths,
                prompt=request.prompt,
                acceptance_criteria=request.acceptance_criteria,
                source_workspace_path=request.workspace_path,
            )
        )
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
        event_type = await _finalize_runtime_status(task, runtime_status, task_runtime, session)
        event = await create_dev_task_event(
            session,
            task_id=task.id,
            project_id=request.project_id,
            event_type=event_type,
            payload=_build_event_payload(
                task,
                status=event_type,
                backend_state=runtime_status.state,
                summary=runtime_status.summary,
                error=runtime_status.error,
            ),
        )
    else:
        task.status = "queued"
    await session.commit()
    sandbox_run = await get_sandbox_run(session, task_id=str(task.id))
    return _serialize_task(task, event, runtime=sandbox_run)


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

    latest_event = await _sync_task_status(
        task=task,
        project_scope=project_scope,
        session=session,
        task_runtime=task_runtime,
    )
    sandbox_run = await get_sandbox_run(session, task_id=task_id)
    return _serialize_task(task, latest_event, runtime=sandbox_run)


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
        metadata=artifact.metadata,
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
) -> DevTaskInfo:
    """Approve or reject one completed dev task patch."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")
    if task.status != "awaiting_approval":
        raise HTTPException(status_code=409, detail="Dev task is not awaiting approval")

    if request.approved:
        patch_path = _validate_task_patch_storage(task)
        target_workspace_path = _task_apply_target_workspace(task)
        if not target_workspace_path:
            raise HTTPException(status_code=409, detail="Dev task workspace is unavailable")
        try:
            _apply_patch_to_workspace(workspace_path=target_workspace_path, patch_path=patch_path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except subprocess.CalledProcessError as exc:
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
    sandbox_coding_backend: SandboxCodingBackendMode = "codex_cli",
) -> FastAPI:
    """Create the sandbox API app with injected DB session dependency."""
    app = FastAPI(title="OpenHive Sandbox", redirect_slashes=False)

    async def _get_db_session():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = _get_db_session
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
    app.dependency_overrides[get_task_runtime] = lambda: runtime
    app.dependency_overrides[get_command_service] = lambda: local_command_service
    app.include_router(sandbox_command_router)
    app.include_router(router)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {
            "status": "ok",
            "role": "sandbox",
        }

    return app
