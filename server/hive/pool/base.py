"""AgentPool — Abstract interface for agent lifecycle management.

Upper-layer code (Gateway) MUST program against this interface only.
The MVP uses LocalAgentPool; Phase 2+ can transparently substitute
ContainerAgentPool or K8sAgentPool.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Protocol

from hive.agent.config import AgentConfig
from hive.agent.run_state import RunResumeRequest, RunResumeStatus


class ManagedAgent(Protocol):
    """Common runtime surface returned by any AgentPool implementation."""

    @property
    def config(self) -> AgentConfig:
        """Return the immutable runtime config for this agent."""
        ...

    @property
    def tools(self) -> object | None:
        """Return the tool registry bound to this agent, if any."""
        ...

    async def run(
        self,
        input_msg: str,
        *,
        sender: str | None = None,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> str:
        """Execute one agent turn and return the response text."""
        ...

    async def resume_from_run_state(
        self,
        request: RunResumeRequest,
        *,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> AgentResumeRunResult:
        """Resume one approval-interrupted run and return response text."""
        ...


@dataclass(frozen=True, slots=True)
class AgentResumeRunResult:
    """Typed result returned after a runtime approval-resume attempt."""

    status: RunResumeStatus
    reply: str


@dataclass(frozen=True, slots=True)
class ChildAgentTaskStatus:
    """Status snapshot for one delegated child-agent task."""

    task_id: str
    parent_agent_id: str
    child_agent_id: str
    profile_name: str | None
    status: str
    created_at: float
    updated_at: float
    pending_messages: int
    last_input: str | None = None
    last_output: str | None = None
    last_error: str | None = None


@dataclass(frozen=True, slots=True)
class DelegationContext:
    """Bounded lineage metadata threaded from one parent run into one child run."""

    parent_agent_id: str
    parent_run_id: str
    child_task_id: str
    target_kind: str
    target_ref: str
    parent_tool_use_id: str | None = None
    profile_name: str | None = None

    def to_payload(self) -> dict[str, str]:
        payload = {
            "parent_agent_id": self.parent_agent_id,
            "parent_run_id": self.parent_run_id,
            "child_task_id": self.child_task_id,
            "target_kind": self.target_kind,
            "target_ref": self.target_ref,
        }
        if self.parent_tool_use_id:
            payload["parent_tool_use_id"] = self.parent_tool_use_id
        if self.profile_name:
            payload["profile_name"] = self.profile_name
        return payload


class AgentPool(ABC):
    """Abstract lifecycle manager for HiveAgent instances."""

    @abstractmethod
    async def get_or_create(self, config: AgentConfig) -> ManagedAgent:
        """Return an existing agent or create a new one from *config*."""
        ...

    @abstractmethod
    async def release(self, agent_id: str) -> None:
        """Persist agent memory, then remove it from the active pool."""
        ...

    @abstractmethod
    async def list_agents(self) -> list[dict]:
        """Return a status snapshot of all currently active agents."""
        ...

    @abstractmethod
    async def resume_run(
        self,
        *,
        config: AgentConfig,
        request: RunResumeRequest,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> AgentResumeRunResult:
        """Route one approval resume request through the managed agent lifecycle."""
        ...

    @abstractmethod
    async def spawn_child(
        self,
        *,
        parent_agent_id: str,
        config: AgentConfig,
        initial_input: str | None = None,
        sender: str | None = None,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> ChildAgentTaskStatus:
        """Create one child agent task and optionally enqueue its first input."""
        ...

    @abstractmethod
    async def send_input(
        self,
        child_task_id: str,
        input_msg: str,
        *,
        sender: str | None = None,
        session_id: str | None = None,
    ) -> ChildAgentTaskStatus:
        """Queue one new input for an existing child agent task."""
        ...

    @abstractmethod
    async def wait_for_result(
        self,
        child_task_id: str,
        *,
        timeout_seconds: float | None = None,
    ) -> ChildAgentTaskStatus:
        """Wait until one child task becomes idle after processing queued work."""
        ...

    @abstractmethod
    async def list_child_tasks(
        self,
        *,
        parent_agent_id: str | None = None,
    ) -> list[ChildAgentTaskStatus]:
        """Return the currently tracked child-agent tasks."""
        ...

    @abstractmethod
    async def close_child(self, child_task_id: str) -> None:
        """Close one child-agent task and release its underlying agent."""
        ...
