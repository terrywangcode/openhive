"""Projects API endpoints for Dashboard.

Provides read-only access to project data, metrics, and audit logs.
All endpoints require authentication and enforce PM-level access control.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol, cast

import httpx
import structlog
import yaml
from fastapi import APIRouter, Depends, HTTPException, Query
from packages.shared.api_types import (
    AgentRunDetail,
    AgentRunEventItem,
    AgentRunListItem,
    AgentRunPage,
    AgentStatus,
    ArchivedProjectLifecycleErrorDetail,
    ChangeDecisionRequest,
    ChangeDecisionResult,
    ChangeRecord,
    ChangeRecordPage,
    ChannelInfo,
    ConnectorDescriptorRecord,
    ConnectorInstallationRecord,
    ConnectorInstallationRequest,
    ConnectorTargetBindingCreateRequest,
    ConnectorTargetBindingRecord,
    ConnectorTargetBindingUpdateRequest,
    ContinuityNoteCandidateDetail,
    ConversationMessageItem,
    ConversationMessagePage,
    ConversationSessionDetail,
    ConversationSessionListItem,
    CreateChannelRequest,
    CreateLocalChatRoomRequest,
    CreateProjectRequest,
    CreateScoutRequest,
    DevTaskApprovalRequest,
    DevTaskArtifactContent,
    DevTaskArtifactInfo,
    DevTaskCreateRequest,
    DevTaskInfo,
    DevTaskRuntimeEventPage,
    DurableFactCandidateDetail,
    EffectiveAgentAISettings,
    EffectiveAISettingsGroup,
    FlatMap,
    FlatMapValue,
    InstalledSkillAssignmentInfo,
    InstalledSkillPatchCandidateDetail,
    JsonMap,
    JsonValue,
    KeeperPairingCodeInfo,
    LocalChatRoomDetail,
    LocalChatRoomSummary,
    MetricsData,
    MetricsDataPoint,
    OperationalActionAuditEventRecord,
    OperationalActionExecutionPage,
    OperationalActionExecutionRecord,
    OperationalActionProposalPage,
    OperationalActionProposalRecord,
    OperationalActionWorkRunIntent,
    OperationalExecutionRetryRequest,
    OperationalFindingPage,
    OperationalFindingRecord,
    OperationalOutcomeRecord,
    OperationalOutcomeUpdateRequest,
    PlatformAISettings,
    PostLocalChatRoomMessageRequest,
    PostRunReviewCandidate,
    PostRunReviewDecisionRequest,
    PostRunReviewDecisionResult,
    PostRunReviewEvidenceRef,
    PostRunReviewQueueSummary,
    PostRunReviewQueueTypeStats,
    PostSessionMessageRequest,
    ProjectAISettings,
    ProjectAISettingsResponse,
    ProjectConnectorSettingsInfo,
    ProjectDetail,
    ProjectEffectiveAISettingsSummary,
    ProjectEntityAliasCreateRequest,
    ProjectEntityAliasRecord,
    ProjectEntityCreateRequest,
    ProjectEntityPage,
    ProjectEntityRecord,
    ProjectEntityUpdateRequest,
    ProjectExtensionAssignment,
    ProjectSummary,
    PromptCandidateUpdateRequest,
    PromptCandidateUpdateResponse,
    PromptReviewConfig,
    PromptReviewStepCandidate,
    PromptReviewValue,
    PromptShadowRunResponse,
    PromptTestRecord,
    RuntimeApprovalResumeRequest,
    RuntimeApprovalResumeResponse,
    ScoutInfo,
    SignalRecord,
    SkillEvolutionCandidate,
    SkillEvolutionDecisionRequest,
    SkillEvolutionDecisionResult,
    SkillEvolutionQueueSummary,
    SourceBindingCreateRequest,
    SourceBindingRecord,
    SourceBindingUpdateRequest,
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
    WorkRunArtifactContent,
    WorkRunArtifactInfo,
    WorkRunCreateRequest,
    WorkRunInfo,
    WorkRunReviewRequest,
    WorkRunRuntimeEventPage,
)
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import case, func, select, update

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
from hive.agent.run_state import RunResumeConflictError, RunResumeRequest, RunStateError
from hive.agent.scope import AgentScope
from hive.agent.tools.scout_tools import send_message_fired
from hive.channels.models import ConversationKind, InboundMessage
from hive.config import load_group_config, load_project_config
from hive.connectors.composition import build_default_connector_registry
from hive.connectors.installations import (
    ConnectorInstallationCreate,
    ConnectorInstallationStore,
    ConnectorInstallationStoreError,
    ConnectorTargetBindingCreate,
    ConnectorTargetBindingUpdate,
    CredentialHandleInfo,
    resolve_credential_handle_for_connector,
    validate_credential_handle,
)
from hive.connectors.models import (
    ConnectorDescriptor,
    ConnectorFactoryContext,
    ConnectorTargetBinding,
    OutcomeSyncConnector,
)
from hive.connectors.registry import ConnectorRegistry, ConnectorRegistryError
from hive.connectors.source import (
    SourceBindingCreate,
    SourceBindingStore,
    SourceBindingStoreError,
    SourceBindingUpdate,
)
from hive.db.models import (
    Agent,
    AgentAIOverride,
    AgentChange,
    AgentMetric,
    AgentRun,
    ConversationSession,
    ExtensionAssignment,
    Group,
    PlatformExtensionEntitlement,
    PlatformExtensionGovernance,
    PlatformSkillUserGrant,
    Project,
    ProjectChannel,
    PromptTestResult,
    SignalQueue,
)
from hive.db.queries import (
    append_conversation_message,
    bind_trace_llm_usage_to_session,
    choose_conversation_session,
    create_keeper_pairing_code,
    get_account_token_usage,
    get_agent_run,
    get_agent_token_usage_summary,
    get_conversation_message,
    get_conversation_session,
    get_project_token_usage_summary,
    get_run_spans,
    get_session_token_usage_summary,
    get_token_usage,
    get_tool_artifact,
    get_trace_spans,
    list_agent_run_events,
    list_agent_runs,
    list_conversation_message_page,
    list_conversation_messages,
    list_conversation_sessions,
    list_tool_artifacts,
    list_traces,
    map_run_ids_for_trace_ids,
)
from hive.db.scoped import ScopedDB
from hive.errors import ConfigError, NotFoundError
from hive.extensions.policy import normalize_platform_extension_entitlement_rights
from hive.governance.approval_results import ToolApprovalResult, ToolApprovalStatus
from hive.governance.change_control import GovernedChangeService
from hive.governance.operational_actions import (
    DemoPackError,
    OperationalActionMetadata,
    list_operational_pack_ids,
    load_demo_pack,
    load_operational_pack,
    parse_operational_action_metadata,
)
from hive.governance.operational_outcomes import (
    OperationalOutcomeError,
    OperationalOutcomeStore,
)
from hive.governance.operational_outcomes import (
    OperationalOutcomeRecordRequest as GovernanceOutcomeRecordRequest,
)
from hive.governance.operational_packs import (
    OperationalPackInstallationError,
    OperationalPackInstallationStore,
    OperationalPackInstallationUpdate,
)
from hive.governance.operational_packs import (
    OperationalPackInstallRequest as GovernanceOperationalPackInstallRequest,
)
from hive.governance.operational_policy import approval_policy_from_project_config
from hive.governance.operational_store import OperationalActionStore
from hive.governance.post_run_review import (
    DurableFactCandidateGovernanceService,
    InstalledSkillPatchCandidateGovernanceService,
)
from hive.governance.project_entities import (
    ProjectEntityAliasCreate,
    ProjectEntityCreate,
    ProjectEntityRegistry,
    ProjectEntityRegistryError,
    ProjectEntityUpdate,
)
from hive.runtime.post_run_review import (
    ContinuityNoteCandidatePayload as RuntimeContinuityNoteCandidatePayload,
)
from hive.runtime.post_run_review import (
    DurableFactCandidatePayload as RuntimeDurableFactCandidatePayload,
)
from hive.runtime.post_run_review import (
    InstalledSkillPatchCandidatePayload as RuntimeInstalledSkillPatchCandidatePayload,
)
from hive.runtime.post_run_review import (
    PostRunReviewCandidateRecord as RuntimePostRunReviewCandidateRecord,
)
from hive.runtime.post_run_review import (
    PostRunReviewCandidateStore,
    PostRunReviewLifecycleService,
)
from hive.runtime.post_run_review import (
    PostRunReviewQueueSummary as RuntimePostRunReviewQueueSummary,
)
from hive.runtime.post_run_review import (
    ReviewEvidenceRef as RuntimeReviewEvidenceRef,
)
from hive.security.memory_sanitizer import MemorySanitizer
from hive.skills.assignments import SkillAssignment
from hive.skills.backfill import InstalledSkillBackfillService
from hive.skills.evolution import (
    ProjectSkillDraftNotFoundError,
    ProjectSkillEvolutionService,
    ProjectSkillPromotionConflictError,
)
from hive.skills.materialization import (
    detect_local_skill_state,
    read_materialized_skill_content,
    write_materialized_skill_content,
)
from hive.tracing import get_trace_id

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("hive.gateway.api.projects")
_PUBLIC_PAYLOAD_SANITIZER = MemorySanitizer()

router = APIRouter(prefix="/api/projects", tags=["projects"], redirect_slashes=False)

_DEFAULT_SIGNAL_METRIC_NAME = "signal_count"
_PROJECT_SKILLS_AUDIT_AGENT_ID = "gateway:project-skills"
_SANDBOX_HTTP_TIMEOUT_SECONDS = 15.0


@dataclass(frozen=True)
class _PromptPromotionResult:
    config_path: str
    promoted_steps: tuple[str, ...]
    already_promoted: bool = False


def _validated_metric_name(metric_name: str) -> str:
    if metric_name == "negative_count":
        raise HTTPException(
            status_code=400,
            detail="metric_name 'negative_count' has been retired; use 'signal_count' instead",
        )
    return metric_name


def _is_project_owned_runtime_agent_id(*, project_id: str, agent_id: str) -> bool:
    prefixes = (
        f"keeper:{project_id}",
        f"scout:{project_id}:",
        f"worker:{project_id}:",
        f"gateway:post-run-review:{project_id}",
    )
    return agent_id.startswith(prefixes)


def _default_runtime_approval_message(status: ToolApprovalStatus) -> str:
    if status is ToolApprovalStatus.APPROVED:
        return "The operator approved this tool call. Continue from the approved result."
    if status is ToolApprovalStatus.REJECTED:
        return "The operator rejected this tool call. Replan with a safer alternative."
    if status is ToolApprovalStatus.EXPIRED:
        return "The approval request expired. Replan without repeating the blocked side effect."
    if status is ToolApprovalStatus.REQUIRES_MORE_CONTEXT:
        return "The operator requested more context before approving this tool call."
    if status is ToolApprovalStatus.SUPERSEDED:
        return "The approval request is no longer active. Refresh state before continuing."
    return "The approval workflow failed. Do not repeat the side effect unless a new approval is requested."


type _ChangeRiskLevel = Literal["low", "medium", "high"]
type _ChangeType = Literal[
    "config_update",
    "prompt_update",
    "prompt_test_review",
    "memory_promotion",
    "skill_update",
    "skill_install",
    "pipeline_deploy",
    "manual",
    "capability_usage",
    "business_action",
]
type _ChangeTriggeredBy = Literal["admin", "keeper", "pm", "system", "validator"]
type _ChangeStatus = Literal["pending", "approved", "rejected", "applied", "failed", "suppressed"]
type _ProjectStatus = Literal["active", "paused", "archived"]
type _ProjectAccessMode = Literal["read", "mutate"]
type _AgentStatusLiteral = Literal["active", "idle", "error", "stopped"]
type _GroupType = Literal["internal", "client"]
type _ExtensionAssignmentType = Literal["project", "agent", "blueprint_default"]
type _SignalSeverity = Literal["low", "medium", "high"]
type _SignalStatus = Literal["pending", "processed", "ignored"]
type _PromptTestStatus = Literal["pending", "approved", "rejected", "superseded"]
type _PostRunReviewCandidateType = Literal["durable_fact", "installed_skill_patch", "continuity_note"]
type _PostRunReviewCandidateStatus = Literal["pending", "approved", "rejected", "applied", "failed", "expired"]
type _ConversationSource = Literal["feishu_private", "feishu_group", "web_direct", "web_group"]
type _KeeperPairingStatus = Literal["active", "used", "expired"]
type _ToolExecutionContext = Literal["tool", "skill"]
type _ProjectSkillRiskLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
type _ProjectSkillMutationAction = Literal["install", "upgrade", "remove", "edit"]
type _QueryParamValue = str | int | float | bool | None
type _QueryParams = Mapping[str, _QueryParamValue | list[_QueryParamValue] | tuple[_QueryParamValue, ...]]


class _ProjectRow(Protocol):
    id: str
    name: str
    status: str
    pm_user_id: str | None
    created_at: datetime


class _AgentRow(Protocol):
    id: str
    project_id: str
    role: str
    status: str
    group_id: str | None
    config_path: str | None
    deleted_at: datetime | None


class _GroupRow(Protocol):
    id: str
    project_id: str
    chat_id: str
    channel_id: str | None
    name: str | None
    group_type: str
    im_platform: str | None
    config_path: str | None
    created_at: datetime
    deleted_at: datetime | None


class _ProjectChannelRow(Protocol):
    id: str
    project_id: str
    feishu_app_id: str
    feishu_app_secret_enc: str
    label: str | None
    is_keeper: bool


class _SignalQueueRow(Protocol):
    id: str | int
    project_id: str
    group_id: str
    raw_content: str
    signal_type: str | None
    severity: str | None
    processed: bool
    created_at: datetime
    processed_at: datetime | None


class _PromptTestRow(Protocol):
    id: str
    project_id: str
    pipeline_id: str
    run_at: datetime
    production_prompt: str | None
    shadow_prompt: str
    input_sample: list[object] | None
    production_output: list[object] | None
    shadow_output: list[object] | None
    diff_count: int
    total_count: int
    status: str
    created_at: datetime


class _ExtensionAssignmentRow(Protocol):
    project_id: str
    extension_id: str
    version: str
    assignment_type: str
    agent_id: str | None
    enabled: bool
    assigned_at: datetime
    assigned_by: str


class _PlatformExtensionEntitlementRow(Protocol):
    extension_id: str
    operator_user_id: str
    can_assign: bool
    can_edit_local_copy: bool
    can_pin_version: bool
    can_upgrade_version: bool
    can_override_source: bool
    can_promote_shared: bool


class _PlatformExtensionGovernanceRow(Protocol):
    extension_id: str
    visibility: str


@dataclass(frozen=True)
class _SkillMutationTarget:
    agent_id: str
    role: Literal["keeper", "scout"]
    group_id: str | None = None


@dataclass(frozen=True)
class _InstalledSkillMutationContext:
    assignment: InstalledSkillAssignmentInfo
    managed_extension_ids: tuple[str, ...] = ()


class _KeeperPairingCodeRow(Protocol):
    code: str
    expires_at: datetime


class _AgentChangeRow(Protocol):
    id: str | int
    project_id: str | None
    agent_id: str
    change_type: str
    description: str | None
    triggered_by: str | None
    status: str | None
    diff_content: str | None
    proposal_risk_level: str | None
    proposal_auto_apply: bool | None
    proposal_application_safe: bool | None
    proposal_metadata: Mapping[str, object] | None
    shadow_test_result: Mapping[str, object] | None
    created_at: datetime


class _ConversationSessionRow(Protocol):
    id: str
    project_id: str
    agent_id: str
    agent_role: str
    source: str
    counterparty_id: str | None
    counterparty_name: str | None
    group_id: str | None
    status: str
    message_count: int
    started_at: datetime
    last_message_at: datetime
    last_trace_id: str | None


class _ConversationMessageRow(Protocol):
    id: str
    session_id: str
    project_id: str
    agent_id: str
    trace_id: str | None
    role: str
    sender_id: str | None
    sender_name: str | None
    content_text: str
    content_json: Mapping[str, object] | None
    message_source_id: str | None
    created_at: datetime


class _AgentRunEventRow(Protocol):
    sequence_no: int
    category: str
    event_type: str
    payload: Mapping[str, object] | None
    created_at: datetime


class _ExecutionSpanRow(Protocol):
    run_id: str | None
    span_id: str
    parent_span_id: str | None
    operation: str
    status: str
    start_time: datetime
    duration_ms: int
    attributes: Mapping[str, object] | None


class _FeishuTenantAccessResponse(Protocol):
    def success(self) -> bool: ...


class _FeishuTenantAccessTokenApi(Protocol):
    def internal(self, req: object) -> _FeishuTenantAccessResponse: ...


class _FeishuAuthV3(Protocol):
    tenant_access_token: _FeishuTenantAccessTokenApi


class _FeishuAuth(Protocol):
    v3: _FeishuAuthV3


def _as_project_row(row: object) -> _ProjectRow:
    return cast(_ProjectRow, row)


def _as_agent_row(row: object) -> _AgentRow:
    return cast(_AgentRow, row)


def _as_group_row(row: object) -> _GroupRow:
    return cast(_GroupRow, row)


def _as_project_channel_row(row: object) -> _ProjectChannelRow:
    return cast(_ProjectChannelRow, row)


def _as_signal_row(row: object) -> _SignalQueueRow:
    return cast(_SignalQueueRow, row)


def _as_prompt_test_row(row: object) -> _PromptTestRow:
    return cast(_PromptTestRow, row)


def _as_keeper_pairing_code_row(row: object) -> _KeeperPairingCodeRow:
    return cast(_KeeperPairingCodeRow, row)


def _as_change_row(row: object) -> _AgentChangeRow:
    return cast(_AgentChangeRow, row)


def _as_conversation_session_row(row: object) -> _ConversationSessionRow:
    return cast(_ConversationSessionRow, row)


def _as_conversation_message_row(row: object) -> _ConversationMessageRow:
    return cast(_ConversationMessageRow, row)


def _as_agent_run_event_row(row: object) -> _AgentRunEventRow:
    return cast(_AgentRunEventRow, row)


def _as_execution_span_row(row: object) -> _ExecutionSpanRow:
    return cast(_ExecutionSpanRow, row)


def _json_value(value: object) -> JsonValue:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    raise TypeError(f"Unsupported JSON value {value!r}.")


def _json_map(value: Mapping[str, object] | None) -> JsonMap:
    if value is None:
        return {}
    return {str(key): _json_value(item) for key, item in value.items()}


def _sanitize_public_json_value(value: JsonValue) -> JsonValue:
    if isinstance(value, str):
        return _PUBLIC_PAYLOAD_SANITIZER.sanitize(value)
    if isinstance(value, list):
        return [_sanitize_public_json_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _sanitize_public_json_value(item) for key, item in value.items()}
    return value


def _sanitize_public_json_map(value: JsonMap | None) -> JsonMap | None:
    if value is None:
        return None
    return cast(JsonMap, _sanitize_public_json_value(value))


def _sanitize_public_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    return _PUBLIC_PAYLOAD_SANITIZER.sanitize(value)


def _serialize_public_optional_json_map(value: object) -> JsonMap | None:
    return _sanitize_public_json_map(_serialize_optional_json_map(value))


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
    raise TypeError(f"Unsupported flat value {value!r}.")


def _flat_map(value: Mapping[str, object] | None) -> FlatMap:
    if value is None:
        return {}
    return {str(key): _flat_map_value(item) for key, item in value.items()}


def _sandbox_base_url() -> str:
    return os.getenv("HIVE_SANDBOX_URL", "http://127.0.0.1:8091").rstrip("/")


def _sandbox_error_detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        text = response.text.strip()
        return text or "Sandbox request failed."
    if isinstance(body, dict):
        detail = body.get("detail")
        if isinstance(detail, str) and detail:
            return detail
    text = response.text.strip()
    return text or "Sandbox request failed."


async def _sandbox_request(
    method: str,
    path: str,
    *,
    project_id: str,
    json_body: object | None = None,
    params: _QueryParams | None = None,
) -> httpx.Response:
    filtered_params = None
    if params is not None:
        filtered_params = {key: value for key, value in params.items() if value is not None}
    try:
        async with httpx.AsyncClient(timeout=_SANDBOX_HTTP_TIMEOUT_SECONDS) as client:
            response = await client.request(
                method,
                f"{_sandbox_base_url()}{path}",
                headers={"X-Project-Id": project_id},
                json=json_body,
                params=filtered_params,
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"Sandbox unavailable: {exc}") from exc
    if response.is_error:
        raise HTTPException(status_code=response.status_code, detail=_sandbox_error_detail(response))
    return response


def _serialize_project_status(value: object) -> _ProjectStatus:
    if value in {"active", "paused", "archived"}:
        return cast(_ProjectStatus, value)
    raise ValueError(f"Unsupported project status: {value!r}")


def _serialize_agent_status(value: object) -> _AgentStatusLiteral:
    if value in {"active", "idle", "error", "stopped"}:
        return cast(_AgentStatusLiteral, value)
    raise ValueError(f"Unsupported agent status: {value!r}")


def _serialize_group_type(value: object) -> _GroupType:
    if value in {"internal", "client"}:
        return cast(_GroupType, value)
    logger.warning("projects.unsupported_group_type_defaulted", group_type=value, default="internal")
    return "internal"


def _serialize_signal_severity(value: object) -> _SignalSeverity:
    if value in {"low", "medium", "high"}:
        return cast(_SignalSeverity, value)
    return "low"


def _serialize_signal_status(value: object) -> _SignalStatus:
    if value in {"pending", "processed", "ignored"}:
        return cast(_SignalStatus, value)
    raise ValueError(f"Unsupported signal status: {value!r}")


def _serialize_prompt_test_status(value: object) -> _PromptTestStatus:
    if value in {"pending", "approved", "rejected", "superseded"}:
        return cast(_PromptTestStatus, value)
    raise ValueError(f"Unsupported prompt test status: {value!r}")


def _serialize_conversation_source(value: object) -> _ConversationSource:
    normalized = "web_direct" if value == "web" else value
    if normalized in {"feishu_private", "feishu_group", "web_direct", "web_group"}:
        return cast(_ConversationSource, normalized)
    raise ValueError(f"Unsupported conversation source: {value!r}")


def _serialize_keeper_pairing_status(value: object) -> _KeeperPairingStatus:
    if value in {"active", "used", "expired"}:
        return cast(_KeeperPairingStatus, value)
    raise ValueError(f"Unsupported keeper pairing status: {value!r}")


def _serialize_tool_execution_context(value: object) -> _ToolExecutionContext:
    if value in {"tool", "skill"}:
        return cast(_ToolExecutionContext, value)
    raise ValueError(f"Unsupported execution context: {value!r}")


def _serialize_project_skill_risk_level(value: object) -> _ProjectSkillRiskLevel:
    if value in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
        return cast(_ProjectSkillRiskLevel, value)
    raise ValueError(f"Unsupported skill risk level: {value!r}")


def _serialize_change_type(value: object) -> _ChangeType:
    if value in {
        "config_update",
        "prompt_update",
        "prompt_test_review",
        "memory_promotion",
        "skill_update",
        "skill_install",
        "pipeline_deploy",
        "manual",
        "capability_usage",
        "business_action",
    }:
        return cast(_ChangeType, value)
    raise ValueError(f"Unsupported change type: {value!r}")


def _serialize_change_triggered_by(value: object) -> _ChangeTriggeredBy:
    if value in {"admin", "keeper", "pm", "system", "validator"}:
        return cast(_ChangeTriggeredBy, value)
    raise ValueError(f"Unsupported triggered_by: {value!r}")


def _serialize_change_status(value: object) -> _ChangeStatus:
    if value in {"pending", "approved", "rejected", "applied", "failed", "suppressed"}:
        return cast(_ChangeStatus, value)
    raise ValueError(f"Unsupported change status: {value!r}")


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


class ProjectSkillCatalogItem(BaseModel):
    """One installable project skill catalog item for a target agent role."""

    skill_name: str
    version: str
    source: Literal["builtin", "project-local"]
    description: str
    compatible_agent_roles: list[str] = Field(default_factory=list)


class ProjectSkillCatalogResponse(BaseModel):
    """Filtered installable skill catalog for one actor/target pair."""

    actor_role: Literal["pm", "admin", "system"]
    target_agent_role: Literal["keeper", "scout"]
    items: list[ProjectSkillCatalogItem] = Field(default_factory=list)
    total: int


class ProjectSkillInstallGrantInfo(BaseModel):
    """One actor -> target-agent skill install grant."""

    allow_any: bool
    allow_override: bool
    allowed_skills: list[str] = Field(default_factory=list)


class ProjectSkillActorGrantInfo(BaseModel):
    """Skill install grants for both Keeper and Scout targets."""

    keeper: ProjectSkillInstallGrantInfo
    scout: ProjectSkillInstallGrantInfo


class ProjectSkillInstallGrantMatrix(BaseModel):
    """Full actor-role grant matrix for project skill installs."""

    pm: ProjectSkillActorGrantInfo
    admin: ProjectSkillActorGrantInfo
    system: ProjectSkillActorGrantInfo


class ProjectSkillPolicyInfo(BaseModel):
    """Resolved project skill install policy."""

    install_grants: ProjectSkillInstallGrantMatrix


class ProjectSkillPolicyUpdateRequest(BaseModel):
    """Full replacement payload for project skill install policy."""

    install_grants: ProjectSkillInstallGrantMatrix


class OperationalActionPackSetting(BaseModel):
    """Project-level operational action pack install state."""

    pack_id: str
    display_name: str
    version: str | None = None
    source: str = "builtin"
    installed: bool = False
    enabled: bool
    rule_count: int
    sample_signal_count: int


class OperationalPackInstallRequest(BaseModel):
    """Install or update one operational action pack for a project."""

    pack_id: str = Field(min_length=1, max_length=128)
    version: str | None = Field(default=None, max_length=64)
    source: Literal["builtin", "project-local"] = "builtin"
    config: JsonMap = Field(default_factory=dict)
    enabled: bool = True


class OperationalPackInstallationRecord(BaseModel):
    """Project-scoped operational action pack installation record."""

    installation_id: str
    project_id: str
    pack_id: str
    display_name: str
    version: str
    source: str
    config: JsonMap = Field(default_factory=dict)
    installed_by: str | None = None
    installed_at: datetime
    enabled: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class OperationalPackInstallationUpdateRequest(BaseModel):
    """Patch one installed operational action pack."""

    version: str | None = Field(default=None, max_length=64)
    config: JsonMap | None = None
    enabled: bool | None = None


class OperationalActionPolicySetting(BaseModel):
    """Project-level approval boundary for operational actions."""

    approval_required: bool = True
    required_role: Literal["pm", "admin"] = "pm"
    connector_mode: Literal["local_record_only", "target_binding"] = "local_record_only"
    external_writeback_enabled: bool = False


class ProjectOperationalActionSettingsInfo(BaseModel):
    """Resolved operational action pack and approval settings for one project."""

    packs: list[OperationalActionPackSetting] = Field(default_factory=list)
    policy: OperationalActionPolicySetting = Field(default_factory=OperationalActionPolicySetting)
    boundary_notes: list[str] = Field(default_factory=list)


class ProjectOperationalActionSettingsUpdateRequest(BaseModel):
    """Admin update payload for project operational action settings."""

    enabled_pack_ids: list[str] = Field(default_factory=list)
    approval_required: bool = True
    required_role: Literal["pm", "admin"] = "pm"
    connector_mode: Literal["local_record_only", "target_binding"] | None = None
    external_writeback_enabled: bool | None = None


class ProjectSkillInstallRequest(BaseModel):
    """Request to install one skill for one concrete target agent."""

    target_agent_id: str | None = None
    target_agent_role: Literal["keeper", "scout"] | None = None
    group_id: str | None = None
    skill_name: str = Field(min_length=1)
    runtime_name: str | None = None
    version: str | None = None
    source: Literal["builtin", "project-local"] | None = None
    install_mode: Literal["catalog", "override"] = "catalog"
    override_reason: str | None = None
    conflict_action: Literal["cancel", "overwrite", "rename"] | None = None

    @model_validator(mode="after")
    def validate_target(self) -> ProjectSkillInstallRequest:
        if self.target_agent_id:
            return self
        if self.target_agent_role == "keeper":
            return self
        if self.target_agent_role == "scout" and self.group_id:
            return self
        raise ValueError("Provide target_agent_id or a compatible legacy target_agent_role/group_id pair.")


class ProjectSkillInstallResponse(BaseModel):
    """Result of one explicit skill install action."""

    target_agent_id: str
    target_agent_role: Literal["keeper", "scout"]
    group_id: str | None = None
    skill_name: str
    template_name: str
    version: str
    source: Literal["builtin", "project-local"]
    local_path: str | None = None
    local_state: Literal["clean", "dirty", "missing"] | None = None
    status: Literal["installed", "already_installed", "conflict"]
    supported_conflict_actions: list[Literal["cancel", "overwrite", "rename"]] = Field(default_factory=list)
    message: str


class ProjectSkillUpgradeRequest(BaseModel):
    """Request to change the pinned version for one installed skill assignment."""

    target_agent_id: str | None = None
    target_agent_role: Literal["keeper", "scout"] | None = None
    group_id: str | None = None
    skill_name: str = Field(min_length=1)
    target_version: str = Field(min_length=1)
    install_mode: Literal["catalog", "override"] = "catalog"
    override_reason: str | None = None
    conflict_action: Literal["cancel", "overwrite", "rename"] | None = None

    @model_validator(mode="after")
    def validate_target(self) -> ProjectSkillUpgradeRequest:
        if self.target_agent_id:
            return self
        if self.target_agent_role == "keeper":
            return self
        if self.target_agent_role == "scout" and self.group_id:
            return self
        raise ValueError("Provide target_agent_id or a compatible legacy target_agent_role/group_id pair.")


class ProjectSkillUpgradeResponse(BaseModel):
    """Result of one explicit skill upgrade action."""

    target_agent_id: str
    target_agent_role: Literal["keeper", "scout"]
    group_id: str | None = None
    skill_name: str
    template_name: str
    previous_version: str
    version: str
    source: Literal["builtin", "project-local"]
    local_path: str | None = None
    local_state: Literal["clean", "dirty", "missing"] | None = None
    status: Literal["upgraded", "already_at_version", "conflict"]
    supported_conflict_actions: list[Literal["cancel", "overwrite", "rename"]] = Field(default_factory=list)
    message: str


class ProjectSkillRemoveRequest(BaseModel):
    """Request to remove one installed skill assignment."""

    target_agent_id: str | None = None
    target_agent_role: Literal["keeper", "scout"] | None = None
    group_id: str | None = None
    skill_name: str = Field(min_length=1)
    install_mode: Literal["catalog", "override"] = "catalog"
    override_reason: str | None = None

    @model_validator(mode="after")
    def validate_target(self) -> ProjectSkillRemoveRequest:
        if self.target_agent_id:
            return self
        if self.target_agent_role == "keeper":
            return self
        if self.target_agent_role == "scout" and self.group_id:
            return self
        raise ValueError("Provide target_agent_id or a compatible legacy target_agent_role/group_id pair.")


class ProjectSkillRemoveResponse(BaseModel):
    """Result of one explicit skill removal action."""

    target_agent_id: str
    target_agent_role: Literal["keeper", "scout"]
    group_id: str | None = None
    skill_name: str
    template_name: str | None = None
    version: str | None = None
    source: Literal["builtin", "project-local"] | None = None
    status: Literal["removed", "not_installed"]
    message: str


class ProjectInstalledSkillContentInfo(BaseModel):
    """Editable content for one installed materialized skill copy."""

    target_agent_id: str
    target_agent_role: Literal["keeper", "scout"]
    group_id: str | None = None
    skill_name: str
    template_name: str | None = None
    version: str
    source: Literal["builtin", "project-local"]
    local_path: str
    local_state: Literal["clean", "dirty", "missing"]
    skill_markdown: str
    script_content: str


class ProjectInstalledSkillContentUpdateRequest(BaseModel):
    """Request to edit one installed materialized skill copy."""

    target_agent_id: str = Field(min_length=1)
    skill_markdown: str = Field(min_length=1)
    script_content: str = Field(min_length=1)


class ProjectRuntimeReleaseResult(BaseModel):
    """Return one explicit project-scoped runtime release action."""

    released_count: int
    released_agent_ids: list[str] = Field(default_factory=list)
    remaining_active_count: int = 0
    remaining_active_agent_ids: list[str] = Field(default_factory=list)


class _BufferedLocalChatMessenger:
    """Capture Local Chat room tool sends so they can be persisted in transcript order."""

    def __init__(self, *, expected_group_id: str) -> None:
        self.expected_group_id = expected_group_id
        self.messages: list[str] = []

    async def send_text(self, group_id: str, text: str, *, thread_id: str | None = None) -> None:
        del thread_id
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


def _serialize_proposal_risk_level(value: object) -> _ChangeRiskLevel | None:
    if value in {"low", "medium", "high"}:
        return cast(_ChangeRiskLevel, value)
    return None


def _serialize_optional_bool(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _serialize_optional_json_map(value: object) -> JsonMap | None:
    return _json_map(value) if isinstance(value, Mapping) else None


def _serialize_string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _as_extension_assignment_row(row: ExtensionAssignment) -> _ExtensionAssignmentRow:
    return cast(_ExtensionAssignmentRow, row)


def _serialize_extension_assignment_type(value: object) -> _ExtensionAssignmentType:
    if value in {"project", "agent", "blueprint_default"}:
        return cast(_ExtensionAssignmentType, value)
    raise ValueError(f"Unsupported extension assignment type: {value!r}")


def _serialize_extension_assignment(assignment: ExtensionAssignment) -> ProjectExtensionAssignment:
    assignment_row = _as_extension_assignment_row(assignment)
    return ProjectExtensionAssignment(
        project_id=assignment_row.project_id,
        extension_id=assignment_row.extension_id,
        version=assignment_row.version,
        assignment_type=_serialize_extension_assignment_type(assignment_row.assignment_type),
        agent_id=assignment_row.agent_id or None,
        enabled=bool(assignment_row.enabled),
        assigned_at=assignment_row.assigned_at,
        assigned_by=assignment_row.assigned_by,
    )


def _serialize_installed_skill_assignments(
    entries: object,
    *,
    project_root: Path | None = None,
) -> list[InstalledSkillAssignmentInfo]:
    """Normalize installed_skills config entries into typed dashboard payload items."""
    if not isinstance(entries, list):
        return []

    assignments: list[InstalledSkillAssignmentInfo] = []
    for entry in entries:
        if isinstance(entry, SkillAssignment):
            assignments.append(
                InstalledSkillAssignmentInfo(
                    name=entry.name,
                    version=entry.version,
                    source=entry.source,
                    template_name=entry.template_name,
                    local_path=entry.local_path,
                    local_state=cast(
                        Literal["clean", "dirty", "missing"] | None,
                        detect_local_skill_state(
                            project_root=project_root,
                            local_path=entry.local_path,
                            expected_fingerprint=entry.materialized_fingerprint,
                        )
                        if project_root is not None
                        else None,
                    ),
                    install_mode=entry.install_mode,
                    managed_by_extensions=[],
                )
            )
            continue
        if isinstance(entry, dict):
            name = entry.get("name")
            if not isinstance(name, str) or not name:
                continue
            version = entry.get("version")
            source = entry.get("source")
            template_name = entry.get("template_name")
            local_path = entry.get("local_path")
            materialized_fingerprint = entry.get("materialized_fingerprint")
            install_mode = entry.get("install_mode")
            managed_by_extensions = entry.get("managed_by_extensions")
            assignments.append(
                InstalledSkillAssignmentInfo(
                    name=name,
                    version=version if isinstance(version, str) and version else "latest",
                    source="project-local" if source == "project-local" else "builtin",
                    template_name=template_name if isinstance(template_name, str) and template_name else None,
                    local_path=local_path if isinstance(local_path, str) and local_path else None,
                    local_state=cast(
                        Literal["clean", "dirty", "missing"] | None,
                        detect_local_skill_state(
                            project_root=project_root,
                            local_path=local_path if isinstance(local_path, str) and local_path else None,
                            expected_fingerprint=(
                                materialized_fingerprint
                                if isinstance(materialized_fingerprint, str) and materialized_fingerprint
                                else None
                            ),
                        )
                        if project_root is not None
                        else None,
                    ),
                    install_mode="override" if install_mode == "override" else "catalog",
                    managed_by_extensions=[
                        extension_id
                        for extension_id in managed_by_extensions
                        if isinstance(extension_id, str) and extension_id
                    ] if isinstance(managed_by_extensions, list) else [],
                )
            )
            continue
        if isinstance(entry, str) and entry:
            assignments.append(
                InstalledSkillAssignmentInfo(
                    name=entry,
                    version="latest",
                    source="builtin",
                    managed_by_extensions=[],
                )
            )
    return assignments


def _serialize_record_id(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, int):
        return str(value)
    raise TypeError(f"Expected a string or integer record id, got {type(value).__name__}.")


def _serialize_applied_at(value: object) -> datetime | None:
    if not isinstance(value, dict):
        return None
    application = value.get("application")
    if not isinstance(application, dict):
        return None
    applied_at = application.get("applied_at")
    if not isinstance(applied_at, str) or not applied_at:
        return None
    try:
        return _as_utc_datetime(datetime.fromisoformat(applied_at))
    except ValueError:
        return None


def _as_utc_datetime(value: datetime) -> datetime:
    """Serialize DB-naive UTC timestamps as explicit UTC at API boundaries."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _serialize_change(change: AgentChange) -> ChangeRecord:
    change_row = _as_change_row(change)
    related_run_id, related_trace_id = _extract_change_links(change_row.diff_content)
    proposal_metadata = _serialize_optional_json_map(change_row.proposal_metadata)
    return ChangeRecord(
        change_id=_serialize_record_id(change_row.id),
        project_id=change_row.project_id,
        agent_id=change_row.agent_id,
        change_type=_serialize_change_type(change_row.change_type),
        description=change_row.description or "",
        triggered_by=_serialize_change_triggered_by(change_row.triggered_by or "system"),
        status=_serialize_change_status(change_row.status or "applied"),
        diff_content=change_row.diff_content,
        proposal_risk_level=_serialize_proposal_risk_level(change_row.proposal_risk_level),
        proposal_auto_apply=_serialize_optional_bool(change_row.proposal_auto_apply),
        proposal_application_safe=_serialize_optional_bool(change_row.proposal_application_safe),
        proposal_metadata=proposal_metadata,
        shadow_test_result=_serialize_optional_json_map(change_row.shadow_test_result),
        related_run_id=related_run_id,
        related_trace_id=related_trace_id,
        created_at=_as_utc_datetime(change_row.created_at),
        applied_at=_serialize_applied_at(proposal_metadata),
    )


def _row_datetime(row: Mapping[str, object], key: str) -> datetime:
    value = row.get(key)
    if isinstance(value, datetime):
        return _as_utc_datetime(value)
    raise HTTPException(status_code=500, detail=f"Operational action row is missing datetime field {key!r}")


def _row_optional_datetime(row: Mapping[str, object], key: str) -> datetime | None:
    value = row.get(key)
    if isinstance(value, datetime):
        return _as_utc_datetime(value)
    return None


def _row_optional_record_id(row: Mapping[str, object], key: str) -> str | None:
    value = row.get(key)
    if value is None:
        return None
    return _serialize_record_id(value)


def _serialize_operational_finding_row(row: Mapping[str, object]) -> OperationalFindingRecord:
    subject: JsonMap = {}
    subject_kind = row.get("subject_kind")
    subject_label = row.get("subject_label")
    if isinstance(subject_kind, str) and subject_kind:
        subject["kind"] = subject_kind
    if isinstance(subject_label, str) and subject_label:
        subject["label"] = subject_label
    confidence_value = row.get("confidence")
    confidence = float(confidence_value) if confidence_value is not None else None
    return OperationalFindingRecord(
        finding_id=_serialize_record_id(row.get("id")),
        project_id=str(row.get("project_id") or ""),
        finding_key=str(row.get("finding_key") or ""),
        title=str(row.get("title") or ""),
        summary=str(row.get("summary") or ""),
        severity=str(row.get("severity") or "medium"),
        confidence=confidence,
        subject=subject,
        status=str(row.get("status") or "open"),
        evidence=_serialize_optional_json_map(row.get("evidence")) or {},
        source_pack_id=cast(str | None, row.get("source_pack_id")),
        rule_id=cast(str | None, row.get("rule_id")),
        metadata=_serialize_optional_json_map(row.get("extra") or row.get("metadata")) or {},
        created_at=_row_datetime(row, "created_at"),
        updated_at=_row_optional_datetime(row, "updated_at"),
    )


def _serialize_operational_execution_row(row: Mapping[str, object]) -> OperationalActionExecutionRecord:
    affected_paths_value = row.get("affected_paths")
    affected_paths = [str(item) for item in affected_paths_value] if isinstance(affected_paths_value, list) else []
    attempt_count_value = row.get("attempt_count")
    attempt_count = int(attempt_count_value) if isinstance(attempt_count_value, (int, float)) else 0
    return OperationalActionExecutionRecord(
        execution_id=_serialize_record_id(row.get("id")),
        project_id=str(row.get("project_id") or ""),
        proposal_id=_serialize_record_id(row.get("proposal_id")),
        change_id=_row_optional_record_id(row, "change_id"),
        connector_id=str(row.get("connector_id") or ""),
        idempotency_key=str(row.get("idempotency_key") or ""),
        status=str(row.get("status") or "queued"),
        dry_run_result=_serialize_public_optional_json_map(row.get("dry_run_result")),
        result=_serialize_public_optional_json_map(row.get("result")),
        external_ref=_serialize_public_optional_json_map(row.get("external_ref")),
        affected_paths=affected_paths,
        error_detail=_sanitize_public_text(row.get("error_detail")),
        attempt_count=attempt_count,
        created_at=_row_datetime(row, "created_at"),
        updated_at=_row_optional_datetime(row, "updated_at"),
        completed_at=_row_optional_datetime(row, "completed_at"),
    )


def _serialize_operational_audit_event_row(row: Mapping[str, object]) -> OperationalActionAuditEventRecord:
    return OperationalActionAuditEventRecord(
        event_id=_serialize_record_id(row.get("id")),
        project_id=str(row.get("project_id") or ""),
        proposal_id=_row_optional_record_id(row, "proposal_id"),
        execution_id=_row_optional_record_id(row, "execution_id"),
        change_id=_row_optional_record_id(row, "change_id"),
        event_type=str(row.get("event_type") or ""),
        actor_id=cast(str | None, row.get("actor_id")),
        message=_sanitize_public_text(str(row.get("message") or "")) or "",
        metadata=_serialize_public_optional_json_map(row.get("extra") or row.get("metadata")) or {},
        created_at=_row_datetime(row, "created_at"),
    )


def _serialize_operational_outcome_row(row: Mapping[str, object]) -> OperationalOutcomeRecord:
    return OperationalOutcomeRecord(
        outcome_id=_serialize_record_id(row.get("id")),
        project_id=str(row.get("project_id") or ""),
        proposal_id=_row_optional_record_id(row, "proposal_id"),
        execution_id=_row_optional_record_id(row, "execution_id"),
        connector_id=cast(str | None, row.get("connector_id")),
        outcome_key=str(row.get("outcome_key") or ""),
        status=str(row.get("status") or ""),
        summary=_sanitize_public_text(row.get("summary")),
        observed_by=cast(str | None, row.get("observed_by")),
        observed_at=_row_datetime(row, "observed_at"),
        source=str(row.get("source") or "manual"),
        external_ref=_serialize_public_optional_json_map(row.get("external_ref")),
        sync_status=str(row.get("sync_status") or "not_synced"),
        sync_error=_sanitize_public_text(row.get("sync_error")),
        last_synced_at=_row_optional_datetime(row, "last_synced_at"),
        metadata=_serialize_public_optional_json_map(row.get("extra") or row.get("metadata")) or {},
        created_at=_row_optional_datetime(row, "created_at"),
        updated_at=_row_optional_datetime(row, "updated_at"),
    )


def _serialize_connector_descriptor(descriptor: ConnectorDescriptor) -> ConnectorDescriptorRecord:
    return ConnectorDescriptorRecord(
        connector_id=descriptor.connector_id,
        connector_type=descriptor.connector_type,
        display_name=descriptor.display_name,
        capabilities=list(descriptor.capabilities),
        supports_dry_run=descriptor.supports_dry_run,
        supports_idempotency=descriptor.supports_idempotency,
        supports_status_sync=descriptor.supports_status_sync,
        external_write=descriptor.external_write,
        credential_classes=list(descriptor.credential_classes),
    )


def _serialize_connector_installation_row(row: Mapping[str, object]) -> ConnectorInstallationRecord:
    return ConnectorInstallationRecord(
        installation_id=str(row.get("id") or ""),
        project_id=str(row.get("project_id") or ""),
        connector_id=str(row.get("connector_id") or ""),
        version=str(row.get("version") or "builtin"),
        status=str(row.get("status") or "enabled"),
        installed_by=cast(str | None, row.get("installed_by")),
        installed_at=_row_datetime(row, "installed_at"),
        config=_serialize_optional_json_map(row.get("config")) or {},
        created_at=_row_optional_datetime(row, "created_at"),
        updated_at=_row_optional_datetime(row, "updated_at"),
    )


def _serialize_connector_target_binding(binding: ConnectorTargetBinding) -> ConnectorTargetBindingRecord:
    credential = _safe_public_credential_info(binding.credential_ref)
    return ConnectorTargetBindingRecord(
        binding_id=binding.binding_id,
        project_id=binding.project_id,
        connector_id=binding.connector_id,
        capability_id=binding.capability_id,
        target_type=binding.target_type,
        target_ref=binding.target_ref,
        display_name=binding.display_name,
        allowed_actions=list(binding.allowed_actions),
        approval_policy_ref=binding.approval_policy_ref,
        credential_ref=None,
        credential_attached=credential.attached if credential else False,
        credential_handle_fingerprint=credential.fingerprint if credential else None,
        credential_label=credential.label if credential else None,
        enabled=binding.enabled,
    )


def _credential_audit_payload(binding: ConnectorTargetBinding) -> dict[str, object]:
    credential = _safe_public_credential_info(binding.credential_ref)
    return {
        "credential_attached": credential.attached if credential else False,
        "credential_handle_fingerprint": credential.fingerprint if credential else None,
    }


def _safe_public_credential_info(value: str | None) -> CredentialHandleInfo | None:
    try:
        return validate_credential_handle(value)
    except ConnectorInstallationStoreError:
        return None


def _resolve_business_action_metadata(change: AgentChange) -> OperationalActionMetadata | None:
    metadata = getattr(change, "proposal_metadata", None)
    parsed = parse_operational_action_metadata(metadata)
    return parsed.metadata if parsed.is_valid and parsed.metadata is not None else None


def _requires_target_binding(change: AgentChange) -> bool:
    metadata = _resolve_business_action_metadata(change)
    if metadata is None:
        return False
    return metadata.proposed_action.payload.get("requires_target_binding") is True


def _validate_approval_target_binding(
    *,
    project_id: str,
    change: AgentChange,
    target_binding: ConnectorTargetBinding,
    registry: ConnectorRegistry,
) -> None:
    if target_binding.project_id != project_id:
        raise HTTPException(status_code=400, detail="Connector target binding does not match project.")
    if not target_binding.enabled:
        raise HTTPException(status_code=400, detail="Connector target binding is not available for approval.")
    try:
        descriptor = registry.get_descriptor(target_binding.connector_id)
    except ConnectorRegistryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if target_binding.capability_id not in descriptor.capabilities:
        raise HTTPException(status_code=400, detail="Connector target binding capability is not compatible.")
    if descriptor.credential_classes:
        try:
            credential = validate_credential_handle(target_binding.credential_ref)
        except ConnectorInstallationStoreError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if credential is None or not credential.attached:
            raise HTTPException(
                status_code=400,
                detail="Connector target binding requires an opaque credential handle.",
            )
    metadata = _resolve_business_action_metadata(change)
    if metadata is None:
        return
    payload = metadata.proposed_action.payload
    connector_id = payload.get("connector_id")
    if isinstance(connector_id, str) and connector_id.strip() and target_binding.connector_id != connector_id.strip():
        raise HTTPException(status_code=400, detail="Connector target binding does not match proposal connector.")
    action_hints = _proposal_target_binding_action_hints(metadata)
    if action_hints and not any(action in target_binding.allowed_actions for action in action_hints):
        raise HTTPException(status_code=400, detail="Connector target binding does not allow this proposal action.")


def _proposal_target_binding_action_hints(metadata: OperationalActionMetadata) -> tuple[str, ...]:
    payload = metadata.proposed_action.payload
    hints = [
        payload.get("connector_action"),
        payload.get("allowed_action"),
        payload.get("required_action"),
        metadata.proposed_action.type,
    ]
    result: list[str] = []
    for hint in hints:
        if isinstance(hint, str) and hint.strip() and hint.strip() not in result:
            result.append(hint.strip())
    return tuple(result)


def _execution_target_binding_id(row: Mapping[str, object]) -> str | None:
    result = row.get("result")
    if isinstance(result, Mapping):
        target_binding_id = result.get("target_binding_id")
        if isinstance(target_binding_id, str) and target_binding_id.strip():
            return target_binding_id.strip()

    dry_run_result = row.get("dry_run_result")
    if isinstance(dry_run_result, Mapping):
        preview = dry_run_result.get("redacted_payload_preview")
        if isinstance(preview, Mapping):
            target_binding_id = preview.get("target_binding_id")
            if isinstance(target_binding_id, str) and target_binding_id.strip():
                return target_binding_id.strip()
    return None


async def _resolve_execution_retry_target_binding(
    *,
    project_id: str,
    session: AsyncSession,
    execution: Mapping[str, object],
    requested_target_binding_id: str | None,
) -> ConnectorTargetBinding | None:
    connector_id = str(execution.get("connector_id") or "")
    registry = build_default_connector_registry()
    try:
        descriptor = registry.get_descriptor(connector_id)
    except ConnectorRegistryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    target_binding_id = (
        requested_target_binding_id.strip()
        if isinstance(requested_target_binding_id, str) and requested_target_binding_id.strip()
        else _execution_target_binding_id(execution)
    )
    if not target_binding_id:
        if descriptor.external_write:
            raise HTTPException(status_code=400, detail="Retry requires a recorded connector target binding.")
        return None

    installation_store = _build_connector_installation_store(project_id=project_id, session=session)
    target_binding = await installation_store.get_target_binding(target_binding_id)
    if target_binding is None or not target_binding.enabled:
        raise HTTPException(status_code=400, detail="Enabled connector target binding required for execution retry.")
    if target_binding.connector_id != connector_id:
        raise HTTPException(status_code=400, detail="Connector target binding does not match execution connector.")
    if target_binding.capability_id not in descriptor.capabilities:
        raise HTTPException(status_code=400, detail="Connector target binding capability is not compatible.")
    try:
        resolve_credential_handle_for_connector(
            target_binding.credential_ref,
            requires_credentials=bool(descriptor.credential_classes),
        )
    except ConnectorInstallationStoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return target_binding


def _serialize_source_binding_row(row: Mapping[str, object]) -> SourceBindingRecord:
    return SourceBindingRecord(
        binding_id=str(row.get("id") or ""),
        project_id=str(row.get("project_id") or ""),
        connector_id=str(row.get("connector_id") or ""),
        source_type=str(row.get("source_type") or ""),
        external_ref=_serialize_optional_json_map(row.get("external_ref")) or {},
        display_name=str(row.get("display_name") or ""),
        pack_ids=_serialize_string_list(row.get("pack_ids")),
        entity_hint_config=_serialize_optional_json_map(row.get("entity_hint_config")) or {},
        enabled=bool(row.get("enabled")),
        created_at=_row_optional_datetime(row, "created_at"),
        updated_at=_row_optional_datetime(row, "updated_at"),
    )


def _serialize_operational_pack_installation_row(row: Mapping[str, object]) -> OperationalPackInstallationRecord:
    return OperationalPackInstallationRecord(
        installation_id=str(row.get("id") or ""),
        project_id=str(row.get("project_id") or ""),
        pack_id=str(row.get("pack_id") or ""),
        display_name=str(row.get("display_name") or ""),
        version=str(row.get("version") or ""),
        source=str(row.get("source") or "builtin"),
        config=_serialize_optional_json_map(row.get("config")) or {},
        installed_by=cast(str | None, row.get("installed_by")),
        installed_at=_row_datetime(row, "installed_at"),
        enabled=bool(row.get("enabled")),
        created_at=_row_optional_datetime(row, "created_at"),
        updated_at=_row_optional_datetime(row, "updated_at"),
    )


def _validate_source_binding_pack_ids(pack_ids: Sequence[str]) -> None:
    available_pack_ids = set(list_operational_pack_ids())
    unknown = sorted(pack_id for pack_id in pack_ids if pack_id not in available_pack_ids)
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown operational pack ids for source binding: {', '.join(unknown)}",
        )


def _validate_source_connector_id(connector_id: str) -> None:
    try:
        descriptor = build_default_connector_registry().get_descriptor(connector_id)
    except ConnectorRegistryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if descriptor.connector_type != "source":
        raise HTTPException(status_code=400, detail=f"Connector {connector_id!r} is not a source connector.")


def _serialize_project_entity_alias_row(row: Mapping[str, object]) -> ProjectEntityAliasRecord:
    return ProjectEntityAliasRecord(
        alias_id=_serialize_record_id(row.get("id")),
        project_id=str(row.get("project_id") or ""),
        entity_id=_serialize_record_id(row.get("entity_id")),
        alias=str(row.get("alias") or ""),
        locale=cast(str | None, row.get("locale")),
        source=cast(str | None, row.get("source")),
        created_at=_row_optional_datetime(row, "created_at"),
        updated_at=_row_optional_datetime(row, "updated_at"),
    )


def _serialize_project_entity_row(
    row: Mapping[str, object],
    aliases: Sequence[Mapping[str, object]] = (),
) -> ProjectEntityRecord:
    entity_id = _serialize_record_id(row.get("id"))
    return ProjectEntityRecord(
        entity_id=entity_id,
        project_id=str(row.get("project_id") or ""),
        entity_type=str(row.get("entity_type") or ""),
        entity_key=str(row.get("entity_key") or ""),
        display_name=str(row.get("display_name") or ""),
        attributes=_serialize_optional_json_map(row.get("attributes")) or {},
        status=str(row.get("status") or "active"),
        aliases=[
            _serialize_project_entity_alias_row(alias)
            for alias in aliases
            if _serialize_record_id(alias.get("entity_id")) == entity_id
        ],
        created_at=_row_optional_datetime(row, "created_at"),
        updated_at=_row_optional_datetime(row, "updated_at"),
    )


async def _serialize_operational_proposal_row(
    row: Mapping[str, object],
    store: OperationalActionStore,
    *,
    include_audit: bool = False,
) -> OperationalActionProposalRecord:
    proposal_id = _required_project_api_int(row.get("id"), "proposal id")
    finding_id = _optional_project_api_int(row.get("finding_id"), "finding id")
    finding = None
    if finding_id is not None:
        finding_row = await store.get_finding(finding_id)
        if finding_row is not None:
            finding = _serialize_operational_finding_row(finding_row)
    latest_execution_row = await store.latest_execution_for_proposal(proposal_id)
    latest_execution = (
        _serialize_operational_execution_row(latest_execution_row)
        if latest_execution_row is not None
        else None
    )
    latest_outcome = None
    if latest_execution_row is not None:
        execution_id = _required_project_api_int(latest_execution_row.get("id"), "execution id")
        latest_outcome_row = await OperationalOutcomeStore(store.db).latest_for_execution(execution_id)
        if latest_outcome_row is not None:
            latest_outcome = _serialize_operational_outcome_row(latest_outcome_row)
    audit_events: list[OperationalActionAuditEventRecord] = []
    if include_audit:
        audit_events = [
            _serialize_operational_audit_event_row(item)
            for item in await store.list_audit_events(proposal_id=proposal_id)
        ]
    return OperationalActionProposalRecord(
        proposal_id=_serialize_record_id(proposal_id),
        project_id=str(row.get("project_id") or ""),
        proposal_key=str(row.get("proposal_key") or ""),
        finding_id=_row_optional_record_id(row, "finding_id"),
        change_id=_row_optional_record_id(row, "change_id"),
        title=str(row.get("title") or ""),
        summary=str(row.get("summary") or ""),
        action_type=str(row.get("action_type") or ""),
        target=_serialize_optional_json_map(row.get("target")) or {},
        payload=_serialize_optional_json_map(row.get("payload")) or {},
        approval_policy=_serialize_optional_json_map(row.get("approval_policy")) or {},
        status=str(row.get("status") or "pending"),
        finding=finding,
        latest_execution=latest_execution,
        latest_outcome=latest_outcome,
        audit_events=audit_events,
        created_at=_row_datetime(row, "created_at"),
        updated_at=_row_optional_datetime(row, "updated_at"),
    )


def _serialize_legacy_operational_change_row(row: Mapping[str, object]) -> OperationalActionProposalRecord:
    parsed = parse_operational_action_metadata(row.get("proposal_metadata"))
    change_id = _serialize_record_id(row.get("id"))
    status = str(row.get("status") or "pending")
    if not parsed.is_valid or parsed.metadata is None:
        return OperationalActionProposalRecord(
            proposal_id=f"change:{change_id}",
            project_id=str(row.get("project_id") or ""),
            proposal_key=f"legacy-change:{change_id}",
            change_id=change_id,
            title=str(row.get("description") or "Legacy operational action"),
            summary=parsed.reason or "Legacy business action metadata could not be parsed.",
            action_type="legacy_business_action",
            status=status,
            created_at=_row_datetime(row, "created_at"),
            updated_at=None,
        )
    metadata = parsed.metadata
    finding = OperationalFindingRecord(
        finding_id=f"change:{change_id}",
        project_id=str(row.get("project_id") or ""),
        finding_key=f"legacy-change:{change_id}",
        title=metadata.finding.title,
        summary=metadata.finding.summary,
        severity=metadata.finding.severity,
        confidence=metadata.finding.confidence,
        subject=cast(JsonMap, metadata.finding.subject.model_dump(mode="json")),
        status="open" if status == "pending" else status,
        evidence=cast(JsonMap, metadata.evidence_packet.model_dump(mode="json")),
        source_pack_id=cast(
            str | None,
            metadata.proposed_action.payload.get("operational_pack_id")
            or metadata.proposed_action.payload.get("demo_pack_id"),
        ),
        rule_id=metadata.finding.type,
        metadata={"proposal_schema": metadata.proposal_schema},
        created_at=_row_datetime(row, "created_at"),
        updated_at=None,
    )
    return OperationalActionProposalRecord(
        proposal_id=f"change:{change_id}",
        project_id=str(row.get("project_id") or ""),
        proposal_key=f"legacy-change:{change_id}",
        finding_id=finding.finding_id,
        change_id=change_id,
        title=metadata.proposed_action.title,
        summary=metadata.proposed_action.summary,
        action_type=metadata.proposed_action.type,
        target=cast(JsonMap, metadata.proposed_action.target.model_dump(mode="json")),
        payload={
            **metadata.proposed_action.payload,
            "application": cast(JsonMap, metadata.application.model_dump(mode="json")),
        },
        approval_policy={
            "approval_required": metadata.proposed_action.requires_approval,
            "auto_apply_allowed": False,
            "required_role": "pm",
        },
        status=status,
        finding=finding,
        created_at=_row_datetime(row, "created_at"),
        updated_at=None,
    )


def _build_operational_action_work_run_intent(
    *,
    proposal: OperationalActionProposalRecord,
    project_id: str,
    current_user: Mapping[str, object],
) -> OperationalActionWorkRunIntent:
    payload = proposal.payload
    run_kind = _optional_non_empty_string(payload.get("run_kind"))
    if run_kind is None or not proposal.action_type.startswith("start_work_run"):
        raise HTTPException(status_code=409, detail="Operational action is not a Work Run trigger proposal.")
    artifact_kind = _optional_non_empty_string(payload.get("artifact_kind")) or "artifact"
    recipe_id = _optional_non_empty_string(payload.get("recipe_id"))
    execution_profile_id = _optional_non_empty_string(payload.get("execution_profile_id"))
    source_refs = _operational_finding_source_refs(proposal)
    prompt = _sanitized_work_run_prompt(
        proposal=proposal,
        run_kind=run_kind,
        artifact_kind=artifact_kind,
        source_refs=source_refs,
    )
    return OperationalActionWorkRunIntent(
        proposal_id=proposal.proposal_id,
        project_id=project_id,
        action_type=proposal.action_type,
        work_run_request=WorkRunCreateRequest(
            project_id=project_id,
            requested_by=_current_user_identifier(current_user),
            requested_via_agent_id=f"keeper:{project_id}",
            backend="codex",
            run_kind=run_kind,
            network_mode="disabled",
            recipe_id=recipe_id,
            execution_profile_id=execution_profile_id,
            target_paths=[],
            prompt=prompt,
            acceptance_criteria=[
                f"Create a reviewable {artifact_kind} artifact for the requested Work Run.",
                "Preserve cited source references from the operational finding.",
                "Do not publish, message, or write to external systems from this Work Run.",
                "Leave any publish or external action as a separate governed proposal.",
            ],
        ),
        source_refs=source_refs,
        safety_notes=[
            "Intent generation does not start a Work Run by itself.",
            "Work Runs use network_mode=disabled by default.",
            "Publishing remains a separate approval and connector target-binding step.",
        ],
    )


def _sanitized_work_run_prompt(
    *,
    proposal: OperationalActionProposalRecord,
    run_kind: str,
    artifact_kind: str,
    source_refs: list[JsonMap],
) -> str:
    finding = proposal.finding
    subject = finding.subject if finding else {}
    subject_label = _optional_non_empty_string(subject.get("label")) or "Unspecified subject"
    subject_kind = _optional_non_empty_string(subject.get("kind")) or "generic"
    ref_lines = [
        (
            f"- {str(ref.get('label') or 'Source ref')} "
            f"({str(ref.get('ref_type') or 'ref')}:{str(ref.get('ref_id') or '')})"
        )
        for ref in source_refs
    ]
    if not ref_lines:
        ref_lines = ["- No source refs were provided; state this limitation in the artifact."]
    prompt = "\n".join(
        [
            f"Run kind: {run_kind}",
            f"Artifact kind: {artifact_kind}",
            f"Operational proposal: {proposal.title}",
            f"Proposal summary: {proposal.summary}",
            f"Finding: {finding.title if finding else proposal.title}",
            f"Finding summary: {finding.summary if finding else proposal.summary}",
            f"Subject: {subject_label} ({subject_kind})",
            "",
            "Source refs to cite:",
            *ref_lines,
            "",
            "Produce a concise, cited draft artifact for human review.",
            "Do not publish, send messages, create external records, or mutate external systems.",
        ]
    )
    return MemorySanitizer().sanitize(prompt)


def _operational_finding_source_refs(proposal: OperationalActionProposalRecord) -> list[JsonMap]:
    finding = proposal.finding
    if finding is None:
        return []
    refs = finding.evidence.get("refs")
    if not isinstance(refs, list):
        return []
    safe_refs: list[JsonMap] = []
    for ref in refs:
        if not isinstance(ref, Mapping):
            continue
        safe_refs.append(
            {
                "ref_type": str(ref.get("ref_type") or "ref"),
                "ref_id": str(ref.get("ref_id") or ""),
                "label": str(ref.get("label") or ""),
            }
        )
    return safe_refs


def _optional_non_empty_string(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _current_user_identifier(current_user: Mapping[str, object]) -> str:
    value = current_user.get("user_id") or current_user.get("username") or current_user.get("email")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return "dashboard"


def _required_project_api_int(value: object, label: str) -> int:
    if isinstance(value, bool):
        raise HTTPException(status_code=500, detail=f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    raise HTTPException(status_code=500, detail=f"{label} must be an integer")


def _optional_project_api_int(value: object, label: str) -> int | None:
    if value is None:
        return None
    return _required_project_api_int(value, label)


def _serialize_prompt_test(row: PromptTestResult) -> PromptTestRecord:
    test_row = _as_prompt_test_row(row)
    return PromptTestRecord(
        test_id=test_row.id,
        project_id=test_row.project_id,
        pipeline_id=test_row.pipeline_id,
        run_at=test_row.run_at,
        production_prompt=test_row.production_prompt,
        shadow_prompt=test_row.shadow_prompt,
        input_sample=cast(list[PromptReviewValue], test_row.input_sample or []),
        production_output=cast(list[PromptReviewValue], test_row.production_output or []),
        shadow_output=cast(list[PromptReviewValue], test_row.shadow_output or []),
        diff_count=test_row.diff_count,
        total_count=test_row.total_count,
        status=_serialize_prompt_test_status(test_row.status),
        created_at=test_row.created_at,
    )


def _decode_prompt_mapping(value: str | None) -> dict[str, str] | None:
    if not value:
        return None
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    result: dict[str, str] = {}
    for key, item in parsed.items():
        if not isinstance(key, str) or not isinstance(item, str):
            return None
        result[key] = item
    return result


def _pipeline_config_path(*, workspace: Path, project_id: str) -> Path:
    return workspace / project_id / "pipeline" / "pipeline.yaml"


def _read_pipeline_config_for_prompt_review(
    *,
    workspace: Path,
    project_id: str,
    allow_missing: bool = False,
) -> tuple[Path, dict[str, object]]:
    config_path = _pipeline_config_path(workspace=workspace, project_id=project_id)
    if not config_path.exists():
        if allow_missing:
            return config_path, {"pipeline_name": "not configured", "steps": []}
        raise HTTPException(
            status_code=404,
            detail="Pipeline config not found. Deploy a pipeline before creating prompt candidates.",
        )
    try:
        raw_config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Pipeline config is invalid: {exc}",
        ) from exc
    if not isinstance(raw_config, dict):
        raise HTTPException(status_code=409, detail="Pipeline config must be a YAML mapping.")
    return config_path, cast(dict[str, object], raw_config)


def _build_prompt_review_config(
    *,
    project_id: str,
    pipeline_config: Mapping[str, object],
) -> PromptReviewConfig:
    raw_steps = pipeline_config.get("steps")
    steps = [str(step) for step in raw_steps] if isinstance(raw_steps, list) else []
    raw_step_configs = pipeline_config.get("step_configs")
    step_configs = raw_step_configs if isinstance(raw_step_configs, Mapping) else {}
    candidates: list[PromptReviewStepCandidate] = []
    for step in steps:
        raw_step_config = step_configs.get(step)
        step_config = raw_step_config if isinstance(raw_step_config, Mapping) else {}
        prompt = step_config.get("prompt")
        production_prompt = step_config.get("production_prompt")
        shadow_prompt = step_config.get("shadow_prompt")
        candidates.append(
            PromptReviewStepCandidate(
                step_id=step,
                prompt=prompt if isinstance(prompt, str) else None,
                production_prompt=production_prompt if isinstance(production_prompt, str) else None,
                shadow_prompt=shadow_prompt if isinstance(shadow_prompt, str) else None,
            )
        )
    pipeline_name = pipeline_config.get("pipeline_name")
    return PromptReviewConfig(
        project_id=project_id,
        pipeline_id=f"pipeline:{project_id}",
        pipeline_name=pipeline_name if isinstance(pipeline_name, str) else "unnamed",
        steps=candidates,
    )


def _write_prompt_candidate(
    *,
    workspace: Path,
    project_id: str,
    request: PromptCandidateUpdateRequest,
) -> PromptCandidateUpdateResponse:
    config_path, pipeline_config = _read_pipeline_config_for_prompt_review(
        workspace=workspace,
        project_id=project_id,
    )
    steps = pipeline_config.get("steps")
    if not isinstance(steps, list) or request.step_id not in {str(step) for step in steps}:
        raise HTTPException(
            status_code=404,
            detail=f"Pipeline step {request.step_id!r} was not found.",
        )
    raw_step_configs = pipeline_config.get("step_configs")
    if not isinstance(raw_step_configs, dict):
        raw_step_configs = {}
        pipeline_config["step_configs"] = raw_step_configs
    step_config = raw_step_configs.get(request.step_id)
    if not isinstance(step_config, dict):
        step_config = {}
        raw_step_configs[request.step_id] = step_config
    current_prompt = step_config.get("prompt")
    if "production_prompt" not in step_config and isinstance(current_prompt, str):
        step_config["production_prompt"] = current_prompt
    step_config["shadow_prompt"] = request.shadow_prompt
    config_path.write_text(
        yaml.safe_dump(pipeline_config, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return PromptCandidateUpdateResponse(
        config=_build_prompt_review_config(project_id=project_id, pipeline_config=pipeline_config),
        updated_step_id=request.step_id,
    )


def _pipeline_has_shadow_candidate(pipeline_config: Mapping[str, object]) -> bool:
    raw_step_configs = pipeline_config.get("step_configs")
    if not isinstance(raw_step_configs, Mapping):
        return False
    return any(
        isinstance(step_config, Mapping)
        and isinstance(step_config.get("shadow_prompt"), str)
        and step_config.get("shadow_prompt", "").strip()
        for step_config in raw_step_configs.values()
    )


async def _latest_prompt_tests(
    *,
    session: AsyncSession,
    project_id: str,
    limit: int,
) -> list[PromptTestRecord]:
    stmt = (
        select(PromptTestResult)
        .where(PromptTestResult.project_id == project_id)
        .order_by(PromptTestResult.created_at.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return [_serialize_prompt_test(row) for row in result.scalars().all()]


def _prompt_promotion_targets(
    *,
    pipeline_config: Mapping[str, object],
    row: PromptTestResult,
) -> dict[str, str]:
    row_data = _as_prompt_test_row(row)
    raw_step_configs = pipeline_config.get("step_configs")
    if not isinstance(raw_step_configs, Mapping):
        raise HTTPException(
            status_code=409,
            detail="Prompt candidate cannot be promoted because the pipeline has no step_configs mapping.",
        )
    step_configs = cast(Mapping[str, object], raw_step_configs)
    prompt_map = _decode_prompt_mapping(row_data.shadow_prompt)
    if prompt_map is not None:
        targets = prompt_map
    else:
        matching_steps = [
            step
            for step, cfg in step_configs.items()
            if isinstance(cfg, Mapping) and cfg.get("shadow_prompt") == row_data.shadow_prompt
        ]
        if len(matching_steps) != 1:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Prompt candidate cannot be promoted because the pending review item "
                    "does not map to exactly one current pipeline step."
                ),
            )
        targets = {matching_steps[0]: row_data.shadow_prompt}

    for step, candidate_prompt in targets.items():
        cfg = step_configs.get(step)
        if not isinstance(cfg, Mapping):
            raise HTTPException(
                status_code=409,
                detail=f"Prompt candidate cannot be promoted because pipeline step {step!r} is missing.",
            )
        current_shadow_prompt = cfg.get("shadow_prompt")
        if current_shadow_prompt != candidate_prompt:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Prompt candidate cannot be promoted because pipeline step {step!r} "
                    "no longer matches this review item."
                ),
            )
    return targets


def _already_promoted_prompt_test_targets(
    *,
    pipeline_config: Mapping[str, object],
    row: PromptTestResult,
) -> dict[str, str] | None:
    row_data = _as_prompt_test_row(row)
    raw_step_configs = pipeline_config.get("step_configs")
    if not isinstance(raw_step_configs, Mapping):
        return None
    step_configs = cast(Mapping[str, object], raw_step_configs)
    prompt_map = _decode_prompt_mapping(row_data.shadow_prompt)
    if prompt_map is not None:
        targets = prompt_map
    else:
        matching_steps = [
            step
            for step, cfg in step_configs.items()
            if isinstance(cfg, Mapping)
            and cfg.get("shadow_prompt") is None
            and (cfg.get("prompt") == row_data.shadow_prompt or cfg.get("production_prompt") == row_data.shadow_prompt)
        ]
        if len(matching_steps) != 1:
            return None
        targets = {matching_steps[0]: row_data.shadow_prompt}

    for step, candidate_prompt in targets.items():
        cfg = step_configs.get(step)
        if (
            not isinstance(cfg, Mapping)
            or cfg.get("shadow_prompt") is not None
            or (cfg.get("prompt") != candidate_prompt and cfg.get("production_prompt") != candidate_prompt)
        ):
            return None
    return targets


def _promote_prompt_test_candidate(
    *,
    workspace: Path,
    project_id: str,
    row: PromptTestResult,
) -> _PromptPromotionResult:
    config_path = workspace / project_id / "pipeline" / "pipeline.yaml"
    if not config_path.exists():
        raise HTTPException(
            status_code=409,
            detail="Prompt candidate cannot be promoted because the pipeline config file is missing.",
        )
    try:
        raw_config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Prompt candidate cannot be promoted because pipeline.yaml is invalid: {exc}",
        ) from exc
    if not isinstance(raw_config, dict):
        raise HTTPException(
            status_code=409,
            detail="Prompt candidate cannot be promoted because pipeline.yaml is not a mapping.",
        )

    try:
        targets = _prompt_promotion_targets(pipeline_config=raw_config, row=row)
    except HTTPException as exc:
        already_promoted_targets = _already_promoted_prompt_test_targets(pipeline_config=raw_config, row=row)
        if exc.status_code != 409 or already_promoted_targets is None:
            raise
        return _PromptPromotionResult(
            config_path=f"projects/{project_id}/pipeline/pipeline.yaml",
            promoted_steps=tuple(already_promoted_targets),
            already_promoted=True,
        )
    step_configs = cast(dict[str, object], raw_config["step_configs"])
    promoted_steps: list[str] = []
    for step, candidate_prompt in targets.items():
        cfg = cast(dict[str, object], step_configs[step])
        cfg["prompt"] = candidate_prompt
        cfg["production_prompt"] = candidate_prompt
        cfg.pop("shadow_prompt", None)
        promoted_steps.append(step)

    config_path.write_text(
        yaml.safe_dump(raw_config, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return _PromptPromotionResult(
        config_path=f"projects/{project_id}/pipeline/pipeline.yaml",
        promoted_steps=tuple(promoted_steps),
    )


async def _supersede_duplicate_pending_prompt_tests(
    *,
    session: AsyncSession,
    row: PromptTestResult,
) -> None:
    row_data = _as_prompt_test_row(row)
    await session.execute(
        update(PromptTestResult)
        .where(
            PromptTestResult.project_id == row_data.project_id,
            PromptTestResult.id != row_data.id,
            PromptTestResult.status == "pending",
            PromptTestResult.shadow_prompt == row_data.shadow_prompt,
        )
        .values(status="superseded")
    )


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
    room_row = _as_group_row(room)
    if conversation is None:
        conversation = await _get_latest_local_chat_room_session(
            session,
            project_id=room_row.project_id,
            room_id=room_row.id,
        )

    resolved_agent_id = scout_agent_id
    if resolved_agent_id is None:
        agent_result = await session.execute(
            select(Agent).where(
                Agent.project_id == room_row.project_id,
                Agent.role == "scout",
                Agent.group_id == room_row.chat_id,
                Agent.deleted_at.is_(None),
            )
        )
        agent = agent_result.scalars().first()
        agent_row = _as_agent_row(agent) if agent is not None else None
        resolved_agent_id = agent_row.id if agent_row is not None else f"scout:{room_row.project_id}:{room_row.id}"

    created_at = room_row.created_at or _utcnow_naive()
    if conversation is None:
        return LocalChatRoomDetail(
            room_id=room_row.id,
            project_id=room_row.project_id,
            room_name=room_row.name or "Local Chat Room",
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
        room_id=room_row.id,
        project_id=room_row.project_id,
        room_name=room_row.name or "Local Chat Room",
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


def get_pipeline_manager():
    """Get the PipelineManager instance for on-demand prompt shadow runs."""
    return None


templates_router = APIRouter(tags=["templates"])


@templates_router.get("/api/templates", response_model=list[TemplateInfo])
async def list_templates(workspace: Path = Depends(get_workspace)):
    """Return available project templates (public — no auth required)."""
    from hive.gateway.template_service import load_templates

    templates_root = workspace.parent / "templates"
    templates = load_templates(templates_root)
    return [TemplateInfo(key=key, name=tmpl.name, description=tmpl.description) for key, tmpl in templates.items()]


@router.get("", response_model=list[ProjectSummary])
async def list_projects(
    status: list[_ProjectStatus] | None = Query(default=None),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get list of projects accessible to current user."""
    user_id = current_user["user_id"]
    role = current_user["role"]
    requested_statuses = tuple(dict.fromkeys(status or ["active"]))

    if role == "admin":
        stmt = select(Project).where(Project.status.in_(requested_statuses))
    else:
        stmt = select(Project).where(
            Project.pm_user_id == user_id,
            Project.status.in_(requested_statuses),
        )

    result = await session.execute(stmt)
    projects = result.scalars().all()

    summaries = []
    for project in (_as_project_row(proj) for proj in projects):
        keeper_stmt = select(Agent).where(
            Agent.project_id == project.id,
            Agent.role == "keeper",
        )
        keeper_result = await session.execute(keeper_stmt)
        keeper = keeper_result.scalars().first()
        keeper_row = _as_agent_row(keeper) if keeper is not None else None

        scout_stmt = select(func.count()).select_from(Group).where(Group.project_id == project.id)
        scout_count = await session.scalar(scout_stmt) or 0

        signal_stmt = (
            select(func.count())
            .select_from(SignalQueue)
            .where(
                SignalQueue.project_id == project.id,
                SignalQueue.processed == False,  # noqa: E712
            )
        )
        pending_signals = await session.scalar(signal_stmt) or 0

        summaries.append(
            ProjectSummary(
                project_id=project.id,
                project_name=project.name,
                status=_serialize_project_status(project.status),
                pm_user_id=project.pm_user_id or "",
                keeper_status=_serialize_agent_status(keeper_row.status) if keeper_row is not None else "stopped",
                scout_count=scout_count,
                pipeline_status=None,
                today_signal_count=0,
                pending_signal_count=pending_signals,
                created_at=project.created_at,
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
        stmt = select(Project.pm_user_id).where(Project.status == "active", Project.pm_user_id.is_not(None)).distinct()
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
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    project_row = _as_project_row(project)

    return ProjectSummary(
        project_id=project_row.id,
        project_name=project_row.name,
        status=_serialize_project_status(project_row.status),
        pm_user_id=project_row.pm_user_id or "",
        keeper_status="active",
        scout_count=0,
        pipeline_status=None,
        today_signal_count=0,
        pending_signal_count=0,
        created_at=project_row.created_at,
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
    project_row = _as_project_row(project)
    project_root = workspace / project_id

    if role != "admin" and project_row.pm_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    agents_result = await session.execute(select(Agent).where(Agent.project_id == project_id))
    agents = agents_result.scalars().all()

    agent_statuses = [
        AgentStatus(
            agent_id=agent_row.id,
            agent_type=cast(Literal["keeper", "scout"], agent_row.role),
            status=_serialize_agent_status(agent_row.status),
            last_active=None,
            error_message=None,
        )
        for agent_row in (_as_agent_row(agent) for agent in agents)
    ]

    scouts_result = await session.execute(select(Group).where(Group.project_id == project_id))
    scouts = scouts_result.scalars().all()

    # Defensive: synthesize AgentStatus for any scout whose agents-table record is
    # missing (e.g. partial failure during create_scout).
    existing_agent_ids = {a.agent_id for a in agent_statuses}
    for scout in (_as_group_row(item) for item in scouts):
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

    extension_assignments_result = await session.execute(
        select(ExtensionAssignment)
        .where(
            ExtensionAssignment.project_id == project_id,
            ExtensionAssignment.enabled.is_(True),
        )
        .order_by(ExtensionAssignment.assigned_at.desc(), ExtensionAssignment.id.desc())
    )
    enabled_extension_assignments = list(extension_assignments_result.scalars().all())
    keeper_extension_assignments: list[ProjectExtensionAssignment] = []
    scout_extension_assignments: dict[str, list[ProjectExtensionAssignment]] = {}
    for assignment in enabled_extension_assignments:
        serialized_assignment = _serialize_extension_assignment(assignment)
        if serialized_assignment.assignment_type == "project" and serialized_assignment.agent_id is None:
            keeper_extension_assignments.append(serialized_assignment)
            continue
        if serialized_assignment.assignment_type == "agent" and serialized_assignment.agent_id:
            scout_extension_assignments.setdefault(serialized_assignment.agent_id, []).append(serialized_assignment)

    backfill_service = InstalledSkillBackfillService(project_root)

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
    for scout in (_as_group_row(item) for item in scouts):
        cfg = _read_group_config(scout.config_path, workspace)
        raw_installed_skills = cfg.get("installed_skills", [])
        raw_skills: list[object] = list(raw_installed_skills) if isinstance(raw_installed_skills, list) else []
        if cfg:
            backfill_result = backfill_service.backfill_scout_assignments(
                group_id=scout.chat_id,
                target_agent_id=f"scout:{project_id}:{scout.id}",
            )
            raw_skills = [record.persisted_entry for record in backfill_result.records]
        installed_skill_assignments = _serialize_installed_skill_assignments(raw_skills, project_root=project_root)
        scout_infos.append(
            ScoutInfo(
                agent_id=f"scout:{project_id}:{scout.id}",
                group_id=scout.chat_id,
                group_name=scout.name or scout.chat_id,
                group_type=_serialize_group_type(scout.group_type),
                status="active",
                installed_skills=[assignment.name for assignment in installed_skill_assignments],
                installed_skill_assignments=installed_skill_assignments,
                extension_assignments=scout_extension_assignments.get(f"scout:{project_id}:{scout.id}", []),
                channel_id=scout.channel_id,
                role_description=cfg.get("scout", {}).get("role"),
                created_at=scout.created_at,
            )
        )

    try:
        project_config = load_project_config(project_id, workspace=workspace)
    except NotFoundError:
        project_config = {}
    keeper_raw_skills: list[object] = (
        list(project_config.get("keeper", {}).get("installed_skills", []))
        if isinstance(project_config.get("keeper", {}).get("installed_skills", []), list)
        else []
    )
    if project_config:
        keeper_backfill = backfill_service.backfill_keeper_assignments()
        keeper_raw_skills = [record.persisted_entry for record in keeper_backfill.records]
    keeper_skill_assignments = _serialize_installed_skill_assignments(keeper_raw_skills, project_root=project_root)
    keeper_installed_skills = [assignment.name for assignment in keeper_skill_assignments]

    changes_result = await session.execute(
        select(AgentChange)
        .where(AgentChange.project_id == project_id)
        .order_by(AgentChange.created_at.desc())
        .limit(10)
    )
    changes = changes_result.scalars().all()

    change_records = [_serialize_change(change) for change in changes]

    return ProjectDetail(
        project_id=project_row.id,
        project_name=project_row.name,
        status=_serialize_project_status(project_row.status),
        pm_user_id=project_row.pm_user_id or "",
        created_at=project_row.created_at,
        agents=agent_statuses,
        keeper_installed_skills=keeper_installed_skills,
        keeper_skill_assignments=keeper_skill_assignments,
        keeper_extension_assignments=keeper_extension_assignments,
        scouts=scout_infos,
        recent_changes=change_records,
    )


@router.get("/{project_id}/metrics", response_model=MetricsData)
async def get_project_metrics(
    project_id: str,
    metric_name: str = _DEFAULT_SIGNAL_METRIC_NAME,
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
    project_row = _as_project_row(project)

    if role != "admin" and project_row.pm_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    validated_metric_name = _validated_metric_name(metric_name)
    agent_ids_result = await session.execute(select(Agent.id).where(Agent.project_id == project_id))
    agent_ids = [row[0] for row in agent_ids_result.all()]

    if not agent_ids:
        return MetricsData(metric_name=validated_metric_name, data_points=[], total=0)

    start_date = datetime.now() - timedelta(days=days)
    metrics_result = await session.execute(
        select(AgentMetric)
        .where(
            AgentMetric.agent_id.in_(agent_ids),
            AgentMetric.metric_type == validated_metric_name,
            AgentMetric.created_at >= start_date,
        )
        .order_by(AgentMetric.created_at)
    )
    metrics = metrics_result.scalars().all()

    data_by_date: dict[str, int] = {}
    for metric in metrics:
        date_str = metric.created_at.date().isoformat()
        raw = metric.value
        num = int(raw) if isinstance(raw, (int, float)) else int(raw.get("count", 0)) if isinstance(raw, dict) else 0
        data_by_date[date_str] = data_by_date.get(date_str, 0) + num

    data_points = [MetricsDataPoint(date=date, value=value) for date, value in sorted(data_by_date.items())]

    return MetricsData(
        metric_name=validated_metric_name,
        data_points=data_points,
        total=sum(p.value for p in data_points),
    )


@router.get("/{project_id}/changes", response_model=ChangeRecordPage)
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
    project_row = _as_project_row(project)

    if role != "admin" and project_row.pm_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    filters = [AgentChange.project_id == project_id]

    if change_type:
        filters.append(AgentChange.change_type == change_type)
    if agent_id:
        filters.append(AgentChange.agent_id == agent_id)
    if triggered_by:
        filters.append(AgentChange.triggered_by == triggered_by)
    if date_from:
        filters.append(AgentChange.created_at >= datetime.fromisoformat(date_from))
    if date_to:
        filters.append(AgentChange.created_at <= datetime.fromisoformat(date_to))

    total_result = await session.execute(select(func.count()).select_from(AgentChange).where(*filters))
    total_count = int(total_result.scalar() or 0)
    stmt = select(AgentChange).where(*filters)
    stmt = stmt.order_by(AgentChange.created_at.desc()).limit(limit).offset(offset)

    changes_result = await session.execute(stmt)
    changes = changes_result.scalars().all()

    return ChangeRecordPage(
        items=[_serialize_change(change) for change in changes],
        total_count=total_count,
    )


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

    return _serialize_change(change)


@router.post("/{project_id}/changes/{change_id}/review", response_model=ChangeDecisionResult)
async def review_project_change(
    project_id: str,
    change_id: int,
    request: ChangeDecisionRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Approve or reject one governed project change from the dashboard."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Governed change review",
    )

    change_result = await session.execute(
        select(AgentChange).where(
            AgentChange.id == change_id,
            AgentChange.project_id == project_id,
        )
    )
    change = change_result.scalars().first()
    if not change:
        raise HTTPException(status_code=404, detail="Change not found")
    if change.change_type == "business_action":
        try:
            project_config = _load_project_config_or_defaults(
                project_id,
                workspace=workspace,
                project=project,
            )
        except ConfigError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        _enforce_operational_action_review_policy(project_config=project_config, current_user=current_user)
    target_binding = None
    if request.approved and change.change_type == "business_action":
        if _requires_target_binding(change) and not request.target_binding_id:
            raise HTTPException(status_code=400, detail="Approval requires a compatible connector target binding.")
        if request.target_binding_id:
            installation_store = _build_connector_installation_store(project_id=project_id, session=session)
            target_binding = await installation_store.get_target_binding(request.target_binding_id)
            if target_binding is None:
                raise HTTPException(status_code=400, detail="Connector target binding is not available for approval.")
            _validate_approval_target_binding(
                project_id=project_id,
                change=change,
                target_binding=target_binding,
                registry=installation_store.registry,
            )

    @asynccontextmanager
    async def _session_factory():
        yield session

    service = GovernedChangeService(
        project_id=project_id,
        session_factory=_session_factory,
        workspace=workspace,
    )
    result = await service.review_change(
        change_id=change_id,
        approved=request.approved,
        approved_by=str(current_user["user_id"]),
        comment=request.comment,
        target_binding=target_binding,
    )

    reviewed_result = await session.execute(
        select(AgentChange).where(
            AgentChange.id == change_id,
            AgentChange.project_id == project_id,
        )
    )
    reviewed_change = reviewed_result.scalars().first() or change
    return _serialize_change_decision_result(
        change=_serialize_change(reviewed_change),
        requested_decision="approve" if request.approved else "reject",
        result_status=result.status,
        message=result.message,
        affected_paths=list(result.affected_paths),
        commit_hash=result.commit_hash,
    )


def _build_operational_action_store(*, project_id: str, session: AsyncSession) -> OperationalActionStore:
    scope = AgentScope(project_id=project_id, agent_id=f"gateway:operational-actions:{project_id}")

    @asynccontextmanager
    async def _session_factory():
        yield session

    return OperationalActionStore(ScopedDB(scope, _session_factory))


def _build_operational_outcome_store(*, project_id: str, session: AsyncSession) -> OperationalOutcomeStore:
    scope = AgentScope(project_id=project_id, agent_id=f"gateway:operational-outcomes:{project_id}")

    @asynccontextmanager
    async def _session_factory():
        yield session

    return OperationalOutcomeStore(ScopedDB(scope, _session_factory))


def _build_connector_installation_store(*, project_id: str, session: AsyncSession) -> ConnectorInstallationStore:
    scope = AgentScope(project_id=project_id, agent_id=f"gateway:connectors:{project_id}")

    @asynccontextmanager
    async def _session_factory():
        yield session

    return ConnectorInstallationStore(ScopedDB(scope, _session_factory), build_default_connector_registry())


def _build_source_binding_store(*, project_id: str, session: AsyncSession) -> SourceBindingStore:
    scope = AgentScope(project_id=project_id, agent_id=f"gateway:source-bindings:{project_id}")

    @asynccontextmanager
    async def _session_factory():
        yield session

    return SourceBindingStore(ScopedDB(scope, _session_factory))


def _build_operational_pack_installation_store(
    *,
    project_id: str,
    session: AsyncSession,
) -> OperationalPackInstallationStore:
    @asynccontextmanager
    async def _session_factory():
        yield session

    scope = AgentScope(project_id=project_id, agent_id=f"gateway:operational-packs:{project_id}")
    return OperationalPackInstallationStore(ScopedDB(scope, _session_factory))


def _build_project_entity_registry(*, project_id: str, session: AsyncSession) -> ProjectEntityRegistry:
    scope = AgentScope(project_id=project_id, agent_id=f"gateway:project-entities:{project_id}")

    @asynccontextmanager
    async def _session_factory():
        yield session

    return ProjectEntityRegistry(ScopedDB(scope, _session_factory))


@router.get("/{project_id}/operational-actions", response_model=OperationalActionProposalPage)
async def list_project_operational_actions(
    project_id: str,
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    include_legacy: bool = Query(default=True),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List first-class operational action proposals for one project."""
    await _get_project_for_user(project_id, current_user, session)
    store = _build_operational_action_store(project_id=project_id, session=session)
    proposal_rows = await store.list_proposals(status=status)
    items = [
        await _serialize_operational_proposal_row(row, store)
        for row in proposal_rows
    ]
    if include_legacy:
        legacy_items = [
            _serialize_legacy_operational_change_row(row)
            for row in await store.list_legacy_changes_without_proposals()
        ]
        if status:
            legacy_items = [item for item in legacy_items if item.status == status]
        items.extend(legacy_items)
    items = sorted(items, key=lambda item: item.created_at, reverse=True)
    total_count = len(items)
    return OperationalActionProposalPage(
        items=items[offset : offset + limit],
        total_count=total_count,
    )


@router.get("/{project_id}/operational-actions/{proposal_id}", response_model=OperationalActionProposalRecord)
async def get_project_operational_action(
    project_id: str,
    proposal_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get one first-class operational action proposal and its audit context."""
    await _get_project_for_user(project_id, current_user, session)
    store = _build_operational_action_store(project_id=project_id, session=session)
    if proposal_id.startswith("change:"):
        change_id = proposal_id.removeprefix("change:")
        legacy_rows = await store.list_legacy_changes_without_proposals()
        for row in legacy_rows:
            if _serialize_record_id(row.get("id")) == change_id:
                return _serialize_legacy_operational_change_row(row)
        raise HTTPException(status_code=404, detail="Operational action not found")
    proposal = await store.get_proposal(_required_project_api_int(proposal_id, "proposal id"))
    if proposal is None:
        legacy_rows = await store.list_legacy_changes_without_proposals()
        for row in legacy_rows:
            if _serialize_record_id(row.get("id")) == proposal_id:
                return _serialize_legacy_operational_change_row(row)
        raise HTTPException(status_code=404, detail="Operational action not found")
    return await _serialize_operational_proposal_row(proposal, store, include_audit=True)


@router.get(
    "/{project_id}/operational-actions/{proposal_id}/work-run-intent",
    response_model=OperationalActionWorkRunIntent,
)
async def get_project_operational_action_work_run_intent(
    project_id: str,
    proposal_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Build a safe Work Run creation intent from a governed operational action proposal."""
    await _get_project_for_user(project_id, current_user, session)
    if proposal_id.startswith("change:"):
        raise HTTPException(status_code=409, detail="Legacy operational changes cannot create Work Run intents.")
    store = _build_operational_action_store(project_id=project_id, session=session)
    proposal = await store.get_proposal(_required_project_api_int(proposal_id, "proposal id"))
    if proposal is None:
        raise HTTPException(status_code=404, detail="Operational action not found")
    serialized = await _serialize_operational_proposal_row(proposal, store, include_audit=True)
    return _build_operational_action_work_run_intent(
        proposal=serialized,
        project_id=project_id,
        current_user=current_user,
    )


@router.get("/{project_id}/operational-findings", response_model=OperationalFindingPage)
async def list_project_operational_findings(
    project_id: str,
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List first-class operational findings/exceptions for one project."""
    await _get_project_for_user(project_id, current_user, session)
    store = _build_operational_action_store(project_id=project_id, session=session)
    rows = await store.list_findings(status=status)
    items = [_serialize_operational_finding_row(row) for row in rows]
    return OperationalFindingPage(
        items=items[offset : offset + limit],
        total_count=len(items),
    )


@router.get("/{project_id}/operational-executions", response_model=OperationalActionExecutionPage)
async def list_project_operational_executions(
    project_id: str,
    proposal_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List safe execution attempts for operational action proposals."""
    await _get_project_for_user(project_id, current_user, session)
    store = _build_operational_action_store(project_id=project_id, session=session)
    rows = await store.list_executions(proposal_id=proposal_id, status=status)
    items = [_serialize_operational_execution_row(row) for row in rows]
    return OperationalActionExecutionPage(
        items=items[offset : offset + limit],
        total_count=len(items),
    )


@router.post(
    "/{project_id}/operational-executions/{execution_id}/retry",
    response_model=ChangeDecisionResult,
)
async def retry_project_operational_execution(
    project_id: str,
    execution_id: str,
    request: OperationalExecutionRetryRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Retry a failed connector execution through the governed approval path."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Operational execution retry",
    )
    execution_id_int = _required_project_api_int(execution_id, "execution id")
    store = _build_operational_action_store(project_id=project_id, session=session)
    execution = await store.db.get_by_id("operational_action_executions", execution_id_int)
    if execution is None:
        raise HTTPException(status_code=404, detail="Execution not found")
    execution_status = str(execution.get("status") or "")
    if execution_status not in {"failed", "retryable"}:
        raise HTTPException(status_code=409, detail="Only failed or retryable executions can be retried.")

    change_id = _required_project_api_int(execution.get("change_id"), "change id")
    change_result = await session.execute(
        select(AgentChange).where(
            AgentChange.id == change_id,
            AgentChange.project_id == project_id,
        )
    )
    change = change_result.scalars().first()
    if not change:
        raise HTTPException(status_code=404, detail="Change not found")
    if change.change_type != "business_action":
        raise HTTPException(status_code=400, detail="Only business action executions can be retried.")

    try:
        project_config = _load_project_config_or_defaults(
            project_id,
            workspace=workspace,
            project=project,
        )
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _enforce_operational_action_review_policy(project_config=project_config, current_user=current_user)

    target_binding = await _resolve_execution_retry_target_binding(
        project_id=project_id,
        session=session,
        execution=execution,
        requested_target_binding_id=request.target_binding_id,
    )

    @asynccontextmanager
    async def _session_factory():
        yield session

    service = GovernedChangeService(
        project_id=project_id,
        session_factory=_session_factory,
        workspace=workspace,
    )
    result = await service.review_change(
        change_id=change_id,
        approved=True,
        approved_by=str(current_user["user_id"]),
        comment=request.comment,
        target_binding=target_binding,
    )

    reviewed_result = await session.execute(
        select(AgentChange).where(
            AgentChange.id == change_id,
            AgentChange.project_id == project_id,
        )
    )
    reviewed_change = reviewed_result.scalars().first() or change
    return _serialize_change_decision_result(
        change=_serialize_change(reviewed_change),
        requested_decision="approve",
        result_status=result.status,
        message=result.message,
        affected_paths=list(result.affected_paths),
        commit_hash=result.commit_hash,
    )


@router.post(
    "/{project_id}/operational-executions/{execution_id}/outcome",
    response_model=OperationalOutcomeRecord,
)
async def record_project_operational_execution_outcome(
    project_id: str,
    execution_id: str,
    request: OperationalOutcomeUpdateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Record a manual outcome for an execution without connector status sync."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Operational outcome update",
    )
    actor_id = request.observed_by or str(current_user.get("user_id") or current_user.get("username") or "")
    outcome_store = _build_operational_outcome_store(project_id=project_id, session=session)
    try:
        row = await outcome_store.record_execution_outcome(
            GovernanceOutcomeRecordRequest(
                execution_id=_required_project_api_int(execution_id, "execution id"),
                status=request.status,
                summary=request.summary,
                observed_by=actor_id or None,
                observed_at=request.observed_at or datetime.now(UTC),
                source="manual",
                external_ref=request.external_ref,
                metadata=request.metadata,
            )
        )
    except OperationalOutcomeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _serialize_operational_outcome_row(row)


@router.post(
    "/{project_id}/operational-executions/{execution_id}/outcome/sync",
    response_model=OperationalOutcomeRecord,
)
async def sync_project_operational_execution_outcome(
    project_id: str,
    execution_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Sync an execution outcome through its connector status hook."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Operational outcome sync",
    )
    execution_id_int = _required_project_api_int(execution_id, "execution id")
    outcome_store = _build_operational_outcome_store(project_id=project_id, session=session)
    execution = await outcome_store.db.get_by_id("operational_action_executions", execution_id_int)
    if execution is None:
        raise HTTPException(status_code=404, detail="Execution not found")

    connector_id = str(execution.get("connector_id") or "")
    registry = build_default_connector_registry()
    try:
        descriptor = registry.get_descriptor(connector_id)
    except ConnectorRegistryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not descriptor.supports_status_sync:
        raise HTTPException(status_code=400, detail=f"Connector {connector_id!r} does not support outcome sync.")

    target_binding_id = _execution_target_binding_id(execution)
    if target_binding_id is None:
        raise HTTPException(status_code=400, detail="Execution is missing an outcome-sync target binding.")
    installation_store = _build_connector_installation_store(project_id=project_id, session=session)
    target_binding = await installation_store.get_target_binding(target_binding_id)
    if target_binding is None or not target_binding.enabled:
        raise HTTPException(status_code=400, detail="Enabled connector target binding required for outcome sync.")
    if target_binding.connector_id != connector_id:
        raise HTTPException(status_code=400, detail="Connector target binding does not match execution connector.")
    try:
        credential_handle = resolve_credential_handle_for_connector(
            target_binding.credential_ref,
            requires_credentials=bool(descriptor.credential_classes),
        )
    except ConnectorInstallationStoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        connector = registry.create_action_connector(
            connector_id,
            ConnectorFactoryContext(
                project_id=project_id,
                workspace=workspace,
                target_binding=target_binding,
            ),
        )
    except ConnectorRegistryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    sync_outcome = getattr(connector, "sync_outcome", None)
    if not callable(sync_outcome):
        raise HTTPException(status_code=400, detail=f"Connector {connector_id!r} has no outcome sync hook.")

    try:
        row = await outcome_store.sync_execution_outcome(
            execution_id=execution_id_int,
            connector=cast(OutcomeSyncConnector, connector),
            target_binding_id=target_binding.binding_id,
            credential_handle=credential_handle,
        )
    except OperationalOutcomeError as exc:
        status_code = 404 if "not found" in str(exc).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    return _serialize_operational_outcome_row(row)


@router.get("/{project_id}/connectors", response_model=ProjectConnectorSettingsInfo)
async def get_project_connectors(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List registered connectors plus project-scoped installation/binding state."""
    await _get_project_for_user(project_id, current_user, session)
    store = _build_connector_installation_store(project_id=project_id, session=session)
    source_store = _build_source_binding_store(project_id=project_id, session=session)
    installations = await store.list_installations()
    target_bindings = await store.list_target_bindings()
    source_bindings = await source_store.list_bindings()
    return ProjectConnectorSettingsInfo(
        connectors=[
            _serialize_connector_descriptor(descriptor)
            for descriptor in store.registry.list_descriptors()
        ],
        installations=[_serialize_connector_installation_row(row) for row in installations],
        target_bindings=[
            _serialize_connector_target_binding(binding)
            for binding in target_bindings
        ],
        source_bindings=[_serialize_source_binding_row(row) for row in source_bindings],
        boundary_notes=[
            "Connector records expose credential handles only; raw secrets stay outside project API payloads.",
            "Source bindings map approved source connectors to packs without invoking models in gateway ingestion.",
        ],
    )


@router.post("/{project_id}/connectors/installations", response_model=ConnectorInstallationRecord, status_code=201)
async def install_project_connector(
    project_id: str,
    request: ConnectorInstallationRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Install or update a registered connector for a project. Admin-only."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project connector installation",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may update project connectors")
    store = _build_connector_installation_store(project_id=project_id, session=session)
    try:
        row = await store.install_connector(
            ConnectorInstallationCreate(
                connector_id=request.connector_id,
                version=request.version,
                status=request.status,
                installed_by=str(current_user.get("user_id") or current_user.get("username") or ""),
                config=request.config,
            )
        )
    except ConnectorInstallationStoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _write_project_connector_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        event_type="connector_installed",
        payload={
            "connector_id": request.connector_id,
            "version": request.version,
            "status": request.status,
            "installation_id": str(row.get("id") or ""),
        },
    )
    await session.commit()
    return _serialize_connector_installation_row(row)


@router.post(
    "/{project_id}/connectors/target-bindings",
    response_model=ConnectorTargetBindingRecord,
    status_code=201,
)
async def create_project_connector_target_binding(
    project_id: str,
    request: ConnectorTargetBindingCreateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Create a project-scoped connector target binding. Admin-only."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project connector target binding creation",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may update project connectors")
    store = _build_connector_installation_store(project_id=project_id, session=session)
    try:
        binding = await store.create_target_binding(
            ConnectorTargetBindingCreate(
                binding_id=request.binding_id,
                connector_id=request.connector_id,
                capability_id=request.capability_id,
                target_type=request.target_type,
                target_ref=request.target_ref,
                display_name=request.display_name,
                allowed_actions=list(request.allowed_actions),
                credential_ref=request.credential_ref,
                approval_policy=request.approval_policy,
                enabled=request.enabled,
            )
        )
    except ConnectorInstallationStoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _write_project_connector_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        event_type="connector_target_binding_created",
        payload={
            "binding_id": binding.binding_id,
            "connector_id": binding.connector_id,
            "capability_id": binding.capability_id,
            "target_type": binding.target_type,
            "display_name": binding.display_name,
            "enabled": binding.enabled,
            **_credential_audit_payload(binding),
        },
    )
    await session.commit()
    return _serialize_connector_target_binding(binding)


@router.patch(
    "/{project_id}/connectors/target-bindings/{binding_id}",
    response_model=ConnectorTargetBindingRecord,
)
async def update_project_connector_target_binding(
    project_id: str,
    binding_id: str,
    request: ConnectorTargetBindingUpdateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Patch a project-scoped connector target binding. Admin-only."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project connector target binding update",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may update project connectors")
    store = _build_connector_installation_store(project_id=project_id, session=session)
    try:
        binding = await store.update_target_binding(
            binding_id,
            ConnectorTargetBindingUpdate(
                target_ref=request.target_ref,
                display_name=request.display_name,
                allowed_actions=request.allowed_actions,
                credential_ref=request.credential_ref,
                approval_policy=request.approval_policy,
                enabled=request.enabled,
            ),
        )
    except ConnectorInstallationStoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if binding is None:
        raise HTTPException(status_code=404, detail="Connector target binding not found")
    _write_project_connector_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        event_type="connector_target_binding_updated",
        payload={
            "binding_id": binding.binding_id,
            "connector_id": binding.connector_id,
            "capability_id": binding.capability_id,
            "target_type": binding.target_type,
            "display_name": binding.display_name,
            "enabled": binding.enabled,
            **_credential_audit_payload(binding),
        },
    )
    await session.commit()
    return _serialize_connector_target_binding(binding)


@router.post(
    "/{project_id}/connectors/source-bindings",
    response_model=SourceBindingRecord,
    status_code=201,
)
async def create_project_source_binding(
    project_id: str,
    request: SourceBindingCreateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Create a deterministic source connector binding. Admin-only."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project source binding creation",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may update project source bindings")
    _validate_source_connector_id(request.connector_id)
    _validate_source_binding_pack_ids(request.pack_ids)
    store = _build_source_binding_store(project_id=project_id, session=session)
    try:
        row = await store.create_binding(
            SourceBindingCreate(
                binding_id=request.binding_id,
                connector_id=request.connector_id,
                source_type=request.source_type,
                external_ref=request.external_ref,
                display_name=request.display_name,
                pack_ids=request.pack_ids,
                entity_hint_config=request.entity_hint_config,
                enabled=request.enabled,
            )
        )
    except (SourceBindingStoreError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _write_project_connector_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        event_type="source_binding_created",
        payload={
            "binding_id": str(row.get("id") or ""),
            "connector_id": str(row.get("connector_id") or ""),
            "source_type": str(row.get("source_type") or ""),
            "display_name": str(row.get("display_name") or ""),
            "pack_ids": _serialize_string_list(row.get("pack_ids")),
            "enabled": bool(row.get("enabled")),
        },
    )
    await session.commit()
    return _serialize_source_binding_row(row)


@router.patch(
    "/{project_id}/connectors/source-bindings/{binding_id}",
    response_model=SourceBindingRecord,
)
async def update_project_source_binding(
    project_id: str,
    binding_id: str,
    request: SourceBindingUpdateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Patch a deterministic source connector binding. Admin-only."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project source binding update",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may update project source bindings")
    if request.pack_ids is not None:
        _validate_source_binding_pack_ids(request.pack_ids)
    store = _build_source_binding_store(project_id=project_id, session=session)
    try:
        row = await store.update_binding(
            binding_id,
            SourceBindingUpdate(
                source_type=request.source_type,
                external_ref=request.external_ref,
                display_name=request.display_name,
                pack_ids=request.pack_ids,
                entity_hint_config=request.entity_hint_config,
                enabled=request.enabled,
            ),
        )
    except (SourceBindingStoreError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Source binding not found")
    _write_project_connector_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        event_type="source_binding_updated",
        payload={
            "binding_id": str(row.get("id") or ""),
            "connector_id": str(row.get("connector_id") or ""),
            "source_type": str(row.get("source_type") or ""),
            "display_name": str(row.get("display_name") or ""),
            "pack_ids": _serialize_string_list(row.get("pack_ids")),
            "enabled": bool(row.get("enabled")),
        },
    )
    await session.commit()
    return _serialize_source_binding_row(row)


@router.get("/{project_id}/entities", response_model=ProjectEntityPage)
async def list_project_entities(
    project_id: str,
    entity_type: str | None = Query(default=None),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List generic project-scoped entities and aliases for pack rules."""
    await _get_project_for_user(project_id, current_user, session)
    registry = _build_project_entity_registry(project_id=project_id, session=session)
    entities = await registry.list_entities(entity_type=entity_type)
    aliases = await registry.list_aliases()
    return ProjectEntityPage(
        items=[_serialize_project_entity_row(entity, aliases) for entity in entities],
        total_count=len(entities),
    )


@router.post("/{project_id}/entities", response_model=ProjectEntityRecord, status_code=201)
async def create_project_entity(
    project_id: str,
    request: ProjectEntityCreateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Create or idempotently fetch a project-scoped entity. Admin-only."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project entity create",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may create project entities")
    if request.status not in {"active", "inactive"}:
        raise HTTPException(status_code=400, detail="Project entity status must be active or inactive")
    registry = _build_project_entity_registry(project_id=project_id, session=session)
    try:
        entity = await registry.create_entity(
            ProjectEntityCreate(
                entity_type=request.entity_type,
                entity_key=request.entity_key,
                display_name=request.display_name,
                attributes=request.attributes,
                status=cast(Literal["active", "inactive"], request.status),
            )
        )
    except (ProjectEntityRegistryError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _write_project_entity_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        event_type="project_entity_created",
        payload={
            "entity_id": entity.get("id"),
            "entity_type": entity.get("entity_type"),
            "entity_key": entity.get("entity_key"),
            "display_name": entity.get("display_name"),
            "status": entity.get("status"),
        },
    )
    await session.commit()
    return _serialize_project_entity_row(entity, await registry.list_aliases(entity_id=str(entity.get("id") or "")))


@router.patch("/{project_id}/entities/{entity_id}", response_model=ProjectEntityRecord)
async def update_project_entity(
    project_id: str,
    entity_id: str,
    request: ProjectEntityUpdateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Patch project entity display fields without changing type/key identity. Admin-only."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project entity update",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may update project entities")
    if request.status is not None and request.status not in {"active", "inactive"}:
        raise HTTPException(status_code=400, detail="Project entity status must be active or inactive")
    registry = _build_project_entity_registry(project_id=project_id, session=session)
    try:
        entity = await registry.update_entity(
            entity_id,
            ProjectEntityUpdate(
                display_name=request.display_name,
                attributes=request.attributes,
                status=cast(Literal["active", "inactive"] | None, request.status),
            ),
        )
    except (ProjectEntityRegistryError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if entity is None:
        raise HTTPException(status_code=404, detail="Project entity not found")
    _write_project_entity_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        event_type="project_entity_updated",
        payload={
            "entity_id": entity.get("id"),
            "display_name": entity.get("display_name"),
            "status": entity.get("status"),
        },
    )
    await session.commit()
    return _serialize_project_entity_row(entity, await registry.list_aliases(entity_id=entity_id))


@router.post("/{project_id}/entities/{entity_id}/aliases", response_model=ProjectEntityAliasRecord, status_code=201)
async def create_project_entity_alias(
    project_id: str,
    entity_id: str,
    request: ProjectEntityAliasCreateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Add an alias to a project-scoped entity. Admin-only."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project entity alias create",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may update project entities")
    registry = _build_project_entity_registry(project_id=project_id, session=session)
    try:
        alias = await registry.add_alias(
            ProjectEntityAliasCreate(
                entity_id=entity_id,
                alias=request.alias,
                locale=request.locale,
                source=request.source,
            )
        )
    except (ProjectEntityRegistryError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _write_project_entity_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        event_type="project_entity_alias_created",
        payload={
            "entity_id": entity_id,
            "alias_id": alias.get("id"),
            "alias": alias.get("alias"),
            "source": alias.get("source"),
        },
    )
    await session.commit()
    return _serialize_project_entity_alias_row(alias)


@router.get("/{project_id}/post-run-review/candidates", response_model=list[PostRunReviewCandidate])
async def list_project_post_run_review_candidates(
    project_id: str,
    status: _PostRunReviewCandidateStatus | None = Query(default=None),
    candidate_type: _PostRunReviewCandidateType | None = Query(default=None),
    run_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List governed post-run review candidates for one project."""
    await _get_project_for_user(project_id, current_user, session)
    services = _build_project_post_run_review_services(project_id=project_id, session=session)
    await _refresh_project_post_run_review_lifecycle(project_id=project_id, services=services)
    candidates = await services.store.list_candidates(
        run_id=run_id,
        status=status,
        candidate_type=candidate_type,
        limit=limit,
    )
    return [_serialize_post_run_review_candidate(candidate) for candidate in candidates]


@router.get("/{project_id}/post-run-review/candidates/{candidate_id}", response_model=PostRunReviewCandidate)
async def get_project_post_run_review_candidate(
    project_id: str,
    candidate_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return one governed post-run review candidate for operator review."""
    await _get_project_for_user(project_id, current_user, session)
    services = _build_project_post_run_review_services(project_id=project_id, session=session)
    await _refresh_project_post_run_review_lifecycle(project_id=project_id, services=services)
    candidate = await services.store.get_candidate(candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Post-run review candidate not found")
    return _serialize_post_run_review_candidate(candidate)


@router.get("/{project_id}/post-run-review/summary", response_model=PostRunReviewQueueSummary)
async def get_project_post_run_review_summary(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return lifecycle summary for the governed post-run review queue."""
    await _get_project_for_user(project_id, current_user, session)
    services = _build_project_post_run_review_services(project_id=project_id, session=session)
    await _refresh_project_post_run_review_lifecycle(project_id=project_id, services=services)
    summary = await services.lifecycle.summarize_queue()
    return _serialize_post_run_review_queue_summary(summary)


@router.post(
    "/{project_id}/post-run-review/candidates/{candidate_id}/review",
    response_model=PostRunReviewDecisionResult,
)
async def review_project_post_run_review_candidate(
    project_id: str,
    candidate_id: str,
    request: PostRunReviewDecisionRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Approve or reject one governed post-run review candidate."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Post-run review decisions",
    )
    services = _build_project_post_run_review_services(
        project_id=project_id,
        session=session,
        workspace=workspace,
    )
    await _refresh_project_post_run_review_lifecycle(project_id=project_id, services=services)
    candidate = await services.store.get_candidate(candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Post-run review candidate not found")

    decision = "approve" if request.approved else "reject"
    reviewed_candidate = candidate

    if candidate.status != "pending":
        return _serialize_post_run_review_decision_result(
            candidate=_serialize_post_run_review_candidate(candidate),
            requested_decision=decision,
            result_status="noop",
            message=f"Candidate {candidate.candidate_id} is already {candidate.status}.",
        )

    if candidate.candidate_type == "durable_fact":
        result = await services.durable_fact_governance.review_candidate(
            candidate_id=candidate_id,
            approved=request.approved,
            approved_by=str(current_user["user_id"]),
            comment=request.comment,
        )
        reviewed_candidate = await services.store.get_candidate(candidate_id) or candidate
        return _serialize_post_run_review_decision_result(
            candidate=_serialize_post_run_review_candidate(reviewed_candidate),
            requested_decision=decision,
            result_status=result.candidate_status,
            message=result.message,
            change_id=result.change_id,
            change_status=result.change_status,
            affected_paths=list(result.affected_paths),
            commit_hash=result.commit_hash,
        )

    if candidate.candidate_type == "installed_skill_patch":
        result = await services.installed_skill_governance.review_candidate(
            candidate_id=candidate_id,
            approved=request.approved,
            approved_by=str(current_user["user_id"]),
            comment=request.comment,
        )
        reviewed_candidate = await services.store.get_candidate(candidate_id) or candidate
        return _serialize_post_run_review_decision_result(
            candidate=_serialize_post_run_review_candidate(reviewed_candidate),
            requested_decision=decision,
            result_status=result.candidate_status,
            message=result.message,
            change_id=result.change_id,
            change_status=result.change_status,
            affected_paths=list(result.affected_paths),
            commit_hash=result.commit_hash,
        )

    if request.approved:
        return _serialize_post_run_review_decision_result(
            candidate=_serialize_post_run_review_candidate(candidate),
            requested_decision="approve",
            result_status="unavailable",
            message=(
                "Continuity notes stay runtime-managed continuity state. "
                "They can be dismissed from this queue, but they are not promoted into durable memory here."
            ),
        )

    reviewed_candidate = await services.store.record_review(candidate_id, status="rejected") or candidate
    return _serialize_post_run_review_decision_result(
        candidate=_serialize_post_run_review_candidate(reviewed_candidate),
        requested_decision="reject",
        result_status="rejected",
        message="Continuity note dismissed from the review queue without durable mutation.",
    )


@router.get("/{project_id}/skill-evolution/candidates", response_model=list[SkillEvolutionCandidate])
async def list_project_skill_evolution_candidates(
    project_id: str,
    status: _PostRunReviewCandidateStatus | None = Query(default=None),
    candidate_type: _PostRunReviewCandidateType | None = Query(default=None),
    run_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """List governed Skill Evolution candidates for one project."""
    return await list_project_post_run_review_candidates(
        project_id=project_id,
        status=status,
        candidate_type=candidate_type,
        run_id=run_id,
        limit=limit,
        current_user=current_user,
        session=session,
    )


@router.get("/{project_id}/skill-evolution/candidates/{candidate_id}", response_model=SkillEvolutionCandidate)
async def get_project_skill_evolution_candidate(
    project_id: str,
    candidate_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return one governed Skill Evolution candidate for operator review."""
    return await get_project_post_run_review_candidate(
        project_id=project_id,
        candidate_id=candidate_id,
        current_user=current_user,
        session=session,
    )


@router.get("/{project_id}/skill-evolution/summary", response_model=SkillEvolutionQueueSummary)
async def get_project_skill_evolution_summary(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return lifecycle summary for the governed Skill Evolution queue."""
    return await get_project_post_run_review_summary(
        project_id=project_id,
        current_user=current_user,
        session=session,
    )


@router.post(
    "/{project_id}/skill-evolution/candidates/{candidate_id}/review",
    response_model=SkillEvolutionDecisionResult,
)
async def review_project_skill_evolution_candidate(
    project_id: str,
    candidate_id: str,
    request: SkillEvolutionDecisionRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Approve or reject one governed Skill Evolution candidate."""
    return await review_project_post_run_review_candidate(
        project_id=project_id,
        candidate_id=candidate_id,
        request=PostRunReviewDecisionRequest.model_validate(request.model_dump()),
        current_user=current_user,
        session=session,
        workspace=workspace,
    )


@router.get("/{project_id}/signals", response_model=list[SignalRecord])
async def get_project_signals(
    project_id: str,
    status: str | None = None,
    limit: int = 50,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get project signal records."""
    user_id = current_user["user_id"]
    role = current_user["role"]

    result = await session.execute(select(Project).where(Project.id == project_id))
    project = result.scalars().first()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if role != "admin" and project.pm_user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    stmt = select(SignalQueue).where(SignalQueue.project_id == project_id)

    if status == "pending":
        stmt = stmt.where(SignalQueue.processed == False)  # noqa: E712
    elif status == "processed":
        stmt = stmt.where(SignalQueue.processed == True)  # noqa: E712

    stmt = stmt.order_by(SignalQueue.created_at.desc()).limit(limit)

    signal_result = await session.execute(stmt)
    signals = signal_result.scalars().all()

    return [
        SignalRecord(
            signal_id=_serialize_record_id(signal_row.id),
            project_id=signal_row.project_id,
            group_id=signal_row.group_id,
            raw_content=signal_row.raw_content,
            signal_type=signal_row.signal_type or "unknown",
            severity=_serialize_signal_severity(signal_row.severity),
            status=_serialize_signal_status("processed" if signal_row.processed else "pending"),
            created_at=signal_row.created_at,
            processed_at=signal_row.processed_at,
        )
        for signal_row in (_as_signal_row(signal) for signal in signals)
    ]


# ============================================================================
# Prompt Shadow Testing
# ============================================================================


@router.get("/{project_id}/prompt-review/config", response_model=PromptReviewConfig)
async def get_prompt_review_config(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Return editable prompt-review configuration for a project's pipeline."""
    await _get_project_for_user(project_id, current_user, session)
    _, pipeline_config = _read_pipeline_config_for_prompt_review(
        workspace=workspace,
        project_id=project_id,
        allow_missing=True,
    )
    return _build_prompt_review_config(project_id=project_id, pipeline_config=pipeline_config)


@router.put("/{project_id}/prompt-review/candidate", response_model=PromptCandidateUpdateResponse)
async def update_prompt_candidate(
    project_id: str,
    request: PromptCandidateUpdateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Create or replace a shadow prompt candidate for one pipeline step."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Prompt candidate editing",
    )
    response = _write_prompt_candidate(
        workspace=workspace,
        project_id=project_id,
        request=request,
    )
    actor_role = current_user.get("role") or ("admin" if current_user.get("is_admin") else "pm")
    actor_user_id = current_user.get("user_id", "")
    session.add(
        AgentChange(
            project_id=project_id,
            agent_id="gateway:prompt-review",
            change_type="prompt_update",
            description=(
                f"Updated shadow prompt candidate for step {request.step_id!r} "
                f"in project {_as_project_row(project).id!r}."
            ),
            diff_content=json.dumps(
                {
                    "event_type": "prompt_candidate_update",
                    "project_id": project_id,
                    "step_id": request.step_id,
                    "shadow_prompt": request.shadow_prompt,
                    "actor_role": actor_role,
                    "actor_user_id": actor_user_id,
                },
                ensure_ascii=False,
                sort_keys=True,
            )[:2000],
            triggered_by=actor_role,
            approved_by=actor_user_id or None,
            status="applied",
        )
    )
    await session.commit()
    return response


@router.post("/{project_id}/prompt-review/run", response_model=PromptShadowRunResponse)
async def run_prompt_shadow_test(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
    pipeline_manager=Depends(get_pipeline_manager),
):
    """Trigger the project pipeline now to create a prompt shadow review item."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Prompt shadow test runs",
    )
    _, pipeline_config = _read_pipeline_config_for_prompt_review(
        workspace=workspace,
        project_id=project_id,
    )
    review_config = _build_prompt_review_config(project_id=project_id, pipeline_config=pipeline_config)
    if not _pipeline_has_shadow_candidate(pipeline_config):
        raise HTTPException(
            status_code=409,
            detail="Add a shadow prompt candidate before running a prompt test.",
        )

    before_count = await session.scalar(
        select(func.count()).select_from(PromptTestResult).where(PromptTestResult.project_id == project_id)
    )
    if pipeline_manager is not None:
        run_result = await pipeline_manager.trigger(project_id)
    else:
        from hive.pipelines.runner import PipelineRunner

        run_result = await PipelineRunner(workspace=workspace).run(project_id)
    after_count = await session.scalar(
        select(func.count()).select_from(PromptTestResult).where(PromptTestResult.project_id == project_id)
    )
    prompt_tests_created = max(int(after_count or 0) - int(before_count or 0), 0)
    return PromptShadowRunResponse(
        project_id=project_id,
        pipeline_name=review_config.pipeline_name,
        success=bool(run_result.success),
        prompt_tests_created=prompt_tests_created,
        latest_prompt_tests=await _latest_prompt_tests(
            session=session,
            project_id=project_id,
            limit=prompt_tests_created or 1,
        ),
        error=run_result.error,
    )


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
            case(
                (PromptTestResult.status == "pending", 0),
                (PromptTestResult.status == "approved", 1),
                (PromptTestResult.status == "rejected", 2),
                (PromptTestResult.status == "superseded", 3),
                else_=4,
            ),
            PromptTestResult.created_at.desc(),
        )
        .limit(limit)
    )
    result = await session.execute(stmt)
    rows = result.scalars().all()

    return [_serialize_prompt_test(row) for row in rows]


@router.post("/{project_id}/prompt-tests/{test_id}/approve", response_model=PromptTestRecord)
async def approve_prompt_test(
    project_id: str,
    test_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Approve a shadow prompt test and promote its candidate prompt."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Prompt review decisions",
    )

    row = await session.get(PromptTestResult, test_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Prompt test not found")
    if _as_prompt_test_row(row).project_id != project_id:
        raise HTTPException(status_code=404, detail="Prompt test not found")
    row_data = _as_prompt_test_row(row)
    if row_data.status != "pending":
        raise HTTPException(status_code=409, detail="Prompt test is not awaiting review")

    promotion = _promote_prompt_test_candidate(
        workspace=workspace,
        project_id=project_id,
        row=row,
    )
    row_data.status = "approved"
    await _supersede_duplicate_pending_prompt_tests(session=session, row=row)
    _write_prompt_test_review_audit_event(
        session=session,
        current_user=current_user,
        row=row,
        project=project,
        decision="approved",
        promotion=promotion,
    )
    await session.commit()
    await session.refresh(row)

    return _serialize_prompt_test(row)


@router.post("/{project_id}/prompt-tests/{test_id}/reject", response_model=PromptTestRecord)
async def reject_prompt_test(
    project_id: str,
    test_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Reject a shadow prompt test — marks it as rejected."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Prompt review decisions",
    )

    row = await session.get(PromptTestResult, test_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Prompt test not found")
    if _as_prompt_test_row(row).project_id != project_id:
        raise HTTPException(status_code=404, detail="Prompt test not found")
    row_data = _as_prompt_test_row(row)
    if row_data.status != "pending":
        raise HTTPException(status_code=409, detail="Prompt test is not awaiting review")

    row_data.status = "rejected"
    _write_prompt_test_review_audit_event(
        session=session,
        current_user=current_user,
        row=row,
        project=project,
        decision="rejected",
    )
    await session.commit()
    await session.refresh(row)

    return _serialize_prompt_test(row)


def _write_prompt_test_review_audit_event(
    *,
    session: AsyncSession,
    current_user: dict,
    row: PromptTestResult,
    project: Project,
    decision: Literal["approved", "rejected"],
    promotion: _PromptPromotionResult | None = None,
) -> None:
    actor_role = current_user.get("role") or ("admin" if current_user.get("is_admin") else "pm")
    actor_user_id = current_user.get("user_id", "")
    row_data = _as_prompt_test_row(row)
    project_row = _as_project_row(project)
    session.add(
        AgentChange(
            project_id=project_row.id,
            agent_id="gateway:prompt-tests",
            change_type="prompt_test_review",
            description=(
                f"{decision.capitalize()} prompt test {row_data.id!r} "
                f"for project {project_row.id!r} after explicit review."
            ),
            diff_content=json.dumps(
                {
                    "event_type": "prompt_test_review",
                    "project_id": project_row.id,
                    "project_name": project_row.name,
                    "test_id": row_data.id,
                    "pipeline_id": row_data.pipeline_id,
                    "decision": decision,
                    "previous_status": "pending",
                    "diff_count": row_data.diff_count,
                    "total_count": row_data.total_count,
                    "promotion_applied": promotion is not None and not promotion.already_promoted,
                    "promotion_already_applied": promotion.already_promoted if promotion else False,
                    "promoted_steps": list(promotion.promoted_steps) if promotion else [],
                    "promotion_config_path": promotion.config_path if promotion else None,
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
    project_row = _as_project_row(project)
    session.add(
        AgentChange(
            project_id=project_row.id,
            agent_id=_PROJECT_SKILLS_AUDIT_AGENT_ID,
            change_type="skill_update",
            description=description,
            diff_content=json.dumps(
                {
                    **payload,
                    "project_id": project_row.id,
                    "project_name": project_row.name,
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


def _write_project_connector_audit_event(
    *,
    session: AsyncSession,
    current_user: dict,
    project: Project,
    event_type: str,
    payload: Mapping[str, object],
) -> None:
    actor_role = current_user.get("role") or ("admin" if current_user.get("is_admin") else "pm")
    actor_user_id = current_user.get("user_id", "")
    project_row = _as_project_row(project)
    session.add(
        AgentChange(
            project_id=project_row.id,
            agent_id="gateway:connectors",
            change_type="config_update",
            description=f"{event_type.replace('_', ' ').capitalize()} for project {project_row.id!r}.",
            diff_content=json.dumps(
                {
                    **dict(payload),
                    "event_type": event_type,
                    "project_id": project_row.id,
                    "project_name": project_row.name,
                    "actor_role": actor_role,
                    "actor_user_id": actor_user_id,
                },
                ensure_ascii=False,
                sort_keys=True,
            )[:2000],
            triggered_by=actor_role,
            approved_by=actor_user_id or None,
            status="applied",
        )
    )


def _write_project_entity_audit_event(
    *,
    session: AsyncSession,
    current_user: dict,
    project: Project,
    event_type: str,
    payload: Mapping[str, object],
) -> None:
    actor_role = current_user.get("role") or ("admin" if current_user.get("is_admin") else "pm")
    actor_user_id = current_user.get("user_id", "")
    project_row = _as_project_row(project)
    session.add(
        AgentChange(
            project_id=project_row.id,
            agent_id="gateway:project-entities",
            change_type="config_update",
            description=f"{event_type.replace('_', ' ').capitalize()} for project {project_row.id!r}.",
            diff_content=json.dumps(
                {
                    **dict(payload),
                    "event_type": event_type,
                    "project_id": project_row.id,
                    "project_name": project_row.name,
                    "actor_role": actor_role,
                    "actor_user_id": actor_user_id,
                },
                ensure_ascii=False,
                sort_keys=True,
            )[:2000],
            triggered_by=actor_role,
            approved_by=actor_user_id or None,
            status="applied",
        )
    )


def _normalize_allowed_skill_names(names: list[str]) -> list[str]:
    """Return unique, non-empty skill names while preserving order."""
    normalized: list[str] = []
    seen: set[str] = set()
    for name in names:
        item = name.strip()
        if not item or item in seen:
            continue
        seen.add(item)
        normalized.append(item)
    return normalized


def _build_skill_policy_response(project_config: dict) -> ProjectSkillPolicyInfo:
    """Return the resolved actor-aware skill install policy for one project."""
    from hive.skills.assignment_policy import resolve_skill_install_grant

    def _grant(
        actor_role: Literal["pm", "admin", "system"],
        target_role: Literal["keeper", "scout"],
    ) -> ProjectSkillInstallGrantInfo:
        grant = resolve_skill_install_grant(
            project_config,
            actor_role=actor_role,
            target_agent_role=target_role,
        )
        return ProjectSkillInstallGrantInfo(
            allow_any=grant.allow_any,
            allow_override=grant.allow_override,
            allowed_skills=list(grant.allowed_skills),
        )

    return ProjectSkillPolicyInfo(
        install_grants=ProjectSkillInstallGrantMatrix(
            pm=ProjectSkillActorGrantInfo(
                keeper=_grant("pm", "keeper"),
                scout=_grant("pm", "scout"),
            ),
            admin=ProjectSkillActorGrantInfo(
                keeper=_grant("admin", "keeper"),
                scout=_grant("admin", "scout"),
            ),
            system=ProjectSkillActorGrantInfo(
                keeper=_grant("system", "keeper"),
                scout=_grant("system", "scout"),
            ),
        )
    )


def _skill_grant_from_platform_row(row: PlatformSkillUserGrant | None) -> ProjectSkillInstallGrantInfo:
    if row is None:
        return ProjectSkillInstallGrantInfo(allow_any=False, allow_override=False, allowed_skills=[])
    row_allowed_skills = getattr(row, "allowed_skills", [])
    allowed_skills = [item for item in row_allowed_skills if isinstance(item, str) and item.strip()]
    return ProjectSkillInstallGrantInfo(
        allow_any=bool(row.allow_any),
        allow_override=bool(row.allow_override),
        allowed_skills=_normalize_allowed_skill_names(allowed_skills),
    )


async def _resolve_platform_skill_user_grant(
    *,
    session: AsyncSession,
    operator_user_id: str,
    target_agent_role: Literal["keeper", "scout"],
) -> ProjectSkillInstallGrantInfo:
    result = await session.execute(
        select(PlatformSkillUserGrant).where(
            PlatformSkillUserGrant.operator_user_id == operator_user_id,
            PlatformSkillUserGrant.target_agent_role == target_agent_role,
        )
    )
    return _skill_grant_from_platform_row(result.scalars().first())


async def _resolve_current_user_skill_grant(
    *,
    session: AsyncSession,
    current_user: Mapping[str, object],
    target_agent_role: Literal["keeper", "scout"],
) -> ProjectSkillInstallGrantInfo:
    actor_role = current_user.get("role")
    if actor_role in {"admin", "system"}:
        return ProjectSkillInstallGrantInfo(allow_any=True, allow_override=True, allowed_skills=[])
    operator_user_id = str(current_user.get("user_id") or "")
    return await _resolve_platform_skill_user_grant(
        session=session,
        operator_user_id=operator_user_id,
        target_agent_role=target_agent_role,
    )


def _filter_installable_skill_names(
    *,
    grant: ProjectSkillInstallGrantInfo,
    available_skill_names: list[str],
) -> list[str]:
    unique_names = list(dict.fromkeys(available_skill_names))
    if grant.allow_any:
        return unique_names
    allowed = set(grant.allowed_skills)
    return [name for name in unique_names if name in allowed]


def _skill_assignment_policy_error_from_grant(
    *,
    grant: ProjectSkillInstallGrantInfo,
    operator_user_id: str,
    target_agent_role: Literal["keeper", "scout"],
    skill_name: str,
    mode: Literal["catalog", "override"],
    override_reason: str | None,
) -> str | None:
    if mode == "override":
        if not grant.allow_override:
            return (
                f"Policy denied: PM '{operator_user_id}' may not use override installs for {target_agent_role}."
            )
        if not isinstance(override_reason, str) or not override_reason.strip():
            return "Policy denied: override installs require a non-empty override_reason."
        return None
    if grant.allow_any or skill_name in grant.allowed_skills:
        return None
    allowlist = ", ".join(grant.allowed_skills) or "(none)"
    return (
        f"Policy denied: PM '{operator_user_id}' may not assign skill '{skill_name}' to {target_agent_role}. "
        f"Allowed skills: {allowlist}."
    )


async def _enforce_pm_skill_assignment_policy(
    *,
    session: AsyncSession,
    current_user: Mapping[str, object],
    target_agent_role: Literal["keeper", "scout"],
    skill_name: str,
    mode: Literal["catalog", "override"],
    override_reason: str | None,
) -> str | None:
    if current_user.get("role") != "pm":
        return None
    operator_user_id = str(current_user.get("user_id") or "")
    grant = await _resolve_platform_skill_user_grant(
        session=session,
        operator_user_id=operator_user_id,
        target_agent_role=target_agent_role,
    )
    return _skill_assignment_policy_error_from_grant(
        grant=grant,
        operator_user_id=operator_user_id,
        target_agent_role=target_agent_role,
        skill_name=skill_name,
        mode=mode,
        override_reason=override_reason,
    )


def _operational_action_config(project_config: Mapping[str, object]) -> Mapping[str, object]:
    value = project_config.get("operational_actions")
    return value if isinstance(value, Mapping) else {}


def _enabled_operational_pack_ids(project_config: Mapping[str, object]) -> set[str]:
    config = _operational_action_config(project_config)
    packs_value = config.get("packs")
    if isinstance(packs_value, Mapping):
        enabled: set[str] = set()
        for pack_id, raw_entry in packs_value.items():
            if isinstance(pack_id, str) and isinstance(raw_entry, Mapping) and raw_entry.get("enabled") is True:
                enabled.add(pack_id)
        return enabled
    if isinstance(packs_value, list):
        return {item for item in packs_value if isinstance(item, str)}
    return set()


def _operational_policy_setting(
    project_config: Mapping[str, object],
    *,
    target_bindings: Sequence[ConnectorTargetBinding] | None = None,
    registry: ConnectorRegistry | None = None,
) -> OperationalActionPolicySetting:
    policy = approval_policy_from_project_config(project_config)
    config = _operational_action_config(project_config)
    if target_bindings is None:
        connector_mode = "target_binding" if config.get("connector_mode") == "target_binding" else "local_record_only"
        external_writeback_enabled = (
            connector_mode == "target_binding" and config.get("external_writeback_enabled") is True
        )
    else:
        external_writeback_enabled = bool(
            _enabled_external_target_bindings(
                target_bindings=target_bindings,
                registry=registry or build_default_connector_registry(),
            )
        )
        connector_mode = "target_binding" if external_writeback_enabled else "local_record_only"
    return OperationalActionPolicySetting(
        approval_required=policy.approval_required,
        required_role=policy.required_role if policy.required_role in {"pm", "admin"} else "pm",
        connector_mode=connector_mode,
        external_writeback_enabled=external_writeback_enabled,
    )


def _current_user_operational_role(current_user: Mapping[str, object]) -> str:
    role = current_user.get("role")
    if isinstance(role, str) and role:
        return role
    return "admin" if current_user.get("is_admin") is True else "pm"


def _can_review_operational_action(*, actor_role: str, required_role: str) -> bool:
    role_rank = {"pm": 1, "admin": 2}
    return role_rank.get(actor_role, 0) >= role_rank.get(required_role, role_rank["admin"])


def _enforce_operational_action_review_policy(
    *,
    project_config: Mapping[str, object],
    current_user: Mapping[str, object],
) -> None:
    policy = _operational_policy_setting(project_config)
    if not policy.approval_required:
        return
    actor_role = _current_user_operational_role(current_user)
    if not _can_review_operational_action(actor_role=actor_role, required_role=policy.required_role):
        raise HTTPException(
            status_code=403,
            detail=f"Operational action approval requires {policy.required_role} role.",
        )


def _build_operational_action_settings_response(
    project_config: Mapping[str, object],
    *,
    pack_installations: Sequence[Mapping[str, object]] = (),
    target_bindings: Sequence[ConnectorTargetBinding] | None = None,
    registry: ConnectorRegistry | None = None,
) -> ProjectOperationalActionSettingsInfo:
    installed_by_pack = {
        str(row.get("pack_id")): row
        for row in pack_installations
        if isinstance(row.get("pack_id"), str) and str(row.get("pack_id")).strip()
    }
    enabled_pack_ids = (
        {
            pack_id
            for pack_id, row in installed_by_pack.items()
            if row.get("enabled") is True
        }
        if installed_by_pack
        else _enabled_operational_pack_ids(project_config)
    )
    policy = _operational_policy_setting(
        project_config,
        target_bindings=target_bindings,
        registry=registry,
    )
    packs: list[OperationalActionPackSetting] = []
    for pack_id in list_operational_pack_ids():
        pack = load_operational_pack(pack_id)
        installed_row = installed_by_pack.get(pack.id)
        packs.append(
            OperationalActionPackSetting(
                pack_id=pack.id,
                display_name=pack.display_name,
                version=str(installed_row.get("version") or pack.version) if installed_row else pack.version,
                source=str(installed_row.get("source") or "builtin") if installed_row else "builtin",
                installed=installed_row is not None,
                enabled=pack.id in enabled_pack_ids,
                rule_count=len(pack.rules),
                sample_signal_count=_operational_pack_sample_signal_count(pack_id),
            )
        )
    return ProjectOperationalActionSettingsInfo(
        packs=packs,
        policy=policy,
        boundary_notes=_operational_action_boundary_notes(
            policy,
            target_bindings=target_bindings,
            registry=registry,
        ),
    )


def _operational_action_boundary_notes(
    policy: OperationalActionPolicySetting,
    *,
    target_bindings: Sequence[ConnectorTargetBinding] | None = None,
    registry: ConnectorRegistry | None = None,
) -> list[str]:
    notes = ["Operational packs are project-configured and deterministic."]
    if policy.connector_mode == "target_binding" and policy.external_writeback_enabled:
        proof_mode = _target_binding_proof_mode(
            target_bindings=target_bindings,
            registry=registry or build_default_connector_registry(),
        )
        if proof_mode == "fixture_external":
            notes.append(
                "The current connector proof mode is fixture_external; approved actions can execute only through "
                "enabled project-scoped fixture connector target bindings."
            )
            notes.append(
                "Fixture external proof validates approval, idempotency, audit, and outcome-sync controls, but it "
                "does not prove customer-visible external writeback."
            )
            return notes
        if proof_mode == "sandbox_blocked":
            notes.append(
                "Real external connector target bindings are configured but not tenant live-proven; treat this as "
                "sandbox/blocked proof mode until a sanitized proof artifact exists."
            )
            notes.append(
                "Approved actions can execute only through enabled project-scoped connector target bindings with "
                "dry run, idempotency, approval, audit, credential isolation, and outcome sync."
            )
            return notes
        notes.append(
            "The current connector mode is target_binding; approved actions can execute only through enabled "
            "project-scoped connector target bindings."
        )
        notes.append(
            "External writeback still requires dry run, idempotency, approval, audit, credential isolation, "
            "outcome sync, and a named fixture/sandbox/tenant proof level before broad claims."
        )
        return notes
    if policy.connector_mode == "target_binding":
        notes.append(
            "The current connector mode is target_binding, but external_writeback_enabled is false; approvals "
            "must not call external writeback connectors."
        )
    else:
        notes.append(
            "The current connector mode is local_record_only; no external CRM, ticketing, chat, "
            "or policy system writeback is enabled."
        )
    notes.append(
        "External writeback requires a connector-specific dry run, idempotency, approval, audit, "
        "credential isolation, and tenant proof before it can be claimed."
    )
    return notes


def _enabled_external_target_bindings(
    *,
    target_bindings: Sequence[ConnectorTargetBinding],
    registry: ConnectorRegistry,
) -> list[ConnectorTargetBinding]:
    external_bindings: list[ConnectorTargetBinding] = []
    for binding in target_bindings:
        if not binding.enabled:
            continue
        try:
            descriptor = registry.get_descriptor(binding.connector_id)
        except ConnectorRegistryError:
            continue
        if descriptor.external_write:
            external_bindings.append(binding)
    return external_bindings


def _target_binding_proof_mode(
    *,
    target_bindings: Sequence[ConnectorTargetBinding] | None,
    registry: ConnectorRegistry,
) -> Literal["none", "fixture_external", "sandbox_blocked"]:
    if target_bindings is None:
        return "none"
    external_bindings = _enabled_external_target_bindings(
        target_bindings=target_bindings,
        registry=registry,
    )
    if not external_bindings:
        return "none"
    if all(binding.connector_id.startswith("fixture.") for binding in external_bindings):
        return "fixture_external"
    return "sandbox_blocked"


def _operational_pack_sample_signal_count(pack_id: str) -> int:
    try:
        return len(load_demo_pack(pack_id).sample_signals)
    except DemoPackError:
        return 0


def _serialize_operational_action_settings_update(
    request: ProjectOperationalActionSettingsUpdateRequest,
    *,
    existing_config: Mapping[str, object] | None = None,
) -> dict[str, object]:
    available = set(list_operational_pack_ids())
    unknown = sorted({pack_id for pack_id in request.enabled_pack_ids if pack_id not in available})
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown operational action pack(s): {', '.join(unknown)}")
    enabled = sorted(set(request.enabled_pack_ids))
    existing_operational_actions = _operational_action_config(existing_config or {})
    connector_mode = request.connector_mode
    if connector_mode is None:
        connector_mode = (
            "target_binding"
            if existing_operational_actions.get("connector_mode") == "target_binding"
            else "local_record_only"
        )
    external_writeback_enabled = (
        bool(request.external_writeback_enabled)
        if request.external_writeback_enabled is not None
        else existing_operational_actions.get("external_writeback_enabled") is True
    )
    if connector_mode == "local_record_only":
        external_writeback_enabled = False
    return {
        "packs": {pack_id: {"enabled": pack_id in enabled} for pack_id in sorted(available)},
        "approval_policy": {
            "approval_required": request.approval_required,
            "required_role": request.required_role,
        },
        "connector_mode": connector_mode,
        "external_writeback_enabled": external_writeback_enabled,
    }


def _serialize_skill_policy_update(request: ProjectSkillPolicyUpdateRequest) -> dict[str, object]:
    """Convert one validated skill policy request into config.yaml payload shape."""

    def _grant_payload(grant: ProjectSkillInstallGrantInfo) -> dict[str, object]:
        return {
            "allow_any": grant.allow_any,
            "allow_override": grant.allow_override,
            "allowed_skills": _normalize_allowed_skill_names(grant.allowed_skills),
        }

    matrix = request.install_grants
    return {
        "pm": {
            "keeper": _grant_payload(matrix.pm.keeper),
            "scout": _grant_payload(matrix.pm.scout),
        },
        "admin": {
            "keeper": _grant_payload(matrix.admin.keeper),
            "scout": _grant_payload(matrix.admin.scout),
        },
        "system": {
            "keeper": _grant_payload(matrix.system.keeper),
            "scout": _grant_payload(matrix.system.scout),
        },
    }


def _write_project_skill_policy_audit_event(
    *,
    session: AsyncSession,
    current_user: dict,
    project: Project,
    payload: dict[str, object],
) -> None:
    """Persist an audit row for one explicit skill-policy update."""
    actor_role = current_user.get("role") or ("admin" if current_user.get("is_admin") else "pm")
    actor_user_id = current_user.get("user_id", "")
    project_row = _as_project_row(project)
    session.add(
        AgentChange(
            project_id=project_row.id,
            agent_id=_PROJECT_SKILLS_AUDIT_AGENT_ID,
            change_type="skill_update",
            description=f"Updated skill install grants for project {project_row.id!r}.",
            diff_content=json.dumps(
                {
                    "event_type": "skill_policy_update",
                    "project_id": project_row.id,
                    "project_name": project_row.name,
                    "install_grants": payload,
                    "actor_role": actor_role,
                    "actor_user_id": actor_user_id,
                },
                ensure_ascii=False,
                sort_keys=True,
            )[:2000],
            triggered_by=actor_role,
            approved_by=actor_user_id or None,
            status="approved",
        )
    )


def _write_operational_action_settings_audit_event(
    *,
    session: AsyncSession,
    current_user: dict,
    project: Project,
    payload: dict[str, object],
) -> None:
    """Persist an audit row for one operational action settings update."""
    actor_role = current_user.get("role") or ("admin" if current_user.get("is_admin") else "pm")
    actor_user_id = current_user.get("user_id", "")
    project_row = _as_project_row(project)
    session.add(
        AgentChange(
            project_id=project_row.id,
            agent_id="gateway:operational-action-settings",
            change_type="config_update",
            description=f"Updated operational action settings for project {project_row.id!r}.",
            diff_content=json.dumps(
                {
                    "event_type": "operational_action_settings_update",
                    "project_id": project_row.id,
                    "project_name": project_row.name,
                    "operational_actions": payload,
                    "actor_role": actor_role,
                    "actor_user_id": actor_user_id,
                    "connector_mode": payload.get("connector_mode"),
                    "external_writeback_enabled": payload.get("external_writeback_enabled") is True,
                },
                ensure_ascii=False,
                sort_keys=True,
            )[:2000],
            triggered_by=actor_role,
            approved_by=actor_user_id or None,
            status="approved",
        )
    )


def _read_installed_skill_mutation_context(
    *,
    project_id: str,
    workspace: Path,
    target: _SkillMutationTarget,
    skill_name: str,
    group_id: str | None = None,
) -> _InstalledSkillMutationContext | None:
    """Return one installed assignment plus extension-management provenance."""
    project_root = workspace / project_id
    backfill_service = InstalledSkillBackfillService(project_root)
    if target.role == "keeper":
        backfill_service.backfill_keeper_assignments()
        config = load_project_config(project_id, workspace=workspace)
        raw_entries = config.get("keeper", {}).get("installed_skills", [])
    else:
        effective_group_id = target.group_id or group_id
        if not effective_group_id:
            return None
        backfill_service.backfill_scout_assignments(
            group_id=effective_group_id,
            target_agent_id=target.agent_id,
        )
        config = load_group_config(project_id, effective_group_id, workspace=workspace)
        raw_entries = config.get("installed_skills", [])

    if not isinstance(raw_entries, list):
        return None

    serialized_items = _serialize_installed_skill_assignments(
        raw_entries,
        project_root=project_root,
    )
    for raw_entry, assignment in zip(raw_entries, serialized_items, strict=False):
        if assignment.name != skill_name:
            continue
        managed_extension_ids = _extract_managed_extension_ids(raw_entry)
        return _InstalledSkillMutationContext(
            assignment=assignment,
            managed_extension_ids=managed_extension_ids,
        )
    return None


def _read_installed_skill_assignment(
    *,
    project_id: str,
    workspace: Path,
    target: _SkillMutationTarget,
    skill_name: str,
    group_id: str | None = None,
) -> InstalledSkillAssignmentInfo | None:
    """Return the normalized installed assignment for one target agent."""
    context = _read_installed_skill_mutation_context(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=skill_name,
        group_id=group_id,
    )
    return context.assignment if context is not None else None


def _extract_managed_extension_ids(raw_entry: object) -> tuple[str, ...]:
    if not isinstance(raw_entry, dict):
        return ()
    raw_extensions = raw_entry.get("managed_by_extensions")
    if not isinstance(raw_extensions, list):
        return ()
    return tuple(
        item
        for item in raw_extensions
        if isinstance(item, str) and item
    )


def _require_editable_materialized_skill_assignment(
    *,
    project_id: str,
    workspace: Path,
    target: _SkillMutationTarget,
    skill_name: str,
) -> InstalledSkillAssignmentInfo:
    """Return one installed assignment only when its local copy is editable."""
    context = _read_installed_skill_mutation_context(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=skill_name,
        group_id=target.group_id,
    )
    assignment = context.assignment if context is not None else None
    if assignment is None:
        raise HTTPException(
            status_code=404,
            detail=f"Installed skill '{skill_name}' was not found on target agent {target.agent_id}.",
        )
    if not assignment.local_path:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Installed skill '{skill_name}' on target agent {target.agent_id} "
                "does not have a materialized local copy."
            ),
        )
    if assignment.local_state == "missing":
        raise HTTPException(
            status_code=409,
            detail=(
                f"Installed skill '{skill_name}' on target agent {target.agent_id} "
                "is missing its materialized local copy. Reinstall it before editing."
            ),
        )
    return assignment


async def _resolve_skill_mutation_target(
    *,
    session: AsyncSession,
    project_id: str,
    target_agent_id: str | None,
    legacy_target_agent_role: Literal["keeper", "scout"] | None,
    legacy_group_id: str | None,
) -> _SkillMutationTarget:
    """Return the canonical target agent context for one skill mutation request."""
    if target_agent_id:
        agent = await _get_agent_for_project(session, project_id=project_id, agent_id=target_agent_id)
        agent_row = _as_agent_row(agent)
        if agent_row.role == "keeper":
            return _SkillMutationTarget(agent_id=agent_row.id, role="keeper")
        if agent_row.role != "scout":
            raise HTTPException(status_code=400, detail="Skill installs are only supported for Keeper and Scout.")
        return _SkillMutationTarget(
            agent_id=agent_row.id,
            role="scout",
            group_id=agent_row.group_id,
        )

    if legacy_target_agent_role == "keeper":
        return _SkillMutationTarget(agent_id=f"keeper:{project_id}", role="keeper")
    if legacy_target_agent_role == "scout" and legacy_group_id:
        result = await session.execute(
            select(Agent).where(
                Agent.project_id == project_id,
                Agent.role == "scout",
                Agent.group_id == legacy_group_id,
                Agent.deleted_at.is_(None),
            )
        )
        agent = result.scalars().first()
        if agent is None:
            return _SkillMutationTarget(
                agent_id=f"scout:{project_id}:{legacy_group_id}",
                role="scout",
                group_id=legacy_group_id,
            )
        agent_row = _as_agent_row(agent)
        fallback_agent_id = f"scout:{project_id}:{legacy_group_id}"
        return _SkillMutationTarget(
            agent_id=agent_row.id if isinstance(agent_row.id, str) and agent_row.id else fallback_agent_id,
            role="scout",
            group_id=legacy_group_id,
        )
    raise HTTPException(status_code=400, detail="A target agent is required for skill assignment changes.")


def _write_project_skill_assignment_audit_event(
    *,
    session: AsyncSession,
    current_user: dict,
    project: Project,
    action: _ProjectSkillMutationAction,
    target_agent_id: str,
    target_agent_role: Literal["keeper", "scout"],
    group_id: str | None,
    skill_name: str,
    template_name: str | None,
    requested_version: str | None,
    version: str | None,
    source: Literal["builtin", "project-local"] | None,
    local_path: str | None = None,
    local_state: Literal["clean", "dirty", "missing"] | None = None,
    previous_version: str | None = None,
    previous_source: Literal["builtin", "project-local"] | None = None,
    install_mode: Literal["catalog", "override"],
    override_reason: str | None,
    outcome: Literal["applied", "rejected"],
    message: str,
) -> None:
    """Persist one skill assignment mutation audit row."""
    actor_role = current_user.get("role") or ("admin" if current_user.get("is_admin") else "pm")
    actor_user_id = current_user.get("user_id", "")
    project_row = _as_project_row(project)
    normalized_target_agent_id = str(target_agent_id)
    action_label = {
        "install": "Installed",
        "upgrade": "Updated",
        "remove": "Removed",
        "edit": "Edited",
    }[action]
    if outcome == "rejected":
        action_label = "Rejected"
    session.add(
        AgentChange(
            project_id=project_row.id,
            agent_id=_PROJECT_SKILLS_AUDIT_AGENT_ID,
            change_type="skill_update",
            description=(f"{action_label} skill {skill_name!r} for {target_agent_role} in project {project_row.id!r}."),
            diff_content=json.dumps(
                {
                    "event_type": f"skill_assignment_{action}",
                    "project_id": project_row.id,
                    "project_name": project_row.name,
                    "target_agent_id": normalized_target_agent_id,
                    "target_agent_role": target_agent_role,
                    "group_id": group_id,
                    "skill_name": skill_name,
                    "template_name": template_name,
                    "requested_version": requested_version,
                    "version": version,
                    "source": source,
                    "local_path": local_path,
                    "local_state": local_state,
                    "previous_version": previous_version,
                    "previous_source": previous_source,
                    "install_mode": install_mode,
                    "override_reason": override_reason,
                    "actor_role": actor_role,
                    "actor_user_id": actor_user_id,
                    "message": message,
                },
                ensure_ascii=False,
                sort_keys=True,
            )[:2000],
            triggered_by=actor_role,
            approved_by=actor_user_id or None,
            status=outcome,
        )
    )


def _require_override_mode_for_direct_admin_mutation(
    *,
    actor_role: Literal["pm", "admin", "system"],
    install_mode: Literal["catalog", "override"],
) -> None:
    if actor_role == "admin" and install_mode != "override":
        raise HTTPException(
            status_code=400,
            detail="Admins may mutate installed skills only through explicit override mode.",
        )


def _is_skill_policy_denial(message: str) -> bool:
    return message.startswith("Policy denied:")


async def _resolve_platform_extension_entitlement_for_user(
    *,
    session: AsyncSession,
    extension_id: str,
    operator_user_id: str,
) -> PlatformExtensionEntitlement | None:
    result = await session.execute(
        select(PlatformExtensionEntitlement).where(
            PlatformExtensionEntitlement.extension_id == extension_id,
            PlatformExtensionEntitlement.operator_user_id == operator_user_id,
        )
    )
    return result.scalars().first()


async def _resolve_platform_extension_governance(
    *,
    session: AsyncSession,
    extension_id: str,
) -> PlatformExtensionGovernance | None:
    result = await session.execute(
        select(PlatformExtensionGovernance).where(
            PlatformExtensionGovernance.extension_id == extension_id,
        )
    )
    return result.scalars().first()


async def _require_pm_extension_edit_right(
    *,
    session: AsyncSession,
    current_user: dict,
    project_id: str,
    skill_name: str,
    target_agent_id: str,
    context: _InstalledSkillMutationContext,
) -> None:
    del project_id
    actor_role = cast(Literal["pm", "admin", "system"], current_user.get("role") or "pm")
    if actor_role != "pm":
        return
    if not context.managed_extension_ids:
        raise HTTPException(
            status_code=403,
            detail=(
                f"PMs may edit installed local copies only for extension-managed assignments. "
                f"Skill '{skill_name}' on target agent {target_agent_id} is not linked to a PM-entitled extension."
            ),
        )

    blocked_extensions: list[str] = []
    operator_user_id = str(current_user.get("user_id") or "")
    for extension_id in context.managed_extension_ids:
        entitlement = await _resolve_platform_extension_entitlement_for_user(
            session=session,
            extension_id=extension_id,
            operator_user_id=operator_user_id,
        )
        if entitlement is None:
            blocked_extensions.append(extension_id)
            continue
        governance = await _resolve_platform_extension_governance(
            session=session,
            extension_id=extension_id,
        )
        if governance is None:
            blocked_extensions.append(extension_id)
            continue
        entitlement_row = cast(_PlatformExtensionEntitlementRow, entitlement)
        rights = normalize_platform_extension_entitlement_rights(
            {
                "can_assign": entitlement_row.can_assign,
                "can_edit_local_copy": entitlement_row.can_edit_local_copy,
                "can_pin_version": entitlement_row.can_pin_version,
                "can_upgrade_version": entitlement_row.can_upgrade_version,
                "can_override_source": entitlement_row.can_override_source,
                "can_promote_shared": entitlement_row.can_promote_shared,
            }
        )
        if not rights.can_edit_local_copy:
            blocked_extensions.append(extension_id)

    if blocked_extensions:
        blocked_list = ", ".join(sorted(dict.fromkeys(blocked_extensions)))
        raise HTTPException(
            status_code=403,
            detail=(
                f"PM edit access is denied for installed skill '{skill_name}' on target agent {target_agent_id}. "
                f"Missing PM extension edit entitlement: {blocked_list}."
            ),
        )


def _reject_pm_direct_skill_mutation(action: str) -> None:
    raise HTTPException(
        status_code=403,
        detail=(
            f"PMs may not use the direct skill {action} compatibility lane. "
            "Use an authorized extension assignment flow instead."
        ),
    )


# ============================================================================
# Helpers
# ============================================================================


def _archived_project_mutation_detail(
    *,
    project_id: str,
    operation: str,
) -> ArchivedProjectLifecycleErrorDetail:
    return ArchivedProjectLifecycleErrorDetail(
        message=(f"Project '{project_id}' is archived and read-only. {operation} is unavailable."),
        project_id=project_id,
    )


def _raise_archived_project_read_only(*, project_id: str, operation: str) -> None:
    raise HTTPException(
        status_code=409,
        detail=_archived_project_mutation_detail(
            project_id=project_id,
            operation=operation,
        ).model_dump(mode="json"),
    )


async def _get_project_for_user(
    project_id: str,
    current_user: dict,
    session: AsyncSession,
    *,
    access_mode: _ProjectAccessMode = "read",
    operation: str = "This action",
) -> Project:
    """Fetch a project and verify the caller has access. Raises 404/403 if not."""
    result = await session.execute(select(Project).where(Project.id == project_id))
    project = result.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    project_row = _as_project_row(project)
    user_role = current_user.get("role") or ("admin" if current_user.get("is_admin") else "pm")
    if user_role != "admin" and project_row.pm_user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")
    if access_mode == "mutate" and project_row.status == "archived":
        _raise_archived_project_read_only(project_id=project_row.id, operation=operation)
    return project


def _minimal_project_config_from_row(project: Project) -> dict[str, object]:
    """Build the smallest config-shaped payload needed by config-backed read APIs."""
    project_row = _as_project_row(project)
    return {
        "project": {
            "id": project_row.id,
            "name": project_row.name,
            "status": project_row.status,
        },
        "pm_user_id": project_row.pm_user_id,
    }


def _load_project_config_or_defaults(
    project_id: str,
    *,
    workspace: Path,
    project: Project,
) -> dict[str, object]:
    """Load config.yaml, falling back to DB-backed defaults for legacy partial projects."""
    try:
        return cast(dict[str, object], load_project_config(project_id, workspace=workspace))
    except NotFoundError:
        logger.info(
            "projects.project_config_missing_using_defaults",
            project_id=project_id,
        )
        return _minimal_project_config_from_row(project)


@dataclass(frozen=True)
class _ProjectPostRunReviewServices:
    """Scoped post-run review services bound to one project request."""

    store: PostRunReviewCandidateStore
    lifecycle: PostRunReviewLifecycleService
    durable_fact_governance: DurableFactCandidateGovernanceService
    installed_skill_governance: InstalledSkillPatchCandidateGovernanceService


async def _refresh_project_post_run_review_lifecycle(
    *,
    project_id: str,
    services: _ProjectPostRunReviewServices,
    expiration_limit: int = 200,
) -> tuple[str, ...]:
    expired_ids = await services.lifecycle.expire_stale_candidates(limit=expiration_limit)
    if expired_ids:
        logger.info(
            "post_run_review.lifecycle.refresh",
            project_id=project_id,
            expired_count=len(expired_ids),
            expired_candidate_ids=expired_ids,
        )
    return expired_ids


def _build_project_post_run_review_services(
    *,
    project_id: str,
    session: AsyncSession,
    workspace: Path | None = None,
) -> _ProjectPostRunReviewServices:
    scope = AgentScope(project_id=project_id, agent_id=f"gateway:post-run-review:{project_id}")

    @asynccontextmanager
    async def _session_factory():
        yield session

    db = ScopedDB(scope, _session_factory)
    store = PostRunReviewCandidateStore(db)
    return _ProjectPostRunReviewServices(
        store=store,
        lifecycle=PostRunReviewLifecycleService(store),
        durable_fact_governance=DurableFactCandidateGovernanceService(
            project_id=project_id,
            session_factory=_session_factory,
            workspace=workspace,
            db=db,
        ),
        installed_skill_governance=InstalledSkillPatchCandidateGovernanceService(
            project_id=project_id,
            session_factory=_session_factory,
            workspace=workspace,
            db=db,
        ),
    )


def _serialize_post_run_review_evidence_ref(ref: RuntimeReviewEvidenceRef) -> PostRunReviewEvidenceRef:
    return PostRunReviewEvidenceRef(
        ref_type=ref.ref_type,
        ref_id=ref.ref_id,
        label=ref.label,
        excerpt=ref.excerpt,
    )


def _serialize_post_run_review_candidate(
    candidate: RuntimePostRunReviewCandidateRecord,
) -> PostRunReviewCandidate:
    detail_payload = None
    if isinstance(candidate.detail_payload, RuntimeDurableFactCandidatePayload):
        detail_payload = DurableFactCandidateDetail(
            payload_type="durable_fact",
            suggested_destination=candidate.detail_payload.suggested_destination,
            fact_category=candidate.detail_payload.fact_category,
            promotion_risk=candidate.detail_payload.promotion_risk,
        )
    elif isinstance(candidate.detail_payload, RuntimeInstalledSkillPatchCandidatePayload):
        detail_payload = InstalledSkillPatchCandidateDetail(
            payload_type="installed_skill_patch",
            target_agent_id=candidate.detail_payload.target_agent_id,
            skill_name=candidate.detail_payload.skill_name,
            local_path=candidate.detail_payload.local_path,
            patch_preview=candidate.detail_payload.patch_preview,
        )
    elif isinstance(candidate.detail_payload, RuntimeContinuityNoteCandidatePayload):
        detail_payload = ContinuityNoteCandidateDetail(
            payload_type="continuity_note",
            note_class=candidate.detail_payload.note_class,
        )

    return PostRunReviewCandidate(
        candidate_id=candidate.candidate_id,
        project_id=candidate.project_id,
        agent_id=candidate.agent_id,
        run_id=candidate.run_id,
        trace_id=candidate.trace_id,
        candidate_type=candidate.candidate_type,
        status=candidate.status,
        state_classification=candidate.state_classification,
        summary=candidate.summary,
        rationale=candidate.rationale,
        evidence_refs=[_serialize_post_run_review_evidence_ref(item) for item in candidate.evidence_refs],
        target_surface=candidate.target_surface,
        confidence=candidate.confidence,
        source_message_count=candidate.source_message_count,
        source_tool_result_count=candidate.source_tool_result_count,
        review_count=candidate.review_count,
        last_reviewed_at=candidate.last_reviewed_at,
        expires_at=candidate.expires_at,
        expired_at=candidate.expired_at,
        detail_payload=detail_payload,
        detail_payload_ref=candidate.detail_payload_ref,
        created_at=candidate.created_at,
    )


def _serialize_post_run_review_queue_summary(
    summary: RuntimePostRunReviewQueueSummary,
) -> PostRunReviewQueueSummary:
    return PostRunReviewQueueSummary(
        generated_at=summary.generated_at,
        total_pending=summary.total_pending,
        total_stale=summary.total_stale,
        total_expired=summary.total_expired,
        type_stats=[
            PostRunReviewQueueTypeStats(
                candidate_type=item.candidate_type,
                total_count=item.total_count,
                pending_count=item.pending_count,
                reviewed_count=item.reviewed_count,
                promoted_count=item.promoted_count,
                rejected_count=item.rejected_count,
                failed_count=item.failed_count,
                expired_count=item.expired_count,
                stale_count=item.stale_count,
                promotion_rate=item.promotion_rate,
            )
            for item in summary.type_stats
        ],
    )


def _serialize_post_run_review_decision_result(
    *,
    candidate: PostRunReviewCandidate,
    requested_decision: Literal["approve", "reject"],
    result_status: Literal["applied", "approved", "rejected", "failed", "noop", "unavailable"],
    message: str,
    change_id: int | None = None,
    change_status: Literal["pending", "approved", "rejected", "applied", "failed", "noop"] | None = None,
    affected_paths: list[str] | None = None,
    commit_hash: str | None = None,
) -> PostRunReviewDecisionResult:
    return PostRunReviewDecisionResult(
        candidate_id=candidate.candidate_id,
        candidate_type=candidate.candidate_type,
        requested_decision=requested_decision,
        result_status=result_status,
        message=message,
        reviewed_candidate=candidate,
        change_id=None if change_id is None else str(change_id),
        change_status=change_status,
        affected_paths=list(affected_paths or ()),
        commit_hash=commit_hash,
    )


def _serialize_change_decision_result(
    *,
    change: ChangeRecord,
    requested_decision: Literal["approve", "reject"],
    result_status: Literal["applied", "rejected", "failed", "noop"],
    message: str,
    affected_paths: list[str] | None = None,
    commit_hash: str | None = None,
) -> ChangeDecisionResult:
    return ChangeDecisionResult(
        change_id=change.change_id,
        requested_decision=requested_decision,
        result_status=result_status,
        message=message,
        reviewed_change=change,
        affected_paths=list(affected_paths or ()),
        commit_hash=commit_hash,
    )


async def _get_channel_for_project(channel_id: str, project_id: str, session: AsyncSession) -> ProjectChannel:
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
    project: Project | None = None,
) -> EffectiveAgentAISettings:
    platform_settings = await get_platform_ai_settings(session)
    project_config = (
        _load_project_config_or_defaults(
            project_id,
            workspace=workspace,
            project=project,
        )
        if project is not None
        else load_project_config(project_id, workspace=workspace)
    )
    project_settings = project_ai_settings_from_config(
        project_config,
        platform_settings=platform_settings,
    )
    agent_row = _as_agent_row(agent)

    group_id: str | None = None
    group_profile: str | None = None
    if agent_row.role == "scout" and agent_row.group_id:
        group_config = load_group_config(project_id, agent_row.group_id, workspace=workspace)
        group_id = agent_row.group_id
        group_profile = get_group_scout_profile(
            group_config,
            platform_settings=platform_settings,
            project_settings=project_settings,
        )

    agent_override_profile = await get_agent_ai_override_profile(session, agent_row.id)
    return resolve_effective_agent_ai_settings(
        project_id=project_id,
        agent_id=agent_row.id,
        role=cast(Literal["queen", "keeper", "scout", "worker"], agent_row.role),
        platform_settings=platform_settings,
        project_settings=project_settings,
        group_id=group_id,
        group_profile=group_profile,
        agent_override_profile=agent_override_profile,
    )


async def _get_agent_ai_override_profiles_for_project(
    session: AsyncSession,
    project_id: str,
) -> dict[str, str]:
    result = await session.execute(
        select(AgentAIOverride).where(AgentAIOverride.project_id == project_id)
    )
    profiles: dict[str, str] = {}
    for row in result.scalars().all():
        agent_id = getattr(row, "agent_id", None)
        profile = getattr(row, "profile", None)
        if isinstance(agent_id, str) and isinstance(profile, str):
            profiles[agent_id] = profile
    return profiles


def _resolve_project_agent_ai_settings_from_context(
    *,
    project_id: str,
    agent: Agent,
    workspace: Path,
    platform_settings: PlatformAISettings,
    project_settings: ProjectAISettings,
    agent_override_profiles: Mapping[str, str],
) -> EffectiveAgentAISettings:
    agent_row = _as_agent_row(agent)

    group_id: str | None = None
    group_profile: str | None = None
    if agent_row.role == "scout" and agent_row.group_id:
        group_config = load_group_config(project_id, agent_row.group_id, workspace=workspace)
        group_id = agent_row.group_id
        group_profile = get_group_scout_profile(
            group_config,
            platform_settings=platform_settings,
            project_settings=project_settings,
        )

    return resolve_effective_agent_ai_settings(
        project_id=project_id,
        agent_id=agent_row.id,
        role=cast(Literal["queen", "keeper", "scout", "worker"], agent_row.role),
        platform_settings=platform_settings,
        project_settings=project_settings,
        group_id=group_id,
        group_profile=group_profile,
        agent_override_profile=agent_override_profiles.get(agent_row.id),
    )


def _build_effective_ai_settings_group(
    item: EffectiveAgentAISettings,
    count: int,
) -> EffectiveAISettingsGroup:
    return EffectiveAISettingsGroup(
        role=item.role,
        effective_profile=item.effective_profile,
        effective_source=item.effective_source,
        llm_config=item.llm_config,
        source_chain=item.source_chain,
        count=count,
    )


def _effective_ai_settings_group_key(
    item: EffectiveAgentAISettings,
) -> tuple[str, str, str, str, str | None, str | None, int, float]:
    return (
        item.role,
        item.effective_profile,
        item.effective_source,
        item.llm_config.model,
        item.llm_config.provider,
        item.llm_config.fallback_model,
        item.llm_config.max_tokens,
        item.llm_config.temperature,
    )


def _dev_task_create_from_work_run(request: WorkRunCreateRequest) -> DevTaskCreateRequest:
    return DevTaskCreateRequest(
        project_id=request.project_id,
        requested_by=request.requested_by,
        requested_via_agent_id=request.requested_via_agent_id,
        backend=request.backend,
        task_type=request.run_kind,
        network_mode=request.network_mode,
        recipe_id=request.recipe_id,
        execution_profile_id=request.execution_profile_id,
        target_paths=list(request.target_paths),
        prompt=request.prompt,
        acceptance_criteria=list(request.acceptance_criteria),
        execution_intent=_json_map(request.execution_intent),
        workspace_path=request.workspace_path,
        workspace_archive_b64=request.workspace_archive_b64,
    )


def _work_run_review_to_dev_task_approval(
    request: WorkRunReviewRequest,
    *,
    reviewed_by: str,
) -> DevTaskApprovalRequest:
    return DevTaskApprovalRequest(
        approved=request.action in {"accept", "publish", "apply_patch"},
        approved_by=reviewed_by,
        comment=request.comment,
    )


def _artifact_manifest_from_dev_task(task: DevTaskInfo) -> JsonMap:
    manifest: JsonMap = {}
    if task.patch_manifest:
        manifest["patch"] = task.patch_manifest
    if task.test_summary:
        manifest["test_summary"] = task.test_summary
    if task.result_summary:
        manifest["summary"] = task.result_summary
    if task.target_paths:
        manifest["target_paths"] = list(task.target_paths)
    return manifest


def _review_status_from_dev_task(task: DevTaskInfo) -> str:
    if task.status == "awaiting_approval":
        return "awaiting_review"
    if task.status in {"applied", "approved"}:
        return "accepted"
    if task.status == "rejected":
        return "rejected"
    if task.status in {"completed", "failed", "cancelled", "stale"}:
        return task.status
    return "not_ready"


def _work_run_from_dev_task(task: DevTaskInfo) -> WorkRunInfo:
    return WorkRunInfo(
        work_run_id=task.id,
        project_id=task.project_id,
        requested_by=task.requested_by,
        requested_via_agent_id=task.requested_via_agent_id,
        backend=task.backend,
        run_kind=task.task_type,
        status=task.status,
        review_status=_review_status_from_dev_task(task),
        network_mode=task.network_mode,
        recipe_id=task.recipe_id,
        execution_profile_id=task.execution_profile_id,
        workspace_path=task.workspace_path,
        target_paths=list(task.target_paths),
        prompt=task.prompt,
        acceptance_criteria=list(task.acceptance_criteria),
        execution_intent=_json_map(getattr(task, "execution_intent", {}) or {}),
        result_summary=task.result_summary,
        artifact_manifest=_artifact_manifest_from_dev_task(task),
        created_at=task.created_at,
        started_at=task.started_at,
        finished_at=task.finished_at,
        latest_event=task.latest_event,
        runtime=task.runtime,
    )


def _work_run_artifact_from_dev_task(artifact: DevTaskArtifactInfo) -> WorkRunArtifactInfo:
    return WorkRunArtifactInfo(
        artifact_id=artifact.artifact_id,
        artifact_kind=artifact.kind,
        path=artifact.path,
        size_bytes=artifact.size_bytes,
        summary=artifact.summary,
        metadata=artifact.metadata,
    )


def _work_run_artifact_content_from_dev_task(content: DevTaskArtifactContent) -> WorkRunArtifactContent:
    return WorkRunArtifactContent(
        artifact_id=content.artifact_id,
        artifact_kind=content.kind,
        encoding=content.encoding,
        content=content.content,
        size_bytes=content.size_bytes,
        metadata=content.metadata,
    )


@router.post("/{project_id}/dev-tasks", response_model=DevTaskInfo, status_code=201)
async def create_project_dev_task(
    project_id: str,
    request: DevTaskCreateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DevTaskInfo:
    """Create one sandbox dev task through the authenticated Gateway facade."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Dev-task creation",
    )
    if request.project_id != project_id:
        raise HTTPException(status_code=403, detail="Project scope mismatch")
    response = await _sandbox_request(
        "POST",
        "/dev-tasks",
        project_id=project_id,
        json_body=request.model_dump(mode="json"),
    )
    return DevTaskInfo.model_validate(response.json())


@router.get("/{project_id}/dev-tasks", response_model=list[DevTaskInfo])
async def list_project_dev_tasks(
    project_id: str,
    limit: int = 25,
    status: str | None = None,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[DevTaskInfo]:
    """List recent sandbox dev tasks through the authenticated Gateway facade."""
    await _get_project_for_user(project_id, current_user, session)
    response = await _sandbox_request(
        "GET",
        "/dev-tasks",
        project_id=project_id,
        params={"limit": limit, "status": status},
    )
    return [DevTaskInfo.model_validate(item) for item in response.json()]


@router.get("/{project_id}/dev-tasks/{task_id}", response_model=DevTaskInfo)
async def get_project_dev_task(
    project_id: str,
    task_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DevTaskInfo:
    """Fetch one sandbox dev task through the authenticated Gateway facade."""
    await _get_project_for_user(project_id, current_user, session)
    response = await _sandbox_request(
        "GET",
        f"/dev-tasks/{task_id}",
        project_id=project_id,
    )
    return DevTaskInfo.model_validate(response.json())


@router.get("/{project_id}/dev-tasks/{task_id}/artifacts", response_model=list[DevTaskArtifactInfo])
async def list_project_dev_task_artifacts(
    project_id: str,
    task_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[DevTaskArtifactInfo]:
    """List sandbox task artifacts through the authenticated Gateway facade."""
    await _get_project_for_user(project_id, current_user, session)
    response = await _sandbox_request(
        "GET",
        f"/dev-tasks/{task_id}/artifacts",
        project_id=project_id,
    )
    return [DevTaskArtifactInfo.model_validate(item) for item in response.json()]


@router.get("/{project_id}/dev-tasks/{task_id}/artifacts/content", response_model=DevTaskArtifactContent)
async def read_project_dev_task_artifact(
    project_id: str,
    task_id: str,
    artifact_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DevTaskArtifactContent:
    """Read one sandbox task artifact through the authenticated Gateway facade."""
    await _get_project_for_user(project_id, current_user, session)
    response = await _sandbox_request(
        "GET",
        f"/dev-tasks/{task_id}/artifacts/content",
        project_id=project_id,
        params={"artifact_id": artifact_id},
    )
    return DevTaskArtifactContent.model_validate(response.json())


@router.get("/{project_id}/dev-tasks/{task_id}/runtime-events", response_model=DevTaskRuntimeEventPage)
async def list_project_dev_task_runtime_events(
    project_id: str,
    task_id: str,
    after: int = 0,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DevTaskRuntimeEventPage:
    """List sandbox runtime events through the authenticated Gateway facade."""
    await _get_project_for_user(project_id, current_user, session)
    response = await _sandbox_request(
        "GET",
        f"/dev-tasks/{task_id}/runtime-events",
        project_id=project_id,
        params={"after": after},
    )
    return DevTaskRuntimeEventPage.model_validate(response.json())


@router.post("/{project_id}/dev-tasks/{task_id}/approval", response_model=DevTaskInfo)
async def approve_project_dev_task(
    project_id: str,
    task_id: str,
    request: DevTaskApprovalRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DevTaskInfo:
    """Approve or reject one sandbox task patch through the authenticated Gateway facade."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Dev-task review decisions",
    )
    approval_request = request.model_copy(update={"approved_by": str(current_user["user_id"])})
    response = await _sandbox_request(
        "POST",
        f"/dev-tasks/{task_id}/approval",
        project_id=project_id,
        json_body=approval_request.model_dump(mode="json"),
    )
    return DevTaskInfo.model_validate(response.json())


@router.post("/{project_id}/dev-tasks/{task_id}/cancel", response_model=DevTaskInfo)
async def cancel_project_dev_task(
    project_id: str,
    task_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DevTaskInfo:
    """Cancel one queued or running sandbox task through the authenticated Gateway facade."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Dev-task cancellation",
    )
    response = await _sandbox_request(
        "POST",
        f"/dev-tasks/{task_id}/cancel",
        project_id=project_id,
    )
    return DevTaskInfo.model_validate(response.json())


@router.post("/{project_id}/dev-tasks/{task_id}/requeue", response_model=DevTaskInfo, status_code=201)
async def requeue_project_dev_task(
    project_id: str,
    task_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DevTaskInfo:
    """Requeue one stale or failed sandbox task through the authenticated Gateway facade."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Dev-task requeue",
    )
    response = await _sandbox_request(
        "POST",
        f"/dev-tasks/{task_id}/requeue",
        project_id=project_id,
    )
    return DevTaskInfo.model_validate(response.json())


@router.post("/{project_id}/dev-tasks/{task_id}/resume", response_model=DevTaskInfo)
async def resume_project_dev_task(
    project_id: str,
    task_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DevTaskInfo:
    """Resume one stale or failed sandbox task through the authenticated Gateway facade."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Dev-task resume",
    )
    response = await _sandbox_request(
        "POST",
        f"/dev-tasks/{task_id}/resume",
        project_id=project_id,
    )
    return DevTaskInfo.model_validate(response.json())


@router.post("/{project_id}/work-runs", response_model=WorkRunInfo, status_code=201)
async def create_project_work_run(
    project_id: str,
    request: WorkRunCreateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkRunInfo:
    """Create one sandbox-backed Work Run through the authenticated Gateway facade."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Work Run creation",
    )
    if request.project_id != project_id:
        raise HTTPException(status_code=403, detail="Project scope mismatch")
    dev_task_request = _dev_task_create_from_work_run(request)
    response = await _sandbox_request(
        "POST",
        "/dev-tasks",
        project_id=project_id,
        json_body=dev_task_request.model_dump(mode="json"),
    )
    return _work_run_from_dev_task(DevTaskInfo.model_validate(response.json()))


@router.get("/{project_id}/work-runs", response_model=list[WorkRunInfo])
async def list_project_work_runs(
    project_id: str,
    limit: int = 25,
    status: str | None = None,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[WorkRunInfo]:
    """List recent sandbox-backed Work Runs through the authenticated Gateway facade."""
    await _get_project_for_user(project_id, current_user, session)
    response = await _sandbox_request(
        "GET",
        "/dev-tasks",
        project_id=project_id,
        params={"limit": limit, "status": status},
    )
    return [_work_run_from_dev_task(DevTaskInfo.model_validate(item)) for item in response.json()]


@router.get("/{project_id}/work-runs/{work_run_id}", response_model=WorkRunInfo)
async def get_project_work_run(
    project_id: str,
    work_run_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkRunInfo:
    """Fetch one sandbox-backed Work Run through the authenticated Gateway facade."""
    await _get_project_for_user(project_id, current_user, session)
    response = await _sandbox_request(
        "GET",
        f"/dev-tasks/{work_run_id}",
        project_id=project_id,
    )
    return _work_run_from_dev_task(DevTaskInfo.model_validate(response.json()))


@router.get("/{project_id}/work-runs/{work_run_id}/artifacts", response_model=list[WorkRunArtifactInfo])
async def list_project_work_run_artifacts(
    project_id: str,
    work_run_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[WorkRunArtifactInfo]:
    """List Work Run artifacts through the authenticated Gateway facade."""
    await _get_project_for_user(project_id, current_user, session)
    response = await _sandbox_request(
        "GET",
        f"/dev-tasks/{work_run_id}/artifacts",
        project_id=project_id,
    )
    return [_work_run_artifact_from_dev_task(DevTaskArtifactInfo.model_validate(item)) for item in response.json()]


@router.get("/{project_id}/work-runs/{work_run_id}/artifacts/content", response_model=WorkRunArtifactContent)
async def read_project_work_run_artifact(
    project_id: str,
    work_run_id: str,
    artifact_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkRunArtifactContent:
    """Read one Work Run artifact through the authenticated Gateway facade."""
    await _get_project_for_user(project_id, current_user, session)
    response = await _sandbox_request(
        "GET",
        f"/dev-tasks/{work_run_id}/artifacts/content",
        project_id=project_id,
        params={"artifact_id": artifact_id},
    )
    return _work_run_artifact_content_from_dev_task(DevTaskArtifactContent.model_validate(response.json()))


@router.get("/{project_id}/work-runs/{work_run_id}/runtime-events", response_model=WorkRunRuntimeEventPage)
async def list_project_work_run_runtime_events(
    project_id: str,
    work_run_id: str,
    after: int = 0,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkRunRuntimeEventPage:
    """List sandbox runtime events through the Work Run facade."""
    await _get_project_for_user(project_id, current_user, session)
    response = await _sandbox_request(
        "GET",
        f"/dev-tasks/{work_run_id}/runtime-events",
        project_id=project_id,
        params={"after": after},
    )
    page = DevTaskRuntimeEventPage.model_validate(response.json())
    return WorkRunRuntimeEventPage(items=page.items, next_after=page.next_after)


@router.post("/{project_id}/work-runs/{work_run_id}/cancel", response_model=WorkRunInfo)
async def cancel_project_work_run(
    project_id: str,
    work_run_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkRunInfo:
    """Cancel one queued or running Work Run through the sandbox facade."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Work Run cancellation",
    )
    response = await _sandbox_request(
        "POST",
        f"/dev-tasks/{work_run_id}/cancel",
        project_id=project_id,
    )
    return _work_run_from_dev_task(DevTaskInfo.model_validate(response.json()))


@router.post("/{project_id}/work-runs/{work_run_id}/requeue", response_model=WorkRunInfo, status_code=201)
async def requeue_project_work_run(
    project_id: str,
    work_run_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkRunInfo:
    """Requeue one stale or failed Work Run through the sandbox facade."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Work Run requeue",
    )
    response = await _sandbox_request(
        "POST",
        f"/dev-tasks/{work_run_id}/requeue",
        project_id=project_id,
    )
    return _work_run_from_dev_task(DevTaskInfo.model_validate(response.json()))


@router.post("/{project_id}/work-runs/{work_run_id}/resume", response_model=WorkRunInfo)
async def resume_project_work_run(
    project_id: str,
    work_run_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkRunInfo:
    """Resume one stale or failed Work Run in place through the sandbox facade."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Work Run resume",
    )
    response = await _sandbox_request(
        "POST",
        f"/dev-tasks/{work_run_id}/resume",
        project_id=project_id,
    )
    return _work_run_from_dev_task(DevTaskInfo.model_validate(response.json()))


@router.post("/{project_id}/work-runs/{work_run_id}/review", response_model=WorkRunInfo)
async def review_project_work_run(
    project_id: str,
    work_run_id: str,
    request: WorkRunReviewRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkRunInfo:
    """Accept, reject, or request changes for one Work Run through the sandbox review facade."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Work Run review decisions",
    )
    approval_request = _work_run_review_to_dev_task_approval(
        request,
        reviewed_by=str(current_user["user_id"]),
    )
    response = await _sandbox_request(
        "POST",
        f"/dev-tasks/{work_run_id}/approval",
        project_id=project_id,
        json_body=approval_request.model_dump(mode="json"),
    )
    return _work_run_from_dev_task(DevTaskInfo.model_validate(response.json()))


@router.get("/{project_id}/ai-settings", response_model=ProjectAISettingsResponse)
async def get_project_ai_settings(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Return the canonical project AI settings plus platform profile options."""
    project = await _get_project_for_user(project_id, current_user, session)

    try:
        project_config = _load_project_config_or_defaults(
            project_id,
            workspace=workspace,
            project=project,
        )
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

    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project AI settings updates",
    )

    try:
        platform_settings = await get_platform_ai_settings(session)
        validated_settings = validate_project_ai_settings(request, platform_settings)
        project_config = _load_project_config_or_defaults(
            project_id,
            workspace=workspace,
            project=project,
        )
        updated_config = apply_project_ai_settings_to_config(project_config, validated_settings)
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    config_path = workspace / project_id / "config.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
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
    "/{project_id}/agents/ai-settings/effective-summary",
    response_model=ProjectEffectiveAISettingsSummary,
)
async def get_project_effective_ai_settings_summary(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Return a grouped effective AI settings preview for a project."""
    project = await _get_project_for_user(project_id, current_user, session)

    try:
        platform_settings = await get_platform_ai_settings(session)
        project_config = _load_project_config_or_defaults(
            project_id,
            workspace=workspace,
            project=project,
        )
        project_settings = project_ai_settings_from_config(
            project_config,
            platform_settings=platform_settings,
        )
        overrides = await _get_agent_ai_override_profiles_for_project(session, project_id)
        result = await session.execute(
            select(Agent)
            .where(
                Agent.project_id == project_id,
                Agent.deleted_at.is_(None),
            )
            .order_by(Agent.role, Agent.id)
        )

        keeper: EffectiveAgentAISettings | None = None
        scout_items: list[EffectiveAgentAISettings] = []
        for agent in result.scalars().all():
            agent_row = _as_agent_row(agent)
            if agent_row.role not in {"keeper", "scout"}:
                continue
            resolved = _resolve_project_agent_ai_settings_from_context(
                project_id=project_id,
                agent=agent,
                workspace=workspace,
                platform_settings=platform_settings,
                project_settings=project_settings,
                agent_override_profiles=overrides,
            )
            if agent_row.role == "keeper" and keeper is None:
                keeper = resolved
            elif agent_row.role == "scout":
                scout_items.append(resolved)

        grouped: dict[
            tuple[str, str, str, str, str | None, str | None, int, float],
            tuple[EffectiveAgentAISettings, int],
        ] = {}
        for item in scout_items:
            key = _effective_ai_settings_group_key(item)
            current = grouped.get(key)
            grouped[key] = (item, 1 if current is None else current[1] + 1)

        exception_sources = {
            "agent_override",
            "group_scout_override",
            "task_explicit_model",
        }
        scout_groups = [
            _build_effective_ai_settings_group(item, count)
            for item, count in grouped.values()
        ]
        scout_groups.sort(key=lambda group: (-group.count, group.effective_source, group.effective_profile))

        return ProjectEffectiveAISettingsSummary(
            project_id=project_id,
            keeper=keeper,
            scout_total=len(scout_items),
            scout_groups=scout_groups,
            scout_exceptions=[
                item
                for item in scout_items
                if item.effective_source in exception_sources
            ],
        )
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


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
    project = await _get_project_for_user(project_id, current_user, session)

    try:
        agent = await _get_agent_for_project(session, project_id=project_id, agent_id=agent_id)
        return await _resolve_project_agent_ai_settings(
            session,
            project_id=project_id,
            agent=agent,
            workspace=workspace,
            project=project,
        )
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{project_id}/sessions", response_model=list[ConversationSessionListItem])
async def list_project_sessions(
    project_id: str,
    agent_id: str | None = None,
    source: str | None = None,
    limit: int = 50,
    offset: int = 0,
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
        offset=offset,
    )
    return [
        ConversationSessionListItem(
            session_id=session_row.id,
            project_id=session_row.project_id,
            agent_id=session_row.agent_id,
            agent_role=session_row.agent_role,
            source=_serialize_conversation_source(session_row.source),
            counterparty_id=session_row.counterparty_id,
            counterparty_name=session_row.counterparty_name,
            group_id=session_row.group_id,
            status=session_row.status,
            message_count=session_row.message_count,
            started_at=session_row.started_at,
            last_message_at=session_row.last_message_at,
            last_trace_id=session_row.last_trace_id or None,
        )
        for session_row in (_as_conversation_session_row(row) for row in rows)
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


@router.get("/{project_id}/sessions/{session_id}/messages", response_model=ConversationMessagePage)
async def get_project_session_messages(
    project_id: str,
    session_id: str,
    before_message_id: str | None = None,
    limit: int = Query(default=40, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return a bounded transcript slice for incremental Local Chat history loading."""
    await _get_project_for_user(project_id, current_user, session)
    conversation = await get_conversation_session(session, project_id=project_id, session_id=session_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Session not found")

    if before_message_id is not None:
        anchor = await get_conversation_message(
            session,
            project_id=project_id,
            session_id=session_id,
            message_id=before_message_id,
        )
        if anchor is None:
            raise HTTPException(status_code=404, detail="Message not found")

    page = await list_conversation_message_page(
        session,
        project_id=project_id,
        session_id=session_id,
        limit=limit,
        before_message_id=before_message_id,
    )
    return ConversationMessagePage(
        session_id=session_id,
        project_id=project_id,
        messages=await _build_conversation_message_items(session, project_id=project_id, messages=page.messages),
        has_more_before=page.has_more_before,
    )


@router.get("/{project_id}/runs", response_model=AgentRunPage)
async def list_project_runs(
    project_id: str,
    agent_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Return persisted runtime invocations for a project."""
    await _get_project_for_user(project_id, current_user, session)
    filters = [AgentRun.project_id == project_id]
    if agent_id:
        filters.append(AgentRun.agent_id == agent_id)
    if status:
        filters.append(AgentRun.status == status)
    total_result = await session.execute(select(func.count()).select_from(AgentRun).where(*filters))
    total_count = int(total_result.scalar() or 0)
    rows = await list_agent_runs(
        session,
        project_id=project_id,
        agent_id=agent_id,
        status=status,
        limit=limit,
        offset=offset,
    )
    return AgentRunPage(
        items=[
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
        ],
        total_count=total_count,
    )


async def _build_project_run_agent_config(
    *,
    project_id: str,
    agent_id: str,
    role: str,
    session: AsyncSession,
    workspace: Path,
):
    project_config = load_project_config(project_id, workspace=workspace)
    project_root = (workspace / project_id) if workspace is not None else None
    if role == "keeper" and agent_id == f"keeper:{project_id}":
        keeper_ai = await resolve_keeper_ai_settings(
            session,
            project_id=project_id,
            project_config=project_config,
        )
        return build_keeper_config(
            project_id,
            project_config,
            project_root=project_root,
            llm=llm_config_from_effective_settings(keeper_ai),
            profile_name=keeper_ai.effective_profile,
            llm_source=keeper_ai.effective_source,
        )
    if role == "scout" and agent_id.startswith(f"scout:{project_id}:"):
        group_uuid = agent_id.removeprefix(f"scout:{project_id}:")
        result = await session.execute(select(Group).where(Group.project_id == project_id, Group.id == group_uuid))
        group_row = result.scalar_one_or_none()
        if group_row is None:
            raise HTTPException(status_code=404, detail="Run agent group not found")
        group = _as_group_row(group_row)
        group_config = load_group_config(project_id, group.chat_id, workspace=workspace)
        scout_ai = await resolve_scout_ai_settings(
            session,
            project_id=project_id,
            group_id=group.chat_id,
            group_config=group_config,
            group_uuid=group.id,
            project_config=project_config,
        )
        return build_scout_config(
            project_id,
            group.chat_id,
            group_config,
            group_uuid=group.id,
            project_config=project_config,
            project_root=project_root,
            llm=llm_config_from_effective_settings(scout_ai),
            profile_name=scout_ai.effective_profile,
            llm_source=scout_ai.effective_source,
        )
    raise HTTPException(status_code=400, detail="Run agent is not resumable through the project API")


@router.post("/{project_id}/runs/{run_id}/approval-resume", response_model=RuntimeApprovalResumeResponse)
async def resume_project_run_approval(
    project_id: str,
    run_id: str,
    request: RuntimeApprovalResumeRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    pool=Depends(get_pool),
    workspace: Path = Depends(get_workspace),
):
    """Authorize and relay a runtime approval decision through AgentPool."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Runtime approval resume",
    )
    run = await get_agent_run(session, project_id=project_id, run_id=run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if not _is_project_owned_runtime_agent_id(project_id=project_id, agent_id=run.agent_id):
        raise HTTPException(status_code=403, detail="Run agent is outside the project runtime scope")

    status = ToolApprovalStatus(request.status)
    approval_result = ToolApprovalResult(
        tool_use_id=request.tool_use_id,
        approval_request_id=request.approval_request_id,
        status=status,
        model_visible_message=request.model_visible_message or _default_runtime_approval_message(status),
        reason=request.reason,
        audit_metadata={
            **request.audit_metadata,
            "actor_id": str(current_user["user_id"]),
            "surface": "project_run_approval_resume",
        },
    )
    resume_request = RunResumeRequest(
        run_id=run_id,
        approval_request_id=request.approval_request_id,
        tool_use_id=request.tool_use_id,
        approval_result=approval_result,
        actor_id=str(current_user["user_id"]),
    )
    config = await _build_project_run_agent_config(
        project_id=project_id,
        agent_id=run.agent_id,
        role=run.role,
        session=session,
        workspace=workspace,
    )
    try:
        resume_result = await pool.resume_run(
            config=config,
            request=resume_request,
            session_id=request.session_id,
        )
    except RunResumeConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RunStateError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    response_status: Literal["resumed", "already_recorded", "expired"] = (
        "already_recorded"
        if resume_result.status.value == "already_recorded"
        else "expired"
        if resume_result.status.value == "expired"
        else "resumed"
    )
    return RuntimeApprovalResumeResponse(
        run_id=run_id,
        project_id=project_id,
        agent_id=run.agent_id,
        status=response_status,
        reply=resume_result.reply,
        message="Approval decision relayed through AgentPool.",
    )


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
    if run.trace_id and (not span_rows or any(getattr(span, "run_id", run_id) != run.id for span in span_rows)):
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
                sequence_no=event_row.sequence_no,
                category=event_row.category,
                event_type=event_row.event_type,
                payload=_json_map(event_row.payload),
                created_at=event_row.created_at,
            )
            for event_row in (_as_agent_run_event_row(event) for event in events)
        ],
        spans=[
            SpanDetail(
                span_id=span_row.span_id,
                parent_span_id=span_row.parent_span_id,
                operation=span_row.operation,
                status=span_row.status,
                start_time=span_row.start_time,
                duration_ms=span_row.duration_ms,
                attributes=_flat_map(span_row.attributes),
            )
            for span_row in (_as_execution_span_row(span) for span in span_rows)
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
            execution_context=_serialize_tool_execution_context(artifact.execution_context),
            execution_name=artifact.execution_name,
            artifact_class=artifact.artifact_class,
            summary_text=artifact.summary_text,
            raw_size_chars=artifact.raw_size_chars,
            content_sha256=artifact.content_sha256,
            metadata=_flat_map(artifact.metadata),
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
        execution_context=_serialize_tool_execution_context(artifact.execution_context),
        execution_name=artifact.execution_name,
        artifact_class=artifact.artifact_class,
        summary_text=artifact.summary_text,
        raw_size_chars=artifact.raw_size_chars,
        content_sha256=artifact.content_sha256,
        metadata=_flat_map(artifact.metadata),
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
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Keeper pairing code creation",
    )
    project_row = _as_project_row(project)
    expires_at = datetime.now() + timedelta(minutes=10)
    code = await create_keeper_pairing_code(
        session,
        project_id=project_id,
        username=project_row.pm_user_id or current_user["user_id"],
        created_by=current_user["user_id"],
        expires_at=expires_at,
    )
    await session.commit()
    code_row = _as_keeper_pairing_code_row(code)
    return KeeperPairingCodeInfo(
        code=code_row.code,
        project_id=project_id,
        expires_at=code_row.expires_at,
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
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Keeper session creation",
    )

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
        project_root=(workspace / project_id) if workspace is not None else None,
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
    await session.commit()
    try:
        reply = await _run_keeper_dashboard_turn(
            session=session,
            keeper=keeper,
            conversation=conversation,
            project_id=project_id,
            agent_id=config.agent_id,
            content_text=inbound.text,
            sender_name=inbound.sender_display_name or inbound.sender_id,
        )
    finally:
        await _release_web_local_agent(
            pool,
            agent_id=config.agent_id,
            project_id=project_id,
            context="keeper_web_session_create",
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
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Keeper session messages",
    )
    conversation = await get_conversation_session(session, project_id=project_id, session_id=session_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Session not found")
    conversation_row = _as_conversation_session_row(conversation)
    if conversation_row.agent_role != "keeper":
        raise HTTPException(status_code=400, detail="Only keeper sessions can be continued from the dashboard")
    if conversation_row.source not in {"web", "web_direct"}:
        raise HTTPException(
            status_code=400,
            detail="Only web direct sessions can be continued from the dashboard",
        )
    if conversation_row.status != "active":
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
        project_root=(workspace / project_id) if workspace is not None else None,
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
    try:
        reply = await _run_keeper_dashboard_turn(
            session=session,
            keeper=keeper,
            conversation=conversation,
            project_id=project_id,
            agent_id=config.agent_id,
            content_text=content_text,
            sender_name=current_user["user_id"],
        )
    finally:
        await _release_web_local_agent(
            pool,
            agent_id=config.agent_id,
            project_id=project_id,
            context="keeper_web_session_message",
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

    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Local Chat room creation",
    )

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
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Local Chat room messages",
    )
    room = await _get_local_chat_room(session, project_id=project_id, room_id=room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="Local Chat room not found")
    room_row = _as_group_row(room)

    content_text = request.content_text.strip()
    sender_id = request.sender_id.strip()
    sender_name = request.sender_name.strip()
    if not content_text:
        raise HTTPException(status_code=400, detail="Message content cannot be empty")
    if not sender_id or not sender_name:
        raise HTTPException(status_code=400, detail="Local Chat room messages require sender_id and sender_name")

    scout_agent_id = f"scout:{project_id}:{room_row.id}"

    conversation = await choose_conversation_session(
        session,
        project_id=project_id,
        agent_id=scout_agent_id,
        agent_role="scout",
        source="web_group",
        counterparty_id=None,
        counterparty_name=room_row.name,
        group_id=room_row.id,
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
    await session.commit()

    try:
        project_config = load_project_config(project_id, workspace=workspace)
        group_config = load_group_config(project_id, room_row.chat_id, workspace=workspace)
        scout_ai = await resolve_scout_ai_settings(
            session,
            project_id=project_id,
            group_id=room_row.chat_id,
            group_config=group_config,
            group_uuid=room_row.id,
            project_config=project_config,
        )
        config = build_scout_config(
            project_id,
            room_row.chat_id,
            group_config,
            group_uuid=room_row.id,
            project_config=project_config,
            project_root=(workspace / project_id) if workspace is not None else None,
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
            room_id=room_row.id,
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

    try:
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
    finally:
        await _release_web_local_agent(
            pool,
            agent_id=scout_agent_id,
            project_id=project_id,
            context="local_chat_room_turn",
        )
    return await _build_local_chat_room_detail(
        session,
        room,
        conversation=conversation,
        scout_agent_id=scout_agent_id,
    )


@router.post("/{project_id}/runtime/release-active-agents", response_model=ProjectRuntimeReleaseResult)
async def release_project_runtime_agents(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    pool=Depends(get_pool),
) -> ProjectRuntimeReleaseResult:
    """Release active runtime agents that belong to one project."""
    await _get_project_for_user(project_id, current_user, session)
    active_agents = await pool.list_agents()
    released_agent_ids: list[str] = []
    for item in active_agents:
        agent_id = item.get("agent_id")
        if not isinstance(agent_id, str) or not _is_project_owned_runtime_agent_id(
            project_id=project_id,
            agent_id=agent_id,
        ):
            continue
        await pool.release(agent_id)
        released_agent_ids.append(agent_id)
    remaining_active_agent_ids: list[str] = []
    for item in await pool.list_agents():
        agent_id = item.get("agent_id")
        if not isinstance(agent_id, str) or not _is_project_owned_runtime_agent_id(
            project_id=project_id,
            agent_id=agent_id,
        ):
            continue
        remaining_active_agent_ids.append(agent_id)
    return ProjectRuntimeReleaseResult(
        released_count=len(released_agent_ids),
        released_agent_ids=released_agent_ids,
        remaining_active_count=len(remaining_active_agent_ids),
        remaining_active_agent_ids=remaining_active_agent_ids,
    )


async def _build_conversation_session_detail(
    session: AsyncSession,
    conversation,
) -> ConversationSessionDetail:
    """Return a typed session detail payload for the given conversation row."""
    conversation_row = _as_conversation_session_row(conversation)
    messages = await list_conversation_messages(
        session,
        project_id=conversation_row.project_id,
        session_id=conversation_row.id,
    )
    return ConversationSessionDetail(
        session_id=conversation_row.id,
        project_id=conversation_row.project_id,
        agent_id=conversation_row.agent_id,
        agent_role=conversation_row.agent_role,
        source=_serialize_conversation_source(conversation_row.source),
        counterparty_id=conversation_row.counterparty_id,
        counterparty_name=conversation_row.counterparty_name,
        group_id=conversation_row.group_id,
        status=conversation_row.status,
        message_count=conversation_row.message_count,
        started_at=conversation_row.started_at,
        last_message_at=conversation_row.last_message_at,
        last_trace_id=conversation_row.last_trace_id or None,
        messages=await _build_conversation_message_items(
            session,
            project_id=conversation_row.project_id,
            messages=messages,
        ),
    )


async def _build_conversation_message_items(
    session: AsyncSession,
    *,
    project_id: str,
    messages: Sequence[object],
) -> list[ConversationMessageItem]:
    """Map persisted transcript rows into API items with correlated run ids."""
    trace_to_run_id = await map_run_ids_for_trace_ids(
        session,
        project_id=project_id,
        trace_ids=[
            message.trace_id for message in (_as_conversation_message_row(msg) for msg in messages) if message.trace_id
        ],
    )
    return [
        ConversationMessageItem(
            message_id=message.id,
            session_id=message.session_id,
            project_id=message.project_id,
            agent_id=message.agent_id,
            run_id=trace_to_run_id.get(message.trace_id or ""),
            trace_id=message.trace_id or None,
            role=message.role,
            sender_id=message.sender_id,
            sender_name=message.sender_name,
            content_text=message.content_text,
            content_json=_flat_map(message.content_json),
            message_source_id=message.message_source_id,
            created_at=message.created_at,
        )
        for message in (_as_conversation_message_row(msg) for msg in messages)
    ]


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
    room_row = _as_group_row(room)
    buffered_messenger = _BufferedLocalChatMessenger(expected_group_id=room_row.chat_id)
    send_tool = None
    previous_client = None
    if scout.tools and "send_message" in scout.tools._tools:
        send_tool = scout.tools._tools["send_message"]
        previous_client = getattr(send_tool, "_im_adapter", None)
        send_tool._im_adapter = buffered_messenger

    send_flag_token = send_message_fired.set(False)
    error_reply: str | None = None
    reply = ""
    try:
        reply = await scout.run(content_text, sender=sender_name, session_id=conversation.id)
    except Exception as exc:
        logger.error(
            "projects.local_chat_room_turn_failed",
            project_id=project_id,
            room_id=room_row.id,
            session_id=conversation.id,
            error=str(exc),
        )
        error_reply = "An error occurred while processing this Local Chat room message. Please try again later."
    finally:
        send_message_fired.reset(send_flag_token)
        if send_tool is not None:
            send_tool._im_adapter = previous_client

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
            "querying data, and recording signals. If needed, please contact the Keeper."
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


async def _release_web_local_agent(
    pool,
    *,
    agent_id: str,
    project_id: str,
    context: str,
) -> None:
    """Release one web-local agent after a dashboard turn so rooms do not pin pool slots."""
    try:
        await pool.release(agent_id)
    except Exception as exc:
        logger.warning(
            "projects.web_local_agent_release_failed",
            project_id=project_id,
            agent_id=agent_id,
            context=context,
            error=str(exc),
        )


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
            reply = "I processed your request but couldn't generate a response. Please rephrase or try again."
    except Exception as exc:
        logger.error(
            "projects.keeper_dashboard_turn_failed",
            project_id=project_id,
            session_id=conversation.id,
            error=str(exc),
        )
        reply = f"Keeper encountered an error: {type(exc).__name__}. Please check the server logs or contact the admin."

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
    body = InternalTenantAccessTokenRequestBody.builder().app_id(app_id).app_secret(app_secret).build()
    req = InternalTenantAccessTokenRequest.builder().request_body(body).build()
    resp = cast(_FeishuAuth, client.auth).v3.tenant_access_token.internal(req)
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
    result = await session.execute(select(ProjectChannel).where(ProjectChannel.project_id == project_id))
    channels = result.scalars().all()
    return [
        ChannelInfo(
            channel_id=channel_row.id,
            feishu_app_id=channel_row.feishu_app_id,
            label=channel_row.label,
            is_keeper=channel_row.is_keeper,
        )
        for channel_row in (_as_project_channel_row(ch) for ch in channels)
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

    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Channel creation",
    )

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
    channel_row = _as_project_channel_row(channel)

    ws_manager.start_channel(
        channel_id,
        project_id,
        request.feishu_app_id,
        request.app_secret,
        is_keeper=channel_row.is_keeper,
    )
    logger.info("channel.created", project_id=project_id, channel_id=channel_id, app_id=request.feishu_app_id)
    return ChannelInfo(
        channel_id=channel_id,
        feishu_app_id=request.feishu_app_id,
        label=request.label,
        is_keeper=channel_row.is_keeper,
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

    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Channel updates",
    )
    channel = await _get_channel_for_project(channel_id, project_id, session)
    channel_row = _as_project_channel_row(channel)

    new_app_id = request.feishu_app_id
    app_id_changed = new_app_id is not None and new_app_id != channel_row.feishu_app_id
    if app_id_changed and not request.app_secret:
        raise HTTPException(status_code=422, detail="app_secret is required when changing feishu_app_id")

    if app_id_changed:
        # Check uniqueness of new app_id within the project
        dup = await session.execute(
            select(ProjectChannel).where(
                ProjectChannel.project_id == project_id,
                ProjectChannel.feishu_app_id == new_app_id,
                ProjectChannel.id != channel_id,
            )
        )
        if dup.scalars().first():
            raise HTTPException(status_code=409, detail="Channel with this app_id already exists")
        if new_app_id is None:
            raise HTTPException(status_code=422, detail="feishu_app_id is required when updating the channel app id")
        channel_row.feishu_app_id = new_app_id

    if request.app_secret:
        channel_row.feishu_app_secret_enc = encrypt_secret(request.app_secret, encryption_key)
    if request.label is not None:
        channel_row.label = request.label
    await session.commit()

    # Restart WS if credentials changed (need the plaintext secret)
    if request.app_secret:
        ws_manager.start_channel(
            channel_id,
            project_id,
            channel_row.feishu_app_id,
            request.app_secret,
            is_keeper=channel_row.is_keeper,
        )
    logger.info("channel.updated", project_id=project_id, channel_id=channel_id)
    return ChannelInfo(
        channel_id=channel_id,
        feishu_app_id=channel_row.feishu_app_id,
        label=channel_row.label,
        is_keeper=channel_row.is_keeper,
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
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Channel deletion",
    )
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

    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Keeper channel updates",
    )
    target = await _get_channel_for_project(channel_id, project_id, session)
    target_row = _as_project_channel_row(target)

    # Unset existing keeper channel(s) for this project
    old_keeper_result = await session.execute(
        select(ProjectChannel).where(
            ProjectChannel.project_id == project_id,
            ProjectChannel.is_keeper == True,  # noqa: E712
            ProjectChannel.id != channel_id,
        )
    )
    old_keepers = old_keeper_result.scalars().all()
    for old_row in (_as_project_channel_row(old) for old in old_keepers):
        old_row.is_keeper = False

    target_row.is_keeper = True
    await session.commit()

    # Restart WS for changed channels so routing takes effect immediately
    for old in old_keepers:
        old_row = _as_project_channel_row(old)
        try:
            secret = decrypt_secret(old_row.feishu_app_secret_enc, encryption_key)
            ws_manager.start_channel(old_row.id, project_id, old_row.feishu_app_id, secret, is_keeper=False)
        except Exception as exc:
            logger.warning("set_keeper.restart_old_failed", channel_id=old_row.id, error=str(exc))

    try:
        secret = decrypt_secret(target_row.feishu_app_secret_enc, encryption_key)
        ws_manager.start_channel(channel_id, project_id, target_row.feishu_app_id, secret, is_keeper=True)
    except Exception as exc:
        logger.warning("set_keeper.restart_new_failed", channel_id=channel_id, error=str(exc))

    logger.info("channel.set_keeper", project_id=project_id, channel_id=channel_id)
    return ChannelInfo(
        channel_id=channel_id,
        feishu_app_id=target_row.feishu_app_id,
        label=target_row.label,
        is_keeper=True,
    )


@router.post("/{project_id}/channels/test", response_model=TestChannelResponse)
async def test_channel(
    project_id: str,
    request: TestChannelRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Test Feishu credentials by requesting a tenant access token (does not save)."""
    import asyncio

    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Channel connection tests",
    )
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

    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Scout creation",
    )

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
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Scout deletion",
    )

    group_result = await session.execute(select(Group).where(Group.project_id == project_id, Group.chat_id == chat_id))
    group = group_result.scalars().first()
    if not group:
        raise HTTPException(status_code=404, detail="Scout not found")
    group_row = _as_group_row(group)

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
        _as_agent_row(agent).deleted_at = now
    group_row.deleted_at = now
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

    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Scout updates",
    )

    group_result = await session.execute(select(Group).where(Group.project_id == project_id, Group.chat_id == chat_id))
    group = group_result.scalars().first()
    if not group:
        raise HTTPException(status_code=404, detail="Scout not found")
    group_row = _as_group_row(group)

    effective_chat_id = chat_id  # may be updated below

    # Apply channel change first so the flush below sees the final (chat_id, channel_id) pair.
    # If channel_id were updated after the flush, the constraint check would use the OLD
    # channel and incorrectly conflict when two Scouts share the same chat_id on different bots.
    if request.channel_id:
        await _get_channel_for_project(request.channel_id, project_id, session)
        group_row.channel_id = request.channel_id

    # Handle chat_id change
    if request.chat_id and request.chat_id != chat_id:
        import sqlalchemy.exc as sa_exc

        new_chat_id = request.chat_id

        # Fast-path dup check against the final channel_id (already updated above if provided).
        dup = await session.execute(
            select(Group).where(
                Group.project_id == project_id,
                Group.chat_id == new_chat_id,
                Group.channel_id == group_row.channel_id,
                Group.id != group_row.id,
            )
        )
        if dup.scalars().first():
            raise HTTPException(
                status_code=409,
                detail=f"A Scout with chat_id '{new_chat_id}' already exists for this channel",
            )

        new_config_path = f"projects/{project_id}/groups/{new_chat_id}/config.yaml"
        group_row.chat_id = new_chat_id
        group_row.config_path = new_config_path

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
        group_row.name = request.group_name
    if request.group_type is not None:
        group_row.group_type = request.group_type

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
            config_path.write_text(yaml.dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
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
        agent_id=f"scout:{project_id}:{group_row.id}",
        group_id=effective_chat_id,
        group_name=group_row.name or effective_chat_id,
        group_type=_serialize_group_type(group_row.group_type),
        status="active",
        installed_skills=[],
        channel_id=group_row.channel_id,
        role_description=role_description,
        created_at=group_row.created_at,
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
                span_id=span_row.span_id,
                parent_span_id=span_row.parent_span_id,
                operation=span_row.operation,
                status=span_row.status,
                start_time=span_row.start_time,
                duration_ms=span_row.duration_ms,
                attributes=_flat_map(span_row.attributes),
            )
            for span_row in (_as_execution_span_row(s) for s in spans)
        ],
    )


# ============================================================================
# Project-local skill evolution — /api/projects/{project_id}/skills/drafts/{skill_name}
# ============================================================================


@router.get("/{project_id}/skills/catalog", response_model=ProjectSkillCatalogResponse)
async def list_project_skill_catalog(
    project_id: str,
    target_agent_role: Literal["keeper", "scout"] = "scout",
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Return the compatibility skill catalog for the session actor and target agent role."""
    from hive.skills.registry import SkillRegistry

    await _get_project_for_user(project_id, current_user, session)
    actor_role = cast(Literal["pm", "admin", "system"], current_user.get("role") or "pm")
    project_root = workspace / project_id
    registry = SkillRegistry.for_project(project_root)

    available_names: list[str] = []
    for skill_name in registry.list_names():
        try:
            registry.get_for_agent_role(skill_name, agent_role=target_agent_role)
        except NotFoundError:
            continue
        available_names.append(skill_name)

    if actor_role == "pm":
        grant = await _resolve_current_user_skill_grant(
            session=session,
            current_user=current_user,
            target_agent_role=target_agent_role,
        )
        allowed_names = _filter_installable_skill_names(
            grant=grant,
            available_skill_names=available_names,
        )
    else:
        allowed_names = available_names

    items = []
    for skill_name in allowed_names:
        meta = registry.get_for_agent_role(skill_name, agent_role=target_agent_role)
        items.append(
            ProjectSkillCatalogItem(
                skill_name=meta.name,
                version=meta.version,
                source=cast(Literal["builtin", "project-local"], meta.provenance),
                description=meta.description,
                compatible_agent_roles=list(meta.compatible_agent_roles),
            )
        )

    return ProjectSkillCatalogResponse(
        actor_role=actor_role,
        target_agent_role=target_agent_role,
        items=items,
        total=len(items),
    )


@router.get("/{project_id}/skill-policy", response_model=ProjectSkillPolicyInfo)
async def get_project_skill_policy(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Return the resolved actor-aware Keeper/Scout install grant policy. Admin-only compatibility lane."""
    project = await _get_project_for_user(project_id, current_user, session)
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may inspect project skill policy")
    try:
        project_config = _load_project_config_or_defaults(
            project_id,
            workspace=workspace,
            project=project,
        )
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _build_skill_policy_response(project_config)


@router.put("/{project_id}/skill-policy", response_model=ProjectSkillPolicyInfo)
async def update_project_skill_policy(
    project_id: str,
    request: ProjectSkillPolicyUpdateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Replace the project skill install grant matrix. Admin-only."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project skill policy updates",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may update project skill policy")

    try:
        project_config = _load_project_config_or_defaults(
            project_id,
            workspace=workspace,
            project=project,
        )
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    project_config.setdefault("skill_policy", {})["install_grants"] = _serialize_skill_policy_update(request)

    project_dir = workspace / project_id
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(project_config, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    _write_project_skill_policy_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        payload=cast(dict[str, object], project_config["skill_policy"]["install_grants"]),
    )
    await session.commit()

    return _build_skill_policy_response(project_config)


@router.get("/{project_id}/operational-action-settings", response_model=ProjectOperationalActionSettingsInfo)
async def get_project_operational_action_settings(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Return project-level operational action pack and approval settings."""
    project = await _get_project_for_user(project_id, current_user, session)
    try:
        project_config = _load_project_config_or_defaults(
            project_id,
            workspace=workspace,
            project=project,
        )
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store = _build_connector_installation_store(project_id=project_id, session=session)
    pack_store = _build_operational_pack_installation_store(project_id=project_id, session=session)
    target_bindings = await store.list_target_bindings()
    pack_installations = await pack_store.list_installations()
    return _build_operational_action_settings_response(
        project_config,
        pack_installations=pack_installations,
        target_bindings=target_bindings,
        registry=store.registry,
    )


@router.post(
    "/{project_id}/operational-action-packs/installations",
    response_model=OperationalPackInstallationRecord,
    status_code=201,
)
async def install_project_operational_action_pack(
    project_id: str,
    request: OperationalPackInstallRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Install or upsert one project-scoped operational action pack. Admin-only."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project operational action pack installation",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may install operational action packs")
    store = _build_operational_pack_installation_store(project_id=project_id, session=session)
    try:
        row = await store.install_pack(
            GovernanceOperationalPackInstallRequest(
                pack_id=request.pack_id,
                version=request.version,
                source=request.source,
                config=request.config,
                installed_by=str(current_user.get("user_id") or ""),
                enabled=request.enabled,
            )
        )
    except OperationalPackInstallationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await session.commit()
    return _serialize_operational_pack_installation_row(row)


@router.patch(
    "/{project_id}/operational-action-packs/installations/{pack_id}",
    response_model=OperationalPackInstallationRecord,
)
async def update_project_operational_action_pack_installation(
    project_id: str,
    pack_id: str,
    request: OperationalPackInstallationUpdateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Update one project-scoped operational action pack installation. Admin-only."""
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project operational action pack installation update",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may update operational action packs")
    store = _build_operational_pack_installation_store(project_id=project_id, session=session)
    try:
        row = await store.update_pack(
            pack_id,
            OperationalPackInstallationUpdate(
                version=request.version,
                config=request.config,
                enabled=request.enabled,
            ),
        )
    except OperationalPackInstallationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Operational action pack is not installed.")
    await session.commit()
    return _serialize_operational_pack_installation_row(row)


@router.put("/{project_id}/operational-action-settings", response_model=ProjectOperationalActionSettingsInfo)
async def update_project_operational_action_settings(
    project_id: str,
    request: ProjectOperationalActionSettingsUpdateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Persist operational action pack and approval settings. Admin-only."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project operational action settings updates",
    )
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may update operational action settings")

    try:
        project_config = _load_project_config_or_defaults(
            project_id,
            workspace=workspace,
            project=project,
        )
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    payload = _serialize_operational_action_settings_update(request, existing_config=project_config)
    project_config["operational_actions"] = payload

    pack_store = _build_operational_pack_installation_store(project_id=project_id, session=session)
    for pack_id in list_operational_pack_ids():
        await pack_store.install_pack(
            GovernanceOperationalPackInstallRequest(
                pack_id=pack_id,
                installed_by=str(current_user.get("user_id") or ""),
                enabled=pack_id in set(request.enabled_pack_ids),
            )
        )

    project_dir = workspace / project_id
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(project_config, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    _write_operational_action_settings_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        payload=payload,
    )
    await session.commit()

    store = _build_connector_installation_store(project_id=project_id, session=session)
    target_bindings = await store.list_target_bindings()
    pack_installations = await pack_store.list_installations()
    return _build_operational_action_settings_response(
        project_config,
        pack_installations=pack_installations,
        target_bindings=target_bindings,
        registry=store.registry,
    )


@router.post("/{project_id}/skills/install", response_model=ProjectSkillInstallResponse)
async def install_project_skill(
    project_id: str,
    request: ProjectSkillInstallRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Install one skill for one concrete Keeper or Scout target."""
    from hive.agent.scope import AgentScope
    from hive.agent.tools.keeper_tools import InstallKeeperSkillTool, InstallSkillTool

    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project skill installs",
    )
    actor_role = cast(Literal["pm", "admin", "system"], current_user.get("role") or "pm")
    _require_override_mode_for_direct_admin_mutation(
        actor_role=actor_role,
        install_mode=request.install_mode,
    )
    target = await _resolve_skill_mutation_target(
        session=session,
        project_id=project_id,
        target_agent_id=request.target_agent_id,
        legacy_target_agent_role=request.target_agent_role,
        legacy_group_id=request.group_id,
    )
    policy_error = await _enforce_pm_skill_assignment_policy(
        session=session,
        current_user=current_user,
        target_agent_role=target.role,
        skill_name=request.skill_name,
        mode=request.install_mode,
        override_reason=request.override_reason,
    )
    if policy_error is not None:
        _write_project_skill_assignment_audit_event(
            session=session,
            current_user=current_user,
            project=project,
            action="install",
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=request.runtime_name or request.skill_name,
            template_name=request.skill_name,
            requested_version=request.version,
            version=request.version,
            source=request.source,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
            outcome="rejected",
            message=policy_error,
        )
        await session.commit()
        raise HTTPException(status_code=403, detail=policy_error)
    tool_actor_role = "admin" if actor_role == "pm" else actor_role
    runtime_name = request.runtime_name or request.skill_name
    before = _read_installed_skill_assignment(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=runtime_name,
        group_id=target.group_id,
    )

    if before is not None and request.conflict_action is None:
        message = (
            f"Skill '{runtime_name}' already exists on target agent {target.agent_id}. "
            "Choose overwrite or rename to continue."
        )
        return ProjectSkillInstallResponse(
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=runtime_name,
            template_name=before.template_name or request.skill_name,
            version=before.version,
            source=before.source,
            local_path=before.local_path,
            local_state=before.local_state,
            status="conflict",
            supported_conflict_actions=["cancel", "overwrite", "rename"],
            message=message,
        )

    scope = AgentScope(project_id=project_id, agent_id=_PROJECT_SKILLS_AUDIT_AGENT_ID)
    if target.role == "keeper":
        tool = InstallKeeperSkillTool(scope=scope, workspace=workspace)
        message = await tool.execute(
            skill_name=request.skill_name,
            runtime_name=runtime_name,
            version=request.version,
            source=request.source,
            actor_role=tool_actor_role,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
        )
    else:
        tool = InstallSkillTool(scope=scope, workspace=workspace)
        message = await tool.execute(
            skill_name=request.skill_name,
            runtime_name=runtime_name,
            group_id=target.group_id,
            target_agent_id=target.agent_id,
            version=request.version,
            source=request.source,
            actor_role=tool_actor_role,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
        )

    after = _read_installed_skill_assignment(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=runtime_name,
        group_id=target.group_id,
    )
    if after is None:
        _write_project_skill_assignment_audit_event(
            session=session,
            current_user=current_user,
            project=project,
            action="install",
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=runtime_name,
            template_name=request.skill_name,
            requested_version=request.version,
            version=request.version,
            source=request.source,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
            outcome="rejected",
            message=message,
        )
        await session.commit()
        raise HTTPException(status_code=403 if _is_skill_policy_denial(message) else 400, detail=message)

    status: Literal["installed", "already_installed"] = "already_installed" if before is not None else "installed"
    _write_project_skill_assignment_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        action="install",
        target_agent_id=target.agent_id,
        target_agent_role=target.role,
        group_id=target.group_id,
        skill_name=runtime_name,
        template_name=after.template_name or request.skill_name,
        requested_version=request.version,
        version=after.version,
        source=after.source,
        local_path=after.local_path,
        local_state=after.local_state,
        previous_version=before.version if before is not None else None,
        previous_source=before.source if before is not None else None,
        install_mode=request.install_mode,
        override_reason=request.override_reason,
        outcome="applied",
        message=message,
    )
    await session.commit()

    return ProjectSkillInstallResponse(
        target_agent_id=target.agent_id,
        target_agent_role=target.role,
        group_id=target.group_id,
        skill_name=runtime_name,
        template_name=after.template_name or request.skill_name,
        version=after.version,
        source=after.source,
        local_path=after.local_path,
        local_state=after.local_state,
        status=status,
        message=message,
    )


@router.post("/{project_id}/skills/upgrade", response_model=ProjectSkillUpgradeResponse)
async def upgrade_project_skill(
    project_id: str,
    request: ProjectSkillUpgradeRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Upgrade one installed skill assignment for Keeper or one Scout."""
    from hive.agent.scope import AgentScope
    from hive.agent.tools.keeper_tools import UpgradeKeeperSkillTool, UpgradeSkillTool

    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project skill upgrades",
    )
    actor_role = cast(Literal["pm", "admin", "system"], current_user.get("role") or "pm")
    _require_override_mode_for_direct_admin_mutation(
        actor_role=actor_role,
        install_mode=request.install_mode,
    )
    target = await _resolve_skill_mutation_target(
        session=session,
        project_id=project_id,
        target_agent_id=request.target_agent_id,
        legacy_target_agent_role=request.target_agent_role,
        legacy_group_id=request.group_id,
    )
    policy_error = await _enforce_pm_skill_assignment_policy(
        session=session,
        current_user=current_user,
        target_agent_role=target.role,
        skill_name=request.skill_name,
        mode=request.install_mode,
        override_reason=request.override_reason,
    )
    if policy_error is not None:
        _write_project_skill_assignment_audit_event(
            session=session,
            current_user=current_user,
            project=project,
            action="upgrade",
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=request.skill_name,
            template_name=request.skill_name,
            requested_version=request.target_version,
            version=None,
            source=None,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
            outcome="rejected",
            message=policy_error,
        )
        await session.commit()
        raise HTTPException(status_code=403, detail=policy_error)
    tool_actor_role = "admin" if actor_role == "pm" else actor_role
    before = _read_installed_skill_assignment(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=request.skill_name,
        group_id=target.group_id,
    )
    if before is not None and before.local_state == "dirty" and request.conflict_action is None:
        return ProjectSkillUpgradeResponse(
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=request.skill_name,
            template_name=before.template_name or request.skill_name,
            previous_version=before.version,
            version=before.version,
            source=before.source,
            local_path=before.local_path,
            local_state=before.local_state,
            status="conflict",
            supported_conflict_actions=["cancel", "overwrite", "rename"],
            message=(
                f"Skill '{request.skill_name}' has local modifications on target agent {target.agent_id}. "
                "Choose overwrite or rename to continue."
            ),
        )

    scope = AgentScope(project_id=project_id, agent_id=_PROJECT_SKILLS_AUDIT_AGENT_ID)
    if target.role == "keeper":
        tool = UpgradeKeeperSkillTool(scope=scope, workspace=workspace)
        message = await tool.execute(
            skill_name=request.skill_name,
            target_version=request.target_version,
            actor_role=tool_actor_role,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
        )
    else:
        tool = UpgradeSkillTool(scope=scope, workspace=workspace)
        message = await tool.execute(
            skill_name=request.skill_name,
            target_version=request.target_version,
            group_id=target.group_id,
            target_agent_id=target.agent_id,
            actor_role=tool_actor_role,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
        )

    after = _read_installed_skill_assignment(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=request.skill_name,
        group_id=target.group_id,
    )
    if _is_skill_policy_denial(message):
        _write_project_skill_assignment_audit_event(
            session=session,
            current_user=current_user,
            project=project,
            action="upgrade",
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=request.skill_name,
            template_name=(before.template_name if before is not None else None) or request.skill_name,
            requested_version=request.target_version,
            version=after.version if after is not None else None,
            source=after.source if after is not None else None,
            local_path=after.local_path if after is not None else None,
            local_state=after.local_state if after is not None else None,
            previous_version=before.version if before is not None else None,
            previous_source=before.source if before is not None else None,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
            outcome="rejected",
            message=message,
        )
        await session.commit()
        raise HTTPException(status_code=403, detail=message)
    if before is None or after is None:
        _write_project_skill_assignment_audit_event(
            session=session,
            current_user=current_user,
            project=project,
            action="upgrade",
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=request.skill_name,
            template_name=(before.template_name if before is not None else None) or request.skill_name,
            requested_version=request.target_version,
            version=after.version if after is not None else None,
            source=after.source if after is not None else None,
            local_path=after.local_path if after is not None else None,
            local_state=after.local_state if after is not None else None,
            previous_version=before.version if before is not None else None,
            previous_source=before.source if before is not None else None,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
            outcome="rejected",
            message=message,
        )
        await session.commit()
        raise HTTPException(status_code=400, detail=message)

    status: Literal["upgraded", "already_at_version"] = (
        "already_at_version"
        if before.version == request.target_version and after.version == request.target_version
        else "upgraded"
    )
    _write_project_skill_assignment_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        action="upgrade",
        target_agent_id=target.agent_id,
        target_agent_role=target.role,
        group_id=target.group_id,
        skill_name=request.skill_name,
        template_name=after.template_name or request.skill_name,
        requested_version=request.target_version,
        version=after.version,
        source=after.source,
        local_path=after.local_path,
        local_state=after.local_state,
        previous_version=before.version,
        previous_source=before.source,
        install_mode=request.install_mode,
        override_reason=request.override_reason,
        outcome="applied",
        message=message,
    )
    await session.commit()

    return ProjectSkillUpgradeResponse(
        target_agent_id=target.agent_id,
        target_agent_role=target.role,
        group_id=target.group_id,
        skill_name=request.skill_name,
        template_name=after.template_name or request.skill_name,
        previous_version=before.version,
        version=after.version,
        source=after.source,
        local_path=after.local_path,
        local_state=after.local_state,
        status=status,
        message=message,
    )


@router.post("/{project_id}/skills/remove", response_model=ProjectSkillRemoveResponse)
async def remove_project_skill(
    project_id: str,
    request: ProjectSkillRemoveRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
):
    """Remove one installed skill assignment from Keeper or one Scout."""
    from hive.agent.scope import AgentScope
    from hive.agent.tools.keeper_tools import RemoveKeeperSkillTool, RemoveSkillTool

    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project skill removal",
    )
    actor_role = cast(Literal["pm", "admin", "system"], current_user.get("role") or "pm")
    _require_override_mode_for_direct_admin_mutation(
        actor_role=actor_role,
        install_mode=request.install_mode,
    )
    target = await _resolve_skill_mutation_target(
        session=session,
        project_id=project_id,
        target_agent_id=request.target_agent_id,
        legacy_target_agent_role=request.target_agent_role,
        legacy_group_id=request.group_id,
    )
    policy_error = await _enforce_pm_skill_assignment_policy(
        session=session,
        current_user=current_user,
        target_agent_role=target.role,
        skill_name=request.skill_name,
        mode=request.install_mode,
        override_reason=request.override_reason,
    )
    if policy_error is not None:
        _write_project_skill_assignment_audit_event(
            session=session,
            current_user=current_user,
            project=project,
            action="remove",
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=request.skill_name,
            template_name=request.skill_name,
            requested_version=None,
            version=None,
            source=None,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
            outcome="rejected",
            message=policy_error,
        )
        await session.commit()
        raise HTTPException(status_code=403, detail=policy_error)
    tool_actor_role = "admin" if actor_role == "pm" else actor_role
    before = _read_installed_skill_assignment(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=request.skill_name,
        group_id=target.group_id,
    )

    scope = AgentScope(project_id=project_id, agent_id=_PROJECT_SKILLS_AUDIT_AGENT_ID)
    if target.role == "keeper":
        tool = RemoveKeeperSkillTool(scope=scope, workspace=workspace)
        message = await tool.execute(
            skill_name=request.skill_name,
            actor_role=tool_actor_role,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
        )
    else:
        tool = RemoveSkillTool(scope=scope, workspace=workspace)
        message = await tool.execute(
            group_id=target.group_id,
            target_agent_id=target.agent_id,
            skill_name=request.skill_name,
            actor_role=tool_actor_role,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
        )

    after = _read_installed_skill_assignment(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=request.skill_name,
        group_id=target.group_id,
    )
    if _is_skill_policy_denial(message):
        _write_project_skill_assignment_audit_event(
            session=session,
            current_user=current_user,
            project=project,
            action="remove",
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=request.skill_name,
            template_name=before.template_name if before is not None else None,
            requested_version=None,
            version=before.version if before is not None else None,
            source=before.source if before is not None else None,
            local_path=before.local_path if before is not None else None,
            local_state=before.local_state if before is not None else None,
            previous_version=before.version if before is not None else None,
            previous_source=before.source if before is not None else None,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
            outcome="rejected",
            message=message,
        )
        await session.commit()
        raise HTTPException(status_code=403, detail=message)
    if before is None:
        _write_project_skill_assignment_audit_event(
            session=session,
            current_user=current_user,
            project=project,
            action="remove",
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=request.skill_name,
            template_name=None,
            requested_version=None,
            version=None,
            source=None,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
            outcome="rejected",
            message=message,
        )
        await session.commit()
        return ProjectSkillRemoveResponse(
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=request.skill_name,
            template_name=None,
            version=None,
            source=None,
            status="not_installed",
            message=message,
        )

    if after is not None:
        template_name = (
            after.template_name if after is not None else before.template_name if before is not None else None
        )
        _write_project_skill_assignment_audit_event(
            session=session,
            current_user=current_user,
            project=project,
            action="remove",
            target_agent_id=target.agent_id,
            target_agent_role=target.role,
            group_id=target.group_id,
            skill_name=request.skill_name,
            template_name=template_name,
            requested_version=None,
            version=after.version,
            source=after.source,
            local_path=after.local_path,
            local_state=after.local_state,
            previous_version=before.version,
            previous_source=before.source,
            install_mode=request.install_mode,
            override_reason=request.override_reason,
            outcome="rejected",
            message=message,
        )
        await session.commit()
        raise HTTPException(status_code=400, detail=message)

    _write_project_skill_assignment_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        action="remove",
        target_agent_id=target.agent_id,
        target_agent_role=target.role,
        group_id=target.group_id,
        skill_name=request.skill_name,
        template_name=before.template_name,
        requested_version=None,
        version=before.version,
        source=before.source,
        previous_version=before.version,
        previous_source=before.source,
        install_mode=request.install_mode,
        override_reason=request.override_reason,
        outcome="applied",
        message=message,
    )
    await session.commit()

    return ProjectSkillRemoveResponse(
        target_agent_id=target.agent_id,
        target_agent_role=target.role,
        group_id=target.group_id,
        skill_name=request.skill_name,
        template_name=before.template_name,
        version=before.version,
        source=before.source,
        status="removed",
        message=message,
    )


@router.get(
    "/{project_id}/skills/installed/{skill_name}/content",
    response_model=ProjectInstalledSkillContentInfo,
)
async def get_installed_skill_content(
    project_id: str,
    skill_name: str,
    target_agent_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
) -> ProjectInstalledSkillContentInfo:
    """Return the editable files for one installed materialized skill copy."""
    await _get_project_for_user(project_id, current_user, session)
    target = await _resolve_skill_mutation_target(
        session=session,
        project_id=project_id,
        target_agent_id=target_agent_id,
        legacy_target_agent_role=None,
        legacy_group_id=None,
    )
    context = _read_installed_skill_mutation_context(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=skill_name,
        group_id=target.group_id,
    )
    if context is None:
        raise HTTPException(
            status_code=404,
            detail=f"Installed skill '{skill_name}' was not found on target agent {target.agent_id}.",
        )
    await _require_pm_extension_edit_right(
        session=session,
        current_user=current_user,
        project_id=project_id,
        skill_name=skill_name,
        target_agent_id=target.agent_id,
        context=context,
    )
    assignment = _require_editable_materialized_skill_assignment(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=skill_name,
    )
    assert assignment.local_path is not None
    project_root = workspace / project_id
    try:
        skill_markdown, script_content = read_materialized_skill_content(
            project_root=project_root,
            local_path=assignment.local_path,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    refreshed_assignment = _read_installed_skill_assignment(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=skill_name,
        group_id=target.group_id,
    )
    if (
        refreshed_assignment is None
        or refreshed_assignment.local_path is None
        or refreshed_assignment.local_state is None
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                f"Installed skill '{skill_name}' on target agent {target.agent_id} "
                "could not be reloaded after reading its local copy."
            ),
        )

    return ProjectInstalledSkillContentInfo(
        target_agent_id=target.agent_id,
        target_agent_role=target.role,
        group_id=target.group_id,
        skill_name=refreshed_assignment.name,
        template_name=refreshed_assignment.template_name,
        version=refreshed_assignment.version,
        source=refreshed_assignment.source,
        local_path=refreshed_assignment.local_path,
        local_state=refreshed_assignment.local_state,
        skill_markdown=skill_markdown,
        script_content=script_content,
    )


@router.put(
    "/{project_id}/skills/installed/{skill_name}/content",
    response_model=ProjectInstalledSkillContentInfo,
)
async def update_installed_skill_content(
    project_id: str,
    skill_name: str,
    request: ProjectInstalledSkillContentUpdateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    workspace: Path = Depends(get_workspace),
) -> ProjectInstalledSkillContentInfo:
    """Persist edited files for one installed materialized skill copy."""
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Installed skill local-copy edits",
    )
    target = await _resolve_skill_mutation_target(
        session=session,
        project_id=project_id,
        target_agent_id=request.target_agent_id,
        legacy_target_agent_role=None,
        legacy_group_id=None,
    )
    context = _read_installed_skill_mutation_context(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=skill_name,
        group_id=target.group_id,
    )
    if context is None:
        raise HTTPException(
            status_code=404,
            detail=f"Installed skill '{skill_name}' was not found on target agent {target.agent_id}.",
        )
    await _require_pm_extension_edit_right(
        session=session,
        current_user=current_user,
        project_id=project_id,
        skill_name=skill_name,
        target_agent_id=target.agent_id,
        context=context,
    )
    assignment = _require_editable_materialized_skill_assignment(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=skill_name,
    )
    assert assignment.local_path is not None
    project_root = workspace / project_id
    try:
        write_materialized_skill_content(
            project_root=project_root,
            local_path=assignment.local_path,
            skill_markdown=request.skill_markdown,
            script_content=request.script_content,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    updated_assignment = _read_installed_skill_assignment(
        project_id=project_id,
        workspace=workspace,
        target=target,
        skill_name=skill_name,
        group_id=target.group_id,
    )
    if updated_assignment is None or updated_assignment.local_path is None or updated_assignment.local_state is None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Installed skill '{skill_name}' on target agent {target.agent_id} "
                "could not be reloaded after editing its local copy."
            ),
        )

    _write_project_skill_assignment_audit_event(
        session=session,
        current_user=current_user,
        project=project,
        action="edit",
        target_agent_id=target.agent_id,
        target_agent_role=target.role,
        group_id=target.group_id,
        skill_name=updated_assignment.name,
        template_name=updated_assignment.template_name,
        requested_version=None,
        version=updated_assignment.version,
        source=updated_assignment.source,
        local_path=updated_assignment.local_path,
        local_state=updated_assignment.local_state,
        previous_version=assignment.version,
        previous_source=assignment.source,
        install_mode=updated_assignment.install_mode or "catalog",
        override_reason=None,
        outcome="applied",
        message=(f"Updated the materialized local copy for skill '{skill_name}' on target agent {target.agent_id}."),
    )
    await session.commit()

    return ProjectInstalledSkillContentInfo(
        target_agent_id=target.agent_id,
        target_agent_role=target.role,
        group_id=target.group_id,
        skill_name=updated_assignment.name,
        template_name=updated_assignment.template_name,
        version=updated_assignment.version,
        source=updated_assignment.source,
        local_path=updated_assignment.local_path,
        local_state=updated_assignment.local_state,
        skill_markdown=request.skill_markdown,
        script_content=request.script_content,
    )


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
    await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project skill draft saves",
    )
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
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project skill draft evaluations",
    )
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
        risk_level=_serialize_project_skill_risk_level(evaluation.risk_level),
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
    project = await _get_project_for_user(
        project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Project skill draft promotion",
    )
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
            f"Promoted project-local skill draft {skill_name!r} for project {project.id!r} after a passing evaluation."
        ),
    )
    await session.commit()

    return ProjectSkillPromotionInfo(
        skill_name=promotion.skill_name,
        promoted_path=promotion.promoted_path,
        status="promoted",
        risk_level=_serialize_project_skill_risk_level(promotion.risk_level),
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
    from hive.skills.registry import SkillRegistry

    project_root = workspace / project_id
    promoted_dir = project_root / "skills" / "promoted" / skill_name
    draft_dir = project_root / "skills" / "drafts" / skill_name
    if promoted_dir.exists():
        skill_dir = promoted_dir
        metadata = SkillRegistry.parse_skill_file(promoted_dir / "SKILL.md")
    elif draft_dir.exists():
        skill_dir = draft_dir
        metadata = SkillRegistry.parse_skill_file(draft_dir / "SKILL.md")
    else:
        registry = SkillRegistry.for_project(project_root)
        try:
            metadata = registry.get(skill_name, provenance="builtin")
        except NotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found") from exc
        skill_dir = metadata.script_path.parent.parent

    if not skill_dir.exists():
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")

    report = scan_skill(skill_dir, network_access=metadata.network_access)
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
