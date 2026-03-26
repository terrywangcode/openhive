"""Projects API endpoints for Dashboard.

Provides read-only access to project data, metrics, and audit logs.
All endpoints require authentication and enforce PM-level access control.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import structlog
from fastapi import APIRouter, Depends, HTTPException
from packages.shared.api_types import (
    AgentStatus,
    ChangeRecord,
    ChannelConfig,
    CreateProjectRequest,
    FeedbackRecord,
    MetricsData,
    MetricsDataPoint,
    ProjectDetail,
    ProjectSummary,
    ScoutInfo,
    TestChannelRequest,
    UpdateChannelRequest,
)
from sqlalchemy import func, select

from hive.db.models import Agent, AgentChange, AgentMetric, FeedbackQueue, Group, Project

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("hive.gateway.api.projects")

router = APIRouter(prefix="/api/projects", tags=["projects"])


# Dependency injection placeholders (overridden by app.py via dependency_overrides)
async def get_current_user() -> dict:
    """Get current authenticated user from session."""
    raise NotImplementedError("Must be overridden by app.py")


async def get_db_session() -> AsyncSession:
    """Get database session."""
    raise NotImplementedError("Must be overridden by app.py")


def get_pool():
    """Get the AgentPool instance."""
    raise NotImplementedError("Must be overridden by main.py")


def get_workspace():
    """Get the workspace Path."""
    raise NotImplementedError("Must be overridden by main.py")


def get_encryption_key() -> str:
    """Get the secret key used for encrypting channel credentials."""
    raise NotImplementedError("Must be overridden by main.py")


def get_project_ws_manager():
    """Get the ProjectWSManager for starting per-project WebSocket connections."""
    raise NotImplementedError("Must be overridden by main.py")


@router.get("/", response_model=list[ProjectSummary])
async def list_projects(
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get list of projects accessible to current user."""
    user_id = current_user["user_id"]
    role = current_user["role"]

    if role == "admin":
        stmt = select(Project).where(Project.status == "active")
    else:
        stmt = select(Project).where(
            Project.pm_user_id == user_id,
            Project.status == "active",
        )

    result = await session.execute(stmt)
    projects = result.scalars().all()

    summaries = []
    for proj in projects:
        keeper_stmt = select(Agent).where(
            Agent.project_id == proj.id,
            Agent.role == "keeper",
        )
        keeper_result = await session.execute(keeper_stmt)
        keeper = keeper_result.scalars().first()

        scout_stmt = select(func.count()).select_from(Group).where(Group.project_id == proj.id)
        scout_count = await session.scalar(scout_stmt) or 0

        feedback_stmt = (
            select(func.count())
            .select_from(FeedbackQueue)
            .where(
                FeedbackQueue.project_id == proj.id,
                FeedbackQueue.processed == False,  # noqa: E712
            )
        )
        pending_feedback = await session.scalar(feedback_stmt) or 0

        summaries.append(
            ProjectSummary(
                project_id=proj.id,
                project_name=proj.name,
                status=proj.status,
                pm_user_id=proj.pm_user_id or "",
                keeper_status=keeper.status if keeper else "stopped",
                scout_count=scout_count,
                forager_status=None,
                today_negative_count=0,
                pending_feedback_count=pending_feedback,
                created_at=proj.created_at,
            )
        )

    return summaries


@router.post("/", response_model=ProjectSummary, status_code=201)
async def create_project(
    request: CreateProjectRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    pool=Depends(get_pool),
    workspace: Path = Depends(get_workspace),
):
    """Create a new project and initialise its Keeper agent."""
    from hive.gateway.project_service import activate_keeper
    from hive.gateway.project_service import create_project as _create_project

    pm_user_id = current_user["user_id"]

    project_id = await _create_project(
        project_name=request.project_name,
        keywords=request.keywords,
        pm_user_id=pm_user_id,
        session=session,
        workspace=workspace,
    )
    await activate_keeper(project_id=project_id, pool=pool, workspace=workspace)

    result = await session.execute(select(Project).where(Project.id == project_id))
    project = result.scalars().first()

    return ProjectSummary(
        project_id=project.id,
        project_name=project.name,
        status=project.status,
        pm_user_id=project.pm_user_id or "",
        keeper_status="active",
        scout_count=0,
        forager_status=None,
        today_negative_count=0,
        pending_feedback_count=0,
        created_at=project.created_at,
    )


@router.get("/{project_id}", response_model=ProjectDetail)
async def get_project_detail(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Get detailed project information."""
    user_id = current_user["user_id"]
    role = current_user["role"]

    result = await session.execute(select(Project).where(Project.id == project_id))
    project = result.scalars().first()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if role != "admin" and project.pm_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    agents_result = await session.execute(
        select(Agent).where(Agent.project_id == project_id)
    )
    agents = agents_result.scalars().all()

    agent_statuses = [
        AgentStatus(
            agent_id=agent.id,
            agent_type=agent.role,
            status=agent.status,
            last_active=None,
            error_message=None,
        )
        for agent in agents
    ]

    scouts_result = await session.execute(
        select(Group).where(Group.project_id == project_id)
    )
    scouts = scouts_result.scalars().all()

    def _read_installed_skills(config_path: str | None, ws: Path) -> list[str]:
        """Return skill names from the group's config.yaml, or [] on any error."""
        if not config_path:
            return []
        try:
            import yaml

            full = ws / Path(config_path).relative_to("projects")
            if not full.exists():
                full = Path(config_path)
            if not full.exists():
                return []
            data = yaml.safe_load(full.read_text(encoding="utf-8")) or {}
            raw: list = data.get("installed_skills", [])
            return [s["name"] if isinstance(s, dict) else str(s) for s in raw]
        except Exception:
            return []

    scout_infos = [
        ScoutInfo(
            agent_id=f"scout:{project_id}:{scout.id}",
            group_id=scout.id,
            group_name=scout.name or scout.id,
            group_type=scout.group_type,
            status="active",
            installed_skills=_read_installed_skills(scout.config_path, workspace),
            created_at=scout.created_at,
        )
        for scout in scouts
    ]

    changes_result = await session.execute(
        select(AgentChange)
        .where(AgentChange.project_id == project_id)
        .order_by(AgentChange.created_at.desc())
        .limit(10)
    )
    changes = changes_result.scalars().all()

    change_records = [
        ChangeRecord(
            change_id=str(change.id),
            project_id=change.project_id,
            change_type=change.change_type,
            description=change.description or "",
            triggered_by=change.triggered_by or "system",
            status=change.status or "applied",
            diff_content=change.diff_content,
            created_at=change.created_at,
            applied_at=None,
        )
        for change in changes
    ]

    return ProjectDetail(
        project_id=project.id,
        project_name=project.name,
        status=project.status,
        pm_user_id=project.pm_user_id or "",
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
    user_id = current_user["user_id"]
    role = current_user["role"]

    result = await session.execute(select(Project).where(Project.id == project_id))
    project = result.scalars().first()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if role != "admin" and project.pm_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    agent_ids_result = await session.execute(
        select(Agent.id).where(Agent.project_id == project_id)
    )
    agent_ids = [row[0] for row in agent_ids_result.all()]

    if not agent_ids:
        return MetricsData(metric_name=metric_name, data_points=[], total=0)

    start_date = datetime.now() - timedelta(days=days)
    metrics_result = await session.execute(
        select(AgentMetric)
        .where(
            AgentMetric.agent_id.in_(agent_ids),
            AgentMetric.metric_type == metric_name,
            AgentMetric.created_at >= start_date,
        )
        .order_by(AgentMetric.created_at)
    )
    metrics = metrics_result.scalars().all()

    data_by_date: dict[str, int] = {}
    for metric in metrics:
        date_str = metric.created_at.date().isoformat()
        raw = metric.value
        num = (
            int(raw)
            if isinstance(raw, (int, float))
            else int(raw.get("count", 0))
            if isinstance(raw, dict)
            else 0
        )
        data_by_date[date_str] = data_by_date.get(date_str, 0) + num

    data_points = [
        MetricsDataPoint(date=date, value=value)
        for date, value in sorted(data_by_date.items())
    ]

    return MetricsData(
        metric_name=metric_name,
        data_points=data_points,
        total=sum(p.value for p in data_points),
    )


@router.get("/{project_id}/changes", response_model=list[ChangeRecord])
async def get_project_changes(
    project_id: str,
    change_type: str | None = None,
    triggered_by: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 50,
    offset: int = 0,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get change history with optional filtering."""
    user_id = current_user["user_id"]
    role = current_user["role"]

    result = await session.execute(select(Project).where(Project.id == project_id))
    project = result.scalars().first()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if role != "admin" and project.pm_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    stmt = select(AgentChange).where(AgentChange.project_id == project_id)

    if change_type:
        stmt = stmt.where(AgentChange.change_type == change_type)
    if triggered_by:
        stmt = stmt.where(AgentChange.triggered_by == triggered_by)
    if date_from:
        stmt = stmt.where(AgentChange.created_at >= datetime.fromisoformat(date_from))
    if date_to:
        stmt = stmt.where(AgentChange.created_at <= datetime.fromisoformat(date_to))

    stmt = stmt.order_by(AgentChange.created_at.desc()).limit(limit).offset(offset)

    changes_result = await session.execute(stmt)
    changes = changes_result.scalars().all()

    return [
        ChangeRecord(
            change_id=str(change.id),
            project_id=change.project_id,
            change_type=change.change_type,
            description=change.description or "",
            triggered_by=change.triggered_by or "system",
            status=change.status or "applied",
            diff_content=change.diff_content,
            created_at=change.created_at,
            applied_at=None,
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
    user_id = current_user["user_id"]
    role = current_user["role"]

    result = await session.execute(select(Project).where(Project.id == project_id))
    project = result.scalars().first()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if role != "admin" and project.pm_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    stmt = select(FeedbackQueue).where(FeedbackQueue.project_id == project_id)

    if status == "pending":
        stmt = stmt.where(FeedbackQueue.processed == False)  # noqa: E712
    elif status == "processed":
        stmt = stmt.where(FeedbackQueue.processed == True)  # noqa: E712

    stmt = stmt.order_by(FeedbackQueue.created_at.desc()).limit(limit)

    feedback_result = await session.execute(stmt)
    feedbacks = feedback_result.scalars().all()

    return [
        FeedbackRecord(
            feedback_id=str(feedback.id),
            project_id=feedback.project_id,
            group_id=feedback.group_id,
            raw_content=feedback.raw_content,
            feedback_type=feedback.feedback_type or "unknown",
            severity=feedback.severity or "low",
            status="processed" if feedback.processed else "pending",
            created_at=feedback.created_at,
            processed_at=feedback.processed_at,
        )
        for feedback in feedbacks
    ]


# ============================================================================
# Channel configuration
# ============================================================================


async def _get_project_for_user(
    project_id: str, current_user: dict, session: AsyncSession
) -> Project:
    """Fetch a project and verify the caller has access. Raises 404/403 if not."""
    result = await session.execute(select(Project).where(Project.id == project_id))
    project = result.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if current_user["role"] != "admin" and project.pm_user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")
    return project


@router.get("/{project_id}/channel", response_model=ChannelConfig)
async def get_channel(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get the current Feishu channel configuration for a project."""
    project = await _get_project_for_user(project_id, current_user, session)
    return ChannelConfig(
        app_id=project.feishu_app_id,
        configured=bool(project.feishu_app_id and project.feishu_app_secret_enc),
    )


@router.patch("/{project_id}/channel", response_model=ChannelConfig)
async def update_channel(
    project_id: str,
    request: UpdateChannelRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    encryption_key: str = Depends(get_encryption_key),
    ws_manager=Depends(get_project_ws_manager),
):
    """Save per-project Feishu channel credentials (app_secret encrypted at rest)."""
    from hive.gateway.crypto import encrypt_secret

    project = await _get_project_for_user(project_id, current_user, session)
    project.feishu_app_id = request.app_id
    project.feishu_app_secret_enc = encrypt_secret(request.app_secret, encryption_key)
    await session.commit()

    # Start (or restart) the WebSocket listener for this project's bot
    ws_manager.start_project(project_id, request.app_id, request.app_secret)

    logger.info("channel.updated", project_id=project_id, app_id=request.app_id)
    return ChannelConfig(app_id=project.feishu_app_id, configured=True)


@router.post("/{project_id}/channel/test")
async def test_channel(
    project_id: str,
    request: TestChannelRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Test Feishu credentials by requesting a tenant access token.

    Accepts credentials in the request body so the PM can test before saving.
    """
    import asyncio

    import lark_oapi as lark
    from lark_oapi.api.auth.v3 import InternalTenantAccessTokenRequest, InternalTenantAccessTokenRequestBody

    await _get_project_for_user(project_id, current_user, session)

    def _check() -> bool:
        client = (
            lark.Client.builder()
            .app_id(request.app_id)
            .app_secret(request.app_secret)
            .domain(lark.FEISHU_DOMAIN)
            .log_level(lark.LogLevel.ERROR)
            .build()
        )
        body = (
            InternalTenantAccessTokenRequestBody.builder()
            .app_id(request.app_id)
            .app_secret(request.app_secret)
            .build()
        )
        req = InternalTenantAccessTokenRequest.builder().request_body(body).build()
        resp = client.auth.v3.tenant_access_token.internal(req)
        return resp.success()

    try:
        valid = await asyncio.to_thread(_check)
    except Exception:
        valid = False

    return {"valid": valid, "message": "Connection successful" if valid else "Invalid credentials"}
