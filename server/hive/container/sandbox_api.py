"""Sandbox dev-task API skeleton.

This module provides the MVP control-plane endpoints for Keeper-driven
development tasks. It persists task metadata and lifecycle events but does not
yet launch a real coding backend.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

from hive.db.queries import (
    create_dev_task,
    create_dev_task_event,
    get_dev_task,
    list_dev_task_events,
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
    backend: Literal["codex", "claude_code"]
    task_type: str = Field(min_length=1, max_length=32)
    network_mode: Literal["disabled", "allowlisted"] = "disabled"
    target_paths: list[str] = Field(default_factory=list)
    prompt: str = Field(min_length=1)
    acceptance_criteria: list[str] = Field(default_factory=list)
    workspace_path: str | None = None


class DevTaskEventInfo(BaseModel):
    """Typed response model for one lifecycle event."""

    id: int
    event_type: str
    payload: dict[str, object] = Field(default_factory=dict)
    created_at: datetime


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
    workspace_path: str | None = None
    target_paths: list[str] = Field(default_factory=list)
    prompt: str
    acceptance_criteria: list[str] = Field(default_factory=list)
    result_summary: str | None = None
    patch_manifest: dict[str, object] | None = None
    test_summary: dict[str, object] | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    latest_event: DevTaskEventInfo | None = None


router = APIRouter(tags=["sandbox-dev-tasks"], redirect_slashes=False)


async def get_db_session() -> AsyncSession:
    """Get database session."""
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


def _serialize_task(row: object, latest_event: object | None) -> DevTaskInfo:
    return DevTaskInfo(
        id=str(row.id),
        project_id=str(row.project_id),
        requested_by=str(row.requested_by),
        requested_via_agent_id=str(row.requested_via_agent_id),
        backend=str(row.backend),
        task_type=str(row.task_type),
        status=str(row.status),
        network_mode=str(row.network_mode),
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
    )


@router.post(
    "/dev-tasks",
    response_model=DevTaskInfo,
    status_code=status.HTTP_201_CREATED,
)
async def post_dev_task(
    request: DevTaskCreateRequest,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
) -> DevTaskInfo:
    """Create a queued dev task and its initial lifecycle event."""
    if request.project_id != project_scope:
        raise HTTPException(status_code=403, detail="Project scope mismatch")

    task = await create_dev_task(
        session,
        project_id=request.project_id,
        requested_by=request.requested_by,
        requested_via_agent_id=request.requested_via_agent_id,
        backend=request.backend,
        task_type=request.task_type,
        network_mode=request.network_mode,
        target_paths=request.target_paths,
        prompt=request.prompt,
        acceptance_criteria=request.acceptance_criteria,
        workspace_path=request.workspace_path,
    )
    event = await create_dev_task_event(
        session,
        task_id=task.id,
        project_id=request.project_id,
        event_type="created",
        payload={"status": "queued", "backend": request.backend},
    )
    await session.commit()
    return _serialize_task(task, event)


@router.get("/dev-tasks/{task_id}", response_model=DevTaskInfo)
async def fetch_dev_task(
    task_id: str,
    project_scope: str = Depends(_require_project_scope),
    session: AsyncSession = Depends(get_db_session),
) -> DevTaskInfo:
    """Return one dev task and its latest lifecycle event within project scope."""
    task = await get_dev_task(session, project_id=project_scope, task_id=task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Dev task not found")

    events = await list_dev_task_events(session, project_id=project_scope, task_id=task_id)
    latest_event = events[-1] if events else None
    return _serialize_task(task, latest_event)


def create_app(*, session_factory) -> FastAPI:
    """Create the sandbox API app with injected DB session dependency."""
    app = FastAPI(title="OpenHive Sandbox", redirect_slashes=False)

    async def _get_db_session():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = _get_db_session
    app.include_router(router)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {
            "status": "ok",
            "role": "sandbox",
        }

    return app
