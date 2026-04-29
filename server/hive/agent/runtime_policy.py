"""Shared runtime policy model for tools, memory, compaction, and delegation."""

from __future__ import annotations

from dataclasses import dataclass, field

from hive.agent.config import DelegationConfig, MemoryConfig
from hive.agent.tools.orchestration import ToolArtifactClass


@dataclass(frozen=True, slots=True)
class ContextRuntimePolicy:
    """Context-fit and compaction heuristics used during the agent loop."""

    token_safety_margin: float = 1.2
    output_token_reserve_ratio: float = 0.15
    protected_message_count: int = 4
    compaction_threshold: float = 0.75
    dialogue_split_ratio: float = 0.6
    dialogue_chunk_message_count: int = 8
    fallback_summary_message_count: int = 6
    fallback_summary_max_chars: int = 220
    flush_durable_memory_before_compaction: bool = True

    def compaction_required(self, usage_ratio: float, *, threshold: float | None = None) -> bool:
        return usage_ratio >= (threshold if threshold is not None else self.compaction_threshold)


@dataclass(frozen=True, slots=True)
class MemoryRuntimePolicy:
    """Memory-layer ordering and session-memory refresh policy."""

    loader_order: tuple[str, ...] = (
        "identity",
        "project_memory",
        "persisted_session_summary",
        "session_scratch",
        "role_files",
        "recent_logs",
        "global_memory",
    )
    compact_enabled: bool = False
    compact_threshold: float = 0.75
    session_scratch_enabled: bool = True
    session_scratch_max_tokens: int = 300
    session_scratch_min_messages: int = 6
    session_scratch_message_delta: int = 4
    auto_recall_enabled: bool = True
    auto_recall_top_k: int = 3
    auto_recall_max_tokens: int = 220
    auto_recall_min_query_chars: int = 8
    auto_recall_min_score: float = 0.45
    auto_recall_snippet_max_chars: int = 220


@dataclass(frozen=True, slots=True)
class ToolRuntimePolicy:
    """Tool orchestration and output-normalization policy."""

    approval_required_tool_names: frozenset[str] = field(
        default_factory=lambda: frozenset(
            {
                "apply_dev_task_patch",
                "approve_change",
                "run_project_command",
            }
        )
    )
    notify_pm_tools: frozenset[str] = field(
        default_factory=lambda: frozenset(
            {
                "create_scout",
                "delegate_task",
                "wait_for_delegation",
                "list_delegations",
                "close_delegation",
                "start_dev_task",
                "get_dev_task_status",
                "apply_dev_task_patch",
                "upsert_draft",
                "evaluate_draft",
                "promote_draft",
                "propose_installed_skill_edit",
                "install_keeper_skill",
                "install_skill",
                "upgrade_keeper_skill",
                "upgrade_skill",
                "deploy_pipeline",
                "update_config",
                "approve_change",
                "run_project_command",
            }
        )
    )
    microcompact_max_chars: int = 1200
    microcompact_max_lines: int = 40
    microcompact_artifact_classes: frozenset[ToolArtifactClass] = field(
        default_factory=lambda: frozenset(
            {
                ToolArtifactClass.TEXT_BLOB,
                ToolArtifactClass.SEARCH_RESULT,
                ToolArtifactClass.FILE_READ,
                ToolArtifactClass.STRUCTURED_QUERY,
            }
        )
    )


@dataclass(frozen=True, slots=True)
class DelegationRuntimePolicy:
    """Reserved policy surface for future child-agent scheduling."""

    allow_child_agents: bool = False
    max_child_depth: int = 0
    scheduling_mode: str = "disabled"


@dataclass(frozen=True, slots=True)
class RuntimePolicy:
    """Unified runtime policy envelope shared by the agent runtime."""

    role: str
    profile_name: str
    context: ContextRuntimePolicy
    memory: MemoryRuntimePolicy
    tools: ToolRuntimePolicy
    delegation: DelegationRuntimePolicy


def build_runtime_policy(
    role: str = "agent",
    memory_config: MemoryConfig | None = None,
    *,
    profile_name: str | None = None,
    delegation_config: DelegationConfig | None = None,
) -> RuntimePolicy:
    """Build one concrete runtime policy from the current agent configuration."""
    effective_memory = memory_config or MemoryConfig(path="MEMORY.md")
    effective_delegation = delegation_config or DelegationConfig()
    return RuntimePolicy(
        role=role,
        profile_name=profile_name or f"{role}_default",
        context=ContextRuntimePolicy(compaction_threshold=effective_memory.compact_threshold),
        memory=MemoryRuntimePolicy(
            compact_enabled=effective_memory.compact_enabled,
            compact_threshold=effective_memory.compact_threshold,
            session_scratch_enabled=effective_memory.session_scratch_enabled,
            session_scratch_max_tokens=effective_memory.session_scratch_max_tokens,
            session_scratch_min_messages=effective_memory.session_scratch_min_messages,
            session_scratch_message_delta=effective_memory.session_scratch_message_delta,
        ),
        tools=ToolRuntimePolicy(),
        delegation=DelegationRuntimePolicy(
            allow_child_agents=effective_delegation.allow_child_agents,
            max_child_depth=effective_delegation.max_child_depth,
            scheduling_mode=effective_delegation.scheduling_mode,
        ),
    )
