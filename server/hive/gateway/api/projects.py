"""Projects API endpoints for Dashboard.

Provides read-only access to project data, metrics, and audit logs.
All endpoints require authentication and enforce PM-level access control.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import structlog
from fastapi import APIRouter, Depends, HTTPException
from packages.shared.api_types import (
    AgentRunDetail,
    AgentRunEventItem,
    AgentRunListItem,
    AgentStatus,
    ChangeRecord,
    ChannelInfo,
    ConversationMessageItem,
    ConversationSessionDetail,
    ConversationSessionListItem,
    CreateChannelRequest,
    CreateLocalChatRoomRequest,
    CreateProjectRequest,
    CreateScoutRequest,
    EffectiveAgentAISettings,
    FeedbackRecord,
    KeeperPairingCodeInfo,
    LocalChatRoomDetail,
    LocalChatRoomSummary,
    MetricsData,
    MetricsDataPoint,
    PostLocalChatRoomMessageRequest,
    PostSessionMessageRequest,
    ProjectAISettings,
    ProjectAISettingsResponse,
    ProjectDetail,
    ProjectSummary,
    PromptTestRecord,
    ScoutInfo,
    SpanDetail,
    TemplateInfo,
    TestChannelRequest,
    TestChannelResponse,
    TokenUsageDayRow,
    TokenUsageScopeRow,
    ToolArtifactDetail,
    ToolArtifactListItem,
    TraceDetail,
    TraceListItem,
    UpdateChannelRequest,
    UpdateScoutRequest,
)
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from hive.agent.ai_settings import (
    apply_project_ai_settings_to_config,
    build_project_ai_settings_response,
    get_agent_ai_override_profile,
    get_group_scout_profile,
    get_platform_ai_settings,
    llm_config_from_effective_settings,
    project_ai_settings_from_config,
    resolve_effective_agent_ai_settings,
    resolve_keeper_ai_settings,
    resolve_scout_ai_settings,
    validate_project_ai_settings,
)
from hive.agent.config import build_keeper_config, build_scout_config
from hive.agent.tools.scout_tools import send_message_fired
from hive.channels.models import ConversationKind, InboundMessage
from hive.config import load_group_config, load_project_config
from hive.db.models import (
    Agent,
    AgentChange,
    AgentMetric,
    ConversationSession,
    FeedbackQueue,
    Group,
    Project,
    ProjectChannel,
    PromptTestResult,
)
from hive.db.queries import (
    append_conversation_message,
    bind_trace_llm_usage_to_session,
    choose_conversation_session,
    create_keeper_pairing_code,
    get_account_token_usage,
    get_agent_run,
    get_agent_token_usage_summary,
    get_conversation_session,
    get_project_token_usage_summary,
    get_run_spans,
    get_session_token_usage_summary,
    get_token_usage,
    get_tool_artifact,
    get_trace_spans,
    list_agent_run_events,
    list_agent_runs,
    list_conversation_messages,
    list_conversation_sessions,
    list_tool_artifacts,
    list_traces,
    map_run_ids_for_trace_ids,
)
from hive.errors import ConfigError
from hive.skills.evolution import (
    ProjectSkillDraftNotFoundError,
    ProjectSkillEvolutionService,
    ProjectSkillPromotionConflictError,
)
from hive.tracing import get_trace_id

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("hive.gateway.api.projects")

router = APIRouter(prefix="/api/projects", tags=["projects"], redirect_slashes=False)

_PROJECT_SKILLS_AUDIT_AGENT_ID = "gateway:project-skills"


class ProjectSkillDraftRequest(BaseModel):
    """Create or replace one project-local skill draft."""

    skill_markdown: str = Field(min_length=1)
    script_content: str = Field(min_length=1)


class ProjectSkillDraftInfo(BaseModel):
    """Project-local skill draft metadata."""

    skill_name: str
    draft_path: str
    status: Literal["draft"]
    updated_at: datetime
    evaluation_path: str | None = None
    promotion_ready: bool = False


class ProjectSkillFindingInfo(BaseModel):
    """One security finding produced during draft evaluation."""

    dimension: str
    severity: str
    file_path: str
    line: int | None = None
    detail: str


class ProjectSkillEvaluationInfo(BaseModel):
    """Result of evaluating one project-local skill draft."""

    skill_name: str
    draft_path: str
    evaluation_path: str
    status: Literal["ready", "blocked"]
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    promotion_ready: bool
    evaluated_at: datetime
    version: str
    description: str
    findings: list[ProjectSkillFindingInfo] = Field(default_factory=list)


class ProjectSkillPromotionInfo(BaseModel):
    """Result of promoting one project-local skill draft."""

    skill_name: str
    promoted_path: str
    status: Literal["promoted"]
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    promoted_at: datetime
    evaluated_at: datetime


class ProjectSkillSecurityScanInfo(BaseModel):
    """Security scan report for one discovered skill."""

    skill_name: str
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    findings: list[ProjectSkillFindingInfo] = Field(default_factory=list)


class _BufferedLocalChatMessenger:
    """Capture Local Chat room tool sends so they can be persisted in transcript order."""

    def __init__(self, *, expected_group_id: str) -> None:
        self.expected_group_id = expected_group_id
        self.messages: list[str] = []

    async def send_text(self, group_id: str, text: str) -> None:
        if group_id != self.expected_group_id:
            raise ValueError("send_message targeted the wrong Local Chat room.")
        self.messages.append(text)


def _extract_change_links(diff_content: str | None) -> tuple[str | None, str | None]:
    """Return related run_id / trace_id hints encoded in diff_content metadata."""
    if not diff_content:
        return None, None

    run_id: str | None = None
    trace_id: str | None = None
    for raw_line in diff_content.splitlines():
        line = raw_line.strip()
        if line.startswith("run_id="):
            run_id = line.removeprefix("run_id=").strip() or None
        elif line.startswith("trace_id="):
            trace_id = line.removeprefix("trace_id=").strip() or None
    return run_id, trace_id


def _public_conversation_source(source: str) -> str:
    """Normalize legacy transcript source aliases for dashboard responses."""
    return "web_direct" if source == "web" else source


def _utcnow_naive() -> datetime:
    """Return a naive UTC timestamp matching the DB column conventions."""
    return datetime.utcnow()


async def _get_local_chat_room(
    session: AsyncSession,
    *,
    project_id: str,
    room_id: str,
) -> Group | None:
    """Return one active web_local room by its stable room id."""
    result = await session.execute(
        select(Group).where(
            Group.project_id == project_id,
            Group.id == room_id,
            Group.im_platform == "web_local",
            Group.deleted_at.is_(None),
        )
    )
    return result.scalars().first()


async def _get_latest_local_chat_room_session(
    session: AsyncSession,
    *,
    project_id: str,
    room_id: str,
) -> ConversationSession | None:
    """Return the newest transcript session for one Local Chat room."""
    result = await session.execute(
        select(ConversationSession)
        .where(
            ConversationSession.project_id == project_id,
            ConversationSession.group_id == room_id,
            ConversationSession.source == "web_group",
        )
        .order_by(ConversationSession.last_message_at.desc())
        .limit(1)
    )
    return result.scalars().first()


async def _build_local_chat_room_detail(
    session: AsyncSession,
    room: Group,
    *,
    conversation: ConversationSession | None = None,
    scout_agent_id: str | None = None,
) -> LocalChatRoomDetail:
    """Return one Local Chat room with its latest transcript."""
    if conversation is None:
        conversation = await _get_latest_local_chat_room_session(
            session,
            project_id=room.project_id,
            room_id=room.id,
        )

    resolved_agent_id = scout_agent_id
    if resolved_agent_id is None:
        agent_result = await session.execute(
            select(Agent).where(
                Agent.project_id == room.project_id,
                Agent.role == "scout",
                Agent.group_id == room.chat_id,
                Agent.deleted_at.is_(None),
            )
        )
        agent = agent_result.scalars().first()
        resolved_agent_id = agent.id if agent is not None else f"scout:{room.project_id}:{room.id}"

    created_at = room.created_at or _utcnow_naive()
    if conversation is None:
        return LocalChatRoomDetail(
            room_id=room.id,
            project_id=room.project_id,
            room_name=room.name or "Local Chat Room",
            scout_agent_id=resolved_agent_id,
            transcript_session_id=None,
            message_count=0,
            last_trace_id=None,
            last_message_at=None,
            created_at=created_at,
            messages=[],
        )

    session_detail = await _build_conversation_session_detail(session, conversation)
    return LocalChatRoomDetail(
        room_id=room.id,
        project_id=room.project_id,
        room_name=room.name or "Local Chat Room",
        scout_agent_id=resolved_agent_id,
        transcript_session_id=session_detail.session_id,
        message_count=session_detail.message_count,
        last_trace_id=session_detail.last_trace_id,
        last_message_at=session_detail.last_message_at,
        created_at=created_at,
        messages=session_detail.messages,
    )


async def _build_local_chat_room_summary(
    session: AsyncSession,
    room: Group,
) -> LocalChatRoomSummary:
    """Return one Local Chat room summary without expanding the whole transcript body."""
    detail = await _build_local_chat_room_detail(session, room)
    return LocalChatRoomSummary(
        room_id=detail.room_id,
        project_id=detail.project_id,
        room_name=detail.room_name,
        scout_agent_id=detail.scout_agent_id,
        source=detail.source,
        transcript_session_id=detail.transcript_session_id,
        message_count=detail.message_count,
        last_trace_id=detail.last_trace_id,
        last_message_at=detail.last_message_at,
        created_at=detail.created_at,
    )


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


templates_router = APIRouter(tags=["templates"])


@templates_router.get("/api/templates", response_model=list[TemplateInfo])
async def list_templates(workspace: Path = Depends(get_workspace)):
    """Return available project templates (public — no auth required)."""
    from hive.gateway.template_service import load_templates

    templates_root = workspace.parent / "templates"
    templates = load_templates(templates_root)
    return [
        TemplateInfo(key=key, name=tmpl.name, description=tmpl.description)
        for key, tmpl in templates.items()
    ]


@router.get("", response_model=list[ProjectSummary])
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


@router.get("/account-token-usage", response_model=list[TokenUsageDayRow])
async def get_account_token_usage_view(
    days: int = 7,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return daily token usage aggregated across all projects visible to the current user."""
    if current_user["role"] == "admin":
        stmt = (
            select(Project.pm_user_id)
            .where(Project.status == "active", Project.pm_user_id.is_not(None))
            .distinct()
        )
        result = await session.execute(stmt)
        account_ids = [row[0] for row in result.all() if row[0]]
    else:
        account_ids = [current_user["user_id"]]
    return await get_account_token_usage(session, account_ids=account_ids, days=days)


@router.get("/account-token-usage/projects", response_model=list[TokenUsageScopeRow])
async def get_account_project_token_usage_view(
    days: int = 7,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return token usage aggregated by visible project and model."""
    if current_user["role"] == "admin":
        stmt = select(Project.id).where(Project.status == "active")
    else:
        stmt = select(Project.id).where(
            Project.pm_user_id == current_user["user_id"],
            Project.status == "active",
        )
    result = await session.execute(stmt)
    project_ids = [row[0] for row in result.all()]
    rows = await get_project_token_usage_summary(session, project_ids=project_ids, days=days)
    return [
        TokenUsageScopeRow(
            scope_id=row.scope_id,
            model=row.model,
            input_tokens=row.input_tokens,
            output_tokens=row.output_tokens,
            cache_read_tokens=row.cache_read_tokens,
            cache_write_tokens=row.cache_write_tokens,
            request_count=row.request_count,
            error_count=row.error_count,
            estimated_cost_usd=row.estimated_cost_usd,
        )
        for row in rows
    ]


@router.post("", response_model=ProjectSummary, status_code=201)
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
        template_name=request.template_name,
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

    # Defensive: synthesize AgentStatus for any scout whose agents-table record is
    # missing (e.g. partial failure during create_scout).
    existing_agent_ids = {a.agent_id for a in agent_statuses}
    for scout in scouts:
        # Use group UUID for agent_id (matches build_scout_config with group_uuid)
        synthesized_id = f"scout:{project_id}:{scout.id}"
        if synthesized_id not in existing_agent_ids:
            agent_statuses.append(
                AgentStatus(
                    agent_id=synthesized_id,
                    agent_type="scout",
                    status="active",
                    last_active=None,
                    error_message=None,
                )
            )

    def _read_group_config(config_path: str | None, ws: Path) -> dict:
        """Return parsed config.yaml for a group, or {} on any error."""
        if not config_path:
            return {}
        try:
            import yaml

            full = ws / Path(config_path).relative_to("projects")
            if not full.exists():
                full = Path(config_path)
            if not full.exists():
                return {}
            return yaml.safe_load(full.read_text(encoding="utf-8")) or {}
        except Exception:
            return {}

    scout_infos = []
    for scout in scouts:
        cfg = _read_group_config(scout.config_path, workspace)
        raw_skills: list = cfg.get("installed_skills", [])
        scout_infos.append(ScoutInfo(
            agent_id=f"scout:{project_id}:{scout.id}",
            group_id=scout.chat_id,
            group_name=scout.name or scout.chat_id,
            group_type=scout.group_type,
            status="active",
            installed_skills=[s["name"] if isinstance(s, dict) else str(s) for s in raw_skills],
            channel_id=scout.channel_id,
            role_description=cfg.get("scout", {}).get("role"),
            created_at=scout.created_at,
        ))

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
            agent_id=change.agent_id,
            change_type=change.change_type,
            description=change.description or "",
            triggered_by=change.triggered_by or "system",
            status=change.status or "applied",
            diff_content=change.diff_content,
            related_run_id=_extract_change_links(change.diff_content)[0],
            related_trace_id=_extract_change_links(change.diff_content)[1],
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
    agent_id: str | None = None,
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
    if agent_id:
        stmt = stmt.where(AgentChange.agent_id == agent_id)
    if triggered_by:
        stmt = stmt.where(AgentChange.triggered_by == triggered_by)
    if date_from:
        stmt = stmt.where(AgentChange.created_at >= datetime.fromisoformat(date_from))
    if date_to:
        stmt = stmt.where(AgentChange.created_at <= datetime.fromisoformat(date_to))

    stmt = stmt.order_by(AgentChange.created_at.desc()).limit(limit).offset(offset)

    changes_result = await session.execute(stmt)
    changes = changes_result.scalars().all()

    records: list[ChangeRecord] = []
    for change in changes:
        related_run_id, related_trace_id = _extract_change_links(change.diff_content)
        records.append(
            ChangeRecord(
                change_id=str(change.id),
                project_id=change.project_id,
                agent_id=change.agent_id,
                change_type=change.change_type,
                description=change.description or "",
                triggered_by=change.triggered_by or "system",
                status=change.status or "applied",
                diff_content=change.diff_content,
                related_run_id=related_run_id,
                related_trace_id=related_trace_id,
                created_at=change.created_at,
                applied_at=None,
            )
        )
    return records


@router.get("/{project_id}/changes/{change_id}", response_model=ChangeRecord)
async def get_project_change_detail(
    project_id: str,
    change_id: int,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get a single change record by ID, including full diff_content."""
    user_id = current_user["user_id"]
    role = current_user["role"]

    result = await session.execute(select(Project).where(Project.id == project_id))
    project = result.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if role != "admin" and project.pm_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    ch_result = await session.execute(
        select(AgentChange).where(
            AgentChange.id == change_id,
            AgentChange.project_id == project_id,
        )
    )
    change = ch_result.scalars().first()
    if not change:
        raise HTTPException(status_code=404, detail="Change not found")

    related_run_id, related_trace_id = _extract_change_links(change.diff_content)
    return ChangeRecord(
        change_id=str(change.id),
        project_id=change.project_id,
        agent_id=change.agent_id,
        change_type=change.change_type,
        description=change.description or "",
        triggered_by=change.triggered_by or "system",
        status=change.status or "applied",
        diff_content=change.diff_content,
        related_run_id=related_run_id,
        related_trace_id=related_trace_id,
        created_at=change.created_at,
        applied_at=None,
    )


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
# Prompt Shadow Testing
# ============================================================================


@router.get("/{project_id}/prompt-tests", response_model=list[PromptTestRecord])
async def list_prompt_tests(
    project_id: str,
    limit: int = 20,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List shadow prompt test results for a project (latest 20, pending first)."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if current_user.get("role") != "admin" and project.pm_user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")

    stmt = (
        select(PromptTestResult)
        .where(PromptTestResult.project_id == project_id)
        .order_by(
            # pending first, then by created_at desc
            PromptTestResult.status.asc(),
            PromptTestResult.created_at.desc(),
        )
        .limit(limit)
    )
    result = await session.execute(stmt)
    rows = result.scalars().all()

    return [
        PromptTestRecord(
            test_id=row.id,
            project_id=row.project_id,
            forager_id=row.forager_id,
            run_at=row.run_at,
            production_prompt=row.production_prompt,
            shadow_prompt=row.shadow_prompt,
            input_sample=row.input_sample or [],
            production_output=row.production_output or [],
            shadow_output=row.shadow_output or [],
            diff_count=row.diff_count,
            total_count=row.total_count,
            status=row.status,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/{project_id}/prompt-tests/{test_id}/approve", response_model=PromptTestRecord)
async def approve_prompt_test(
    project_id: str,
    test_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Approve a shadow prompt test — marks it as approved."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if current_user.get("role") != "admin" and project.pm_user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")

    row = await session.get(PromptTestResult, test_id)
    if not row or row.project_id != project_id:
        raise HTTPException(status_code=404, detail="Prompt test not found")
    if row.status != "pending":
        raise HTTPException(status_code=409, detail="Prompt test is not awaiting review")

    row.status = "approved"
    _write_prompt_test_review_audit_event(
        session=session,
        current_user=current_user,
        row=row,
        project=project,
        decision="approved",
    )
    await session.commit()
    await session.refresh(row)

    return PromptTestRecord(
        test_id=row.id,
        project_id=row.project_id,
        forager_id=row.forager_id,
        run_at=row.run_at,
        production_prompt=row.production_prompt,
        shadow_prompt=row.shadow_prompt,
        input_sample=row.input_sample or [],
        production_output=row.production_output or [],
        shadow_output=row.shadow_output or [],
        diff_count=row.diff_count,
        total_count=row.total_count,
        status=row.status,
        created_at=row.created_at,
    )


@router.post("/{project_id}/prompt-tests/{test_id}/reject", response_model=PromptTestRecord)
async def reject_prompt_test(
    project_id: str,
    test_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Reject a shadow prompt test — marks it as rejected."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if current_user.get("role") != "admin" and project.pm_user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")

    row = await session.get(PromptTestResult, test_id)
    if not row or row.project_id != project_id:
        raise HTTPException(status_code=404, detail="Prompt test not found")
    if row.status != "pending":
        raise HTTPException(status_code=409, detail="Prompt test is not awaiting review")

    row.status = "rejected"
    _write_prompt_test_review_audit_event(
        session=session,
        current_user=current_user,
        row=row,
        project=project,
        decision="rejected",
    )
    await session.commit()
    await session.refresh(row)

    return PromptTestRecord(
        test_id=row.id,
        project_id=row.project_id,
        forager_id=row.forager_id,
        run_at=row.run_at,
        production_prompt=row.production_prompt,
        shadow_prompt=row.shadow_prompt,
        input_sample=row.input_sample or [],
        production_output=row.production_output or [],
        shadow_output=row.shadow_output or [],
        diff_count=row.diff_count,
        total_count=row.total_count,
        status=row.status,
        created_at=row.created_at,
    )


def _write_prompt_test_review_audit_event(
    *,
    session: AsyncSession,
    current_user: dict,
    row: PromptTestResult,
    project: Project,
    decision: Literal["approved", "rejected"],
) -> None:
    actor_role = current_user.get("role") or ("admin" if current_user.get("is_admin") else "pm")
    actor_user_id = current_user.get("user_id", "")
    session.add(
        AgentChange(
            project_id=project.id,
            agent_id="gateway:prompt-tests",
            change_type="prompt_test_review",
            description=(
                f"{decision.capitalize()} prompt test {row.id!r} for project {project.id!r} "
                f"after explicit review."
            ),
            diff_content=json.dumps(
                {
                    "event_type": "prompt_test_review",
                    "project_id": project.id,
                    "project_name": project.name,
                    "test_id": row.id,
                    "forager_id": row.forager_id,
                    "decision": decision,
                    "previous_status": "pending",
                    "diff_count": row.diff_count,
                    "total_count": row.total_count,
                    "actor_role": actor_role,
                    "actor_user_id": actor_user_id,
                },
                ensure_ascii=False,
                sort_keys=True,
            )[:2000],
            triggered_by=actor_role,
            approved_by=actor_user_id or None,
            status=decision,
        )
    )


def _write_project_skill_evolution_audit_event(
    *,
    session: AsyncSession,
    current_user: dict,
    project: Project,
    skill_name: str,
    action: Literal["evaluate", "promote"],
    status: str,
    payload: dict[str, object],
    description: str,
) -> None:
    actor_role = current_user.get("role") or ("admin" if current_user.get("is_admin") else "pm")
    actor_user_id = current_user.get("user_id", "")
    session.add(
        AgentChange(
            project_id=project.id,
            agent_id=_PROJECT_SKILLS_AUDIT_AGENT_ID,
            change_type="skill_update",
            description=description,
            diff_content=json.dumps(
                {
                    **payload,
                    "project_id": project.id,
                    "project_name": project.name,
                    "skill_name": skill_name,
                    "action": action,
                    "actor_role": actor_role,
                    "actor_user_id": actor_user_id,
                },
                ensure_ascii=False,
                sort_keys=True,
            )[:2000],
            triggered_by=actor_role,
            approved_by=actor_user_id or None,
            status=status,
        )
    )


# ============================================================================
# Helpers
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


async def _get_channel_for_project(
    channel_id: str, project_id: str, session: AsyncSession
) -> ProjectChannel:
    """Fetch a channel and verify it belongs to the project. Raises 404 if not."""
    result = await session.execute(
        select(ProjectChannel).where(
            ProjectChannel.id == channel_id,
            ProjectChannel.project_id == project_id,
        )
    )
    channel = result.scalars().first()
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    return channel


async def _get_agent_for_project(
    session: AsyncSession,
    *,
    project_id: str,
    agent_id: str,
) -> Agent:
    result = await session.execute(
        select(Agent).where(
            Agent.project_id == project_id,
            Agent.id == agent_id,
            Agent.deleted_at.is_(None),
        )
    )
    agent = result.scalars().first()
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


async def _resolve_project_agent_ai_settings(
    session: AsyncSession,
    *,
    project_id: str,
    agent: Agent,
    workspace: Path,
) -> EffectiveAgentAISettings:
    platform_settings = await get_platform_ai_settings(session)
    project_config = load_project_config(project_id, workspace=workspace)
    project_settings = project_ai_settings_from_config(
        project_config,
        platform_settings=platform_settings,
    )

    group_id: str | None = None
    group_profile: str | None = None
    if agent.role == "scout" and agent.group_id:
        group_config = load_group_config(project_id, agent.group_id, workspace=workspace)
        group_id = agent.group_id
        group_profile = get_group_scout_profile(
            group_config,
            platform_settings=platform_settings,
            project_settings=project_settings,
        )

    agent_override_profile = await get_agent_ai_override_profile(session, agent.id)
    return resolve_effective_agent_ai_settings(
        project_id=project_id,
        agent_id=agent.id,
        role=agent.role,
        platform_settings=platform_settings,
        project_settings=project_settings,
        group_id=group_id,
        group_profile=group_profile,
        agent_override_profile=agent_override_profile,
    )


@router.get("/{project_id}/ai-settings", response_model=ProjectAISettingsResponse)
async def get_project_ai_settings(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Return the canonical project AI settings plus platform profile options."""
    await _get_project_for_user(project_id, current_user, session)

    try:
        project_config = load_project_config(project_id, workspace=workspace)
        platform_settings = await get_platform_ai_settings(session)
        return build_project_ai_settings_response(
            project_id,
            project_config,
            platform_settings=platform_settings,
        )
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/{project_id}/ai-settings", response_model=ProjectAISettingsResponse)
async def update_project_ai_settings(
    project_id: str,
    request: ProjectAISettings,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Persist the project's canonical AI settings block into config.yaml."""
    import yaml

    await _get_project_for_user(project_id, current_user, session)

    try:
        platform_settings = await get_platform_ai_settings(session)
        validated_settings = validate_project_ai_settings(request, platform_settings)
        project_config = load_project_config(project_id, workspace=workspace)
        updated_config = apply_project_ai_settings_to_config(project_config, validated_settings)
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    config_path = workspace / project_id / "config.yaml"
    config_path.write_text(
        yaml.dump(updated_config, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    session.add(
        AgentChange(
            project_id=project_id,
            agent_id="gateway:project-ai-settings",
            change_type="config_update",
            description="Updated project AI settings",
            diff_content=(
                f"scope=project_ai_settings\n"
                f"default_profile={validated_settings.default_profile}\n"
                f"updated_by={current_user['user_id']}"
            ),
            triggered_by="pm",
            approved_by=current_user["user_id"],
            status="applied",
        )
    )
    await session.commit()

    return build_project_ai_settings_response(
        project_id,
        updated_config,
        platform_settings=platform_settings,
    )


@router.get(
    "/{project_id}/agents/{agent_id}/ai-settings/effective",
    response_model=EffectiveAgentAISettings,
)
async def get_effective_agent_ai_settings(
    project_id: str,
    agent_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Return the fully resolved AI settings for one Keeper or Scout agent."""
    await _get_project_for_user(project_id, current_user, session)

    try:
        agent = await _get_agent_for_project(session, project_id=project_id, agent_id=agent_id)
        return await _resolve_project_agent_ai_settings(
            session,
            project_id=project_id,
            agent=agent,
            workspace=workspace,
        )
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{project_id}/sessions", response_model=list[ConversationSessionListItem])
async def list_project_sessions(
    project_id: str,
    agent_id: str | None = None,
    source: str | None = None,
    limit: int = 50,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return stored conversation sessions for a project."""
    await _get_project_for_user(project_id, current_user, session)
    rows = await list_conversation_sessions(
        session,
        project_id=project_id,
        agent_id=agent_id,
        source=source,
        limit=limit,
    )
    return [
        ConversationSessionListItem(
            session_id=row.id,
            project_id=row.project_id,
            agent_id=row.agent_id,
            agent_role=row.agent_role,
            source=_public_conversation_source(row.source),
            counterparty_id=row.counterparty_id,
            counterparty_name=row.counterparty_name,
            group_id=row.group_id,
            status=row.status,
            message_count=int(row.message_count),
            started_at=row.started_at,
            last_message_at=row.last_message_at,
            last_trace_id=row.last_trace_id or None,
        )
        for row in rows
    ]


@router.get("/{project_id}/sessions/{session_id}", response_model=ConversationSessionDetail)
async def get_project_session_detail(
    project_id: str,
    session_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return one conversation session with its ordered messages."""
    await _get_project_for_user(project_id, current_user, session)
    conversation = await get_conversation_session(session, project_id=project_id, session_id=session_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Session not found")

    return await _build_conversation_session_detail(session, conversation)


@router.get("/{project_id}/runs", response_model=list[AgentRunListItem])
async def list_project_runs(
    project_id: str,
    agent_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return persisted runtime invocations for a project."""
    await _get_project_for_user(project_id, current_user, session)
    rows = await list_agent_runs(
        session,
        project_id=project_id,
        agent_id=agent_id,
        status=status,
        limit=limit,
    )
    return [
        AgentRunListItem(
            run_id=row.id,
            trace_id=row.trace_id or None,
            project_id=row.project_id,
            agent_id=row.agent_id,
            role=row.role,
            invocation_source=row.invocation_source,
            sender_name=row.sender_name,
            status=row.status,
            llm_calls=row.llm_calls,
            tool_calls=row.tool_calls,
            total_input_tokens=row.total_input_tokens,
            total_output_tokens=row.total_output_tokens,
            duration_ms=row.duration_ms,
            started_at=row.started_at,
            finished_at=row.finished_at,
        )
        for row in rows
    ]


@router.get("/{project_id}/runs/{run_id}", response_model=AgentRunDetail)
async def get_project_run_detail(
    project_id: str,
    run_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return one runtime invocation with ordered events and correlated spans."""
    await _get_project_for_user(project_id, current_user, session)
    run = await get_agent_run(session, project_id=project_id, run_id=run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    events = await list_agent_run_events(session, project_id=project_id, run_id=run_id)
    span_rows = await get_run_spans(session, project_id=project_id, run_id=run_id)
    if run.trace_id and (
        not span_rows or any(getattr(span, "run_id", run_id) != run.id for span in span_rows)
    ):
        span_rows = await get_trace_spans(session, project_id=project_id, trace_id=run.trace_id)
    return AgentRunDetail(
        run_id=run.id,
        trace_id=run.trace_id or None,
        project_id=run.project_id,
        agent_id=run.agent_id,
        role=run.role,
        invocation_source=run.invocation_source,
        sender_name=run.sender_name,
        status=run.status,
        llm_calls=run.llm_calls,
        tool_calls=run.tool_calls,
        total_input_tokens=run.total_input_tokens,
        total_output_tokens=run.total_output_tokens,
        duration_ms=run.duration_ms,
        started_at=run.started_at,
        finished_at=run.finished_at,
        error_message=run.error_message,
        events=[
            AgentRunEventItem(
                sequence_no=int(event.sequence_no),
                category=event.category,
                event_type=event.event_type,
                payload=event.payload or {},
                created_at=event.created_at,
            )
            for event in events
        ],
        spans=[
            SpanDetail(
                span_id=str(span.span_id),
                parent_span_id=str(span.parent_span_id) if span.parent_span_id is not None else None,
                operation=str(span.operation),
                status=str(span.status),
                start_time=span.start_time,
                duration_ms=span.duration_ms,
                attributes=dict(span.attributes or {}),
            )
            for span in span_rows
        ],
    )


@router.get("/{project_id}/runs/{run_id}/artifacts", response_model=list[ToolArtifactListItem])
async def list_project_run_artifacts(
    project_id: str,
    run_id: str,
    execution_context: Literal["tool", "skill"] | None = None,
    tool_use_id: str | None = None,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return persisted oversized tool or skill outputs for one run."""
    await _get_project_for_user(project_id, current_user, session)
    run = await get_agent_run(session, project_id=project_id, run_id=run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    artifacts = await list_tool_artifacts(
        session,
        project_id=project_id,
        run_id=run_id,
        execution_context=execution_context,
        tool_use_id=tool_use_id,
    )
    return [
        ToolArtifactListItem(
            artifact_id=artifact.id,
            run_id=artifact.run_id,
            trace_id=artifact.trace_id or None,
            project_id=artifact.project_id,
            agent_id=artifact.agent_id,
            tool_use_id=artifact.tool_use_id,
            tool_name=artifact.tool_name,
            execution_context=artifact.execution_context,
            execution_name=artifact.execution_name,
            artifact_class=artifact.artifact_class,
            summary_text=artifact.summary_text,
            raw_size_chars=artifact.raw_size_chars,
            content_sha256=artifact.content_sha256,
            metadata=artifact.metadata,
            created_at=artifact.created_at,
        )
        for artifact in artifacts
    ]


@router.get("/{project_id}/runs/{run_id}/artifacts/{artifact_id}", response_model=ToolArtifactDetail)
async def get_project_run_artifact(
    project_id: str,
    run_id: str,
    artifact_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return full persisted content for one oversized tool or skill output."""
    await _get_project_for_user(project_id, current_user, session)
    run = await get_agent_run(session, project_id=project_id, run_id=run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    artifact = await get_tool_artifact(
        session,
        project_id=project_id,
        run_id=run_id,
        artifact_id=artifact_id,
    )
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found")

    return ToolArtifactDetail(
        artifact_id=artifact.id,
        run_id=artifact.run_id,
        trace_id=artifact.trace_id or None,
        project_id=artifact.project_id,
        agent_id=artifact.agent_id,
        tool_use_id=artifact.tool_use_id,
        tool_name=artifact.tool_name,
        execution_context=artifact.execution_context,
        execution_name=artifact.execution_name,
        artifact_class=artifact.artifact_class,
        summary_text=artifact.summary_text,
        raw_size_chars=artifact.raw_size_chars,
        content_sha256=artifact.content_sha256,
        metadata=artifact.metadata,
        created_at=artifact.created_at,
        full_content=artifact.full_content or "",
    )


@router.post("/{project_id}/keeper-pairing-code", response_model=KeeperPairingCodeInfo, status_code=201)
async def create_project_keeper_pairing_code(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Create a short-lived pairing code for binding a PM to the project Keeper bot."""
    project = await _get_project_for_user(project_id, current_user, session)
    expires_at = datetime.now() + timedelta(minutes=10)
    code = await create_keeper_pairing_code(
        session,
        project_id=project_id,
        username=project.pm_user_id or current_user["user_id"],
        created_by=current_user["user_id"],
        expires_at=expires_at,
    )
    await session.commit()
    return KeeperPairingCodeInfo(
        code=code.code,
        project_id=project_id,
        expires_at=code.expires_at,
        status="active",
    )


@router.post("/{project_id}/keeper-sessions", response_model=ConversationSessionDetail, status_code=201)
async def create_keeper_web_session(
    project_id: str,
    request: PostSessionMessageRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    pool=Depends(get_pool),
    workspace: Path = Depends(get_workspace),
):
    """Start a fresh web-local direct Keeper session and send the first message."""
    await _get_project_for_user(project_id, current_user, session)

    content_text = request.content_text.strip()
    if not content_text:
        raise HTTPException(status_code=400, detail="Message content cannot be empty")

    inbound = InboundMessage(
        provider="web_local",
        conversation_kind=ConversationKind.DIRECT,
        conversation_id=f"webdm:{project_id}:{current_user['user_id']}",
        sender_id=current_user["user_id"],
        sender_display_name=current_user["user_id"],
        text=content_text,
    )

    project_config = load_project_config(project_id, workspace=workspace)
    keeper_ai = await resolve_keeper_ai_settings(
        session,
        project_id=project_id,
        project_config=project_config,
    )
    config = build_keeper_config(
        project_id,
        project_config,
        llm=llm_config_from_effective_settings(keeper_ai),
        profile_name=keeper_ai.effective_profile,
        llm_source=keeper_ai.effective_source,
    )
    keeper = await pool.get_or_create(config)

    conversation = await choose_conversation_session(
        session,
        project_id=project_id,
        agent_id=config.agent_id,
        agent_role="keeper",
        source=inbound.conversation_source,
        counterparty_id=inbound.sender_id,
        counterparty_name=inbound.sender_display_name or inbound.sender_id,
        group_id=None,
        manual_reset=True,
    )
    await append_conversation_message(
        session,
        conversation=conversation,
        project_id=project_id,
        agent_id=config.agent_id,
        trace_id=get_trace_id(),
        role="user",
        content_text=inbound.text,
        sender_id=inbound.sender_id,
        sender_name=inbound.sender_display_name or inbound.sender_id,
        message_source_id=None,
    )
    reply = await _run_keeper_dashboard_turn(
        session=session,
        keeper=keeper,
        conversation=conversation,
        project_id=project_id,
        agent_id=config.agent_id,
        content_text=inbound.text,
        sender_name=inbound.sender_display_name or inbound.sender_id,
    )
    logger.info(
        "projects.create_keeper_web_session",
        project_id=project_id,
        session_id=conversation.id,
        reply_length=len(reply),
    )
    return await _build_conversation_session_detail(session, conversation)


@router.post("/{project_id}/sessions/{session_id}/messages", response_model=ConversationSessionDetail)
async def post_project_session_message(
    project_id: str,
    session_id: str,
    request: PostSessionMessageRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    pool=Depends(get_pool),
    workspace: Path = Depends(get_workspace),
):
    """Append a dashboard-authored message to an existing Keeper web-direct session."""
    await _get_project_for_user(project_id, current_user, session)
    conversation = await get_conversation_session(session, project_id=project_id, session_id=session_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if conversation.agent_role != "keeper":
        raise HTTPException(status_code=400, detail="Only keeper sessions can be continued from the dashboard")
    if conversation.source not in {"web", "web_direct"}:
        raise HTTPException(
            status_code=400,
            detail="Only web direct sessions can be continued from the dashboard",
        )
    if conversation.status != "active":
        raise HTTPException(status_code=409, detail="This session is no longer active")

    content_text = request.content_text.strip()
    if not content_text:
        raise HTTPException(status_code=400, detail="Message content cannot be empty")

    project_config = load_project_config(project_id, workspace=workspace)
    keeper_ai = await resolve_keeper_ai_settings(
        session,
        project_id=project_id,
        project_config=project_config,
    )
    config = build_keeper_config(
        project_id,
        project_config,
        llm=llm_config_from_effective_settings(keeper_ai),
        profile_name=keeper_ai.effective_profile,
        llm_source=keeper_ai.effective_source,
    )
    keeper = await pool.get_or_create(config)

    await append_conversation_message(
        session,
        conversation=conversation,
        project_id=project_id,
        agent_id=config.agent_id,
        trace_id=get_trace_id(),
        role="user",
        content_text=content_text,
        sender_id=current_user["user_id"],
        sender_name=current_user["user_id"],
        message_source_id=None,
    )
    reply = await _run_keeper_dashboard_turn(
        session=session,
        keeper=keeper,
        conversation=conversation,
        project_id=project_id,
        agent_id=config.agent_id,
        content_text=content_text,
        sender_name=current_user["user_id"],
    )
    logger.info(
        "projects.post_project_session_message",
        project_id=project_id,
        session_id=session_id,
        reply_length=len(reply),
    )
    return await _build_conversation_session_detail(session, conversation)


@router.get("/{project_id}/local-chat/rooms", response_model=list[LocalChatRoomSummary])
async def list_local_chat_rooms(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return Local Chat Scout rooms for one project."""
    await _get_project_for_user(project_id, current_user, session)
    result = await session.execute(
        select(Group)
        .where(
            Group.project_id == project_id,
            Group.im_platform == "web_local",
            Group.deleted_at.is_(None),
        )
        .order_by(Group.created_at.desc())
    )
    rooms = result.scalars().all()
    return [await _build_local_chat_room_summary(session, room) for room in rooms]


@router.post("/{project_id}/local-chat/rooms", response_model=LocalChatRoomDetail, status_code=201)
async def create_local_chat_room(
    project_id: str,
    request: CreateLocalChatRoomRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Create one Local Chat Scout room backed by the shared groups model."""
    import yaml

    await _get_project_for_user(project_id, current_user, session)

    room_name = request.room_name.strip()
    if not room_name:
        raise HTTPException(status_code=400, detail="Room name cannot be empty")

    room_id = uuid.uuid4().hex
    room_chat_id = f"webgrp:{room_id}"
    config_path = f"projects/{project_id}/groups/{room_chat_id}/config.yaml"
    scout_agent_id = f"scout:{project_id}:{room_id}"

    room = Group(
        id=room_id,
        project_id=project_id,
        chat_id=room_chat_id,
        channel_id=None,
        name=room_name,
        group_type="internal",
        im_platform="web_local",
        config_path=config_path,
    )
    session.add(room)
    session.add(
        Agent(
            id=scout_agent_id,
            project_id=project_id,
            role="scout",
            group_id=room_chat_id,
            config_path=config_path,
            status="active",
        )
    )
    await session.commit()

    group_dir = workspace / project_id / "groups" / room_chat_id
    group_dir.mkdir(parents=True, exist_ok=True)
    group_config = {
        "group": {
            "id": room_id,
            "name": room_name,
            "type": "local_room",
            "provider": "web_local",
        },
        "scout": {
            "role": request.role_description
            or "You are a collaborative Scout helping the Local Chat room participants.",
        },
        "installed_skills": [],
    }
    (group_dir / "config.yaml").write_text(
        yaml.dump(group_config, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    (group_dir / "MEMORY.md").write_text(
        f"# {room_name}\n\n> Local Chat room created, no memories yet.\n",
        encoding="utf-8",
    )

    logger.info("projects.local_chat_room_created", project_id=project_id, room_id=room_id, room_chat_id=room_chat_id)
    return await _build_local_chat_room_detail(
        session,
        room,
        scout_agent_id=scout_agent_id,
    )


@router.get("/{project_id}/local-chat/rooms/{room_id}", response_model=LocalChatRoomDetail)
async def get_local_chat_room(
    project_id: str,
    room_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return one Local Chat Scout room with its latest transcript."""
    await _get_project_for_user(project_id, current_user, session)
    room = await _get_local_chat_room(session, project_id=project_id, room_id=room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="Local Chat room not found")
    return await _build_local_chat_room_detail(session, room)


@router.post("/{project_id}/local-chat/rooms/{room_id}/messages", response_model=LocalChatRoomDetail)
async def post_local_chat_room_message(
    project_id: str,
    room_id: str,
    request: PostLocalChatRoomMessageRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    pool=Depends(get_pool),
    workspace: Path = Depends(get_workspace),
):
    """Append one explicit-actor message to a Local Chat Scout room and run Scout."""
    await _get_project_for_user(project_id, current_user, session)
    room = await _get_local_chat_room(session, project_id=project_id, room_id=room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="Local Chat room not found")

    content_text = request.content_text.strip()
    sender_id = request.sender_id.strip()
    sender_name = request.sender_name.strip()
    if not content_text:
        raise HTTPException(status_code=400, detail="Message content cannot be empty")
    if not sender_id or not sender_name:
        raise HTTPException(status_code=400, detail="Local Chat room messages require sender_id and sender_name")

    scout_agent_id = f"scout:{project_id}:{room.id}"

    conversation = await choose_conversation_session(
        session,
        project_id=project_id,
        agent_id=scout_agent_id,
        agent_role="scout",
        source="web_group",
        counterparty_id=None,
        counterparty_name=room.name,
        group_id=room.id,
        manual_reset=False,
    )
    await append_conversation_message(
        session,
        conversation=conversation,
        project_id=project_id,
        agent_id=scout_agent_id,
        trace_id=get_trace_id(),
        role="user",
        content_text=content_text,
        sender_id=sender_id,
        sender_name=sender_name,
        message_source_id=None,
    )

    try:
        project_config = load_project_config(project_id, workspace=workspace)
        group_config = load_group_config(project_id, room.chat_id, workspace=workspace)
        scout_ai = await resolve_scout_ai_settings(
            session,
            project_id=project_id,
            group_id=room.chat_id,
            group_config=group_config,
            group_uuid=room.id,
            project_config=project_config,
        )
        config = build_scout_config(
            project_id,
            room.chat_id,
            group_config,
            group_uuid=room.id,
            project_config=project_config,
            llm=llm_config_from_effective_settings(scout_ai),
            profile_name=scout_ai.effective_profile,
            llm_source=scout_ai.effective_source,
        )
        scout_agent_id = config.agent_id
        scout = await pool.get_or_create(config)
    except Exception as exc:
        logger.error(
            "projects.local_chat_room_setup_failed",
            project_id=project_id,
            room_id=room.id,
            session_id=conversation.id,
            error=str(exc),
        )
        await append_conversation_message(
            session,
            conversation=conversation,
            project_id=project_id,
            agent_id=scout_agent_id,
            trace_id=get_trace_id(),
            role="assistant",
            content_text="An error occurred while preparing this Local Chat room message. Please try again later.",
            sender_id=None,
            sender_name="Scout",
            message_source_id=None,
        )
        await session.commit()
        return await _build_local_chat_room_detail(
            session,
            room,
            conversation=conversation,
            scout_agent_id=scout_agent_id,
        )

    await _run_scout_local_room_turn(
        session=session,
        scout=scout,
        room=room,
        conversation=conversation,
        project_id=project_id,
        agent_id=scout_agent_id,
        content_text=content_text,
        sender_name=sender_name,
    )
    return await _build_local_chat_room_detail(
        session,
        room,
        conversation=conversation,
        scout_agent_id=scout_agent_id,
    )


async def _build_conversation_session_detail(
    session: AsyncSession,
    conversation,
) -> ConversationSessionDetail:
    """Return a typed session detail payload for the given conversation row."""
    messages = await list_conversation_messages(
        session,
        project_id=conversation.project_id,
        session_id=conversation.id,
    )
    trace_to_run_id = await map_run_ids_for_trace_ids(
        session,
        project_id=conversation.project_id,
        trace_ids=[msg.trace_id for msg in messages if msg.trace_id],
    )
    return ConversationSessionDetail(
        session_id=conversation.id,
        project_id=conversation.project_id,
        agent_id=conversation.agent_id,
        agent_role=conversation.agent_role,
        source=_public_conversation_source(conversation.source),
        counterparty_id=conversation.counterparty_id,
        counterparty_name=conversation.counterparty_name,
        group_id=conversation.group_id,
        status=conversation.status,
        message_count=int(conversation.message_count),
        started_at=conversation.started_at,
        last_message_at=conversation.last_message_at,
        last_trace_id=conversation.last_trace_id or None,
        messages=[
            ConversationMessageItem(
                message_id=msg.id,
                session_id=msg.session_id,
                project_id=msg.project_id,
                agent_id=msg.agent_id,
                run_id=trace_to_run_id.get(msg.trace_id or ""),
                trace_id=msg.trace_id or None,
                role=msg.role,
                sender_id=msg.sender_id,
                sender_name=msg.sender_name,
                content_text=msg.content_text,
                content_json=msg.content_json or {},
                message_source_id=msg.message_source_id,
                created_at=msg.created_at,
            )
            for msg in messages
        ],
    )


async def _run_scout_local_room_turn(
    *,
    session: AsyncSession,
    scout,
    room: Group,
    conversation,
    project_id: str,
    agent_id: str,
    content_text: str,
    sender_name: str,
) -> None:
    """Execute one Local Chat Scout room turn and persist visible outbound messages."""
    buffered_messenger = _BufferedLocalChatMessenger(expected_group_id=room.chat_id)
    send_tool = None
    previous_client = None
    if scout.tools and "send_message" in scout.tools._tools:
        send_tool = scout.tools._tools["send_message"]
        previous_client = getattr(send_tool, "_feishu", None)
        send_tool._feishu = buffered_messenger

    send_flag_token = send_message_fired.set(False)
    error_reply: str | None = None
    reply = ""
    try:
        reply = await scout.run(content_text, sender=sender_name, session_id=conversation.id)
    except Exception as exc:
        logger.error(
            "projects.local_chat_room_turn_failed",
            project_id=project_id,
            room_id=room.id,
            session_id=conversation.id,
            error=str(exc),
        )
        error_reply = (
            "An error occurred while processing this Local Chat room message. "
            "Please try again later."
        )
    finally:
        send_message_fired.reset(send_flag_token)
        if send_tool is not None:
            send_tool._feishu = previous_client

    await bind_trace_llm_usage_to_session(
        session,
        project_id=project_id,
        trace_id=get_trace_id(),
        session_id=conversation.id,
    )

    for buffered_text in buffered_messenger.messages:
        await append_conversation_message(
            session,
            conversation=conversation,
            project_id=project_id,
            agent_id=agent_id,
            trace_id=get_trace_id(),
            role="assistant",
            content_text=buffered_text,
            sender_id=None,
            sender_name="Scout",
            message_source_id=None,
        )

    if error_reply is not None:
        await append_conversation_message(
            session,
            conversation=conversation,
            project_id=project_id,
            agent_id=agent_id,
            trace_id=get_trace_id(),
            role="assistant",
            content_text=error_reply,
            sender_id=None,
            sender_name="Scout",
            message_source_id=None,
        )
        await session.commit()
        return

    if reply and not buffered_messenger.messages:
        await append_conversation_message(
            session,
            conversation=conversation,
            project_id=project_id,
            agent_id=agent_id,
            trace_id=get_trace_id(),
            role="assistant",
            content_text=reply,
            sender_id=None,
            sender_name="Scout",
            message_source_id=None,
        )
    elif not reply and not buffered_messenger.messages:
        fallback = (
            "Sorry, I couldn't process that request. My capabilities include: answering questions, "
            "querying data, and recording feedback. If needed, please contact the Keeper."
        )
        await append_conversation_message(
            session,
            conversation=conversation,
            project_id=project_id,
            agent_id=agent_id,
            trace_id=get_trace_id(),
            role="assistant",
            content_text=fallback,
            sender_id=None,
            sender_name="Scout",
            message_source_id=None,
        )

    await session.commit()


async def _run_keeper_dashboard_turn(
    *,
    session: AsyncSession,
    keeper,
    conversation,
    project_id: str,
    agent_id: str,
    content_text: str,
    sender_name: str,
) -> str:
    """Execute one Keeper turn for a dashboard-authored message and persist the reply."""
    try:
        reply = await keeper.run(content_text, sender=sender_name, session_id=conversation.id)
        if not reply:
            reply = (
                "I processed your request but couldn't generate a response. "
                "Please rephrase or try again."
            )
    except Exception as exc:
        logger.error(
            "projects.keeper_dashboard_turn_failed",
            project_id=project_id,
            session_id=conversation.id,
            error=str(exc),
        )
        reply = (
            f"Keeper encountered an error: {type(exc).__name__}. "
            "Please check the server logs or contact the admin."
        )

    await bind_trace_llm_usage_to_session(
        session,
        project_id=project_id,
        trace_id=get_trace_id(),
        session_id=conversation.id,
    )
    await append_conversation_message(
        session,
        conversation=conversation,
        project_id=project_id,
        agent_id=agent_id,
        trace_id=get_trace_id(),
        role="assistant",
        content_text=reply,
        sender_id=None,
        sender_name="Keeper",
        message_source_id=None,
    )
    await session.commit()
    return reply


def _feishu_test(app_id: str, app_secret: str) -> bool:
    """Call Feishu auth API synchronously to validate credentials. Returns True on success."""
    import lark_oapi as lark
    from lark_oapi.api.auth.v3 import (
        InternalTenantAccessTokenRequest,
        InternalTenantAccessTokenRequestBody,
    )

    client = (
        lark.Client.builder()
        .app_id(app_id)
        .app_secret(app_secret)
        .domain(lark.FEISHU_DOMAIN)
        .log_level(lark.LogLevel.ERROR)
        .build()
    )
    body = (
        InternalTenantAccessTokenRequestBody.builder()
        .app_id(app_id)
        .app_secret(app_secret)
        .build()
    )
    req = InternalTenantAccessTokenRequest.builder().request_body(body).build()
    resp = client.auth.v3.tenant_access_token.internal(req)
    return resp.success()


# ============================================================================
# Channel CRUD — /api/projects/{project_id}/channels
# ============================================================================


@router.get("/{project_id}/token-usage", response_model=list[TokenUsageDayRow])
async def get_project_token_usage(
    project_id: str,
    days: int = 7,
    agent_id: str | None = None,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return daily token consumption aggregated by model for the last N days."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if current_user.get("role") != "admin" and project.pm_user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")

    rows = await get_token_usage(session, project_id=project_id, days=days, agent_id=agent_id)
    return [
        TokenUsageDayRow(
            date=row.date,
            model=row.model,
            input_tokens=row.input_tokens,
            output_tokens=row.output_tokens,
        )
        for row in rows
    ]


@router.get("/{project_id}/token-usage/agents", response_model=list[TokenUsageScopeRow])
async def get_project_agent_token_usage(
    project_id: str,
    days: int = 7,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return token usage aggregated by agent_id and model for a project."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if current_user.get("role") != "admin" and project.pm_user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")

    rows = await get_agent_token_usage_summary(session, project_id=project_id, days=days)
    return [
        TokenUsageScopeRow(
            scope_id=row.scope_id,
            model=row.model,
            input_tokens=row.input_tokens,
            output_tokens=row.output_tokens,
            cache_read_tokens=row.cache_read_tokens,
            cache_write_tokens=row.cache_write_tokens,
            request_count=row.request_count,
            error_count=row.error_count,
            estimated_cost_usd=row.estimated_cost_usd,
        )
        for row in rows
    ]


@router.get("/{project_id}/token-usage/sessions", response_model=list[TokenUsageScopeRow])
async def get_project_session_token_usage(
    project_id: str,
    days: int = 7,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return token usage aggregated by session_id and model for a project."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if current_user.get("role") != "admin" and project.pm_user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")

    rows = await get_session_token_usage_summary(session, project_id=project_id, days=days)
    return [
        TokenUsageScopeRow(
            scope_id=row.scope_id,
            model=row.model,
            input_tokens=row.input_tokens,
            output_tokens=row.output_tokens,
            cache_read_tokens=row.cache_read_tokens,
            cache_write_tokens=row.cache_write_tokens,
            request_count=row.request_count,
            error_count=row.error_count,
            estimated_cost_usd=row.estimated_cost_usd,
        )
        for row in rows
    ]


@router.get("/{project_id}/channels", response_model=list[ChannelInfo])
async def list_channels(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List all Feishu channels configured for a project."""
    await _get_project_for_user(project_id, current_user, session)
    result = await session.execute(
        select(ProjectChannel).where(ProjectChannel.project_id == project_id)
    )
    channels = result.scalars().all()
    return [
        ChannelInfo(channel_id=ch.id, feishu_app_id=ch.feishu_app_id, label=ch.label, is_keeper=ch.is_keeper)
        for ch in channels
    ]


@router.post("/{project_id}/channels", response_model=ChannelInfo, status_code=201)
async def create_channel(
    project_id: str,
    request: CreateChannelRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    encryption_key: str = Depends(get_encryption_key),
    ws_manager=Depends(get_project_ws_manager),
):
    """Add a new Feishu App channel to a project and start its WebSocket listener."""
    import uuid

    from hive.gateway.crypto import encrypt_secret

    await _get_project_for_user(project_id, current_user, session)

    # Guard: duplicate app_id within the same project
    existing = await session.execute(
        select(ProjectChannel).where(
            ProjectChannel.project_id == project_id,
            ProjectChannel.feishu_app_id == request.feishu_app_id,
        )
    )
    if existing.scalars().first():
        raise HTTPException(status_code=409, detail="Channel with this app_id already exists")

    channel_id = uuid.uuid4().hex
    channel = ProjectChannel(
        id=channel_id,
        project_id=project_id,
        feishu_app_id=request.feishu_app_id,
        feishu_app_secret_enc=encrypt_secret(request.app_secret, encryption_key),
        label=request.label,
        is_keeper=False,
    )
    session.add(channel)
    await session.commit()

    ws_manager.start_channel(
        channel_id, project_id, request.feishu_app_id, request.app_secret,
        is_keeper=channel.is_keeper,
    )
    logger.info("channel.created", project_id=project_id, channel_id=channel_id, app_id=request.feishu_app_id)
    return ChannelInfo(
        channel_id=channel_id, feishu_app_id=request.feishu_app_id,
        label=request.label, is_keeper=channel.is_keeper,
    )


@router.patch("/{project_id}/channels/{channel_id}", response_model=ChannelInfo)
async def update_channel(
    project_id: str,
    channel_id: str,
    request: UpdateChannelRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    encryption_key: str = Depends(get_encryption_key),
    ws_manager=Depends(get_project_ws_manager),
):
    """Update a channel's app_id, app_secret, and/or label.

    - app_secret is required when changing feishu_app_id.
    - label-only edits do not require app_secret.
    """
    from hive.gateway.crypto import encrypt_secret

    await _get_project_for_user(project_id, current_user, session)
    channel = await _get_channel_for_project(channel_id, project_id, session)

    app_id_changed = request.feishu_app_id and request.feishu_app_id != channel.feishu_app_id
    if app_id_changed and not request.app_secret:
        raise HTTPException(status_code=422, detail="app_secret is required when changing feishu_app_id")

    if app_id_changed:
        # Check uniqueness of new app_id within the project
        dup = await session.execute(
            select(ProjectChannel).where(
                ProjectChannel.project_id == project_id,
                ProjectChannel.feishu_app_id == request.feishu_app_id,
                ProjectChannel.id != channel_id,
            )
        )
        if dup.scalars().first():
            raise HTTPException(status_code=409, detail="Channel with this app_id already exists")
        channel.feishu_app_id = request.feishu_app_id

    if request.app_secret:
        channel.feishu_app_secret_enc = encrypt_secret(request.app_secret, encryption_key)
    if request.label is not None:
        channel.label = request.label
    await session.commit()

    # Restart WS if credentials changed (need the plaintext secret)
    if request.app_secret:
        ws_manager.start_channel(
            channel_id, project_id, channel.feishu_app_id, request.app_secret,
            is_keeper=channel.is_keeper,
        )
    logger.info("channel.updated", project_id=project_id, channel_id=channel_id)
    return ChannelInfo(
        channel_id=channel_id, feishu_app_id=channel.feishu_app_id,
        label=channel.label, is_keeper=channel.is_keeper,
    )


@router.delete("/{project_id}/channels/{channel_id}", status_code=204)
async def delete_channel(
    project_id: str,
    channel_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    ws_manager=Depends(get_project_ws_manager),
):
    """Delete a channel and stop its WebSocket listener."""
    await _get_project_for_user(project_id, current_user, session)
    channel = await _get_channel_for_project(channel_id, project_id, session)

    ws_manager.stop_channel(channel_id)
    await session.delete(channel)
    await session.commit()
    logger.info("channel.deleted", project_id=project_id, channel_id=channel_id)


@router.post("/{project_id}/channels/{channel_id}/set-keeper", response_model=ChannelInfo)
async def set_keeper_channel(
    project_id: str,
    channel_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    encryption_key: str = Depends(get_encryption_key),
    ws_manager=Depends(get_project_ws_manager),
):
    """Designate one channel as the Keeper channel for this project.

    Atomically unsets is_keeper on all other channels, sets it on this one,
    and restarts both old and new keeper WS connections with updated routing.
    Only the keeper channel routes PM private messages to the Keeper agent.
    """
    from hive.gateway.crypto import decrypt_secret

    await _get_project_for_user(project_id, current_user, session)
    target = await _get_channel_for_project(channel_id, project_id, session)

    # Unset existing keeper channel(s) for this project
    old_keeper_result = await session.execute(
        select(ProjectChannel).where(
            ProjectChannel.project_id == project_id,
            ProjectChannel.is_keeper == True,  # noqa: E712
            ProjectChannel.id != channel_id,
        )
    )
    old_keepers = old_keeper_result.scalars().all()
    for old in old_keepers:
        old.is_keeper = False

    target.is_keeper = True
    await session.commit()

    # Restart WS for changed channels so routing takes effect immediately
    for old in old_keepers:
        try:
            secret = decrypt_secret(old.feishu_app_secret_enc, encryption_key)
            ws_manager.start_channel(old.id, project_id, old.feishu_app_id, secret, is_keeper=False)
        except Exception as exc:
            logger.warning("set_keeper.restart_old_failed", channel_id=old.id, error=str(exc))

    try:
        secret = decrypt_secret(target.feishu_app_secret_enc, encryption_key)
        ws_manager.start_channel(channel_id, project_id, target.feishu_app_id, secret, is_keeper=True)
    except Exception as exc:
        logger.warning("set_keeper.restart_new_failed", channel_id=channel_id, error=str(exc))

    logger.info("channel.set_keeper", project_id=project_id, channel_id=channel_id)
    return ChannelInfo(channel_id=channel_id, feishu_app_id=target.feishu_app_id, label=target.label, is_keeper=True)


@router.post("/{project_id}/channels/test", response_model=TestChannelResponse)
async def test_channel(
    project_id: str,
    request: TestChannelRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Test Feishu credentials by requesting a tenant access token (does not save)."""
    import asyncio

    await _get_project_for_user(project_id, current_user, session)
    try:
        valid = await asyncio.to_thread(_feishu_test, request.app_id, request.app_secret)
    except Exception:
        valid = False
    return TestChannelResponse(
        valid=valid,
        message="Connection successful" if valid else "Invalid credentials",
    )


# ============================================================================
# Scout binding — /api/projects/{project_id}/scouts
# ============================================================================


@router.post("/{project_id}/scouts", response_model=ScoutInfo, status_code=201)
async def create_scout(
    project_id: str,
    request: CreateScoutRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Create a Scout binding from the Dashboard.

    Equivalent to asking Keeper to call create_scout, but structured and instant.
    Validates that the channel belongs to the project before creating the group record.
    """
    import uuid
    from datetime import UTC, datetime

    import yaml

    await _get_project_for_user(project_id, current_user, session)

    # Verify channel belongs to this project
    await _get_channel_for_project(request.channel_id, project_id, session)

    # Guard: duplicate (chat_id, channel_id) within the same project
    existing = await session.execute(
        select(Group).where(
            Group.chat_id == request.chat_id,
            Group.channel_id == request.channel_id,
        )
    )
    if existing.scalars().first():
        raise HTTPException(
            status_code=409,
            detail="A Scout for this group and channel already exists",
        )

    group_uuid = uuid.uuid4().hex
    config_path = f"projects/{project_id}/groups/{request.chat_id}/config.yaml"

    group = Group(
        id=group_uuid,
        project_id=project_id,
        chat_id=request.chat_id,
        channel_id=request.channel_id,
        name=request.group_name,
        group_type=request.group_type,
        config_path=config_path,
    )
    session.add(group)

    # Use group UUID as agent_id so two Scouts in the same Feishu group
    # (same chat_id, different channels) have distinct pool entries.
    agent_id = f"scout:{project_id}:{group_uuid}"
    agent = Agent(
        id=agent_id,
        project_id=project_id,
        role="scout",
        group_id=request.chat_id,
        config_path=config_path,
        status="active",
    )
    session.add(agent)
    await session.commit()

    # Write group config.yaml to workspace
    group_dir = workspace / project_id / "groups" / request.chat_id
    group_dir.mkdir(parents=True, exist_ok=True)

    group_config = {
        "group": {"id": request.chat_id, "name": request.group_name, "type": request.group_type},
        "scout": {"role": request.role_description},
        "installed_skills": [],
    }
    (group_dir / "config.yaml").write_text(
        yaml.dump(group_config, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    (group_dir / "MEMORY.md").write_text(
        f"# {request.group_name}\n\n> Scout just created, no memories yet.\n",
        encoding="utf-8",
    )

    logger.info("scout.created", project_id=project_id, chat_id=request.chat_id, channel_id=request.channel_id)
    return ScoutInfo(
        agent_id=agent_id,
        group_id=request.chat_id,
        group_name=request.group_name,
        group_type=request.group_type,
        status="active",
        installed_skills=[],
        channel_id=request.channel_id,
        created_at=datetime.now(UTC),
    )


@router.delete("/{project_id}/scouts/{chat_id}", status_code=204)
async def delete_scout(
    project_id: str,
    chat_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Delete a Scout binding — removes the group and agent records.

    Config files on disk are retained so the data can be recovered if needed.
    """
    await _get_project_for_user(project_id, current_user, session)

    group_result = await session.execute(
        select(Group).where(Group.project_id == project_id, Group.chat_id == chat_id)
    )
    group = group_result.scalars().first()
    if not group:
        raise HTTPException(status_code=404, detail="Scout not found")

    # Look up agent by group_id (chat_id) — works for both old (chat_id-based)
    # and new (group-uuid-based) agent_id formats.
    agent_result = await session.execute(
        select(Agent).where(
            Agent.project_id == project_id,
            Agent.role == "scout",
            Agent.group_id == chat_id,
        )
    )
    agent = agent_result.scalars().first()

    # Soft delete: set deleted_at instead of hard delete to preserve audit trail
    from datetime import UTC, datetime
    now = datetime.now(UTC)
    if agent:
        agent.deleted_at = now
    group.deleted_at = now
    await session.commit()
    logger.info("scout.deleted", project_id=project_id, chat_id=chat_id)


@router.patch("/{project_id}/scouts/{chat_id}", response_model=ScoutInfo)
async def update_scout(
    project_id: str,
    chat_id: str,
    request: UpdateScoutRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Update a Scout's chat_id, name, type, role description, or channel binding.

    The URL parameter {chat_id} identifies the current Scout.
    If request.chat_id is provided and differs, the routing key is updated:
    - groups.chat_id is changed
    - agents.group_id and agents.id are updated to the new chat_id
    - config_path in groups is updated to the new path
    - Config files on disk are kept at their old path (content is intact)
    """
    import yaml
    from sqlalchemy import update as sa_update

    await _get_project_for_user(project_id, current_user, session)

    group_result = await session.execute(
        select(Group).where(Group.project_id == project_id, Group.chat_id == chat_id)
    )
    group = group_result.scalars().first()
    if not group:
        raise HTTPException(status_code=404, detail="Scout not found")

    effective_chat_id = chat_id  # may be updated below

    # Apply channel change first so the flush below sees the final (chat_id, channel_id) pair.
    # If channel_id were updated after the flush, the constraint check would use the OLD
    # channel and incorrectly conflict when two Scouts share the same chat_id on different bots.
    if request.channel_id:
        await _get_channel_for_project(request.channel_id, project_id, session)
        group.channel_id = request.channel_id

    # Handle chat_id change
    if request.chat_id and request.chat_id != chat_id:
        import sqlalchemy.exc as sa_exc

        new_chat_id = request.chat_id

        # Fast-path dup check against the final channel_id (already updated above if provided).
        dup = await session.execute(
            select(Group).where(
                Group.project_id == project_id,
                Group.chat_id == new_chat_id,
                Group.channel_id == group.channel_id,
                Group.id != group.id,
            )
        )
        if dup.scalars().first():
            raise HTTPException(
                status_code=409,
                detail=f"A Scout with chat_id '{new_chat_id}' already exists for this channel",
            )

        new_config_path = f"projects/{project_id}/groups/{new_chat_id}/config.yaml"
        group.chat_id = new_chat_id
        group.config_path = new_config_path

        # Flush now — both chat_id and channel_id are in their final state so the
        # UNIQUE(chat_id, channel_id) constraint is evaluated correctly.
        try:
            await session.flush()
        except sa_exc.IntegrityError:
            await session.rollback()
            raise HTTPException(
                status_code=409,
                detail=f"A Scout with chat_id '{new_chat_id}' already exists for this channel",
            )

        # Update agent group_id to match new chat_id.
        # agents.id stays stable (UUID-based, no rename needed).
        await session.execute(
            sa_update(Agent)
            .where(
                Agent.project_id == project_id,
                Agent.role == "scout",
                Agent.group_id == chat_id,
            )
            .values(group_id=new_chat_id, config_path=new_config_path)
        )
        effective_chat_id = new_chat_id

    if request.group_name is not None:
        group.name = request.group_name
    if request.group_type is not None:
        group.group_type = request.group_type

    await session.commit()

    # When chat_id changed, move the whole group directory so load_group_config
    # can find config.yaml at the new path.  Do this before the config-update
    # block below so that block always works against the final location.
    if effective_chat_id != chat_id:
        old_dir = workspace / project_id / "groups" / chat_id
        new_dir = workspace / project_id / "groups" / effective_chat_id
        if old_dir.exists() and not new_dir.exists():
            try:
                old_dir.rename(new_dir)
            except Exception as exc:
                logger.warning(
                    "scout.rename_dir_failed",
                    project_id=project_id,
                    old=str(old_dir),
                    new=str(new_dir),
                    error=str(exc),
                )

    # Update config.yaml on disk — use old path if the rename above failed
    old_config_path = workspace / project_id / "groups" / chat_id / "config.yaml"
    new_config_path_fs = workspace / project_id / "groups" / effective_chat_id / "config.yaml"
    config_path = old_config_path if old_config_path.exists() else new_config_path_fs
    if config_path.exists():
        try:
            cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
            if request.group_name is not None:
                cfg.setdefault("group", {})["name"] = request.group_name
            if request.group_type is not None:
                cfg.setdefault("group", {})["type"] = request.group_type
            if request.role_description is not None:
                cfg.setdefault("scout", {})["role"] = request.role_description
            config_path.write_text(
                yaml.dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8"
            )
        except Exception as exc:
            logger.warning("scout.update_config_failed", project_id=project_id, chat_id=chat_id, error=str(exc))

    # Re-read config for the response
    role_description: str | None = None
    if config_path.exists():
        try:
            cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
            role_description = cfg.get("scout", {}).get("role")
        except Exception:
            pass

    logger.info("scout.updated", project_id=project_id, chat_id=effective_chat_id)
    return ScoutInfo(
        agent_id=f"scout:{project_id}:{group.id}",
        group_id=effective_chat_id,
        group_name=group.name or effective_chat_id,
        group_type=group.group_type,
        status="active",
        installed_skills=[],
        channel_id=group.channel_id,
        role_description=role_description,
        created_at=group.created_at,
    )


# ============================================================================
# Traces — /api/projects/{project_id}/traces
# ============================================================================


@router.get("/{project_id}/traces", response_model=list[TraceListItem])
async def list_project_traces(
    project_id: str,
    days: int = 7,
    limit: int = 50,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return root spans for agent executions in a project."""
    await _get_project_for_user(project_id, current_user, session)
    rows = await list_traces(session, project_id=project_id, days=days, limit=limit)
    return [
        TraceListItem(
            trace_id=r.trace_id,
            agent_id=r.agent_id,
            operation=r.operation,
            status=r.status,
            duration_ms=r.duration_ms,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/{project_id}/traces/{trace_id}", response_model=TraceDetail)
async def get_trace_detail(
    project_id: str,
    trace_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return all spans for one trace."""
    await _get_project_for_user(project_id, current_user, session)
    spans = await get_trace_spans(session, project_id=project_id, trace_id=trace_id)
    if not spans:
        raise HTTPException(status_code=404, detail="Trace not found")
    return TraceDetail(
        trace_id=trace_id,
        project_id=project_id,
        spans=[
            SpanDetail(
                span_id=s.span_id,
                parent_span_id=s.parent_span_id,
                operation=s.operation,
                status=s.status,
                start_time=s.start_time,
                duration_ms=s.duration_ms,
                attributes=s.attributes or {},
            )
            for s in spans
        ],
    )


# ============================================================================
# Project-local skill evolution — /api/projects/{project_id}/skills/drafts/{skill_name}
# ============================================================================


@router.put("/{project_id}/skills/drafts/{skill_name}", response_model=ProjectSkillDraftInfo)
async def upsert_project_skill_draft(
    project_id: str,
    skill_name: str,
    request: ProjectSkillDraftRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Create or replace one project-local skill draft inside the project workspace."""
    await _get_project_for_user(project_id, current_user, session)
    service = ProjectSkillEvolutionService(workspace / project_id)
    try:
        draft = service.upsert_draft(
            skill_name=skill_name,
            skill_markdown=request.skill_markdown,
            script_content=request.script_content,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return ProjectSkillDraftInfo(
        skill_name=draft.skill_name,
        draft_path=draft.draft_path,
        status="draft",
        updated_at=draft.updated_at,
        evaluation_path=draft.evaluation_path,
        promotion_ready=draft.promotion_ready,
    )


@router.post(
    "/{project_id}/skills/drafts/{skill_name}/evaluate",
    response_model=ProjectSkillEvaluationInfo,
)
async def evaluate_project_skill_draft(
    project_id: str,
    skill_name: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Evaluate one project-local skill draft and persist a promotion gate report."""
    project = await _get_project_for_user(project_id, current_user, session)
    service = ProjectSkillEvolutionService(workspace / project_id)
    try:
        evaluation = service.evaluate_draft(skill_name)
    except ProjectSkillDraftNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _write_project_skill_evolution_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        skill_name=skill_name,
        action="evaluate",
        status="approved" if evaluation.promotion_ready else "rejected",
        payload={
            "event_type": "project_skill_evaluation",
            "skill_name": evaluation.skill_name,
            "risk_level": evaluation.risk_level,
            "promotion_ready": evaluation.promotion_ready,
            "evaluation_path": evaluation.evaluation_path,
            "draft_path": evaluation.draft_path,
            "version": evaluation.metadata.version,
        },
        description=(
            f"Evaluated project-local skill draft {skill_name!r} for project {project.id!r} "
            f"with risk level {evaluation.risk_level!r}."
        ),
    )
    await session.commit()

    return ProjectSkillEvaluationInfo(
        skill_name=evaluation.skill_name,
        draft_path=evaluation.draft_path,
        evaluation_path=evaluation.evaluation_path,
        status="ready" if evaluation.promotion_ready else "blocked",
        risk_level=evaluation.risk_level,
        promotion_ready=evaluation.promotion_ready,
        evaluated_at=evaluation.evaluated_at,
        version=evaluation.metadata.version,
        description=evaluation.metadata.description,
        findings=[
            ProjectSkillFindingInfo(
                dimension=finding.dimension.value,
                severity=finding.severity.value,
                file_path=finding.file_path,
                line=finding.line,
                detail=finding.detail,
            )
            for finding in evaluation.findings
        ],
    )


@router.post(
    "/{project_id}/skills/drafts/{skill_name}/promote",
    response_model=ProjectSkillPromotionInfo,
)
async def promote_project_skill_draft(
    project_id: str,
    skill_name: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Promote one evaluated project-local skill draft into the promoted skill slot."""
    project = await _get_project_for_user(project_id, current_user, session)
    service = ProjectSkillEvolutionService(workspace / project_id)
    try:
        promotion = service.promote_draft(skill_name)
    except ProjectSkillDraftNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProjectSkillPromotionConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _write_project_skill_evolution_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        skill_name=skill_name,
        action="promote",
        status="applied",
        payload={
            "event_type": "project_skill_promotion",
            "skill_name": promotion.skill_name,
            "promoted_path": promotion.promoted_path,
            "risk_level": promotion.risk_level,
            "evaluated_at": promotion.evaluated_at.isoformat(),
            "promoted_at": promotion.promoted_at.isoformat(),
        },
        description=(
            f"Promoted project-local skill draft {skill_name!r} for project {project.id!r} "
            f"after a passing evaluation."
        ),
    )
    await session.commit()

    return ProjectSkillPromotionInfo(
        skill_name=promotion.skill_name,
        promoted_path=promotion.promoted_path,
        status="promoted",
        risk_level=promotion.risk_level,
        promoted_at=promotion.promoted_at,
        evaluated_at=promotion.evaluated_at,
    )


# ============================================================================
# Skill security scan — /api/projects/{project_id}/skills/{skill_name}/security-scan
# ============================================================================


@router.post(
    "/{project_id}/skills/{skill_name}/security-scan",
    response_model=ProjectSkillSecurityScanInfo,
)
async def scan_skill_security(
    project_id: str,
    skill_name: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
) -> ProjectSkillSecurityScanInfo:
    """Run a security scan on a skill and return the report."""
    await _get_project_for_user(project_id, current_user, session)

    from hive.security.skill_scanner import scan_skill

    skills_root = workspace / ".." / "skills"
    if not skills_root.exists():
        skills_root = Path("skills")

    skill_dirs = list(skills_root.rglob(skill_name)) if skills_root.exists() else []
    if not skill_dirs:
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")

    skill_dir = skill_dirs[0]

    # Check network_access from SKILL.md
    network_access = False
    skill_md = skill_dir / "SKILL.md" if skill_dir.is_dir() else skill_dir
    if skill_md.exists():
        try:
            raw = skill_md.read_text(encoding="utf-8")
            if "network_access: true" in raw or "network_access: True" in raw:
                network_access = True
        except Exception:
            pass

    report = scan_skill(skill_dir, network_access=network_access)
    return ProjectSkillSecurityScanInfo(
        skill_name=report.skill_name,
        risk_level=report.risk_level.value,
        findings=[
            ProjectSkillFindingInfo(
                dimension=f.dimension.value,
                severity=f.severity.value,
                file_path=f.file_path,
                line=f.line,
                detail=f.detail,
            )
            for f in report.findings
        ],
    )
