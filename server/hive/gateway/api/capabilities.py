"""Capability bundle APIs for operator-facing assignment flows."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal, Protocol, cast

from fastapi import APIRouter, Depends, HTTPException
from packages.shared.api_types import (
    AssignCapabilityBundleRequest,
    CapabilityBundleRecord,
    ListCapabilityBundlesResponse,
    ProjectCapabilityBundleAssignment,
)
from sqlalchemy import select

from hive.capabilities import BUILTIN_CAPABILITY_BUNDLE_REGISTRY
from hive.db.models import Agent, CapabilityBundleAssignment, Project
from hive.extensions.hub import LocalExtensionMarketplaceService
from hive.extensions.policy import capability_bundle_assignment_decision

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/capabilities", tags=["capabilities"], redirect_slashes=False)

type _CapabilityBundleAssignmentType = Literal["project", "agent"]


class _CapabilityBundleAssignmentRow(Protocol):
    project_id: str
    bundle_id: str
    assignment_type: str
    agent_id: str | None
    assigned_at: datetime
    assigned_by: str


class _AgentRow(Protocol):
    project_id: str


def _as_capability_bundle_assignment_row(row: CapabilityBundleAssignment) -> _CapabilityBundleAssignmentRow:
    return cast(_CapabilityBundleAssignmentRow, row)


def _serialize_assignment_type(value: object) -> _CapabilityBundleAssignmentType:
    if value in {"project", "agent"}:
        return cast(_CapabilityBundleAssignmentType, value)
    raise ValueError(f"Unsupported capability bundle assignment type: {value!r}")


async def get_current_user() -> dict:
    """Get current authenticated user from session."""
    raise NotImplementedError("Must be overridden by main.py")


async def get_db_session() -> AsyncSession:
    """Get database session."""
    raise NotImplementedError("Must be overridden by main.py")


def get_extension_marketplace_service() -> LocalExtensionMarketplaceService:
    """Get the local extension marketplace service for bundle policy checks."""
    raise NotImplementedError("Must be overridden by main.py")


@router.get("/bundles", response_model=ListCapabilityBundlesResponse)
async def list_capability_bundles(
    _current_user: dict = Depends(get_current_user),
) -> ListCapabilityBundlesResponse:
    items = [
        CapabilityBundleRecord(
            bundle_id=spec.bundle_id,
            display_name=spec.display_name,
            description=spec.description,
            capability_ids=list(spec.capability_ids),
            suggested_extension_ids=list(spec.suggested_extension_ids),
        )
        for spec in BUILTIN_CAPABILITY_BUNDLE_REGISTRY.list()
    ]
    return ListCapabilityBundlesResponse(items=items, total=len(items))


@router.post("/bundles/assign", response_model=ProjectCapabilityBundleAssignment)
async def assign_capability_bundle(
    request: AssignCapabilityBundleRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    marketplace_service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> ProjectCapabilityBundleAssignment:
    await _get_project_for_user(request.project_id, current_user, session)
    if request.assignment_type == "agent":
        assert request.agent_id is not None
        await _get_agent_for_project(
            agent_id=request.agent_id,
            project_id=request.project_id,
            session=session,
        )

    bundle = BUILTIN_CAPABILITY_BUNDLE_REGISTRY.get(request.bundle_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Capability bundle not found")
    enabled_extension_ids = {
        item.extension_id
        for item in marketplace_service.list_installed_extensions()
        if item.enabled
    }
    decision = capability_bundle_assignment_decision(
        bundle,
        enabled_extension_ids=enabled_extension_ids,
    )
    if not decision.allow:
        raise HTTPException(status_code=409, detail=decision.model_dump(mode="json"))

    target_agent_id = request.agent_id or ""
    result = await session.execute(
        select(CapabilityBundleAssignment).where(
            CapabilityBundleAssignment.project_id == request.project_id,
            CapabilityBundleAssignment.bundle_id == request.bundle_id,
            CapabilityBundleAssignment.assignment_type == request.assignment_type,
            CapabilityBundleAssignment.agent_id == target_agent_id,
        )
    )
    assignment = result.scalars().first()
    assigned_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)

    if assignment is None:
        assignment = CapabilityBundleAssignment(
            project_id=request.project_id,
            bundle_id=request.bundle_id,
            assignment_type=request.assignment_type,
            agent_id=target_agent_id,
            assigned_by=current_user["user_id"],
            assigned_at=assigned_at,
        )
        session.add(assignment)
    else:
        assignment_row = _as_capability_bundle_assignment_row(assignment)
        assignment_row.assigned_by = current_user["user_id"]
        assignment_row.assigned_at = assigned_at

    await session.commit()
    return _serialize_assignment(assignment)


async def _get_project_for_user(
    project_id: str,
    current_user: dict,
    session: AsyncSession,
) -> Project:
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if current_user["role"] != "admin" and project.pm_user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")
    return project


async def _get_agent_for_project(
    *,
    agent_id: str,
    project_id: str,
    session: AsyncSession,
) -> Agent:
    agent = await session.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    agent_row = cast(_AgentRow, agent)
    if agent_row.project_id != project_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


def _serialize_assignment(
    assignment: CapabilityBundleAssignment,
) -> ProjectCapabilityBundleAssignment:
    assignment_row = _as_capability_bundle_assignment_row(assignment)
    bundle = BUILTIN_CAPABILITY_BUNDLE_REGISTRY.resolve(assignment_row.bundle_id)
    return ProjectCapabilityBundleAssignment(
        project_id=assignment_row.project_id,
        bundle_id=assignment_row.bundle_id,
        assignment_type=_serialize_assignment_type(assignment_row.assignment_type),
        agent_id=assignment_row.agent_id or None,
        capability_ids=list(bundle.capability_ids),
        assigned_at=assignment_row.assigned_at,
        assigned_by=assignment_row.assigned_by,
    )
