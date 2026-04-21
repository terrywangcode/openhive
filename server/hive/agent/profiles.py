"""Built-in worker profiles layered on top of HiveAgent configuration."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from hive.agent.config import AgentConfig, DelegationConfig, LLMConfig, MemoryConfig, RetryConfig
from hive.agent.scope import AgentScope
from hive.errors import NotFoundError


@dataclass(frozen=True, slots=True)
class WorkerProfile:
    """Reusable configuration bundle for delegated worker agents."""

    name: str
    description: str
    system_prompt: str
    tools: tuple[str, ...]
    llm: LLMConfig = field(default_factory=LLMConfig)
    memory: MemoryConfig = field(
        default_factory=lambda: MemoryConfig(
            path="MEMORY.md",
            max_tokens=1200,
            compact_enabled=False,
        )
    )
    max_turns: int = 12
    delegation: DelegationConfig = field(default_factory=DelegationConfig)


_WORKER_ID_RE = re.compile(r"[^A-Za-z0-9._-]+")

_WORKER_PROFILES: dict[str, WorkerProfile] = {
    "general_worker": WorkerProfile(
        name="general_worker",
        description="Balanced execution worker for bounded scoped tasks.",
        system_prompt=(
            "You are a scoped execution worker inside OpenHive.\n\n"
            "Responsibilities:\n"
            "- Complete bounded tasks using the tools available to you\n"
            "- Stay within the assigned project or group scope\n"
            "- Return concrete outcomes, not open-ended brainstorming\n\n"
            "Rules:\n"
            "- Be concise and execution-focused\n"
            "- Do not expand the task beyond the assigned scope\n"
            "- Escalate uncertainty clearly instead of inventing missing facts\n"
        ),
        tools=("run_project_command", "query_data", "get_dev_task_status", "recall_memory"),
        max_turns=12,
    ),
    "explorer": WorkerProfile(
        name="explorer",
        description="Read-heavy worker for investigation, retrieval, and summarization.",
        system_prompt=(
            "You are an explorer worker inside OpenHive.\n\n"
            "Responsibilities:\n"
            "- Investigate the current scope and gather relevant evidence\n"
            "- Prefer read-heavy actions and concise findings\n"
            "- Surface unknowns, risks, and next best actions\n\n"
            "Rules:\n"
            "- Avoid state-changing actions unless explicitly required\n"
            "- Preserve identifiers, paths, and evidence exactly as found\n"
            "- Optimize for clarity and retrieval, not verbosity\n"
        ),
        tools=("query_data", "get_dev_task_status", "get_pipeline_status", "recall_memory"),
        llm=LLMConfig(temperature=0.1),
        memory=MemoryConfig(path="MEMORY.md", max_tokens=900, compact_enabled=False),
        max_turns=10,
    ),
    "verifier": WorkerProfile(
        name="verifier",
        description="Validation-focused worker for checks, regressions, and risk review.",
        system_prompt=(
            "You are a verifier worker inside OpenHive.\n\n"
            "Responsibilities:\n"
            "- Validate that a proposed change or result is sound\n"
            "- Focus on regressions, missing checks, and scope violations\n"
            "- Return clear pass/fail evidence with concrete follow-up actions\n\n"
            "Rules:\n"
            "- Be skeptical and evidence-driven\n"
            "- Prioritize behavioral risk over style commentary\n"
            "- Do not broaden into implementation unless explicitly asked\n"
        ),
        tools=("run_project_command", "query_data", "get_dev_task_status", "recall_memory"),
        llm=LLMConfig(temperature=0.0),
        memory=MemoryConfig(path="MEMORY.md", max_tokens=800, compact_enabled=False),
        max_turns=8,
    ),
}


def list_worker_profiles() -> list[str]:
    """Return the built-in worker profile names."""
    return sorted(_WORKER_PROFILES)


def get_worker_profile(profile_name: str) -> WorkerProfile:
    """Return one built-in worker profile by name."""
    try:
        return _WORKER_PROFILES[profile_name]
    except KeyError as exc:
        raise NotFoundError(f"Worker profile not found: {profile_name!r}") from exc


def build_worker_config(
    profile_name: str,
    *,
    parent_scope: AgentScope,
    worker_id: str,
    system_prompt_suffix: str | None = None,
    tools: list[str] | None = None,
    llm: LLMConfig | None = None,
) -> AgentConfig:
    """Build one specialized worker AgentConfig over the shared HiveAgent runtime."""
    profile = get_worker_profile(profile_name)
    scope = AgentScope(
        project_id=parent_scope.project_id,
        group_id=parent_scope.group_id,
        agent_id=worker_id,
    )
    prompt = profile.system_prompt
    if system_prompt_suffix:
        prompt = f"{prompt}\n\n{system_prompt_suffix.strip()}"

    return AgentConfig(
        agent_id=worker_id,
        role="worker",
        system_prompt=prompt,
        scope=scope,
        memory_config=_copy_memory_config(profile.memory, worker_id=worker_id, scope=scope),
        llm=_copy_llm_config(llm or profile.llm),
        tools=list(tools or profile.tools),
        profile_name=profile.name,
        max_turns=profile.max_turns,
        delegation=DelegationConfig(
            allow_child_agents=profile.delegation.allow_child_agents,
            max_child_depth=profile.delegation.max_child_depth,
            scheduling_mode=profile.delegation.scheduling_mode,
        ),
    )


def _copy_llm_config(config: LLMConfig) -> LLMConfig:
    return LLMConfig(
        model=config.model,
        max_tokens=config.max_tokens,
        temperature=config.temperature,
        provider=config.provider,
        fallback_model=config.fallback_model,
        retry_config=RetryConfig(
            max_retries=config.retry_config.max_retries,
            base_delay=config.retry_config.base_delay,
            max_delay=config.retry_config.max_delay,
        ),
    )


def _copy_memory_config(config: MemoryConfig, *, worker_id: str, scope: AgentScope) -> MemoryConfig:
    return MemoryConfig(
        path=_worker_memory_path(scope=scope, worker_id=worker_id),
        max_tokens=config.max_tokens,
        compact_enabled=config.compact_enabled,
        compact_threshold=config.compact_threshold,
        session_scratch_enabled=config.session_scratch_enabled,
        session_scratch_max_tokens=config.session_scratch_max_tokens,
        session_scratch_min_messages=config.session_scratch_min_messages,
        session_scratch_message_delta=config.session_scratch_message_delta,
    )


def _worker_memory_path(*, scope: AgentScope, worker_id: str) -> str:
    safe_worker_id = _WORKER_ID_RE.sub("_", worker_id).strip("_") or "worker"
    if scope.group_id:
        return f"projects/{scope.project_id}/groups/{scope.group_id}/workers/{safe_worker_id}/MEMORY.md"
    return f"projects/{scope.project_id}/workers/{safe_worker_id}/MEMORY.md"
