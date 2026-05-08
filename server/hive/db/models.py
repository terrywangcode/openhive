"""SQLAlchemy ORM models for all Hive platform tables.

Core design constraint: no business-specific enum values in Core tables.
Fields like ``signal_type`` and ``severity`` are plain VARCHAR; concrete
values are defined by Plugin/Skill layers.
"""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.sql import func
from sqlalchemy.types import UserDefinedType


class VectorType(UserDefinedType):
    cache_ok = True

    def __init__(self, dimensions: int) -> None:
        self.dimensions = dimensions

    def get_col_spec(self, **_) -> str:
        return f"vector({self.dimensions})"

    def bind_processor(self, dialect):
        def process(value):
            if value is None:
                return None
            return "[" + ",".join(str(float(item)) for item in value) + "]"

        return process

    def result_processor(self, dialect, coltype):
        def process(value):
            if value is None:
                return None
            if isinstance(value, list):
                return value
            stripped = str(value).strip()
            if not stripped:
                return []
            if stripped[0] == "[" and stripped[-1] == "]":
                stripped = stripped[1:-1]
            if not stripped:
                return []
            return [float(item) for item in stripped.split(",")]

        return process


class TSVectorType(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **_) -> str:
        return "tsvector"


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------------
# projects
# ---------------------------------------------------------------------------


class Project(Base):
    __tablename__ = "projects"

    id = Column(String(64), primary_key=True)
    name = Column(String(128), nullable=False)
    status = Column(String(20), nullable=False, default="active")
    # Canonical project owner field: platform username, not a Feishu user ID.
    pm_user_id = Column(String(128), nullable=True)
    config_path = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)  # NULL = active


# ---------------------------------------------------------------------------
# project_channels — per-project Feishu App credentials (N per project)
# ---------------------------------------------------------------------------


class ProjectChannel(Base):
    __tablename__ = "project_channels"

    id = Column(String(64), primary_key=True)  # uuid4
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    feishu_app_id = Column(String(128), nullable=False)
    feishu_app_secret_enc = Column(Text, nullable=False)  # Fernet-encrypted
    label = Column(String(128), nullable=True)  # human-readable, e.g. "采集Bot"
    # True = PM uses this channel to talk to Keeper
    is_keeper = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("project_id", "feishu_app_id", name="uq_channel_project_app"),
        Index("idx_channels_project", "project_id"),
    )


# ---------------------------------------------------------------------------
# agents
# ---------------------------------------------------------------------------


class Agent(Base):
    __tablename__ = "agents"

    id = Column(String(128), primary_key=True)  # "keeper:project_alpha" | "scout:project_alpha:group_xxx"
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    role = Column(String(20), nullable=False)  # keeper | scout
    group_id = Column(String(128), nullable=True)
    config_path = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="active")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)  # NULL = active

    __table_args__ = (
        Index("idx_agents_project", "project_id"),
        Index("idx_agents_group", "group_id"),
    )


# ---------------------------------------------------------------------------
# groups
# ---------------------------------------------------------------------------


class Group(Base):
    __tablename__ = "groups"

    id = Column(String(64), primary_key=True)  # uuid4
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    chat_id = Column(String(128), nullable=False)  # Feishu group chat_id
    channel_id = Column(String(64), ForeignKey("project_channels.id"), nullable=True)
    feishu_app_id = Column(String(128), nullable=True)  # denorm: which bot serves this group
    name = Column(String(128), nullable=True)
    group_type = Column(String(20), nullable=False, default="internal")
    im_platform = Column(String(20), nullable=False, default="feishu")
    config_path = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)  # NULL = active

    __table_args__ = (
        Index("idx_groups_project", "project_id"),
        UniqueConstraint("chat_id", "channel_id", name="uq_group_chat_channel"),
    )


# ---------------------------------------------------------------------------
# scout_tasks — message deduplication (no checkpoint/resume in MVP)
# ---------------------------------------------------------------------------


class ScoutTask(Base):
    __tablename__ = "scout_tasks"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), nullable=False)
    group_id = Column(String(128), nullable=False)
    agent_id = Column(String(128), nullable=False)
    message_id = Column(String(128), nullable=False, unique=True)
    raw_message = Column(Text, nullable=False)
    sender_id = Column(String(128), nullable=True)
    sender_name = Column(String(128), nullable=True)
    state = Column(String(20), nullable=False, default="pending")
    result = Column(JSONB, default={})
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    completed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("message_id", name="uq_scout_tasks_message_id"),
        Index("idx_scout_tasks_state", "state"),
        Index("idx_scout_tasks_project", "project_id", "state"),
        Index("idx_scout_tasks_group", "group_id", "created_at"),
    )


# ---------------------------------------------------------------------------
# signal_queue — Scout writes, Keeper consumes; storage keeps the legacy table name for migration compatibility
# ---------------------------------------------------------------------------


class SignalQueue(Base):
    __tablename__ = "feedback_queue"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), nullable=False)
    group_id = Column(String(128), nullable=False)
    agent_id = Column(String(128), nullable=True)
    sender_id = Column(String(128), nullable=True)
    sender_name = Column(String(128), nullable=True)
    raw_content = Column(Text, nullable=False)
    signal_type = Column("feedback_type", String(32), nullable=True)  # values defined by Plugin
    severity = Column(String(16), nullable=True)  # values defined by Plugin
    extra = Column("metadata", JSONB, default={})
    processed = Column(Boolean, default=False)
    processed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)  # NULL = active

    __table_args__ = (Index("idx_feedback_project_processed", "project_id", "processed"),)


# ---------------------------------------------------------------------------
# source_bindings / normalized_source_events — deterministic connector ingestion
# ---------------------------------------------------------------------------


class SourceBinding(Base):
    __tablename__ = "source_bindings"

    id = Column(String(64), primary_key=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    connector_id = Column(String(128), nullable=False)
    source_type = Column(String(64), nullable=False)
    external_ref = Column(JSONB, nullable=False, default=dict)
    display_name = Column(String(128), nullable=False)
    pack_ids = Column(JSONB, nullable=False, default=list)
    entity_hint_config = Column(JSONB, nullable=False, default=dict)
    enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)

    __table_args__ = (
        UniqueConstraint("project_id", "connector_id", "external_ref", name="uq_source_bindings_project_external"),
        Index("idx_source_bindings_project_connector", "project_id", "connector_id"),
    )


class NormalizedSourceEvent(Base):
    __tablename__ = "normalized_source_events"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    source_binding_id = Column(String(64), ForeignKey("source_bindings.id"), nullable=True)
    signal_id = Column(BigInteger, nullable=True)
    connector_id = Column(String(128), nullable=False)
    provider = Column(String(64), nullable=False)
    source_event_id = Column(String(160), nullable=False)
    source_thread_id = Column(String(160), nullable=True)
    source_url = Column(Text, nullable=True)
    source_type = Column(String(64), nullable=False)
    occurred_at = Column(DateTime, nullable=False)
    actor = Column(JSONB, nullable=True)
    conversation = Column(JSONB, nullable=True)
    raw_text = Column(Text, nullable=False)
    normalized_text = Column(Text, nullable=False)
    language = Column(String(32), nullable=True)
    entity_hints = Column(JSONB, nullable=False, default=list)
    labels = Column(JSONB, nullable=False, default=list)
    extra = Column("metadata", JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, server_default=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)

    __table_args__ = (
        UniqueConstraint("project_id", "connector_id", "source_event_id", name="uq_source_events_project_event"),
        Index("idx_source_events_project_binding_created", "project_id", "source_binding_id", "created_at"),
        Index("idx_source_events_project_source_created", "project_id", "source_type", "created_at"),
    )


class OperationalSignalPackRun(Base):
    __tablename__ = "operational_signal_pack_runs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    signal_id = Column(BigInteger, nullable=False)
    source_event_id = Column(BigInteger, nullable=True)
    source_binding_id = Column(String(64), nullable=True)
    pack_id = Column(String(128), nullable=False)
    rule_id = Column(String(128), nullable=True)
    status = Column(String(32), nullable=False)
    ledger_key = Column(String(256), nullable=False)
    dedupe_key = Column(String(256), nullable=True)
    proposal_id = Column(BigInteger, nullable=True)
    change_id = Column(BigInteger, nullable=True)
    error_detail = Column(Text, nullable=True)
    extra = Column("metadata", JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("project_id", "ledger_key", name="uq_operational_signal_pack_runs_project_key"),
        Index("idx_operational_signal_pack_runs_project_pack_status", "project_id", "pack_id", "status", "created_at"),
        Index("idx_operational_signal_pack_runs_project_signal", "project_id", "signal_id"),
    )


class OperationalPackInstallation(Base):
    __tablename__ = "operational_pack_installations"

    id = Column(String(64), primary_key=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    pack_id = Column(String(128), nullable=False)
    version = Column(String(64), nullable=False)
    source = Column(String(64), nullable=False, default="builtin")
    display_name = Column(String(160), nullable=False)
    config = Column(JSONB, nullable=False, default=dict)
    installed_by = Column(String(128), nullable=True)
    installed_at = Column(DateTime, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)

    __table_args__ = (
        UniqueConstraint("project_id", "pack_id", name="uq_operational_pack_installations_project_pack"),
        Index("idx_operational_pack_installations_project_enabled", "project_id", "enabled"),
        Index("idx_operational_pack_installations_project_source", "project_id", "source"),
    )


# ---------------------------------------------------------------------------
# connector installations / target bindings — project-scoped connector admin
# ---------------------------------------------------------------------------


class ConnectorInstallation(Base):
    __tablename__ = "connector_installations"

    id = Column(String(64), primary_key=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    connector_id = Column(String(128), nullable=False)
    version = Column(String(64), nullable=False, default="builtin")
    status = Column(String(32), nullable=False, default="enabled")
    installed_by = Column(String(128), nullable=True)
    installed_at = Column(DateTime, nullable=False)
    config = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)

    __table_args__ = (
        UniqueConstraint("project_id", "connector_id", name="uq_connector_installations_project_connector"),
        Index("idx_connector_installations_project_status", "project_id", "status"),
    )


class ConnectorTargetBinding(Base):
    __tablename__ = "connector_target_bindings"

    id = Column(String(64), primary_key=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    connector_id = Column(String(128), nullable=False)
    capability_id = Column(String(128), nullable=False)
    target_type = Column(String(64), nullable=False)
    target_ref = Column(JSONB, nullable=False, default=dict)
    display_name = Column(String(128), nullable=False)
    allowed_actions = Column(JSONB, nullable=False, default=list)
    credential_ref = Column(String(160), nullable=True)
    approval_policy = Column(JSONB, nullable=False, default=dict)
    enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)

    __table_args__ = (
        Index("idx_connector_target_bindings_project_connector", "project_id", "connector_id"),
        Index("idx_connector_target_bindings_project_capability", "project_id", "capability_id"),
        Index("idx_connector_target_bindings_project_enabled", "project_id", "enabled"),
    )


# ---------------------------------------------------------------------------
# project entity registry — generic project data for pack-owned semantics
# ---------------------------------------------------------------------------


class ProjectEntity(Base):
    __tablename__ = "project_entities"

    id = Column(String(64), primary_key=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    entity_type = Column(String(64), nullable=False)
    entity_key = Column(String(128), nullable=False)
    display_name = Column(Text, nullable=False)
    attributes = Column(JSONB, nullable=False, default=dict)
    status = Column(String(32), nullable=False, default="active")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)

    __table_args__ = (
        UniqueConstraint("project_id", "entity_type", "entity_key", name="uq_project_entities_project_type_key"),
        Index("idx_project_entities_project_type_status", "project_id", "entity_type", "status"),
    )


class ProjectEntityAlias(Base):
    __tablename__ = "project_entity_aliases"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    entity_id = Column(String(64), ForeignKey("project_entities.id"), nullable=False)
    alias = Column(Text, nullable=False)
    locale = Column(String(32), nullable=True)
    source = Column(String(64), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)

    __table_args__ = (
        UniqueConstraint("project_id", "entity_id", "alias", name="uq_project_entity_aliases_project_entity_alias"),
        Index("idx_project_entity_aliases_project_alias", "project_id", "alias"),
    )


# ---------------------------------------------------------------------------
# agent_changes — audit log + rollback support
# ---------------------------------------------------------------------------


class AgentChange(Base):
    __tablename__ = "agent_changes"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), nullable=True)  # NULL for platform-level audit events
    agent_id = Column(String(128), nullable=False)
    change_type = Column(String(32), nullable=False)  # prompt_update | config_update | skill_update
    description = Column(Text, nullable=True)
    diff_content = Column(Text, nullable=True)
    git_commit_hash = Column(String(64), nullable=True)
    proposal_risk_level = Column(String(16), nullable=True)
    proposal_auto_apply = Column(Boolean, nullable=True)
    proposal_application_safe = Column(Boolean, nullable=True)
    proposal_metadata = Column(JSONB, nullable=True)
    shadow_test_result = Column(JSONB, nullable=True)
    triggered_by = Column(String(32), nullable=True)
    approved_by = Column(String(128), nullable=True)
    status = Column(String(20), default="applied")
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (Index("idx_agent_changes_project", "project_id", "created_at"),)


# ---------------------------------------------------------------------------
# operational action platform — first-class exception/action/audit records
# ---------------------------------------------------------------------------


class OperationalFinding(Base):
    __tablename__ = "operational_findings"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    finding_key = Column(String(128), nullable=False)
    source_pack_id = Column(String(128), nullable=True)
    rule_id = Column(String(128), nullable=True)
    title = Column(Text, nullable=False)
    summary = Column(Text, nullable=False)
    severity = Column(String(16), nullable=False)
    confidence = Column(Numeric, nullable=True)
    subject_kind = Column(String(64), nullable=True)
    subject_label = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="open")
    evidence = Column(JSONB, nullable=False, default=dict)
    extra = Column("metadata", JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime, nullable=True, default=None)

    __table_args__ = (
        UniqueConstraint("project_id", "finding_key", name="uq_operational_findings_project_key"),
        Index("idx_operational_findings_project_status_created", "project_id", "status", "created_at"),
    )


class OperationalActionProposal(Base):
    __tablename__ = "operational_action_proposals"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    finding_id = Column(BigInteger, ForeignKey("operational_findings.id"), nullable=True)
    change_id = Column(BigInteger, ForeignKey("agent_changes.id"), nullable=True)
    proposal_key = Column(String(128), nullable=False)
    action_type = Column(String(128), nullable=False)
    title = Column(Text, nullable=False)
    summary = Column(Text, nullable=False)
    target = Column(JSONB, nullable=False, default=dict)
    payload = Column(JSONB, nullable=False, default=dict)
    approval_policy = Column(JSONB, nullable=False, default=dict)
    status = Column(String(32), nullable=False, default="pending")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("project_id", "proposal_key", name="uq_operational_action_proposals_project_key"),
        Index("idx_operational_action_proposals_project_status_created", "project_id", "status", "created_at"),
        Index("idx_operational_action_proposals_project_change", "project_id", "change_id"),
    )


class OperationalActionExecution(Base):
    __tablename__ = "operational_action_executions"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    proposal_id = Column(BigInteger, ForeignKey("operational_action_proposals.id"), nullable=False)
    change_id = Column(BigInteger, ForeignKey("agent_changes.id"), nullable=True)
    connector_id = Column(String(128), nullable=False)
    idempotency_key = Column(String(256), nullable=False)
    status = Column(String(32), nullable=False, default="queued")
    dry_run_result = Column(JSONB, nullable=True)
    result = Column(JSONB, nullable=True)
    external_ref = Column(JSONB, nullable=True)
    affected_paths = Column(JSONB, nullable=True)
    error_detail = Column(Text, nullable=True)
    attempt_count = Column(BigInteger, nullable=False, default=0)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    completed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("project_id", "idempotency_key", name="uq_operational_action_executions_project_idempotency"),
        Index("idx_operational_action_executions_project_status_created", "project_id", "status", "created_at"),
        Index("idx_operational_action_executions_project_proposal", "project_id", "proposal_id"),
        Index("idx_operational_action_executions_project_change", "project_id", "change_id"),
    )


class OperationalActionAuditEvent(Base):
    __tablename__ = "operational_action_audit_events"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    proposal_id = Column(BigInteger, ForeignKey("operational_action_proposals.id"), nullable=True)
    execution_id = Column(BigInteger, ForeignKey("operational_action_executions.id"), nullable=True)
    change_id = Column(BigInteger, ForeignKey("agent_changes.id"), nullable=True)
    event_type = Column(String(64), nullable=False)
    actor_id = Column(String(128), nullable=True)
    message = Column(Text, nullable=False)
    extra = Column("metadata", JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_operational_action_audit_events_project_created", "project_id", "created_at"),
        Index("idx_operational_action_audit_events_project_proposal", "project_id", "proposal_id"),
        Index("idx_operational_action_audit_events_project_execution", "project_id", "execution_id"),
        Index("idx_operational_action_audit_events_project_change", "project_id", "change_id"),
    )


class OperationalActionOutcome(Base):
    __tablename__ = "operational_action_outcomes"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    proposal_id = Column(BigInteger, ForeignKey("operational_action_proposals.id"), nullable=True)
    execution_id = Column(BigInteger, ForeignKey("operational_action_executions.id"), nullable=True)
    connector_id = Column(String(128), nullable=True)
    outcome_key = Column(String(160), nullable=False)
    status = Column(String(32), nullable=False)
    summary = Column(Text, nullable=True)
    observed_by = Column(String(128), nullable=True)
    observed_at = Column(DateTime, nullable=False)
    source = Column(String(64), nullable=False, default="manual")
    external_ref = Column(JSONB, nullable=True)
    sync_status = Column(String(32), nullable=False, default="not_synced")
    sync_error = Column(Text, nullable=True)
    last_synced_at = Column(DateTime, nullable=True)
    extra = Column("metadata", JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("project_id", "outcome_key", name="uq_operational_action_outcomes_project_key"),
        Index("idx_operational_action_outcomes_project_status_created", "project_id", "status", "created_at"),
        Index("idx_operational_action_outcomes_project_connector", "project_id", "connector_id"),
        Index("idx_operational_action_outcomes_project_execution", "project_id", "execution_id"),
        Index("idx_operational_action_outcomes_project_proposal", "project_id", "proposal_id"),
    )


# ---------------------------------------------------------------------------
# platform_ai_config — admin-managed AI profiles and defaults
# ---------------------------------------------------------------------------


class PlatformAIConfig(Base):
    __tablename__ = "platform_ai_config"

    id = Column(String(32), primary_key=True)  # singleton row: "default"
    default_profile = Column(String(64), nullable=False)
    role_defaults = Column(JSONB, nullable=False, default=dict)
    profiles = Column(JSONB, nullable=False, default=dict)
    updated_by = Column(String(128), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


# ---------------------------------------------------------------------------
# llm_provider_catalog / llm_provider_models — admin-managed provider metadata
# ---------------------------------------------------------------------------


class LLMProviderCatalog(Base):
    __tablename__ = "llm_provider_catalog"

    provider_id = Column(String(64), primary_key=True)
    adapter_type = Column(String(64), nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    display_name = Column(String(128), nullable=False)
    base_url_override = Column(Text, nullable=True)
    api_key_secret_enc = Column(Text, nullable=True)
    secret_binding_mode = Column(String(32), nullable=False, default="env")
    secret_binding_status = Column(String(32), nullable=False, default="unknown")
    secret_binding_error = Column(Text, nullable=True)
    secret_last_checked_at = Column(DateTime, nullable=True)
    secret_last_rotated_at = Column(DateTime, nullable=True)
    secret_last_rotated_by = Column(String(128), nullable=True)
    updated_by = Column(String(128), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class LLMProviderModel(Base):
    __tablename__ = "llm_provider_models"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    provider_id = Column(String(64), ForeignKey("llm_provider_catalog.provider_id"), nullable=False)
    model_id = Column(String(128), nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    display_name = Column(String(128), nullable=True)
    input_price_usd_per_million = Column(Numeric(12, 6), nullable=True)
    output_price_usd_per_million = Column(Numeric(12, 6), nullable=True)
    cache_read_price_usd_per_million = Column(Numeric(12, 6), nullable=True)
    cache_write_price_usd_per_million = Column(Numeric(12, 6), nullable=True)
    pricing_source = Column(String(32), nullable=False, default="unconfigured")
    pricing_updated_at = Column(DateTime, nullable=True)
    pricing_updated_by = Column(String(128), nullable=True)
    updated_by = Column(String(128), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("provider_id", "model_id", name="uq_llm_provider_models_provider_model"),
        Index("idx_llm_provider_models_provider_enabled", "provider_id", "enabled", "updated_at"),
    )


# ---------------------------------------------------------------------------
# agent_ai_overrides — future per-agent AI profile overrides
# ---------------------------------------------------------------------------


class AgentAIOverride(Base):
    __tablename__ = "agent_ai_overrides"

    agent_id = Column(String(128), ForeignKey("agents.id"), primary_key=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    profile = Column(String(64), nullable=False)
    updated_by = Column(String(128), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (Index("idx_agent_ai_overrides_project", "project_id", "updated_at"),)


# ---------------------------------------------------------------------------
# agent_checkpoints — crash recovery state (last N conversation turns)
# ---------------------------------------------------------------------------


class AgentCheckpoint(Base):
    __tablename__ = "agent_checkpoints"

    agent_id = Column(String(128), primary_key=True)  # same as agents.id
    conversation_jsonb = Column(JSONB, nullable=False, default=list)  # last 20 messages
    memory_md_snapshot = Column(Text, nullable=True)  # MEMORY.md at checkpoint time
    session_scratch_summary = Column(Text, nullable=True)
    saved_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


# ---------------------------------------------------------------------------
# agent_metrics — heartbeat + performance data (Phase 2: Queen reads these)
# ---------------------------------------------------------------------------


class AgentMetric(Base):
    __tablename__ = "agent_metrics"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    agent_id = Column(String(128), nullable=False)
    metric_type = Column(String(32), nullable=False)
    value = Column(JSONB, default={})
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (Index("idx_agent_metrics_agent", "agent_id", "created_at"),)


# ---------------------------------------------------------------------------
# platform_authorized_users — Gateway Bot admission
# ---------------------------------------------------------------------------


class PlatformAuthorizedUser(Base):
    __tablename__ = "platform_authorized_users"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    username = Column(String(128), nullable=False, unique=True)
    password_hash = Column(String(256), nullable=False)
    name = Column(String(128), nullable=True)
    role = Column(String(20), nullable=False, default="pm")  # pm | admin
    status = Column(String(32), nullable=False, default="active")  # pending_activation | active | disabled
    feishu_user_id = Column(String(128), nullable=True)  # optional, for bot binding
    external_identity_provider = Column(String(64), nullable=True)
    external_user_id = Column(String(160), nullable=True)
    activation_token = Column(String(128), nullable=True)
    activation_expires_at = Column(DateTime, nullable=True)
    status_changed_at = Column(DateTime, nullable=True)
    status_changed_by = Column(String(128), nullable=True)
    invited_by = Column(String(128), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("username", name="uq_auth_users_username"),
        UniqueConstraint(
            "external_identity_provider",
            "external_user_id",
            name="uq_auth_users_external_identity",
        ),
        Index("idx_auth_users_activation_token", "activation_token"),
    )


class PlatformSkillUserGrant(Base):
    __tablename__ = "platform_skill_user_grants"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    operator_user_id = Column(String(128), nullable=False)
    target_agent_role = Column(String(20), nullable=False)
    allow_any = Column(Boolean, nullable=False, default=False)
    allow_override = Column(Boolean, nullable=False, default=False)
    allowed_skills = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    updated_by = Column(String(128), nullable=False, default="")

    __table_args__ = (
        UniqueConstraint(
            "operator_user_id",
            "target_agent_role",
            name="uq_platform_skill_user_grants_operator_target",
        ),
        Index("idx_platform_skill_user_grants_operator", "operator_user_id"),
    )


# ---------------------------------------------------------------------------
# invite_codes — one-time admission tokens
# ---------------------------------------------------------------------------


class InviteCode(Base):
    __tablename__ = "invite_codes"

    code = Column(String(32), primary_key=True)
    created_by = Column(String(128), nullable=False)
    used_by = Column(String(128), nullable=True)
    used_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class ExtensionAssignment(Base):
    __tablename__ = "extension_assignments"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    extension_id = Column(String(120), nullable=False)
    version = Column(String(64), nullable=False)
    assignment_type = Column(String(32), nullable=False)
    agent_id = Column(String(128), nullable=False, default="")
    enabled = Column(Boolean, nullable=False, default=True)
    assigned_by = Column(String(128), nullable=False)
    assigned_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "extension_id",
            "assignment_type",
            "agent_id",
            name="uq_extension_assignments_target",
        ),
        Index("idx_extension_assignments_project_assigned", "project_id", "assigned_at"),
        Index("idx_extension_assignments_agent_assigned", "agent_id", "assigned_at"),
    )


class ProjectExtensionAuthorization(Base):
    __tablename__ = "project_extension_authorizations"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    extension_id = Column(String(120), nullable=False)
    operator_user_id = Column(String(128), nullable=False, default="")
    can_assign = Column(Boolean, nullable=False, default=True)
    can_edit_local_copy = Column(Boolean, nullable=False, default=True)
    can_pin_version = Column(Boolean, nullable=False, default=True)
    can_upgrade_version = Column(Boolean, nullable=False, default=True)
    can_override_source = Column(Boolean, nullable=False, default=False)
    can_promote_shared = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    updated_by = Column(String(128), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "extension_id",
            "operator_user_id",
            name="uq_project_extension_authorizations_scope",
        ),
        Index(
            "idx_project_extension_authorizations_project_updated",
            "project_id",
            "updated_at",
        ),
        Index(
            "idx_project_extension_authorizations_operator_updated",
            "operator_user_id",
            "updated_at",
        ),
    )


class PlatformExtensionGovernance(Base):
    __tablename__ = "platform_extension_governance"

    extension_id = Column(String(120), primary_key=True)
    visibility = Column(String(32), nullable=False, default="hidden")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    updated_by = Column(String(128), nullable=False)

    __table_args__ = (
        Index("idx_platform_extension_governance_visibility", "visibility", "updated_at"),
    )


class PlatformExtensionEntitlement(Base):
    __tablename__ = "platform_extension_entitlements"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    extension_id = Column(
        String(120),
        ForeignKey("platform_extension_governance.extension_id"),
        nullable=False,
    )
    operator_user_id = Column(String(128), nullable=False)
    can_assign = Column(Boolean, nullable=False, default=True)
    can_edit_local_copy = Column(Boolean, nullable=False, default=True)
    can_pin_version = Column(Boolean, nullable=False, default=True)
    can_upgrade_version = Column(Boolean, nullable=False, default=True)
    can_override_source = Column(Boolean, nullable=False, default=False)
    can_promote_shared = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    updated_by = Column(String(128), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "extension_id",
            "operator_user_id",
            name="uq_platform_extension_entitlements_operator",
        ),
        Index(
            "idx_platform_extension_entitlements_operator",
            "operator_user_id",
            "extension_id",
        ),
    )


class CapabilityBundleAssignment(Base):
    __tablename__ = "capability_bundle_assignments"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    bundle_id = Column(String(120), nullable=False)
    assignment_type = Column(String(32), nullable=False)
    agent_id = Column(String(128), nullable=False, default="")
    assigned_by = Column(String(128), nullable=False)
    assigned_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "bundle_id",
            "assignment_type",
            "agent_id",
            name="uq_capability_bundle_assignments_target",
        ),
        Index(
            "idx_capability_bundle_assignments_project_assigned",
            "project_id",
            "assigned_at",
        ),
        Index(
            "idx_capability_bundle_assignments_agent_assigned",
            "agent_id",
            "assigned_at",
        ),
    )


class KeeperPairingCode(Base):
    __tablename__ = "keeper_pairing_codes"

    code = Column(String(32), primary_key=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    username = Column(String(128), nullable=False)
    created_by = Column(String(128), nullable=False)
    used_by_feishu_user_id = Column(String(128), nullable=True)
    used_by_provider = Column(String(64), nullable=True)
    used_by_external_user_id = Column(String(160), nullable=True)
    used_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_keeper_pairing_project_created", "project_id", "created_at"),
        Index("idx_keeper_pairing_username_created", "username", "created_at"),
        Index("idx_keeper_pairing_used_identity", "used_by_provider", "used_by_external_user_id"),
    )


class ProjectPmBinding(Base):
    __tablename__ = "project_pm_bindings"

    project_id = Column(String(64), ForeignKey("projects.id"), primary_key=True)
    username = Column(String(128), nullable=False)
    feishu_user_id = Column(String(128), nullable=True)
    provider = Column(String(64), nullable=True)
    external_user_id = Column(String(160), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("idx_project_pm_bindings_username", "username"),
        Index("idx_project_pm_bindings_feishu", "feishu_user_id"),
        Index("idx_project_pm_bindings_identity", "provider", "external_user_id"),
    )


# ---------------------------------------------------------------------------
# dev_tasks / dev_task_events — Keeper-driven sandbox coding tasks
# ---------------------------------------------------------------------------


class DevTask(Base):
    __tablename__ = "dev_tasks"

    id = Column(String(64), primary_key=True)  # uuid4 hex
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    requested_by = Column(String(128), nullable=False)
    requested_via_agent_id = Column(String(128), nullable=False)
    backend = Column(String(32), nullable=False)
    task_type = Column(String(32), nullable=False)
    status = Column(String(32), nullable=False, default="queued")
    network_mode = Column(String(32), nullable=False, default="disabled")
    recipe_id = Column(String(120), nullable=True)
    execution_profile_id = Column(String(120), nullable=True)
    workspace_path = Column(Text, nullable=True)
    target_paths = Column(JSONB, nullable=False, default=list)
    prompt = Column(Text, nullable=False)
    acceptance_criteria = Column(JSONB, nullable=False, default=list)
    execution_intent = Column(JSONB, nullable=False, default=dict)
    result_summary = Column(Text, nullable=True)
    patch_manifest = Column(JSONB, nullable=True)
    test_summary = Column(JSONB, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("idx_dev_tasks_project_created", "project_id", "created_at"),
        Index("idx_dev_tasks_project_status", "project_id", "status"),
        Index("idx_dev_tasks_agent_created", "requested_via_agent_id", "created_at"),
    )


class DevTaskEvent(Base):
    __tablename__ = "dev_task_events"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    task_id = Column(String(64), ForeignKey("dev_tasks.id"), nullable=False)
    project_id = Column(String(64), nullable=False)
    event_type = Column(String(32), nullable=False)
    payload = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_dev_task_events_task_created", "task_id", "created_at"),
        Index("idx_dev_task_events_project_created", "project_id", "created_at"),
    )


class DevTaskCheckpoint(Base):
    __tablename__ = "dev_task_checkpoints"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    task_id = Column(String(64), ForeignKey("dev_tasks.id"), nullable=False)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    sequence_no = Column(BigInteger, nullable=False)
    phase = Column(String(64), nullable=False)
    phase_label = Column(String(160), nullable=False)
    progress_percent = Column(BigInteger, nullable=True)
    payload = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_dev_task_checkpoints_task_sequence", "task_id", "sequence_no"),
        Index("idx_dev_task_checkpoints_task_created", "task_id", "created_at"),
        Index("idx_dev_task_checkpoints_project_created", "project_id", "created_at"),
    )


class SandboxRun(Base):
    __tablename__ = "sandbox_runs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    task_id = Column(String(64), ForeignKey("dev_tasks.id"), nullable=False, unique=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    backend = Column(String(32), nullable=False)
    backend_run_id = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False, default="queued")
    execution_class = Column(String(32), nullable=False, default="sandbox_local")
    workspace_path = Column(Text, nullable=True)
    scratch_path = Column(Text, nullable=True)
    artifact_root = Column(Text, nullable=True)
    log_root = Column(Text, nullable=True)
    pid = Column(BigInteger, nullable=True)
    command_argv = Column(JSONB, nullable=False, default=list)
    result_path = Column(Text, nullable=True)
    pid_path = Column(Text, nullable=True)
    cancel_path = Column(Text, nullable=True)
    last_heartbeat = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("idx_sandbox_runs_task", "task_id"),
        Index("idx_sandbox_runs_project_status", "project_id", "status"),
        Index("idx_sandbox_runs_backend_run", "backend", "backend_run_id"),
    )


class SandboxRunAttempt(Base):
    __tablename__ = "sandbox_run_attempts"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    task_id = Column(String(64), ForeignKey("dev_tasks.id"), nullable=False)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    attempt_no = Column(BigInteger, nullable=False)
    backend = Column(String(32), nullable=False)
    backend_run_id = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False, default="queued")
    execution_class = Column(String(32), nullable=False, default="sandbox_local")
    workspace_path = Column(Text, nullable=True)
    scratch_path = Column(Text, nullable=True)
    artifact_root = Column(Text, nullable=True)
    log_root = Column(Text, nullable=True)
    pid = Column(BigInteger, nullable=True)
    command_argv = Column(JSONB, nullable=False, default=list)
    result_path = Column(Text, nullable=True)
    pid_path = Column(Text, nullable=True)
    cancel_path = Column(Text, nullable=True)
    last_heartbeat = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("task_id", "attempt_no", name="uq_sandbox_run_attempts_task_attempt"),
        Index("idx_sandbox_run_attempts_task_attempt", "task_id", "attempt_no"),
        Index("idx_sandbox_run_attempts_project_status", "project_id", "status"),
        Index("idx_sandbox_run_attempts_backend_run", "backend", "backend_run_id"),
    )


# ---------------------------------------------------------------------------
# prompt_test_results — shadow prompt A/B comparison (v1.2)
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# llm_usage — per-LLM-call token consumption for cost tracking
# ---------------------------------------------------------------------------


class LlmUsage(Base):
    __tablename__ = "llm_usage"

    id = Column(String(64), primary_key=True)  # uuid4
    run_id = Column(String(64), nullable=True)
    trace_id = Column(String(32), nullable=False, default="")
    session_id = Column(String(64), nullable=True)
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    model = Column(String(128), nullable=False)
    input_tokens = Column(BigInteger, nullable=False, default=0)
    output_tokens = Column(BigInteger, nullable=False, default=0)
    cache_read_tokens = Column(BigInteger, nullable=False, default=0)
    cache_write_tokens = Column(BigInteger, nullable=False, default=0)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_llm_usage_project_created", "project_id", "created_at"),
        Index("idx_llm_usage_agent", "agent_id", "created_at"),
        Index("idx_llm_usage_session", "session_id", "created_at"),
        Index("idx_llm_usage_trace", "trace_id"),
    )


class TokenUsageRollup(Base):
    __tablename__ = "token_usage_rollups"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    bucket_granularity = Column(String(16), nullable=False, default="day")
    bucket_start = Column(DateTime, nullable=False)
    scope_type = Column(String(16), nullable=False)  # project | agent | session | account
    scope_id = Column(String(128), nullable=False)
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=True)
    session_id = Column(String(64), nullable=True)
    model = Column(String(128), nullable=False)
    input_tokens = Column(BigInteger, nullable=False, default=0)
    output_tokens = Column(BigInteger, nullable=False, default=0)
    cache_read_tokens = Column(BigInteger, nullable=False, default=0)
    cache_write_tokens = Column(BigInteger, nullable=False, default=0)
    request_count = Column(BigInteger, nullable=False, default=0)
    error_count = Column(BigInteger, nullable=False, default=0)
    estimated_cost_usd = Column(Numeric(12, 6), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint(
            "bucket_granularity",
            "bucket_start",
            "scope_type",
            "scope_id",
            "model",
            name="uq_token_usage_rollups_bucket_scope_model",
        ),
        Index("idx_token_usage_rollups_project_bucket", "project_id", "bucket_start"),
        Index("idx_token_usage_rollups_scope_bucket", "scope_type", "scope_id", "bucket_start"),
        Index("idx_token_usage_rollups_session_bucket", "session_id", "bucket_start"),
    )


class MemoryChunk(Base):
    __tablename__ = "memory_chunks"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    source_file = Column(Text, nullable=False)
    chunk_text = Column(Text, nullable=False)
    chunk_index = Column(BigInteger, nullable=False)
    content_hash = Column(String(64), nullable=False)
    embedding = Column(VectorType(1536), nullable=False)
    tsv = Column(
        TSVectorType(),
        Computed("to_tsvector('simple', chunk_text)", persisted=True),
        nullable=True,
    )
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("agent_id", "source_file", "chunk_index", name="uq_memory_chunks_agent_source_idx"),
        Index("idx_memory_chunks_project_agent", "project_id", "agent_id"),
    )


class PromptTestResult(Base):
    __tablename__ = "prompt_test_results"

    id = Column(String(64), primary_key=True)  # uuid4
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=False)
    pipeline_id = Column(String(128), nullable=False)  # e.g. "pipeline:proj1"
    run_at = Column(DateTime, nullable=False, server_default=func.now())
    production_prompt = Column(Text, nullable=True)  # prompt used in production run
    shadow_prompt = Column(Text, nullable=False)  # candidate prompt being tested
    input_sample = Column(JSONB, nullable=False, default=list)  # first 20 inputs
    production_output = Column(JSONB, nullable=False, default=list)  # production results
    shadow_output = Column(JSONB, nullable=False, default=list)  # shadow results (never sent to users)
    diff_count = Column(BigInteger, nullable=False, default=0)  # inputs where outputs differ
    total_count = Column(BigInteger, nullable=False, default=0)  # total inputs processed
    status = Column(String(20), nullable=False, default="pending")  # pending | approved | rejected
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (Index("idx_prompt_tests_project_status", "project_id", "status"),)


# ---------------------------------------------------------------------------
# message_inbox — write-ahead log for crash recovery
# ---------------------------------------------------------------------------


class MessageInbox(Base):
    __tablename__ = "message_inbox"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    feishu_message_id = Column(String(128), nullable=True)
    provider = Column(String(64), nullable=False, default="feishu")
    source = Column(String(64), nullable=True)
    message_source_id = Column(String(160), nullable=False)
    chat_id = Column(String(128), nullable=False)
    sender_id = Column(String(128), nullable=True)
    sender_name = Column(String(128), nullable=True)
    text = Column(Text, nullable=False)  # post-classification text for Scout
    is_private = Column(Boolean, nullable=False)
    role = Column(String(20), nullable=False)  # "keeper" | "scout"
    project_id = Column(String(64), nullable=False)
    group_id = Column(String(128), nullable=True)  # NULL for Keeper messages
    state = Column(String(20), nullable=False, server_default="pending")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    completed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("provider", "message_source_id", name="uq_inbox_provider_message_source"),
        Index("idx_inbox_state_created", "state", "created_at"),
        Index("idx_inbox_project", "project_id", "state"),
    )


# ---------------------------------------------------------------------------
# conversation_sessions / conversation_messages — transcript persistence
# ---------------------------------------------------------------------------


class ConversationSession(Base):
    __tablename__ = "conversation_sessions"

    id = Column(String(64), primary_key=True)  # uuid4 hex
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    agent_role = Column(String(20), nullable=False)
    source = Column(String(32), nullable=False)  # feishu_private | feishu_group | web
    counterparty_id = Column(String(128), nullable=True)
    counterparty_name = Column(String(128), nullable=True)
    group_id = Column(String(128), nullable=True)
    status = Column(String(20), nullable=False, server_default="active")
    message_count = Column(BigInteger, nullable=False, server_default="0")
    started_at = Column(DateTime, nullable=False, server_default=func.now())
    last_message_at = Column(DateTime, nullable=False, server_default=func.now())
    last_trace_id = Column(String(32), nullable=False, server_default="")
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_conversation_sessions_project_last", "project_id", "last_message_at"),
        Index("idx_conversation_sessions_agent_last", "agent_id", "last_message_at"),
        Index("idx_conversation_sessions_group_last", "group_id", "last_message_at"),
    )


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"

    id = Column(String(64), primary_key=True)  # uuid4 hex
    session_id = Column(String(64), ForeignKey("conversation_sessions.id"), nullable=False)
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    trace_id = Column(String(32), nullable=False, server_default="")
    role = Column(String(20), nullable=False)  # user | assistant | tool | system
    sender_id = Column(String(128), nullable=True)
    sender_name = Column(String(128), nullable=True)
    content_text = Column(Text, nullable=False)
    content_json = Column(JSONB, default={})
    message_source_id = Column(String(128), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_conversation_messages_session_created", "session_id", "created_at"),
        Index("idx_conversation_messages_project_created", "project_id", "created_at"),
        Index("idx_conversation_messages_trace", "trace_id"),
    )


# ---------------------------------------------------------------------------
# agent_session_summaries — persisted semantic continuity per conversation
# ---------------------------------------------------------------------------


class AgentSessionSummary(Base):
    __tablename__ = "agent_session_summaries"

    id = Column(String(64), primary_key=True)  # uuid4 hex
    session_id = Column(String(64), ForeignKey("conversation_sessions.id"), nullable=False)
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    summary_text = Column(Text, nullable=False)
    message_count = Column(BigInteger, nullable=False, server_default="0")
    refreshed_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("session_id", "agent_id", name="uq_agent_session_summary_session_agent"),
        Index("idx_agent_session_summaries_project_refreshed", "project_id", "refreshed_at"),
        Index("idx_agent_session_summaries_session_refreshed", "session_id", "refreshed_at"),
    )


# ---------------------------------------------------------------------------
# execution_spans — hierarchical span tracing for agent runs
# ---------------------------------------------------------------------------


class ExecutionSpan(Base):
    __tablename__ = "execution_spans"

    id = Column(String(64), primary_key=True)  # uuid4 hex
    run_id = Column(String(64), nullable=True)
    trace_id = Column(String(32), nullable=False)
    span_id = Column(String(32), nullable=False)
    parent_span_id = Column(String(32), nullable=True)  # NULL = root span
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    operation = Column(String(64), nullable=False)  # agent.run | llm.chat | tool.execute | context.compact
    status = Column(String(20), nullable=False, server_default="ok")
    start_time = Column(DateTime, nullable=False)
    duration_ms = Column(BigInteger, nullable=False)
    attributes = Column(JSONB, default={})
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_spans_trace", "trace_id"),
        Index("idx_spans_project_created", "project_id", "created_at"),
    )


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id = Column(String(64), primary_key=True)
    trace_id = Column(String(32), nullable=False, default="")
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    role = Column(String(20), nullable=False)
    invocation_source = Column(String(20), nullable=False, default="human")
    sender_name = Column(String(128), nullable=True)
    input_preview = Column(Text, nullable=False, default="")
    status = Column(String(20), nullable=False, default="running")
    llm_calls = Column(BigInteger, nullable=False, default=0)
    tool_calls = Column(BigInteger, nullable=False, default=0)
    total_input_tokens = Column(BigInteger, nullable=False, default=0)
    total_output_tokens = Column(BigInteger, nullable=False, default=0)
    duration_ms = Column(BigInteger, nullable=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime, server_default=func.now())
    finished_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("idx_agent_runs_project_started", "project_id", "started_at"),
        Index("idx_agent_runs_agent_started", "agent_id", "started_at"),
        Index("idx_agent_runs_trace", "trace_id"),
    )


class AgentRunEvent(Base):
    __tablename__ = "agent_run_events"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    run_id = Column(String(64), ForeignKey("agent_runs.id"), nullable=False)
    trace_id = Column(String(32), nullable=False, default="")
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    sequence_no = Column(BigInteger, nullable=False)
    category = Column(String(32), nullable=False)
    event_type = Column(String(64), nullable=False)
    payload = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_agent_run_events_run_sequence", "run_id", "sequence_no"),
        Index("idx_agent_run_events_project_created", "project_id", "created_at"),
    )


class AgentRunState(Base):
    __tablename__ = "agent_run_states"

    id = Column(String(64), primary_key=True)
    run_id = Column(String(64), ForeignKey("agent_runs.id"), nullable=False, unique=True)
    trace_id = Column(String(32), nullable=False, default="")
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    status = Column(String(32), nullable=False, default="running")
    state_jsonb = Column(JSONB, nullable=False, default=dict)
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("idx_agent_run_states_project_status", "project_id", "status", "updated_at"),
        Index("idx_agent_run_states_agent_status", "agent_id", "status", "updated_at"),
        Index("idx_agent_run_states_run", "run_id"),
        Index("idx_agent_run_states_expires", "expires_at"),
    )


class ToolArtifact(Base):
    __tablename__ = "tool_artifacts"

    id = Column(String(64), primary_key=True)
    run_id = Column(String(64), ForeignKey("agent_runs.id"), nullable=False)
    trace_id = Column(String(32), nullable=False, default="")
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    tool_use_id = Column(String(128), nullable=True)
    tool_name = Column(String(128), nullable=False)
    execution_context = Column(String(32), nullable=False, default="tool")
    execution_name = Column(String(128), nullable=False)
    artifact_class = Column(String(32), nullable=False)
    summary_text = Column(Text, nullable=False)
    full_content = Column(Text, nullable=False)
    raw_size_chars = Column(BigInteger, nullable=False, default=0)
    content_sha256 = Column(String(64), nullable=False)
    extra = Column("metadata", JSONB, default={})
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_tool_artifacts_run_created", "run_id", "created_at"),
        Index("idx_tool_artifacts_project_created", "project_id", "created_at"),
        Index("idx_tool_artifacts_context_tool_use", "execution_context", "tool_use_id", "created_at"),
    )


class AgentMemoryEntry(Base):
    __tablename__ = "agent_memory_entries"

    id = Column(String(64), primary_key=True)
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    run_id = Column(String(64), nullable=True)
    session_id = Column(String(64), nullable=True)
    trace_id = Column(String(32), nullable=False, default="")
    source_event = Column(String(32), nullable=False)
    storage_path = Column(Text, nullable=False)
    content_text = Column(Text, nullable=False)
    content_hash = Column(String(64), nullable=False)
    extra = Column("metadata", JSONB, default={})
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_agent_memory_entries_project_agent_created", "project_id", "agent_id", "created_at"),
        Index("idx_agent_memory_entries_run_created", "run_id", "created_at"),
        Index("idx_agent_memory_entries_session_created", "session_id", "created_at"),
        Index("idx_agent_memory_entries_trace", "trace_id"),
    )


class PostRunReviewCandidate(Base):
    __tablename__ = "post_run_review_candidates"

    id = Column(String(64), primary_key=True)  # uuid4 hex
    project_id = Column(String(64), nullable=False)
    agent_id = Column(String(128), nullable=False)
    run_id = Column(String(64), nullable=True)
    trace_id = Column(String(32), nullable=False, default="")
    candidate_type = Column(String(32), nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    state_classification = Column(String(32), nullable=False, default="runtime_continuity")
    summary = Column(Text, nullable=False)
    rationale = Column(Text, nullable=True)
    evidence_refs = Column(JSONB, nullable=False, default=list)
    target_surface = Column(String(128), nullable=False)
    confidence = Column(Numeric(4, 3), nullable=True)
    source_message_count = Column(BigInteger, nullable=False, default=0)
    source_tool_result_count = Column(BigInteger, nullable=False, default=0)
    review_count = Column(BigInteger, nullable=False, default=0)
    last_reviewed_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    expired_at = Column(DateTime, nullable=True)
    detail_payload = Column(JSONB, nullable=True)
    detail_payload_ref = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index(
            "idx_post_run_review_candidates_project_status_created",
            "project_id",
            "status",
            "created_at",
        ),
        Index("idx_post_run_review_candidates_run_created", "run_id", "created_at"),
        Index("idx_post_run_review_candidates_trace", "trace_id"),
        Index("idx_post_run_review_candidates_status_expires", "status", "expires_at"),
    )
