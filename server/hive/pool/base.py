"""AgentPool — Abstract interface for agent lifecycle management."""

from abc import ABC, abstractmethod

from hive.agent.config import AgentConfig


class AgentPool(ABC):

    @abstractmethod
    async def get_or_create(self, config: AgentConfig):  # -> HiveAgent
        ...

    @abstractmethod
    async def release(self, agent_id: str) -> None:
        ...

    @abstractmethod
    async def list_agents(self) -> list[dict]:
        ...
