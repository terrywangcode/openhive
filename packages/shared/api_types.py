"""Shared dashboard API models for OpenHive.

These Pydantic models feed FastAPI's OpenAPI output. TypeScript dashboard types
are generated from the OpenAPI schema rather than maintained as a parallel
manual mirror.
"""

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel as PydanticBaseModel
from pydantic import Field, field_serializer, field_validator, model_validator

FlatScalar = str | int | float | bool | None
FlatScalarList = list[str] | list[int] | list[float] | list[bool]
FlatMapValue = FlatScalar | FlatScalarList
FlatMap = dict[str, FlatMapValue]
type JsonValue = (
    str | int | float | bool | None | list[JsonValue] | dict[str, JsonValue]
)
type JsonMap = dict[str, JsonValue]
PromptReviewValue = str | FlatMap


class BaseModel(PydanticBaseModel):
    """Shared API base model with explicit UTC serialization for naive DB datetimes."""

    @field_serializer("*", when_used="json", check_fields=False)
    def _serialize_datetime_fields(self, value: object) -> object:
        if isinstance(value, datetime):
            if value.tzinfo is None:
                value = value.replace(tzinfo=UTC)
            else:
                value = value.astimezone(UTC)
            return value.isoformat().replace("+00:00", "Z")
        return value


# ============================================================================
# Project Types
# ============================================================================


class AgentStatus(BaseModel):
    """Status of a single agent (Keeper/Scout)."""

    agent_id: str
    agent_type: Literal["keeper", "scout"]
    status: Literal["active", "idle", "error", "stopped"]
    last_active: datetime | None = None
    error_message: str | None = None


class AgentPoolHealth(BaseModel):
    """Health summary for the running agent pool."""

    active: int


class PlatformHealth(BaseModel):
    """Top-level platform health status exposed to the dashboard."""

    status: Literal["ok", "degraded"]
    db: Literal["healthy", "unreachable"]
    agents: AgentPoolHealth


class QueenMonitorStatus(BaseModel):
    """Admin-only summary of the Queen platform monitor's current health."""

    agent_id: str
    current_status: Literal["healthy", "running", "delayed", "failed", "never_run"]
    loaded_in_pool: bool
    active_agent_count: int
    silent_agent_count: int
    silent_keeper_count: int
    anomalies_in_latest_window: int
    restart_actions_in_latest_window: int
    last_heartbeat_at: datetime | None = None
    last_finished_at: datetime | None = None
    last_success_at: datetime | None = None
    next_scheduled_run_at: datetime
    last_duration_ms: int | None = None
    latest_trace_id: str | None = None
    latest_error_message: str | None = None
    failed_runs_last_12: int = 0
    consecutive_healthy_runs: int = 0
    last_non_healthy_at: datetime | None = None
    last_failed_at: datetime | None = None
    last_delayed_by_minutes: int | None = None
    missed_runs_last_24h: int = 0


class OrphanedProjectInfo(BaseModel):
    """One active DB project whose runtime config is missing on disk."""

    project_id: str
    project_name: str
    pm_user_id: str | None = None
    config_path: str
    created_at: datetime


class ArchivedProjectLifecycleErrorDetail(BaseModel):
    """Structured lifecycle error for archived project mutation attempts."""

    code: Literal["project_archived_read_only"] = "project_archived_read_only"
    message: str
    project_id: str
    project_status: Literal["archived"] = "archived"


class ProjectSummary(BaseModel):
    """Project card data for overview page."""

    project_id: str
    project_name: str
    status: Literal["active", "paused", "archived"]
    pm_user_id: str
    keeper_status: Literal["active", "idle", "error", "stopped"]
    scout_count: int
    pipeline_status: Literal["running", "stopped", "error"] | None = None
    today_signal_count: int = 0
    pending_signal_count: int = 0
    created_at: datetime


class InstalledSkillAssignmentInfo(BaseModel):
    """One installed skill assignment with its pinned version/source."""

    name: str
    version: str = "latest"
    source: Literal["builtin", "project-local"] = "builtin"
    template_name: str | None = None
    local_path: str | None = None
    local_state: Literal["clean", "dirty", "missing"] | None = None
    install_mode: Literal["catalog", "override"] | None = None
    managed_by_extensions: list[str] = Field(default_factory=list)


class ProjectDetail(BaseModel):
    """Full project details for detail page."""

    project_id: str
    project_name: str
    status: Literal["active", "paused", "archived"]
    pm_user_id: str
    created_at: datetime
    agents: list[AgentStatus]
    keeper_installed_skills: list[str] = Field(default_factory=list)
    keeper_skill_assignments: list[InstalledSkillAssignmentInfo] = Field(
        default_factory=list
    )
    keeper_extension_assignments: list["ProjectExtensionAssignment"] = Field(
        default_factory=list
    )
    scouts: list["ScoutInfo"]
    recent_changes: list["ChangeRecord"]


class ScoutInfo(BaseModel):
    """Scout information for project detail page."""

    agent_id: str
    group_id: str
    group_name: str
    group_type: Literal["internal", "client"]
    status: Literal["active", "idle", "error"]
    installed_skills: list[str]
    installed_skill_assignments: list[InstalledSkillAssignmentInfo] = Field(
        default_factory=list
    )
    extension_assignments: list["ProjectExtensionAssignment"] = Field(
        default_factory=list
    )
    channel_id: str | None = None  # which ProjectChannel this Scout uses
    role_description: str | None = (
        None  # from config.yaml, for pre-filling the edit form
    )
    created_at: datetime


# ============================================================================
# Metrics Types
# ============================================================================


class MetricsDataPoint(BaseModel):
    """Single data point in time series."""

    date: str  # ISO date string (YYYY-MM-DD)
    value: int


class MetricsData(BaseModel):
    """Time series metrics for trend charts."""

    metric_name: str
    data_points: list[MetricsDataPoint]
    total: int


# ============================================================================
# Change/Audit Types
# ============================================================================


class ChangeRecord(BaseModel):
    """Change/audit log record."""

    change_id: str
    project_id: str | None = None
    agent_id: str
    change_type: Literal[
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
    description: str
    triggered_by: Literal["admin", "keeper", "pm", "system", "validator"]
    status: Literal[
        "pending", "approved", "rejected", "applied", "failed", "suppressed"
    ]
    diff_content: str | None = None
    proposal_risk_level: Literal["low", "medium", "high"] | None = None
    proposal_auto_apply: bool | None = None
    proposal_application_safe: bool | None = None
    proposal_metadata: JsonMap | None = None
    shadow_test_result: JsonMap | None = None
    related_run_id: str | None = None
    related_trace_id: str | None = None
    created_at: datetime
    applied_at: datetime | None = None


class ChangeRecordPage(BaseModel):
    """Paginated change/audit log records with an exact filtered total."""

    items: list[ChangeRecord] = Field(default_factory=list)
    total_count: int


class ChangeDecisionRequest(BaseModel):
    """Approve or reject one governed project change from the dashboard."""

    approved: bool
    comment: str | None = Field(default=None, max_length=2000)
    target_binding_id: str | None = Field(
        default=None,
        max_length=128,
        description="Optional connector target binding to use when approving a governed business action.",
    )


class ChangeDecisionResult(BaseModel):
    """Outcome of reviewing one governed project change."""

    change_id: str
    requested_decision: Literal["approve", "reject"]
    result_status: Literal["applied", "rejected", "failed", "noop"]
    message: str
    reviewed_change: ChangeRecord
    affected_paths: list[str] = Field(default_factory=list)
    commit_hash: str | None = None


class OperationalFindingRecord(BaseModel):
    """First-class operational finding/exception record."""

    finding_id: str
    project_id: str
    finding_key: str
    title: str
    summary: str
    severity: str
    confidence: float | None = None
    subject: JsonMap = Field(default_factory=dict)
    status: str
    evidence: JsonMap = Field(default_factory=dict)
    source_pack_id: str | None = None
    rule_id: str | None = None
    metadata: JsonMap = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime | None = None


class OperationalActionExecutionRecord(BaseModel):
    """One safe execution attempt for an approved operational action."""

    execution_id: str
    project_id: str
    proposal_id: str
    change_id: str | None = None
    connector_id: str
    idempotency_key: str
    status: str
    dry_run_result: JsonMap | None = None
    result: JsonMap | None = None
    external_ref: JsonMap | None = None
    affected_paths: list[str] = Field(default_factory=list)
    error_detail: str | None = None
    attempt_count: int = 0
    created_at: datetime
    updated_at: datetime | None = None
    completed_at: datetime | None = None


class OperationalExecutionRetryRequest(BaseModel):
    """Retry one failed or retryable governed operational execution."""

    comment: str | None = Field(default=None, max_length=2000)
    target_binding_id: str | None = Field(
        default=None,
        max_length=128,
        description="Optional enabled target binding override for retrying a connector execution.",
    )


class OperationalOutcomeRecord(BaseModel):
    """Generic outcome state for an executed operational action."""

    outcome_id: str
    project_id: str
    proposal_id: str | None = None
    execution_id: str | None = None
    connector_id: str | None = None
    outcome_key: str
    status: str
    summary: str | None = None
    observed_by: str | None = None
    observed_at: datetime
    source: str = "manual"
    external_ref: JsonMap | None = None
    sync_status: str = "not_synced"
    sync_error: str | None = None
    last_synced_at: datetime | None = None
    metadata: JsonMap = Field(default_factory=dict)
    created_at: datetime | None = None
    updated_at: datetime | None = None


class OperationalOutcomeUpdateRequest(BaseModel):
    """Manual outcome update payload for an operational action execution."""

    status: str = Field(min_length=1, max_length=32)
    summary: str | None = Field(default=None, max_length=4000)
    observed_by: str | None = Field(default=None, max_length=128)
    observed_at: datetime | None = None
    external_ref: JsonMap | None = None
    metadata: JsonMap = Field(default_factory=dict)


class ProjectEntityAliasRecord(BaseModel):
    """Project-scoped entity alias record."""

    alias_id: str
    project_id: str
    entity_id: str
    alias: str
    locale: str | None = None
    source: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ProjectEntityRecord(BaseModel):
    """Generic project entity record for pack-driven rules."""

    entity_id: str
    project_id: str
    entity_type: str
    entity_key: str
    display_name: str
    attributes: JsonMap = Field(default_factory=dict)
    status: str
    aliases: list[ProjectEntityAliasRecord] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ProjectEntityPage(BaseModel):
    """Page of project-scoped entities."""

    items: list[ProjectEntityRecord] = Field(default_factory=list)
    total_count: int


class ProjectEntityCreateRequest(BaseModel):
    """Create or idempotently fetch one project-scoped entity."""

    entity_type: str = Field(min_length=1, max_length=64)
    entity_key: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=256)
    attributes: JsonMap = Field(default_factory=dict)
    status: str = Field(default="active", min_length=1, max_length=32)


class ProjectEntityUpdateRequest(BaseModel):
    """Patch generic project entity fields without changing type/key identity."""

    display_name: str | None = Field(default=None, min_length=1, max_length=256)
    attributes: JsonMap | None = None
    status: str | None = Field(default=None, min_length=1, max_length=32)


class ProjectEntityAliasCreateRequest(BaseModel):
    """Add an alias to a project-scoped entity."""

    alias: str = Field(min_length=1, max_length=256)
    locale: str | None = Field(default=None, max_length=32)
    source: str | None = Field(default=None, max_length=64)


class OperationalActionAuditEventRecord(BaseModel):
    """One immutable lifecycle/audit event for operational actions."""

    event_id: str
    project_id: str
    proposal_id: str | None = None
    execution_id: str | None = None
    change_id: str | None = None
    event_type: str
    actor_id: str | None = None
    message: str
    metadata: JsonMap = Field(default_factory=dict)
    created_at: datetime


class OperationalActionProposalRecord(BaseModel):
    """First-class proposed operational action linked to governed review."""

    proposal_id: str
    project_id: str
    proposal_key: str
    finding_id: str | None = None
    change_id: str | None = None
    title: str
    summary: str
    action_type: str
    target: JsonMap = Field(default_factory=dict)
    payload: JsonMap = Field(default_factory=dict)
    approval_policy: JsonMap = Field(default_factory=dict)
    status: str
    finding: OperationalFindingRecord | None = None
    latest_execution: OperationalActionExecutionRecord | None = None
    latest_outcome: OperationalOutcomeRecord | None = None
    audit_events: list[OperationalActionAuditEventRecord] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime | None = None


class OperationalActionProposalPage(BaseModel):
    """Paginated operational action proposal records."""

    items: list[OperationalActionProposalRecord] = Field(default_factory=list)
    total_count: int


class OperationalFindingPage(BaseModel):
    """Paginated operational finding records."""

    items: list[OperationalFindingRecord] = Field(default_factory=list)
    total_count: int


class OperationalActionExecutionPage(BaseModel):
    """Paginated operational action execution records."""

    items: list[OperationalActionExecutionRecord] = Field(default_factory=list)
    total_count: int


class ConnectorDescriptorRecord(BaseModel):
    """Safe registered connector metadata for project admin surfaces."""

    connector_id: str
    connector_type: Literal["source", "action", "publish"]
    display_name: str
    capabilities: list[str] = Field(default_factory=list)
    supports_dry_run: bool
    supports_idempotency: bool
    supports_status_sync: bool
    external_write: bool
    credential_classes: list[str] = Field(default_factory=list)


class ConnectorInstallationRecord(BaseModel):
    """Project-scoped connector installation state without raw credentials."""

    installation_id: str
    project_id: str
    connector_id: str
    version: str
    status: str
    installed_by: str | None = None
    installed_at: datetime
    config: JsonMap = Field(default_factory=dict)
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ConnectorTargetBindingRecord(BaseModel):
    """Project-scoped connector target binding with credential handles only."""

    binding_id: str
    project_id: str
    connector_id: str
    capability_id: str
    target_type: str
    target_ref: JsonMap = Field(default_factory=dict)
    display_name: str
    allowed_actions: list[str] = Field(default_factory=list)
    approval_policy_ref: str | None = None
    credential_attached: bool = False
    credential_handle_fingerprint: str | None = None
    credential_label: str | None = None
    credential_ref: str | None = None
    enabled: bool = True


class SourceBindingRecord(BaseModel):
    """Project-scoped deterministic source binding without raw credentials."""

    binding_id: str
    project_id: str
    connector_id: str
    source_type: str
    external_ref: JsonMap = Field(default_factory=dict)
    display_name: str
    pack_ids: list[str] = Field(default_factory=list)
    entity_hint_config: JsonMap = Field(default_factory=dict)
    enabled: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ConnectorInstallationRequest(BaseModel):
    """Install or update a project connector without exposing credentials."""

    connector_id: str = Field(min_length=1, max_length=128)
    version: str = Field(default="builtin", min_length=1, max_length=64)
    status: str = Field(default="enabled", min_length=1, max_length=32)
    config: JsonMap = Field(default_factory=dict)


class ConnectorTargetBindingCreateRequest(BaseModel):
    """Create one project-scoped target binding for an installed connector."""

    binding_id: str | None = Field(default=None, min_length=1, max_length=64)
    connector_id: str = Field(min_length=1, max_length=128)
    capability_id: str = Field(min_length=1, max_length=128)
    target_type: str = Field(min_length=1, max_length=64)
    target_ref: JsonMap = Field(default_factory=dict)
    display_name: str = Field(min_length=1, max_length=128)
    allowed_actions: list[str] = Field(default_factory=list)
    credential_ref: str | None = Field(default=None, max_length=160)
    approval_policy: JsonMap = Field(default_factory=dict)
    enabled: bool = True


class ConnectorTargetBindingUpdateRequest(BaseModel):
    """Patch one target binding without changing connector/capability identity."""

    target_ref: JsonMap | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=128)
    allowed_actions: list[str] | None = None
    credential_ref: str | None = Field(default=None, max_length=160)
    approval_policy: JsonMap | None = None
    enabled: bool | None = None


class SourceBindingCreateRequest(BaseModel):
    """Create one deterministic source connector binding for a project."""

    binding_id: str | None = Field(default=None, min_length=1, max_length=64)
    connector_id: str = Field(min_length=1, max_length=128)
    source_type: str = Field(min_length=1, max_length=64)
    external_ref: JsonMap = Field(default_factory=dict)
    display_name: str = Field(min_length=1, max_length=128)
    pack_ids: list[str] = Field(default_factory=list)
    entity_hint_config: JsonMap = Field(default_factory=dict)
    enabled: bool = True


class SourceBindingUpdateRequest(BaseModel):
    """Patch one source binding without changing connector identity."""

    source_type: str | None = Field(default=None, min_length=1, max_length=64)
    external_ref: JsonMap | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=128)
    pack_ids: list[str] | None = None
    entity_hint_config: JsonMap | None = None
    enabled: bool | None = None


class ProjectConnectorSettingsInfo(BaseModel):
    """Registered connectors and scoped project binding state."""

    connectors: list[ConnectorDescriptorRecord] = Field(default_factory=list)
    installations: list[ConnectorInstallationRecord] = Field(default_factory=list)
    target_bindings: list[ConnectorTargetBindingRecord] = Field(default_factory=list)
    source_bindings: list[SourceBindingRecord] = Field(default_factory=list)
    boundary_notes: list[str] = Field(default_factory=list)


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


class PostRunReviewEvidenceRef(BaseModel):
    """One bounded evidence pointer attached to a post-run review candidate."""

    ref_type: Literal[
        "message", "conversation_message", "run_event", "tool_artifact", "memory_entry"
    ]
    ref_id: str
    label: str | None = None
    excerpt: str | None = None


class DurableFactCandidateDetail(BaseModel):
    """Typed detail payload for one durable-fact post-run review candidate."""

    payload_type: Literal["durable_fact"]
    suggested_destination: str
    fact_category: str
    promotion_risk: Literal["low", "medium", "high"]


class InstalledSkillPatchCandidateDetail(BaseModel):
    """Typed detail payload for one installed local-copy patch candidate."""

    payload_type: Literal["installed_skill_patch"]
    target_agent_id: str
    skill_name: str
    local_path: str
    patch_preview: str


class ContinuityNoteCandidateDetail(BaseModel):
    """Typed detail payload for one runtime continuity-note candidate."""

    payload_type: Literal["continuity_note"]
    note_class: str | None = None


type PostRunReviewCandidateDetailPayload = Annotated[
    DurableFactCandidateDetail
    | InstalledSkillPatchCandidateDetail
    | ContinuityNoteCandidateDetail,
    Field(discriminator="payload_type"),
]


class PostRunReviewCandidate(BaseModel):
    """Typed project-scoped record for one governed post-run review candidate."""

    candidate_id: str
    project_id: str
    agent_id: str
    run_id: str | None = None
    trace_id: str
    candidate_type: Literal["durable_fact", "installed_skill_patch", "continuity_note"]
    status: Literal["pending", "approved", "rejected", "applied", "failed", "expired"]
    state_classification: Literal["runtime_continuity"]
    summary: str
    rationale: str | None = None
    evidence_refs: list[PostRunReviewEvidenceRef] = Field(default_factory=list)
    target_surface: str
    confidence: float | None = None
    source_message_count: int = 0
    source_tool_result_count: int = 0
    review_count: int = 0
    last_reviewed_at: datetime | None = None
    expires_at: datetime | None = None
    expired_at: datetime | None = None
    detail_payload: PostRunReviewCandidateDetailPayload | None = None
    detail_payload_ref: str | None = None
    created_at: datetime


class PostRunReviewQueueTypeStats(BaseModel):
    """Aggregated lifecycle stats for one post-run review candidate type."""

    candidate_type: Literal["durable_fact", "installed_skill_patch", "continuity_note"]
    total_count: int = 0
    pending_count: int = 0
    reviewed_count: int = 0
    promoted_count: int = 0
    rejected_count: int = 0
    failed_count: int = 0
    expired_count: int = 0
    stale_count: int = 0
    promotion_rate: float = 0.0


class PostRunReviewQueueSummary(BaseModel):
    """Project-scoped lifecycle summary for the post-run review queue."""

    generated_at: datetime
    total_pending: int = 0
    total_stale: int = 0
    total_expired: int = 0
    type_stats: list[PostRunReviewQueueTypeStats] = Field(default_factory=list)


class PostRunReviewDecisionRequest(BaseModel):
    """Typed operator review request for one post-run review candidate."""

    approved: bool
    comment: str | None = Field(default=None, max_length=1000)


class PostRunReviewDecisionResult(BaseModel):
    """Typed operator review outcome for one post-run review candidate."""

    candidate_id: str
    candidate_type: Literal["durable_fact", "installed_skill_patch", "continuity_note"]
    requested_decision: Literal["approve", "reject"]
    result_status: Literal[
        "applied", "approved", "rejected", "failed", "noop", "unavailable"
    ]
    message: str
    reviewed_candidate: PostRunReviewCandidate
    change_id: str | None = None
    change_status: (
        Literal["pending", "approved", "rejected", "applied", "failed", "noop"] | None
    ) = None
    affected_paths: list[str] = Field(default_factory=list)
    commit_hash: str | None = None


class SkillEvolutionEvidenceRef(PostRunReviewEvidenceRef):
    """Semantic evidence pointer for one Skill Evolution candidate."""


class SkillEvolutionCandidate(BaseModel):
    """Product-facing Skill Evolution candidate over governed post-run review records."""

    candidate_id: str
    project_id: str
    agent_id: str
    run_id: str | None = None
    trace_id: str
    candidate_type: str
    status: Literal["pending", "approved", "rejected", "applied", "failed", "expired"]
    state_classification: str
    summary: str
    rationale: str | None = None
    evidence_refs: list[SkillEvolutionEvidenceRef] = Field(default_factory=list)
    target_surface: str
    confidence: float | None = None
    source_message_count: int = 0
    source_tool_result_count: int = 0
    review_count: int = 0
    last_reviewed_at: datetime | None = None
    expires_at: datetime | None = None
    expired_at: datetime | None = None
    detail_payload: PostRunReviewCandidateDetailPayload | None = None
    detail_payload_ref: str | None = None
    created_at: datetime


class SkillEvolutionQueueTypeStats(BaseModel):
    """Product-facing lifecycle stats for one Skill Evolution candidate type."""

    candidate_type: str
    total_count: int = 0
    pending_count: int = 0
    reviewed_count: int = 0
    promoted_count: int = 0
    rejected_count: int = 0
    failed_count: int = 0
    expired_count: int = 0
    stale_count: int = 0
    promotion_rate: float = 0.0


class SkillEvolutionQueueSummary(BaseModel):
    """Project-scoped lifecycle summary for the Skill Evolution review queue."""

    generated_at: datetime
    total_pending: int = 0
    total_stale: int = 0
    total_expired: int = 0
    type_stats: list[SkillEvolutionQueueTypeStats] = Field(default_factory=list)


class SkillEvolutionDecisionRequest(BaseModel):
    """Typed operator review request for one Skill Evolution candidate."""

    approved: bool
    comment: str | None = Field(default=None, max_length=1000)


class SkillEvolutionDecisionResult(BaseModel):
    """Typed operator review outcome for one Skill Evolution candidate."""

    candidate_id: str
    candidate_type: str
    requested_decision: Literal["approve", "reject"]
    result_status: Literal[
        "applied", "approved", "rejected", "failed", "noop", "unavailable"
    ]
    message: str
    reviewed_candidate: SkillEvolutionCandidate
    change_id: str | None = None
    change_status: (
        Literal["pending", "approved", "rejected", "applied", "failed", "noop"] | None
    ) = None
    affected_paths: list[str] = Field(default_factory=list)
    commit_hash: str | None = None


# ============================================================================
# Signal Types
# ============================================================================


class SignalRecord(BaseModel):
    """Signal queue record."""

    signal_id: str
    project_id: str
    group_id: str
    raw_content: str
    signal_type: str
    severity: Literal["low", "medium", "high"]
    status: Literal["pending", "processed", "ignored"]
    created_at: datetime
    processed_at: datetime | None = None


# ============================================================================
# Prompt Shadow Testing Types
# ============================================================================


class PromptTestRecord(BaseModel):
    """Shadow prompt A/B test result record."""

    test_id: str
    project_id: str
    pipeline_id: str
    run_at: datetime
    production_prompt: str | None = None
    shadow_prompt: str
    input_sample: list[PromptReviewValue] = Field(default_factory=list)
    production_output: list[PromptReviewValue] = Field(default_factory=list)
    shadow_output: list[PromptReviewValue] = Field(default_factory=list)
    diff_count: int
    total_count: int
    status: Literal["pending", "approved", "rejected", "superseded"]
    created_at: datetime


class PromptReviewStepCandidate(BaseModel):
    """One pipeline step's current prompt and optional shadow candidate."""

    step_id: str
    prompt: str | None = None
    production_prompt: str | None = None
    shadow_prompt: str | None = None


class PromptReviewConfig(BaseModel):
    """Editable prompt-review configuration for a project's pipeline."""

    project_id: str
    pipeline_id: str
    pipeline_name: str
    steps: list[PromptReviewStepCandidate] = Field(default_factory=list)


class PromptCandidateUpdateRequest(BaseModel):
    """Create or replace one pipeline step shadow prompt candidate."""

    step_id: str = Field(min_length=1, max_length=128)
    shadow_prompt: str = Field(min_length=1)


class PromptCandidateUpdateResponse(BaseModel):
    """Result of editing a shadow prompt candidate."""

    config: PromptReviewConfig
    updated_step_id: str


class PromptShadowRunResponse(BaseModel):
    """Result of triggering a prompt shadow test run."""

    project_id: str
    pipeline_name: str
    success: bool
    prompt_tests_created: int
    latest_prompt_tests: list[PromptTestRecord] = Field(default_factory=list)
    error: str | None = None


# ============================================================================
# Admin Types
# ============================================================================


class AIProfileDefinition(BaseModel):
    """One admin-managed AI profile that resolves to a concrete LLMConfig."""

    model: str = Field(min_length=1, max_length=128)
    provider: str | None = Field(default=None, min_length=1, max_length=32)
    fallback_model: str | None = Field(default=None, min_length=1, max_length=128)
    max_tokens: int = Field(default=4096, ge=1, le=128000)
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)


class AIProfileReference(BaseModel):
    """A settings-layer reference to one named admin-managed AI profile."""

    profile: str = Field(min_length=1, max_length=64)


class AIRoleProfileMap(BaseModel):
    """Role-targeted profile references across platform and project scopes."""

    queen: AIProfileReference | None = None
    keeper: AIProfileReference | None = None
    scout: AIProfileReference | None = None
    worker: AIProfileReference | None = None

    def get_for_role(self, role: str) -> AIProfileReference | None:
        if role == "queen":
            return self.queen
        if role == "keeper":
            return self.keeper
        if role == "scout":
            return self.scout
        if role == "worker":
            return self.worker
        return None


class PlatformAISettings(BaseModel):
    """Admin-managed platform AI settings and profile catalog."""

    default_profile: str = Field(min_length=1, max_length=64)
    role_defaults: AIRoleProfileMap = Field(default_factory=AIRoleProfileMap)
    profiles: dict[str, AIProfileDefinition] = Field(default_factory=dict)
    updated_at: datetime | None = None
    updated_by: str | None = None

    @model_validator(mode="after")
    def validate_profile_references(self) -> "PlatformAISettings":
        if not self.profiles:
            raise ValueError("At least one AI profile is required")
        if self.default_profile not in self.profiles:
            raise ValueError(
                "default_profile must reference a defined platform profile"
            )
        for role_name in ("queen", "keeper", "scout", "worker"):
            ref = self.role_defaults.get_for_role(role_name)
            if ref is not None and ref.profile not in self.profiles:
                raise ValueError(
                    f"role default for {role_name} must reference a defined platform profile"
                )
        return self


class ProjectAISettings(BaseModel):
    """Project-managed AI profile selection and role overrides."""

    default_profile: str = Field(min_length=1, max_length=64)
    allowed_profiles: list[str] = Field(default_factory=list)
    role_overrides: AIRoleProfileMap = Field(default_factory=AIRoleProfileMap)

    @model_validator(mode="after")
    def validate_project_profile_references(self) -> "ProjectAISettings":
        if not self.allowed_profiles:
            raise ValueError("allowed_profiles must contain at least one profile")
        if len(set(self.allowed_profiles)) != len(self.allowed_profiles):
            raise ValueError("allowed_profiles must not contain duplicates")
        if self.default_profile not in self.allowed_profiles:
            raise ValueError("default_profile must appear in allowed_profiles")
        for role_name in ("queen", "keeper", "scout", "worker"):
            ref = self.role_overrides.get_for_role(role_name)
            if ref is not None and ref.profile not in self.allowed_profiles:
                raise ValueError(
                    f"role override for {role_name} must reference an allowed profile"
                )
        return self


class AIModelCatalogEntry(BaseModel):
    """One model option exposed to the admin UI."""

    model_id: str
    provider: str
    context_window: int
    max_output: int
    display_name: str | None = None
    base_url: str | None = None
    enabled: bool = True
    provider_enabled: bool = True


PricingSource = Literal["default", "admin", "unconfigured"]


class AIProviderModelEntry(BaseModel):
    """One provider-scoped model option exposed in the admin provider catalog."""

    model_id: str
    enabled: bool = True
    display_name: str | None = None
    context_window: int | None = None
    max_output: int | None = None
    base_url: str | None = None
    input_price_usd_per_million: float | None = Field(default=None, ge=0)
    output_price_usd_per_million: float | None = Field(default=None, ge=0)
    cache_read_price_usd_per_million: float | None = Field(default=None, ge=0)
    cache_write_price_usd_per_million: float | None = Field(default=None, ge=0)
    pricing_source: PricingSource = "unconfigured"
    pricing_updated_at: datetime | None = None
    pricing_updated_by: str | None = None
    updated_at: datetime | None = None
    updated_by: str | None = None


class AIProviderEntry(BaseModel):
    """One admin-facing provider entry with provider metadata and scoped models."""

    provider_id: str
    adapter_type: str
    enabled: bool = True
    display_name: str
    base_url_override: str | None = None
    secret_binding_mode: str
    secret_binding_status: str
    secret_masked_value: str | None = None
    secret_last_checked_at: datetime | None = None
    secret_last_rotated_at: datetime | None = None
    secret_last_rotated_by: str | None = None
    updated_at: datetime | None = None
    updated_by: str | None = None
    models: list[AIProviderModelEntry] = Field(default_factory=list)


class AIProviderCatalogResponse(BaseModel):
    """Wrapper for the admin provider catalog response."""

    providers: list[AIProviderEntry] = Field(default_factory=list)


class AIProviderSecretWriteRequest(BaseModel):
    """Write-only provider secret payload for the admin gateway-managed secret flow."""

    secret: str = Field(min_length=1, max_length=4096)


class AIProviderModelUpdate(BaseModel):
    """One admin-submitted provider model update."""

    model_id: str = Field(min_length=1, max_length=128)
    enabled: bool = True
    display_name: str | None = Field(default=None, max_length=128)
    input_price_usd_per_million: float | None = Field(default=None, ge=0)
    output_price_usd_per_million: float | None = Field(default=None, ge=0)
    cache_read_price_usd_per_million: float | None = Field(default=None, ge=0)
    cache_write_price_usd_per_million: float | None = Field(default=None, ge=0)


class AIProviderUpdate(BaseModel):
    """One admin-submitted provider update."""

    provider_id: str = Field(min_length=1, max_length=64)
    enabled: bool = True
    display_name: str = Field(min_length=1, max_length=128)
    base_url_override: str | None = None
    models: list[AIProviderModelUpdate] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_models(self) -> "AIProviderUpdate":
        model_ids = [model.model_id for model in self.models]
        if len(set(model_ids)) != len(model_ids):
            raise ValueError(
                "provider model updates must not contain duplicate model_id values"
            )
        return self


class AIProviderCatalogUpdateRequest(BaseModel):
    """Full admin-submitted provider catalog snapshot."""

    providers: list[AIProviderUpdate] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_providers(self) -> "AIProviderCatalogUpdateRequest":
        provider_ids = [provider.provider_id for provider in self.providers]
        if len(set(provider_ids)) != len(provider_ids):
            raise ValueError(
                "provider updates must not contain duplicate provider_id values"
            )
        return self


class ProjectAISettingsResponse(BaseModel):
    """Project AI settings plus the platform profiles available to PMs."""

    project_id: str
    settings: ProjectAISettings
    available_profiles: dict[str, AIProfileDefinition] = Field(default_factory=dict)
    platform_default_profile: str
    platform_role_defaults: AIRoleProfileMap = Field(default_factory=AIRoleProfileMap)


class ResolvedLLMConfig(BaseModel):
    """Serializable view of the effective runtime LLMConfig."""

    model: str
    provider: str | None = None
    fallback_model: str | None = None
    max_tokens: int
    temperature: float


class AISettingsSourceEntry(BaseModel):
    """One inheritance layer considered while resolving the effective profile."""

    layer: Literal[
        "task_explicit_model",
        "agent_override",
        "group_scout_override",
        "project_role_override",
        "project_default",
        "platform_role_default",
        "platform_default",
    ]
    profile: str
    selected: bool = False


class EffectiveAgentAISettings(BaseModel):
    """Resolved AI settings for one agent, including the winning source layer."""

    agent_id: str
    project_id: str
    role: Literal["queen", "keeper", "scout", "worker"]
    group_id: str | None = None
    effective_profile: str
    effective_source: Literal[
        "task_explicit_model",
        "agent_override",
        "group_scout_override",
        "project_role_override",
        "project_default",
        "platform_role_default",
        "platform_default",
    ]
    llm_config: ResolvedLLMConfig
    source_chain: list[AISettingsSourceEntry] = Field(default_factory=list)


class EffectiveAISettingsGroup(BaseModel):
    """One grouped effective AI settings bucket for many agents."""

    role: Literal["queen", "keeper", "scout", "worker"]
    effective_profile: str
    effective_source: Literal[
        "task_explicit_model",
        "agent_override",
        "group_scout_override",
        "project_role_override",
        "project_default",
        "platform_role_default",
        "platform_default",
    ]
    llm_config: ResolvedLLMConfig
    source_chain: list[AISettingsSourceEntry] = Field(default_factory=list)
    count: int


class ProjectEffectiveAISettingsSummary(BaseModel):
    """Project-level effective AI settings preview without per-agent request fanout."""

    project_id: str
    keeper: EffectiveAgentAISettings | None = None
    scout_total: int = 0
    scout_groups: list[EffectiveAISettingsGroup] = Field(default_factory=list)
    scout_exceptions: list[EffectiveAgentAISettings] = Field(default_factory=list)


class AuthorizedUser(BaseModel):
    """Platform authorized user."""

    username: str
    name: str | None = None
    role: Literal["pm", "admin"]
    status: Literal["pending_activation", "active", "disabled"] = "active"
    activation_expires_at: datetime | None = None
    status_changed_at: datetime | None = None
    status_changed_by: str | None = None
    feishu_user_id: str | None = None
    invited_by: str | None = None
    created_at: datetime


class InviteCodeInfo(BaseModel):
    """Invite code information."""

    code: str
    created_by: str
    used_by: str | None = None
    used_at: datetime | None = None
    expires_at: datetime
    status: Literal["active", "used", "expired"]


class CreateInviteCodeRequest(BaseModel):
    """Request to create a new invite code."""

    expires_in_hours: int = Field(default=72, ge=1, le=720)  # 1 hour to 30 days


class AddUserRequest(BaseModel):
    """Request to add an authorized user."""

    username: str = Field(min_length=3, max_length=128)
    password: str | None = Field(default=None, min_length=8)
    role: Literal["pm", "admin"] = "pm"
    activation_mode: Literal["pending_activation", "active"] = "pending_activation"


class AddUserResponse(BaseModel):
    """Result of creating an authorized user from the admin UI."""

    user: AuthorizedUser
    activation_url: str | None = None


class ReissueActivationResponse(BaseModel):
    """Result of reissuing a dashboard activation link."""

    user: AuthorizedUser
    activation_url: str


class UpdateUserStatusRequest(BaseModel):
    """Admin request to change one platform user's lifecycle status."""

    status: Literal["disabled", "active", "pending_activation"]


class UpdateUserStatusResponse(BaseModel):
    """Result of changing one platform user's lifecycle status."""

    user: AuthorizedUser
    activation_url: str | None = None


class ArchiveOrphanedProjectsRequest(BaseModel):
    """Admin request to archive stale projects whose runtime config is missing."""

    project_ids: list[str] = Field(min_length=1)

    @field_validator("project_ids")
    @classmethod
    def validate_project_ids(cls, value: list[str]) -> list[str]:
        normalized_ids = [
            project_id.strip() for project_id in value if project_id.strip()
        ]
        if len(normalized_ids) != len(value):
            raise ValueError("project_ids must not contain blank values")
        if len(set(normalized_ids)) != len(normalized_ids):
            raise ValueError("project_ids must not contain duplicates")
        return normalized_ids


class ArchivedOrphanedProjectResult(BaseModel):
    """One orphaned project row that was archived successfully."""

    project_id: str
    project_name: str


class SkippedOrphanedProjectResult(BaseModel):
    """One requested project that was skipped during orphaned-project archival."""

    project_id: str
    project_name: str | None = None
    reason: Literal[
        "project_not_found",
        "already_archived",
        "not_active",
        "runtime_config_present",
        "not_currently_orphaned",
    ]
    message: str


class ArchiveOrphanedProjectsResponse(BaseModel):
    """Admin result for archiving one or more stale runtime projects."""

    archived_projects: list[ArchivedOrphanedProjectResult] = Field(default_factory=list)
    skipped_projects: list[SkippedOrphanedProjectResult] = Field(default_factory=list)
    archived_project_ids: list[str] = Field(default_factory=list)
    skipped_project_ids: list[str] = Field(default_factory=list)
    audit_change_id: str | None = None
    audit_agent_id: str | None = None


class UpdateUserFeishuBindingRequest(BaseModel):
    """Admin request to update a platform user's Feishu binding."""

    feishu_user_id: str | None = Field(default=None, max_length=128)


class KeeperPairingCodeInfo(BaseModel):
    """One-time code used to bind a PM's Feishu account to a project Keeper bot."""

    code: str
    project_id: str
    expires_at: datetime
    status: Literal["active", "used", "expired"]


class LoginRequest(BaseModel):
    """Request to log in with username and password."""

    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    """Request to change the current user's password."""

    current_password: str
    new_password: str = Field(min_length=8)


class ActivateAccountRequest(BaseModel):
    """Request to activate a pending account after invite redemption."""

    token: str = Field(min_length=8)
    username: str = Field(min_length=3, max_length=128)
    password: str = Field(min_length=8)
    name: str | None = Field(default=None, max_length=128)


class ActivateAccountResponse(BaseModel):
    """Result of successfully activating a pending account."""

    message: str
    username: str


class BindExistingAccountRequest(BaseModel):
    """Bind a pending admission to an existing active platform account."""

    token: str = Field(min_length=8)
    username: str = Field(min_length=3, max_length=128)
    password: str = Field(min_length=8)


class BindExistingAccountResponse(BaseModel):
    """Result of successfully binding a pending admission to an existing account."""

    message: str
    username: str


class MessageResponse(BaseModel):
    """Simple success payload carrying one human-readable message."""

    message: str


class ActivationStatusResponse(BaseModel):
    """Status of an activation token before showing the activation form."""

    status: Literal["pending_activation", "already_activated", "invalid_or_expired"]
    message: str
    username: str | None = None


class ResetPasswordRequest(BaseModel):
    """Admin request to reset another user's password (no current password required)."""

    new_password: str = Field(min_length=8)


class TemplateInfo(BaseModel):
    """Summary of an available project template (public, no auth required)."""

    key: str
    name: str
    description: str


class TokenUsageDayRow(BaseModel):
    """Aggregated token consumption for one model on one calendar day."""

    date: str  # ISO date string, e.g. "2026-05-26"
    model: str
    input_tokens: int
    output_tokens: int


class TokenUsageScopeRow(BaseModel):
    """Aggregated token consumption for one scope (agent/session) and model."""

    scope_id: str
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    request_count: int
    error_count: int = 0
    estimated_cost_usd: float | None = None


class CreateProjectRequest(BaseModel):
    """Request to create a new project from the Dashboard."""

    project_name: str = Field(min_length=1, max_length=128)
    keywords: list[str] = Field(default_factory=list)
    template_name: str | None = None


class ChannelInfo(BaseModel):
    """A configured Feishu App channel for a project (secret is never exposed)."""

    channel_id: str
    feishu_app_id: str
    label: str | None = None
    is_keeper: bool = False  # True = PM uses this channel to talk to Keeper


class CreateChannelRequest(BaseModel):
    """Request to add a new Feishu channel to a project."""

    feishu_app_id: str = Field(min_length=1, max_length=128)
    app_secret: str = Field(min_length=1)
    label: str | None = Field(default=None, max_length=128)


class UpdateChannelRequest(BaseModel):
    """Request to update an existing channel's credentials or label.

    app_secret is required when feishu_app_id changes; optional for label-only edits.
    """

    feishu_app_id: str | None = Field(default=None, min_length=1, max_length=128)
    app_secret: str | None = Field(default=None, min_length=1)
    label: str | None = Field(default=None, max_length=128)


class TestChannelRequest(BaseModel):
    """Request to test Feishu credentials without saving them."""

    app_id: str
    app_secret: str


class TestChannelResponse(BaseModel):
    """Result of testing Feishu credentials."""

    valid: bool
    message: str


class CreateScoutRequest(BaseModel):
    """Request to create a Scout binding from the Dashboard."""

    chat_id: str = Field(min_length=1)  # Feishu group chat_id (oc_xxxxxxxx)
    group_name: str = Field(min_length=1, max_length=128)
    group_type: Literal["internal", "client"] = "internal"
    role_description: str = Field(min_length=1)
    channel_id: str  # which ProjectChannel serves this Scout


class UpdateScoutRequest(BaseModel):
    """Request to update an existing Scout's configuration.

    All fields optional — only provided fields are updated.
    Changing chat_id updates the routing key; the old config files on disk
    are kept at their original path (config_path is updated in the DB).
    """

    chat_id: str | None = Field(default=None, min_length=1)
    group_name: str | None = Field(default=None, min_length=1, max_length=128)
    group_type: Literal["internal", "client"] | None = None
    role_description: str | None = Field(default=None, min_length=1)
    channel_id: str | None = None


# ============================================================================
# Auth Types
# ============================================================================


class ConversationSessionListItem(BaseModel):
    """Summary row for one stored conversation session."""

    session_id: str
    project_id: str
    agent_id: str
    agent_role: Literal["keeper", "scout", "queen", "worker"] | str
    source: Literal["feishu_private", "feishu_group", "web_direct", "web_group"]
    counterparty_id: str | None = None
    counterparty_name: str | None = None
    group_id: str | None = None
    status: str
    message_count: int
    started_at: datetime
    last_message_at: datetime
    last_trace_id: str | None = None


class ConversationMessageItem(BaseModel):
    """One message within a stored conversation transcript."""

    message_id: str
    session_id: str
    project_id: str
    agent_id: str
    run_id: str | None = None
    trace_id: str | None = None
    role: Literal["user", "assistant", "tool", "system"] | str
    sender_id: str | None = None
    sender_name: str | None = None
    content_text: str
    content_json: FlatMap = Field(default_factory=dict)
    message_source_id: str | None = None
    created_at: datetime


class ConversationMessagePage(BaseModel):
    """One paginated slice of a conversation transcript."""

    session_id: str
    project_id: str
    messages: list[ConversationMessageItem]
    has_more_before: bool = False


class ConversationSessionDetail(ConversationSessionListItem):
    """Full transcript view for one conversation session."""

    messages: list[ConversationMessageItem]


class LocalChatRoomSummary(BaseModel):
    """Summary row for one Local Chat Scout room."""

    room_id: str
    project_id: str
    room_name: str
    scout_agent_id: str
    source: Literal["web_group"] = "web_group"
    transcript_session_id: str | None = None
    message_count: int = 0
    last_trace_id: str | None = None
    last_message_at: datetime | None = None
    created_at: datetime


class LocalChatRoomDetail(LocalChatRoomSummary):
    """Full Local Chat Scout room transcript."""

    messages: list[ConversationMessageItem] = Field(default_factory=list)


class CreateLocalChatRoomRequest(BaseModel):
    """Create one Local Chat Scout room."""

    room_name: str = Field(min_length=1, max_length=128)
    role_description: str | None = Field(default=None, min_length=1, max_length=4000)


class PostLocalChatRoomMessageRequest(BaseModel):
    """Post one explicit-actor message into a Local Chat Scout room."""

    sender_id: str = Field(min_length=1, max_length=160)
    sender_name: str = Field(min_length=1, max_length=160)
    content_text: str = Field(min_length=1, max_length=20000)


class PostSessionMessageRequest(BaseModel):
    """Post one user-authored message from the dashboard into a Keeper session."""

    content_text: str = Field(min_length=1, max_length=20000)


# ============================================================================
# Trace / Span Types
# ============================================================================


class SpanDetail(BaseModel):
    """One span within a trace."""

    span_id: str
    parent_span_id: str | None = None
    operation: str
    status: str
    start_time: datetime
    duration_ms: int
    attributes: FlatMap = Field(default_factory=dict)


class TraceListItem(BaseModel):
    """Summary of one root span for the trace list view."""

    trace_id: str
    agent_id: str
    operation: str
    status: str
    duration_ms: int
    created_at: datetime


class TraceDetail(BaseModel):
    """Full trace with all child spans."""

    trace_id: str
    project_id: str
    spans: list[SpanDetail]


class AgentRunListItem(BaseModel):
    """Summary of one persisted HiveAgent.run() invocation."""

    run_id: str
    trace_id: str | None = None
    project_id: str
    agent_id: str
    role: str
    invocation_source: str
    sender_name: str | None = None
    status: str
    llm_calls: int
    tool_calls: int
    total_input_tokens: int
    total_output_tokens: int
    duration_ms: int | None = None
    started_at: datetime
    finished_at: datetime | None = None


class AgentRunPage(BaseModel):
    """Paginated runtime invocation summaries with an exact filtered total."""

    items: list[AgentRunListItem] = Field(default_factory=list)
    total_count: int


class AgentRunEventItem(BaseModel):
    """One ordered runtime event inside an agent run."""

    sequence_no: int
    category: str
    event_type: str
    payload: JsonMap = Field(default_factory=dict)
    created_at: datetime


class AgentRunDetail(AgentRunListItem):
    """Detailed view of one agent run with events and correlated spans."""

    error_message: str | None = None
    events: list[AgentRunEventItem]
    spans: list[SpanDetail]


class RuntimeApprovalResumeRequest(BaseModel):
    """Operator decision for resuming one approval-interrupted runtime run."""

    approval_request_id: str
    tool_use_id: str
    status: Literal["approved", "rejected", "expired", "requires_more_context", "superseded", "failed"]
    model_visible_message: str | None = None
    reason: str = ""
    audit_metadata: dict[str, str] = Field(default_factory=dict)
    session_id: str | None = None


class RuntimeApprovalResumeResponse(BaseModel):
    """Bounded response after a runtime approval resume attempt."""

    run_id: str
    project_id: str
    agent_id: str
    status: Literal["resumed", "already_recorded", "expired"]
    reply: str
    message: str


class ToolArtifactListItem(BaseModel):
    """Stored oversized tool or skill output linked to one agent run."""

    artifact_id: str
    run_id: str
    trace_id: str | None = None
    project_id: str
    agent_id: str
    tool_use_id: str | None = None
    tool_name: str
    execution_context: Literal["tool", "skill"]
    execution_name: str
    artifact_class: str
    summary_text: str
    raw_size_chars: int
    content_sha256: str
    metadata: FlatMap = Field(default_factory=dict)
    created_at: datetime


class ToolArtifactDetail(ToolArtifactListItem):
    """Full persisted content for one oversized tool or skill output."""

    full_content: str


# ============================================================================
# Capability Bundle Types
# ============================================================================

type CapabilityBundleAssignmentType = Literal["project", "agent"]


class CapabilityBundleRecord(BaseModel):
    """One named capability bundle exposed to operators."""

    bundle_id: str
    display_name: str
    description: str
    capability_ids: list[str] = Field(default_factory=list)
    suggested_extension_ids: list[str] = Field(default_factory=list)


class ListCapabilityBundlesResponse(BaseModel):
    """Capability bundle listing for future dashboard assignment flows."""

    items: list[CapabilityBundleRecord] = Field(default_factory=list)
    total: int = 0


class ProjectCapabilityBundleAssignment(BaseModel):
    """One capability bundle assignment to a project or agent target."""

    project_id: str
    bundle_id: str
    assignment_type: CapabilityBundleAssignmentType
    agent_id: str | None = None
    capability_ids: list[str] = Field(default_factory=list)
    assigned_at: datetime
    assigned_by: str


class AssignCapabilityBundleRequest(BaseModel):
    """Request to assign one named capability bundle."""

    project_id: str = Field(min_length=1, max_length=64)
    bundle_id: str = Field(min_length=3, max_length=120)
    assignment_type: CapabilityBundleAssignmentType
    agent_id: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def validate_target_shape(self) -> "AssignCapabilityBundleRequest":
        if self.assignment_type == "agent" and not self.agent_id:
            raise ValueError("agent_id is required for agent assignments.")
        if self.assignment_type != "agent" and self.agent_id is not None:
            raise ValueError(
                "agent_id must be omitted unless assignment_type is 'agent'."
            )
        return self


# ============================================================================
# Extension Hub Types
# ============================================================================


type MarketplaceSourceType = Literal[
    "built_in",
    "community_registry",
    "private_registry",
    "local_upload",
]

type ExtensionInstallState = Literal["installed", "failed", "pending", "removed"]

type ExtensionTrustTier = Literal[
    "first_party",
    "verified_public",
    "private_signed",
    "private_unreviewed",
    "experimental",
]

type ExtensionRuntime = Literal["builtin", "sandboxed_package", "remote_plugin"]

type ExtensionKind = Literal["plugin", "skill_pack", "bundle", "blueprint"]
type ExtensionAssignmentType = Literal["project", "agent", "blueprint_default"]
type PlatformExtensionVisibility = Literal["hidden", "internal", "published"]


class ExtensionCatalogRecord(BaseModel):
    """One extension entry exposed through the dashboard Extension Hub."""

    extension_id: str
    extension_type: ExtensionKind
    version: str
    publisher: str
    display_name: str
    description: str
    source_type: MarketplaceSourceType
    source_id: str
    trust_tier: ExtensionTrustTier
    review_status: str
    runtime: ExtensionRuntime
    supported_channel_providers: list[str] = Field(default_factory=list)
    capabilities_provided: list[str] = Field(default_factory=list)
    capabilities_required: list[str] = Field(default_factory=list)
    install_ref: str | None = None
    docs_url: str | None = None


class InstalledExtensionRecord(BaseModel):
    """Local operational install state for one extension."""

    extension_id: str
    version: str
    installed_from_source_id: str
    installed_from_source_type: MarketplaceSourceType
    install_state: ExtensionInstallState
    enabled: bool
    installed_at: datetime
    installed_by: str
    local_runtime_ref: str | None = None
    error: str | None = None


class MarketplaceSourceRecord(BaseModel):
    """One configured marketplace source exposed to dashboard operators."""

    source_id: str
    source_type: MarketplaceSourceType
    display_name: str
    base_url: str | None = None
    enabled: bool = True
    priority: int = 100
    requires_auth: bool = False
    last_sync_at: datetime | None = None
    last_sync_status: str | None = None


class ListExtensionCatalogResponse(BaseModel):
    """Merged extension catalog response for the dashboard Extension Hub."""

    items: list[ExtensionCatalogRecord] = Field(default_factory=list)
    total: int = 0


class ListInstalledExtensionsResponse(BaseModel):
    """Local install-state response for the Extension Hub."""

    items: list[InstalledExtensionRecord] = Field(default_factory=list)


class ListMarketplaceSourcesResponse(BaseModel):
    """Configured marketplace sources and their latest sync state."""

    items: list[MarketplaceSourceRecord] = Field(default_factory=list)


class PlatformExtensionEntitlementRights(BaseModel):
    """PM-facing rights for one platform-entitled extension."""

    can_assign: bool = True
    can_edit_local_copy: bool = True
    can_pin_version: bool = True
    can_upgrade_version: bool = True
    can_override_source: bool = False
    can_promote_shared: bool = False


class PlatformExtensionEntitlementRecord(BaseModel):
    """One PM-specific platform usage entitlement for an extension."""

    extension_id: str
    operator_user_id: str
    rights: PlatformExtensionEntitlementRights = Field(
        default_factory=PlatformExtensionEntitlementRights
    )
    created_at: datetime
    updated_at: datetime
    updated_by: str


class PlatformExtensionGovernanceRecord(BaseModel):
    """Admin-managed platform visibility state for one extension."""

    extension_id: str
    visibility: PlatformExtensionVisibility = "hidden"
    entitled_operator_user_ids: list[str] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    updated_by: str | None = None


class UpdatePlatformExtensionGovernanceRequest(BaseModel):
    """Admin payload to replace platform visibility.

    `entitled_operator_user_ids` is accepted as a deprecated compatibility field
    for older clients, but entitlement rows are managed only by the dedicated
    `/api/extensions/entitlements` endpoints.
    """

    visibility: PlatformExtensionVisibility
    entitled_operator_user_ids: list[str] | None = None


class UpdatePlatformExtensionEntitlementRequest(BaseModel):
    """Admin payload to create or replace one PM usage entitlement."""

    rights: PlatformExtensionEntitlementRights = Field(
        default_factory=PlatformExtensionEntitlementRights
    )


class ListPlatformExtensionEntitlementsResponse(BaseModel):
    """Admin platform extension entitlement listing."""

    items: list[PlatformExtensionEntitlementRecord] = Field(default_factory=list)
    total: int = 0


class ListPlatformExtensionGovernanceResponse(BaseModel):
    """Admin platform extension governance listing."""

    items: list[PlatformExtensionGovernanceRecord] = Field(default_factory=list)
    total: int = 0


class VisibleExtensionCatalogItem(BaseModel):
    """One platform-visible extension for the current PM."""

    catalog: ExtensionCatalogRecord
    governance: PlatformExtensionGovernanceRecord
    entitlement: PlatformExtensionEntitlementRecord | None = None
    request_access_required: bool = False


class ListVisibleExtensionCatalogResponse(BaseModel):
    """Role-aware platform-visible extension discovery response."""

    items: list[VisibleExtensionCatalogItem] = Field(default_factory=list)
    total: int = 0


class InstallExtensionRequest(BaseModel):
    """Request to install one extension from a known local source."""

    source_id: str = Field(min_length=1, max_length=120)
    extension_id: str = Field(min_length=3, max_length=120)
    version: str = Field(min_length=1, max_length=64)


class InstallExtensionResponse(BaseModel):
    """Result of a local extension install action."""

    extension_id: str
    version: str
    install_state: ExtensionInstallState


class SyncMarketplaceSourceResponse(BaseModel):
    """Result of syncing one marketplace source into local storage."""

    source_id: str
    accepted: bool
    status: str
    imported_count: int = 0
    synced_at: datetime | None = None


class SetExtensionEnabledRequest(BaseModel):
    """Request to enable or disable one installed extension."""

    enabled: bool


class SetExtensionEnabledResponse(BaseModel):
    """Result of toggling the enabled state for an installed extension."""

    extension_id: str
    version: str
    install_state: ExtensionInstallState
    enabled: bool


class ProjectExtensionAuthorizationRights(BaseModel):
    """Deprecated compatibility alias for legacy project-scoped authorization rights."""

    can_assign: bool = True
    can_edit_local_copy: bool = True
    can_pin_version: bool = True
    can_upgrade_version: bool = True
    can_override_source: bool = False
    can_promote_shared: bool = False


class ProjectExtensionAuthorizationRecord(BaseModel):
    """Stored authorization row for one project extension and optional PM subject."""

    project_id: str
    extension_id: str
    operator_user_id: str | None = None
    rights: ProjectExtensionAuthorizationRights
    created_at: datetime
    updated_at: datetime
    updated_by: str


class ProjectExtensionAuthorizationUpdateRequest(BaseModel):
    """Admin payload to create or replace one project-scoped extension authorization."""

    operator_user_id: str | None = Field(default=None, max_length=128)
    rights: ProjectExtensionAuthorizationRights = Field(
        default_factory=ProjectExtensionAuthorizationRights
    )


class ListProjectExtensionAuthorizationsResponse(BaseModel):
    """Project-scoped extension authorization listing."""

    items: list[ProjectExtensionAuthorizationRecord] = Field(default_factory=list)
    total: int


class ProjectExtensionAssignment(BaseModel):
    """One extension assignment to a project or agent target."""

    project_id: str
    extension_id: str
    version: str
    assignment_type: ExtensionAssignmentType
    agent_id: str | None = None
    enabled: bool = True
    assigned_at: datetime
    assigned_by: str


class AuthorizedProjectExtensionItem(BaseModel):
    """One PM-usable project extension with user entitlement, install, and assignment context."""

    catalog: ExtensionCatalogRecord
    installed: InstalledExtensionRecord | None = None
    entitlement: PlatformExtensionEntitlementRecord
    assignments: list[ProjectExtensionAssignment] = Field(default_factory=list)


class ListAuthorizedProjectExtensionsResponse(BaseModel):
    """Project-scoped list of extensions visible to the current operator."""

    project_id: str
    items: list[AuthorizedProjectExtensionItem] = Field(default_factory=list)
    total: int


class AssignExtensionRequest(BaseModel):
    """Request to assign an installed extension to a project or agent."""

    project_id: str = Field(min_length=1, max_length=64)
    extension_id: str = Field(min_length=3, max_length=120)
    version: str = Field(min_length=1, max_length=64)
    assignment_type: ExtensionAssignmentType
    agent_id: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def validate_target_shape(self) -> "AssignExtensionRequest":
        if self.assignment_type == "agent" and not self.agent_id:
            raise ValueError("agent_id is required for agent assignments.")
        if self.assignment_type != "agent" and self.agent_id is not None:
            raise ValueError(
                "agent_id must be omitted unless assignment_type is 'agent'."
            )
        return self


class UpdateExtensionAssignmentVersionRequest(BaseModel):
    """Request to pin or upgrade one extension assignment for a project target."""

    project_id: str = Field(min_length=1, max_length=64)
    extension_id: str = Field(min_length=3, max_length=120)
    target_version: str = Field(min_length=1, max_length=64)
    assignment_type: Literal["project", "agent"]
    agent_id: str | None = Field(default=None, max_length=128)
    conflict_action: Literal["cancel", "overwrite"] | None = None

    @model_validator(mode="after")
    def validate_target_shape(self) -> "UpdateExtensionAssignmentVersionRequest":
        if self.assignment_type == "agent" and not self.agent_id:
            raise ValueError("agent_id is required for agent assignments.")
        if self.assignment_type != "agent" and self.agent_id is not None:
            raise ValueError(
                "agent_id must be omitted unless assignment_type is 'agent'."
            )
        return self


class UpdateExtensionAssignmentVersionResponse(BaseModel):
    """Result of one extension-context project version pin or upgrade action."""

    project_id: str
    extension_id: str
    assignment_type: Literal["project", "agent"]
    agent_id: str | None = None
    target_agent_id: str
    target_agent_role: Literal["keeper", "scout"]
    group_id: str | None = None
    previous_version: str
    version: str
    installed_version: str
    status: Literal["updated", "already_at_version", "conflict"]
    message: str
    affected_local_copies: list[InstalledSkillAssignmentInfo] = Field(default_factory=list)
    supported_conflict_actions: list[Literal["cancel", "overwrite"]] = Field(default_factory=list)


class UnassignExtensionRequest(BaseModel):
    """Request to revoke one extension assignment from a project or agent."""

    project_id: str = Field(min_length=1, max_length=64)
    extension_id: str = Field(min_length=3, max_length=120)
    assignment_type: Literal["project", "agent"]
    agent_id: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def validate_target_shape(self) -> "UnassignExtensionRequest":
        if self.assignment_type == "agent" and not self.agent_id:
            raise ValueError("agent_id is required for agent assignments.")
        if self.assignment_type != "agent" and self.agent_id is not None:
            raise ValueError(
                "agent_id must be omitted unless assignment_type is 'agent'."
            )
        return self


# ============================================================================
# Sandbox Dev Task Types
# ============================================================================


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
    """Typed response model for one dev-task lifecycle event."""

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
    """Typed response model for one sandbox dev task."""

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
    """Typed payload for approving or rejecting one sandbox dev task patch."""

    approved: bool
    approved_by: str = Field(min_length=1, max_length=128)
    comment: str | None = Field(default=None, max_length=1000)


class DevTaskArtifactInfo(BaseModel):
    """Typed metadata for one sandbox task artifact."""

    artifact_id: str
    kind: str
    path: str
    size_bytes: int
    summary: str | None = None
    metadata: JsonMap = Field(default_factory=dict)


class DevTaskArtifactContent(BaseModel):
    """Typed response for one sandbox artifact payload."""

    artifact_id: str
    kind: str
    encoding: Literal["utf-8", "base64"]
    content: str
    size_bytes: int
    metadata: JsonMap = Field(default_factory=dict)


# ============================================================================
# Sandbox Runtime Event Types
# ============================================================================


class DevTaskLifecycleEventPayload(BaseModel):
    """Lifecycle status update for one sandbox dev task."""

    status: Literal["queued", "running", "completed", "failed", "cancelled", "stale"]
    backend: str
    phase: str | None = Field(default=None, max_length=64)
    phase_label: str | None = Field(default=None, max_length=160)
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    checkpoint_sequence_no: int | None = Field(default=None, ge=1)
    durable: bool = False
    checkpoint_payload: JsonMap = Field(default_factory=dict)
    summary: str | None = None
    error: str | None = None
    terminal: bool = False


class DevTaskLogEventPayload(BaseModel):
    """One stdout/stderr line emitted by the sandbox backend."""

    line: str
    line_no: int


class DevTaskArtifactReadyPayload(BaseModel):
    """Metadata announcing that one sandbox artifact is ready to inspect."""

    artifact_id: str
    kind: Literal["patch", "changed_files", "command_log", "test_summary", "summary"]
    path: str
    size_bytes: int
    summary: str | None = None


class DevTaskLifecycleEventInfo(BaseModel):
    """Typed lifecycle event envelope for a sandbox dev task."""

    sequence_no: int
    event_kind: Literal["lifecycle"]
    created_at: datetime
    payload: DevTaskLifecycleEventPayload


class DevTaskStdoutEventInfo(BaseModel):
    """Typed stdout event envelope for a sandbox dev task."""

    sequence_no: int
    event_kind: Literal["stdout"]
    created_at: datetime
    payload: DevTaskLogEventPayload


class DevTaskStderrEventInfo(BaseModel):
    """Typed stderr event envelope for a sandbox dev task."""

    sequence_no: int
    event_kind: Literal["stderr"]
    created_at: datetime
    payload: DevTaskLogEventPayload


class DevTaskArtifactReadyEventInfo(BaseModel):
    """Typed artifact announcement envelope for a sandbox dev task."""

    sequence_no: int
    event_kind: Literal["artifact_ready"]
    created_at: datetime
    payload: DevTaskArtifactReadyPayload


type DevTaskRuntimeEventInfo = Annotated[
    DevTaskLifecycleEventInfo
    | DevTaskStdoutEventInfo
    | DevTaskStderrEventInfo
    | DevTaskArtifactReadyEventInfo,
    Field(discriminator="event_kind"),
]


class DevTaskRuntimeEventPage(BaseModel):
    """Incremental page of typed sandbox runtime events."""

    items: list[DevTaskRuntimeEventInfo] = Field(default_factory=list)
    next_after: int = 0


class WorkRunCreateRequest(BaseModel):
    """Semantic payload for creating one sandbox-backed Work Run."""

    project_id: str = Field(min_length=1, max_length=64)
    requested_by: str = Field(min_length=1, max_length=128)
    requested_via_agent_id: str = Field(min_length=1, max_length=128)
    backend: Literal["codex"]
    run_kind: str = Field(min_length=1, max_length=64)
    network_mode: Literal["disabled", "allowlisted"] = "disabled"
    recipe_id: str | None = Field(default=None, max_length=120)
    execution_profile_id: str | None = Field(default=None, max_length=120)
    target_paths: list[str] = Field(default_factory=list)
    prompt: str = Field(min_length=1)
    acceptance_criteria: list[str] = Field(default_factory=list)
    execution_intent: JsonMap = Field(default_factory=dict)
    workspace_path: str | None = None
    workspace_archive_b64: str | None = None


class OperationalActionWorkRunIntent(BaseModel):
    """Safe Work Run creation intent derived from a governed operational action."""

    proposal_id: str
    project_id: str
    action_type: str
    work_run_request: WorkRunCreateRequest
    source_refs: list[JsonMap] = Field(default_factory=list)
    safety_notes: list[str] = Field(default_factory=list)


class WorkRunInfo(BaseModel):
    """Semantic Work Run view over existing sandbox task records."""

    work_run_id: str
    project_id: str
    requested_by: str
    requested_via_agent_id: str
    backend: str
    run_kind: str
    status: str
    review_status: str
    network_mode: str
    recipe_id: str | None = None
    execution_profile_id: str | None = None
    workspace_path: str | None = None
    target_paths: list[str] = Field(default_factory=list)
    prompt: str
    acceptance_criteria: list[str] = Field(default_factory=list)
    execution_intent: JsonMap = Field(default_factory=dict)
    result_summary: str | None = None
    artifact_manifest: JsonMap = Field(default_factory=dict)
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    latest_event: DevTaskEventInfo | None = None
    runtime: DevTaskRuntimeInfo | None = None


class WorkRunReviewRequest(BaseModel):
    """Governed review request for a Work Run result or patch."""

    action: Literal["accept", "reject", "request_changes", "publish", "apply_patch"]
    reviewed_by: str = Field(min_length=1, max_length=128)
    comment: str | None = Field(default=None, max_length=1000)


class WorkRunArtifactInfo(BaseModel):
    """Typed metadata for one Work Run artifact."""

    artifact_id: str
    artifact_kind: str
    path: str
    size_bytes: int
    summary: str | None = None
    metadata: JsonMap = Field(default_factory=dict)


class WorkRunArtifactContent(BaseModel):
    """Typed response for one Work Run artifact payload."""

    artifact_id: str
    artifact_kind: str
    encoding: Literal["utf-8", "base64"]
    content: str
    size_bytes: int
    metadata: JsonMap = Field(default_factory=dict)


class WorkRunRuntimeEventPage(BaseModel):
    """Incremental page of sandbox runtime events using Work Run terminology."""

    items: list[DevTaskRuntimeEventInfo] = Field(default_factory=list)
    next_after: int = 0


class CurrentUser(BaseModel):
    """Current authenticated user info."""

    username: str
    role: Literal["pm", "admin"]
    projects: list[str]  # project_ids the user has access to
