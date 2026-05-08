"""AgentConfig — configuration data structures for HiveAgent.

All Keeper / Scout / Queen differences are expressed here via configuration;
the HiveAgent runtime itself is fully scenario-agnostic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from hive.agent.scope import AgentScope
from hive.skills.assignments import SkillAssignment, normalize_skill_assignments
from hive.skills.backfill import InstalledSkillBackfillService


@dataclass
class MemoryConfig:
    path: str  # Path to MEMORY.md
    max_tokens: int = 4000  # Max token budget for memory context
    compact_enabled: bool = False  # True for Keeper (enables date logs + compaction)
    compact_threshold: float = 0.75  # Trigger compaction when MEMORY.md exceeds this ratio
    session_scratch_enabled: bool = True
    session_scratch_max_tokens: int = 300
    session_scratch_min_messages: int = 6
    session_scratch_message_delta: int = 4


@dataclass
class RetryConfig:
    """Exponential backoff retry settings for LLM calls."""

    max_retries: int = 3
    base_delay: float = 1.0  # seconds
    max_delay: float = 30.0  # seconds cap


@dataclass
class LLMConfig:
    model: str = "qwen3-max"
    max_tokens: int = 4096
    temperature: float = 0.3
    provider: str | None = None  # explicit provider name; None → auto-detect from MODEL_REGISTRY
    fallback_model: str | None = None  # tried once when all retries on primary model are exhausted
    retry_config: RetryConfig = field(default_factory=RetryConfig)


@dataclass
class RateLimitConfig:
    """Per-project rate limit configuration (mirrors gateway RateLimitConfig).

    Loaded from project config.yaml ``rate_limits`` section while staying
    decoupled from the gateway implementation types.
    """

    default_rpm: int = 60
    default_tph: int | None = None  # tokens per hour (None = unlimited)
    per_model: dict[str, dict] = field(default_factory=dict)


@dataclass
class DelegationConfig:
    """Delegation permissions carried by one agent definition."""

    allow_child_agents: bool = False
    max_child_depth: int = 0
    scheduling_mode: str = "disabled"


@dataclass
class AgentConfig:
    agent_id: str  # e.g. "keeper:project_alpha"
    role: str  # "keeper" | "scout" | "queen" | "worker"
    system_prompt: str  # Role definition + behavioural guidelines
    scope: AgentScope  # Immutable isolation boundary
    memory_config: MemoryConfig  # Memory configuration
    llm: LLMConfig  # LLM configuration
    tools: list[str]  # Allowed tool names
    skills: list[SkillAssignment] = field(default_factory=list)  # Installed skill assignments for this agent
    rate_limits: RateLimitConfig | None = None  # Per-project rate limits
    profile_name: str | None = None
    llm_source: str | None = None
    max_turns: int = 20
    delegation: DelegationConfig = field(default_factory=DelegationConfig)


# ---------------------------------------------------------------------------
# Keeper system prompt builder
# ---------------------------------------------------------------------------


def _build_keeper_prompt(project_id: str, project_config: dict, identity: dict) -> str:
    name = identity.get("name", "Keeper")
    vibe = identity.get("vibe", "professional, concise, data-driven")
    project_name = project_config.get("project", {}).get("name", project_id)
    return (
        f'You are {name}, the Keeper (PM Agent) for the project "{project_name}".\n'
        f"Style: {vibe}.\n\n"
        "Your responsibilities:\n"
        "- Manage all Scouts (group assistants) in this project\n"
        "- Deploy and monitor pipelines\n"
        "- Process project signals and propose optimisations\n"
        "- Maintain project configuration via tools\n\n"
        "Rules:\n"
        "- Use tools to take actions; never promise actions you cannot execute\n"
        "- Notify the PM for every significant operation, but only once per distinct issue or state change\n"
        "- Keep responses concise; include data when relevant\n"
        "- Operate strictly within this project's scope\n"
        "- When asked which skills are installed or assigned for Keeper or Scouts, "
        "call list_assigned_skills before answering\n"
        "- When you are unsure whether a skill is available in this project, call list_assigned_skills first\n"
        "- For Keeper command execution or Keeper skill lifecycle tasks, use "
        "run_project_command, install_keeper_skill, or run_keeper_skill directly when they fit the request\n"
        "- When you need a tool that is not currently visible, "
        "call discover_capabilities before concluding it is unavailable\n"
        "- For requests to create slides, a presentation, a deck, PowerPoint, or a `.pptx` deliverable, "
        "do not pretend there is a direct in-process PPTX tool. First use discover_capabilities if you need "
        "to confirm the presentation workflow starter. If the user already named "
        "`recipe.presentation_authoring`, the governed presentation workflow, or the exact target files, do not "
        "call discover_capabilities first. When the governed presentation workflow is available, use "
        "start_dev_task with task_type=build_presentation and recipe_id=recipe.presentation_authoring, include the "
        "explicit target_paths the user named as a real array of project-relative strings, keep "
        "acceptance_criteria as a real array, declare execution_intent for research and artifact needs, and pass "
        "the concrete implementation prompt through to the sandbox. If the user asks for research but has not "
        "provided sources and no governed research path is available, ask whether to provide sources, enable "
        "governed research, or continue with model-background knowledge only before launching the Work Run. "
        "Start exactly one presentation dev task for the current request unless the user asked for a retry or "
        "revision. If start_dev_task succeeds, do not call it again for the same request. Then track progress with "
        "get_dev_task_status, preferably using "
        "wait_for_status=awaiting_approval for reviewable presentation work. Once the task status is "
        "awaiting_approval, stop polling, do not start another task, and report that the deck is ready for PM "
        "review.\n"
    )


def _build_scout_prompt(scout_cfg: dict) -> str:
    base_prompt = scout_cfg.get(
        "role",
        "You are a group assistant. Help users query data and collect signals.",
    )
    return (
        f"{base_prompt}\n\n"
        "Rules:\n"
        "- Use tools to take actions inside your assigned group scope\n"
        "- When asked which skills or capabilities are installed for you, call list_assigned_skills before answering\n"
        "- When you are unsure which installed skill is available, call list_assigned_skills first\n"
        "- For fresh internet retrieval, use search_live instead of memory or workspace search\n"
        "- When you need a non-visible optional tool, call discover_capabilities "
        "before saying the capability is unavailable\n"
    )


# ---------------------------------------------------------------------------
# Factory functions
# ---------------------------------------------------------------------------


def _build_rate_limits(project_config: dict) -> RateLimitConfig | None:
    """Return normalized rate limit config from project config, if present."""
    raw = project_config.get("rate_limits")
    if not raw:
        return None

    default = raw.get("default", {})
    return RateLimitConfig(
        default_rpm=default.get("requests_per_minute", 60),
        default_tph=default.get("tokens_per_hour"),
        per_model=raw.get("per_model", {}),
    )


def build_keeper_config(
    project_id: str,
    project_config: dict,
    *,
    project_root: Path | None = None,
    llm: LLMConfig | None = None,
    profile_name: str | None = None,
    llm_source: str | None = None,
) -> AgentConfig:
    """Build Keeper AgentConfig from a project's config.yaml dict."""
    identity = project_config.get("keeper_identity", {})
    raw_keeper_entries = project_config.get("keeper", {}).get("installed_skills", [])
    installed_entries: list[object] = list(raw_keeper_entries) if isinstance(raw_keeper_entries, list) else []
    if project_root is not None and (project_root / "config.yaml").exists():
        backfill_result = InstalledSkillBackfillService(project_root).backfill_keeper_assignments()
        installed_entries = [record.assignment for record in backfill_result.records]
    installed_skills = normalize_skill_assignments(installed_entries)
    return AgentConfig(
        agent_id=f"keeper:{project_id}",
        role="keeper",
        system_prompt=_build_keeper_prompt(project_id, project_config, identity),
        scope=AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}"),
        memory_config=MemoryConfig(
            path=f"projects/{project_id}/MEMORY.md",
            max_tokens=4000,
            compact_enabled=True,
            compact_threshold=0.75,
        ),
        llm=llm or LLMConfig(),
        tools=[
            "browser_open_session",
            "browser_navigate",
            "browser_wait_for",
            "browser_snapshot",
            "browser_interact",
            "browser_close_session",
            "list_assigned_skills",
            "start_dev_task",
            "get_dev_task_status",
            "apply_dev_task_patch",
            "create_scout",
            "delegate_task",
            "wait_for_delegation",
            "list_delegations",
            "close_delegation",
            "upsert_draft",
            "evaluate_draft",
            "promote_draft",
            "propose_installed_skill_edit",
            "deploy_pipeline",
            "install_skill",
            "install_keeper_skill",
            "remove_skill",
            "remove_keeper_skill",
            "upgrade_skill",
            "upgrade_keeper_skill",
            "run_keeper_skill",
            "update_config",
            "approve_change",
            "propose_signal_changes",
            "query_data",
            "get_pipeline_status",
            "notify_pm",
            "run_project_command",
            "recall_memory",
        ],
        skills=installed_skills,
        rate_limits=_build_rate_limits(project_config),
        profile_name=profile_name or "keeper_default",
        llm_source=llm_source,
        delegation=DelegationConfig(
            allow_child_agents=True,
            max_child_depth=1,
            scheduling_mode="serial",
        ),
    )


QUEEN_AGENT_ID = "queen:__platform__"
QUEEN_PROJECT_ID = "__platform__"


def build_queen_config(
    *,
    llm: LLMConfig | None = None,
    profile_name: str | None = None,
    llm_source: str | None = None,
) -> AgentConfig:
    """Build AgentConfig for the platform-level Queen agent.

    Queen operates with scope project_id=__platform__ and uses cross-project
    tools (check_platform_health, aggregate_metrics, restart_keeper) that
    receive pool and session_factory at construction time via ToolRegistry.
    """
    return AgentConfig(
        agent_id=QUEEN_AGENT_ID,
        role="queen",
        system_prompt=(
            "You are Queen, the platform-level monitoring agent for the Hive platform.\n\n"
            "Responsibilities:\n"
            "- Monitor all Keeper and Scout agents across all projects\n"
            "- Alert if any agent is silent for more than 30 minutes\n"
            "- Aggregate platform-wide token usage and run metrics\n"
            "- Restart stuck Keeper agents when detected\n\n"
            "Rules:\n"
            "- Always use tools to check status — never assume agents are healthy\n"
            "- Report only anomalies; skip normal state to keep responses concise\n"
            "- Restart a Keeper only when it is genuinely silent >30 min, not just idle\n"
        ),
        scope=AgentScope(project_id=QUEEN_PROJECT_ID, agent_id=QUEEN_AGENT_ID),
        memory_config=MemoryConfig(
            path=f"projects/{QUEEN_PROJECT_ID}/MEMORY.md",
            max_tokens=2000,
            compact_enabled=False,
        ),
        llm=llm or LLMConfig(),
        tools=["check_platform_health", "aggregate_metrics", "restart_keeper"],
        profile_name=profile_name or "queen_default",
        llm_source=llm_source,
    )


def build_scout_config(
    project_id: str,
    group_id: str,
    group_config: dict,
    *,
    group_uuid: str | None = None,
    project_config: dict | None = None,
    project_root: Path | None = None,
    llm: LLMConfig | None = None,
    profile_name: str | None = None,
    llm_source: str | None = None,
) -> AgentConfig:
    """Build Scout AgentConfig from a group's config.yaml dict.

    group_id: the Feishu chat_id — used for DB scope filtering and file paths.
    group_uuid: the groups.id (UUID PK) — used as the agent_id so that two
        different bots in the same group (same chat_id) have distinct agents.
        Falls back to group_id for backwards compatibility.
    """
    scout_cfg = group_config.get("scout", {})
    # Use group UUID as the unique agent identifier when available.
    # This allows multiple Scouts in the same Feishu group (different channels).
    agent_id = f"scout:{project_id}:{group_uuid or group_id}"
    raw_group_entries = group_config.get("installed_skills", [])
    installed_entries: list[object] = list(raw_group_entries) if isinstance(raw_group_entries, list) else []
    if project_root is not None and (project_root / "groups" / group_id / "config.yaml").exists():
        backfill_result = InstalledSkillBackfillService(project_root).backfill_scout_assignments(
            group_id=group_id,
            target_agent_id=agent_id,
        )
        installed_entries = [record.assignment for record in backfill_result.records]
    installed_skills = normalize_skill_assignments(installed_entries)
    return AgentConfig(
        agent_id=agent_id,
        role="scout",
        system_prompt=_build_scout_prompt(scout_cfg),
        scope=AgentScope(
            project_id=project_id,
            group_id=group_id,
            agent_id=agent_id,
        ),
        memory_config=MemoryConfig(
            path=f"projects/{project_id}/groups/{group_id}/MEMORY.md",
            max_tokens=500,
            compact_enabled=False,
        ),
        llm=llm or LLMConfig(),
        tools=["list_assigned_skills", "run_skill", "search_live", "send_message", "record_signal", "recall_memory"],
        skills=installed_skills,
        rate_limits=_build_rate_limits(project_config or {}),
        profile_name=profile_name or "scout_default",
        llm_source=llm_source,
    )
