"""AgentPool — Abstract interface for agent lifecycle management.

Upper-layer code (Gateway) MUST program against this interface only.
The MVP uses LocalAgentPool; Phase 2+ can transparently substitute
ContainerAgentPool or K8sAgentPool.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Protocol

from hive.agent.config import AgentConfig


class ManagedAgent(Protocol):
    """Common runtime surface returned by any AgentPool implementation."""

    config: AgentConfig
    tools: object | None

    async def run(
        self,
        input_msg: str,
        *,
        sender: str | None = None,
        session_id: str | None = None,
    ) -> str:
        """Execute one agent turn and return the response text."""
        ...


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
