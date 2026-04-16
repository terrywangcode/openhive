"""Shared contracts for separated agent-runtime backends."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from hive.agent.config import AgentConfig


@dataclass(frozen=True)
class AgentContainerRecord:
    """Runtime metadata for one isolated agent runtime instance."""

    agent_id: str
    container_id: str
    base_url: str
    status: str
    owner_id: str | None = None


@dataclass(frozen=True)
class ContainerReconcileResult:
    """One reconciliation decision for a separated agent runtime."""

    agent_id: str
    container_id: str
    status: str
    owner_id: str | None
    action: str
    reason: str


class AgentContainerRuntime(Protocol):
    """Lifecycle backend for containerized or otherwise isolated agents."""

    async def ensure_agent(self, config: AgentConfig) -> AgentContainerRecord:
        """Create or reuse the runtime that should host one agent."""
        ...

    async def stop_agent(self, *, agent_id: str, container_id: str) -> None:
        """Stop and clean up one isolated runtime instance."""
        ...

    async def list_agents(self) -> list[AgentContainerRecord]:
        """Return the backend's current view of managed isolated runtimes."""
        ...
