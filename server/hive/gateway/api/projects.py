"""Projects API endpoints for Dashboard.

Provides read-only access to project data, metrics, and audit logs.
All endpoints require authentication and enforce PM-level access control.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select

from hive.db.models import Agent, AgentChange, AgentMetric, FeedbackQueue, Group, Project

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from packages.shared.api_types import (
        ChangeRecord,
        FeedbackRecord,
        MetricsData,
        ProjectDetail,
        ProjectSummary,
    )

logger = structlog.get_logger("hive.gateway.api.projects")

router = APIRouter(prefix="/api/projects", tags=["projects"])


# Dependency injection placeholders (will be set by app.py)
async def get_current_user():
    """Get current authenticated user from session."""
    raise NotImplementedError("Must be overridden by app.py")


async def get_db_session() -> AsyncSession:
    """Get database session."""
    raise NotImplementedError("Must be overridden by app.py")


@router.get("/", response_model=list[ProjectSummary])
async def list_projects(
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get list of projects accessible to current user."""
    from packages.shared.api_types import ProjectSummary

    user_id = current_user["feishu_user_id"]
    role = current_user["role"]

    # Admin sees all projects, PM sees only their own
    if role == "admin":
        stmt = select(Project).where(Project.status == "active")
    else:
        stmt = select(Project).where(
            Project.pm_feishu_user_id == user_id,
            Project.status == "active",
        )

    result = await session.execute(stmt)
    projects = result.scalars().all()

    summaries = []
    for proj in projects:
        # Get keeper status
        keeper_stmt = select(Agent).where(
            Agent.project_id == proj.id,
            Agent.agent_type == "keeper",
        )
        keeper_result = await session.execute(keeper_stmt)
        keeper = keeper_result.scalars().first()

        # Count scouts
        scout_stmt = select(func.count()).select_from(Group).where(Group.project_id == proj.id)
        scout_count = await session.scalar(scout_stmt) or 0

        # Get today's negative count (placeholder - would query metrics)
        today_negative = 0

        # Get pending feedback count
        feedback_stmt = (
            select(func.count())
            .select_from(FeedbackQueue)
            .where(
                FeedbackQueue.project_id == proj.id,
                FeedbackQueue.status == "pending",
            )
        )
        pending_feedback = await session.scalar(feedback_stmt) or 0

        summaries.append(
            ProjectSummary(
                project_id=proj.id,
                project_name=proj.name,
                status=proj.status,
                pm_feishu_user_id=proj.pm_feishu_user_id,
                keeper_status=keeper.status if keeper else "stopped",
                scout_count=scout_count,
                forager_status=None,  # TODO: get from forager manager
                today_negative_count=today_negative,
                pending_feedback_count=pending_feedback,
                created_at=proj.created_at,
            )
        )

    return summaries


@router.get("/{project_id}", response_model=ProjectDetail)
async def get_project_detail(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get detailed project information."""
    from packages.shared.api_types import AgentStatus, ChangeRecord, ProjectDetail, ScoutInfo

    # Check access
    user_id = current_user["feishu_user_id"]
    role = current_user["role"]

    stmt = select(Project).where(Project.id == project_id)
    result = await session.execute(stmt)
    project = result.scalars().first()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if role != "admin" and project.pm_feishu_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Get all agents
    agents_stmt = select(Agent).where(Agent.project_id == project_id)
    agents_result = await session.execute(agents_stmt)
    agents = agents_result.scalars().all()

    agent_statuses = [
        AgentStatus(
            agent_id=agent.agent_id,
            agent_type=agent.agent_type,
            status=agent.status,
            last_active=agent.last_active,
            error_message=None,
        )
        for agent in agents
    ]

    # Get scouts
    scouts_stmt = select(Group).where(Group.project_id == project_id)
    scouts_result = await session.execute(scouts_stmt)
    scouts = scouts_result.scalars().all()

    scout_infos = [
        ScoutInfo(
            agent_id=f"scout:{project_id}:{scout.group_id}",
            group_id=scout.group_id,
            group_name=scout.group_name,
            group_type=scout.group_type,
            status="active",  # TODO: get from agent status
            installed_skills=[],  # TODO: parse from config
            created_at=scout.created_at,
        )
        for scout in scouts
    ]

    # Get recent changes
    changes_stmt = (
        select(AgentChange)
        .where(AgentChange.project_id == project_id)
        .order_by(AgentChange.created_at.desc())
        .limit(10)
    )
    changes_result = await session.execute(changes_stmt)
    changes = changes_result.scalars().all()

    change_records = [
        ChangeRecord(
            change_id=str(change.id),
            project_id=change.project_id,
            change_type=change.change_type,
            description=change.description,
            triggered_by=change.triggered_by,
            status=change.status,
            diff_content=change.diff_content,
            created_at=change.created_at,
            applied_at=change.applied_at,
        )
        for change in changes
    ]

    return ProjectDetail(
        project_id=project.id,
        project_name=project.name,
        status=project.status,
        pm_feishu_user_id=project.pm_feishu_user_id,
        created_at=project.created_at,
        agents=agent_statuses,
        scouts=scout_infos,
        recent_changes=change_records,
    )


@router.get("/{project_id}/metrics", response_model=MetricsData)
async def get_project_metrics(
    project_id: str,
    metric_name: str = "negative_count",
    days: int = 7,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get time series metrics for trend charts."""
    from packages.shared.api_types import MetricsData, MetricsDataPoint

    # Check access
    user_id = current_user["feishu_user_id"]
    role = current_user["role"]

    stmt = select(Project).where(Project.id == project_id)
    result = await session.execute(stmt)
    project = result.scalars().first()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if role != "admin" and project.pm_feishu_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Query metrics
    start_date = datetime.now() - timedelta(days=days)
    metrics_stmt = (
        select(AgentMetric)
        .where(
            AgentMetric.project_id == project_id,
            AgentMetric.metric_name == metric_name,
            AgentMetric.timestamp >= start_date,
        )
        .order_by(AgentMetric.timestamp)
    )
    metrics_result = await session.execute(metrics_stmt)
    metrics = metrics_result.scalars().all()

    # Group by date
    data_by_date: dict[str, int] = {}
    for metric in metrics:
        date_str = metric.timestamp.date().isoformat()
        data_by_date[date_str] = data_by_date.get(date_str, 0) + metric.value

    data_points = [MetricsDataPoint(date=date, value=value) for date, value in sorted(data_by_date.items())]

    total = sum(point.value for point in data_points)

    return MetricsData(
        metric_name=metric_name,
        data_points=data_points,
        total=total,
    )


@router.get("/{project_id}/changes", response_model=list[ChangeRecord])
async def get_project_changes(
    project_id: str,
    change_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get change history with optional filtering."""
    from packages.shared.api_types import ChangeRecord

    # Check access
    user_id = current_user["feishu_user_id"]
    role = current_user["role"]

    stmt = select(Project).where(Project.id == project_id)
    result = await session.execute(stmt)
    project = result.scalars().first()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if role != "admin" and project.pm_feishu_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Build query
    changes_stmt = select(AgentChange).where(AgentChange.project_id == project_id)

    if change_type:
        changes_stmt = changes_stmt.where(AgentChange.change_type == change_type)

    changes_stmt = changes_stmt.order_by(AgentChange.created_at.desc()).limit(limit).offset(offset)

    changes_result = await session.execute(changes_stmt)
    changes = changes_result.scalars().all()

    return [
        ChangeRecord(
            change_id=str(change.id),
            project_id=change.project_id,
            change_type=change.change_type,
            description=change.description,
            triggered_by=change.triggered_by,
            status=change.status,
            diff_content=change.diff_content,
            created_at=change.created_at,
            applied_at=change.applied_at,
        )
        for change in changes
    ]


@router.get("/{project_id}/feedback", response_model=list[FeedbackRecord])
async def get_project_feedback(
    project_id: str,
    status: str | None = None,
    limit: int = 50,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get feedback queue records."""
    from packages.shared.api_types import FeedbackRecord

    # Check access
    user_id = current_user["feishu_user_id"]
    role = current_user["role"]

    stmt = select(Project).where(Project.id == project_id)
    result = await session.execute(stmt)
    project = result.scalars().first()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if role != "admin" and project.pm_feishu_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Build query
    feedback_stmt = select(FeedbackQueue).where(FeedbackQueue.project_id == project_id)

    if status:
        feedback_stmt = feedback_stmt.where(FeedbackQueue.status == status)

    feedback_stmt = feedback_stmt.order_by(FeedbackQueue.created_at.desc()).limit(limit)

    feedback_result = await session.execute(feedback_stmt)
    feedbacks = feedback_result.scalars().all()

    return [
        FeedbackRecord(
            feedback_id=str(feedback.id),
            project_id=feedback.project_id,
            group_id=feedback.group_id,
            raw_content=feedback.raw_content,
            feedback_type=feedback.feedback_type,
            severity=feedback.severity,
            status=feedback.status,
            created_at=feedback.created_at,
            processed_at=feedback.processed_at,
        )
        for feedback in feedbacks
    ]
