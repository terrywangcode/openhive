"""Tests for DB model schema definitions.

Verifies column presence and nullability expectations so that model changes
don't silently break routing or audit queries.
"""

from __future__ import annotations

from sqlalchemy import inspect


def _col(model_class, col_name: str):
    """Return the SQLAlchemy Column object for a model attribute, or None."""
    mapper = inspect(model_class)
    for col in mapper.columns:
        if col.key == col_name:
            return col
    return None


# ---------------------------------------------------------------------------
# Group model — #39-c
# ---------------------------------------------------------------------------


def test_group_model_has_feishu_app_id_column():
    """Group model must have a nullable feishu_app_id column (issue #39-c).

    feishu_app_id identifies which Feishu App (bot) is listening in the group
    so Keeper can include it in bot-invite instructions after create_scout.
    """
    from hive.db.models import Group

    col = _col(Group, "feishu_app_id")
    assert col is not None, (
        "Group model is missing 'feishu_app_id' column. Add it per issue #39-c and create migration 0005."
    )
    assert col.nullable, "feishu_app_id must be nullable (existing groups lack this field)"


# ---------------------------------------------------------------------------
# AgentChange model — #40-b
# ---------------------------------------------------------------------------


def test_agent_change_project_id_is_nullable():
    """agent_changes.project_id must be nullable (issue #40-b).

    Platform-level admin audit events (invite-code redemption, credential
    updates) don't belong to any project, so project_id=NULL must be allowed.
    """
    from hive.db.models import AgentChange

    col = _col(AgentChange, "project_id")
    assert col is not None, "AgentChange is missing 'project_id' column"
    assert col.nullable, (
        "agent_changes.project_id must be nullable for platform-level audit events. "
        "Make it nullable and create migration 0006."
    )


def test_memory_chunk_tsv_is_server_generated():
    """memory_chunks.tsv must be a generated column for live PG inserts.

    The Phase 2 hybrid-memory path relies on PostgreSQL maintaining the tsvector
    from chunk_text, so the ORM model must declare the computed column instead of
    treating it as a normal writable field.
    """
    from hive.db.models import MemoryChunk

    col = _col(MemoryChunk, "tsv")
    assert col is not None, "MemoryChunk is missing the 'tsv' column"
    assert col.computed is not None, (
        "memory_chunks.tsv must be declared as a computed/generated column so "
        "SQLAlchemy matches the live PostgreSQL schema."
    )


def test_conversation_session_model_has_rotation_fields():
    """conversation_sessions must carry the fields required for rotation and listing."""
    from hive.db.models import ConversationSession

    for name in ["source", "status", "message_count", "last_message_at", "last_trace_id"]:
        assert _col(ConversationSession, name) is not None, (
            f"ConversationSession is missing required field {name!r} for transcript persistence."
        )


def test_conversation_message_model_has_trace_and_source_id():
    """conversation_messages must retain trace linkage and source message identity."""
    from hive.db.models import ConversationMessage

    assert _col(ConversationMessage, "trace_id") is not None
    assert _col(ConversationMessage, "message_source_id") is not None


def test_message_inbox_model_has_provider_neutral_identity_fields():
    """message_inbox must track provider-aware message identity for replay and dedup."""
    from hive.db.models import MessageInbox

    for name in ["feishu_message_id", "provider", "source", "message_source_id"]:
        assert _col(MessageInbox, name) is not None, f"MessageInbox is missing required field {name!r}."


def test_operational_signal_pack_run_model_has_pack_scoped_ledger_fields():
    """operational_signal_pack_runs must track signal processing per pack."""
    from hive.db.models import OperationalSignalPackRun

    for name in [
        "project_id",
        "signal_id",
        "source_event_id",
        "source_binding_id",
        "pack_id",
        "rule_id",
        "status",
        "ledger_key",
        "dedupe_key",
        "proposal_id",
        "change_id",
        "error_detail",
    ]:
        assert _col(OperationalSignalPackRun, name) is not None, (
            f"OperationalSignalPackRun is missing required field {name!r}."
        )
    assert getattr(OperationalSignalPackRun, "extra") is not None


def test_agent_session_summary_model_has_persisted_continuity_fields():
    """agent_session_summaries must be distinct from checkpoints and durable memory."""
    from hive.db.models import AgentSessionSummary

    for name in ["session_id", "project_id", "agent_id", "summary_text", "message_count", "refreshed_at"]:
        assert _col(AgentSessionSummary, name) is not None, f"AgentSessionSummary is missing required field {name!r}."


def test_post_run_review_candidate_model_has_runtime_continuity_fields():
    """post_run_review_candidates must stay runtime-managed and typed."""
    from hive.db.models import PostRunReviewCandidate

    for name in [
        "project_id",
        "agent_id",
        "run_id",
        "trace_id",
        "candidate_type",
        "status",
        "state_classification",
        "summary",
        "evidence_refs",
        "target_surface",
        "confidence",
        "source_message_count",
        "source_tool_result_count",
        "review_count",
        "last_reviewed_at",
        "expires_at",
        "expired_at",
        "detail_payload",
        "detail_payload_ref",
        "created_at",
    ]:
        assert _col(PostRunReviewCandidate, name) is not None, (
            f"PostRunReviewCandidate is missing required field {name!r}."
        )


def test_keeper_pairing_code_model_has_provider_aware_usage_fields():
    """keeper_pairing_codes must support one-time secure bot pairing per provider."""
    from hive.db.models import KeeperPairingCode

    for name in [
        "project_id",
        "username",
        "used_by_feishu_user_id",
        "used_by_provider",
        "used_by_external_user_id",
        "used_at",
        "expires_at",
    ]:
        assert _col(KeeperPairingCode, name) is not None, f"KeeperPairingCode is missing required field {name!r}."


def test_platform_authorized_user_model_has_provider_aware_external_identity_fields():
    """platform_authorized_users must support provider-aware external identity bindings."""
    from hive.db.models import PlatformAuthorizedUser

    for name in ["feishu_user_id", "external_identity_provider", "external_user_id"]:
        assert _col(PlatformAuthorizedUser, name) is not None, (
            f"PlatformAuthorizedUser is missing required field {name!r}."
        )


def test_platform_authorized_user_model_tracks_status_audit_metadata():
    """platform_authorized_users must record lifecycle status audit metadata."""
    from hive.db.models import PlatformAuthorizedUser

    for name in ["status_changed_at", "status_changed_by"]:
        assert _col(PlatformAuthorizedUser, name) is not None, (
            f"PlatformAuthorizedUser is missing required field {name!r}."
        )


def test_project_pm_binding_model_has_project_scoped_provider_aware_binding():
    """project_pm_bindings must store Keeper pairing per project, not globally."""
    from hive.db.models import ProjectPmBinding

    for name in ["project_id", "username", "feishu_user_id", "provider", "external_user_id", "updated_at"]:
        assert _col(ProjectPmBinding, name) is not None, f"ProjectPmBinding is missing required field {name!r}."


def test_extension_assignment_model_has_required_fields():
    """extension_assignments must persist project and agent assignment targets."""
    from hive.db.models import ExtensionAssignment

    for name in [
        "project_id",
        "extension_id",
        "version",
        "assignment_type",
        "agent_id",
        "enabled",
        "assigned_by",
        "assigned_at",
    ]:
        assert _col(ExtensionAssignment, name) is not None, f"ExtensionAssignment is missing required field {name!r}."


def test_capability_bundle_assignment_model_has_required_fields():
    """capability_bundle_assignments must persist project and agent targets."""
    from hive.db.models import CapabilityBundleAssignment

    for name in [
        "project_id",
        "bundle_id",
        "assignment_type",
        "agent_id",
        "assigned_by",
        "assigned_at",
    ]:
        assert _col(CapabilityBundleAssignment, name) is not None, (
            f"CapabilityBundleAssignment is missing required field {name!r}."
        )


def test_dev_task_model_has_required_mvp_fields():
    """dev_tasks must carry the control-plane state needed for issue #105."""
    from hive.db.models import DevTask

    for name in [
        "project_id",
        "requested_by",
        "requested_via_agent_id",
        "backend",
        "task_type",
        "status",
        "network_mode",
        "recipe_id",
        "execution_profile_id",
        "target_paths",
        "prompt",
        "acceptance_criteria",
        "result_summary",
        "patch_manifest",
        "test_summary",
        "started_at",
        "finished_at",
    ]:
        assert _col(DevTask, name) is not None, f"DevTask is missing required field {name!r}."


def test_dev_task_event_model_has_required_fields():
    """dev_task_events must link one task to its lifecycle log."""
    from hive.db.models import DevTaskEvent

    for name in ["task_id", "project_id", "event_type", "payload", "created_at"]:
        assert _col(DevTaskEvent, name) is not None, f"DevTaskEvent is missing required field {name!r}."


def test_llm_provider_catalog_model_has_required_fields():
    """llm_provider_catalog must persist provider metadata and secret-binding status."""
    from hive.db.models import LLMProviderCatalog

    for name in [
        "provider_id",
        "adapter_type",
        "enabled",
        "display_name",
        "base_url_override",
        "api_key_secret_enc",
        "secret_binding_mode",
        "secret_binding_status",
        "secret_binding_error",
        "secret_last_checked_at",
        "secret_last_rotated_at",
        "secret_last_rotated_by",
        "updated_by",
        "updated_at",
    ]:
        assert _col(LLMProviderCatalog, name) is not None, f"LLMProviderCatalog is missing required field {name!r}."


def test_llm_provider_model_has_required_fields():
    """llm_provider_models must tie approved models to one provider entry."""
    from hive.db.models import LLMProviderModel

    for name in [
        "provider_id",
        "model_id",
        "enabled",
        "display_name",
        "input_price_usd_per_million",
        "output_price_usd_per_million",
        "cache_read_price_usd_per_million",
        "cache_write_price_usd_per_million",
        "pricing_source",
        "pricing_updated_at",
        "pricing_updated_by",
        "updated_by",
        "updated_at",
    ]:
        assert _col(LLMProviderModel, name) is not None, f"LLMProviderModel is missing required field {name!r}."


def test_sandbox_run_model_has_persisted_runtime_fields():
    """sandbox_runs must persist runtime state beyond in-memory bindings."""
    from hive.db.models import SandboxRun

    for name in [
        "task_id",
        "project_id",
        "backend",
        "backend_run_id",
        "status",
        "execution_class",
        "workspace_path",
        "scratch_path",
        "artifact_root",
        "log_root",
        "pid",
        "command_argv",
        "result_path",
        "pid_path",
        "cancel_path",
        "last_heartbeat",
        "started_at",
        "finished_at",
    ]:
        assert _col(SandboxRun, name) is not None, f"SandboxRun is missing required field {name!r}."


def test_agent_run_models_have_execution_spine_fields():
    """agent_runs / agent_run_events must exist as the runtime execution spine."""
    from hive.db.models import (
        AgentMemoryEntry,
        AgentRun,
        AgentRunEvent,
        ExecutionSpan,
        LlmUsage,
        TokenUsageRollup,
        ToolArtifact,
    )

    for name in [
        "trace_id",
        "project_id",
        "agent_id",
        "role",
        "invocation_source",
        "status",
        "llm_calls",
        "tool_calls",
        "duration_ms",
    ]:
        assert _col(AgentRun, name) is not None, f"AgentRun is missing required field {name!r}."

    for name in ["run_id", "sequence_no", "category", "event_type", "payload"]:
        assert _col(AgentRunEvent, name) is not None, f"AgentRunEvent is missing required field {name!r}."

    assert _col(ExecutionSpan, "run_id") is not None
    for name in ["run_id", "session_id", "cache_read_tokens", "cache_write_tokens"]:
        assert _col(LlmUsage, name) is not None, f"LlmUsage is missing required field {name!r}."

    for name in [
        "bucket_granularity",
        "bucket_start",
        "scope_type",
        "scope_id",
        "project_id",
        "agent_id",
        "session_id",
        "model",
        "request_count",
        "error_count",
        "estimated_cost_usd",
    ]:
        assert _col(TokenUsageRollup, name) is not None, f"TokenUsageRollup is missing required field {name!r}."

    for name in [
        "run_id",
        "trace_id",
        "project_id",
        "agent_id",
        "tool_use_id",
        "tool_name",
        "execution_context",
        "execution_name",
        "artifact_class",
        "summary_text",
        "full_content",
        "raw_size_chars",
        "content_sha256",
        "metadata",
    ]:
        assert _col(ToolArtifact, name) is not None, f"ToolArtifact is missing required field {name!r}."

    for name in [
        "project_id",
        "agent_id",
        "run_id",
        "session_id",
        "trace_id",
        "source_event",
        "storage_path",
        "content_text",
        "content_hash",
        "metadata",
    ]:
        assert _col(AgentMemoryEntry, name) is not None, f"AgentMemoryEntry is missing required field {name!r}."
