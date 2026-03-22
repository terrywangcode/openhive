"""AgentConfig — Agent configuration. All Keeper/Scout/Queen differences defined here."""

from dataclasses import dataclass, field

from hive.agent.scope import AgentScope


@dataclass
class MemoryConfig:
    path: str
    max_tokens: int = 4000
    compact_enabled: bool = False
    compact_threshold: float = 0.75


@dataclass
class LLMConfig:
    model: str = "claude-sonnet-4-6"
    max_tokens: int = 4096
    temperature: float = 0.3


@dataclass
class AgentConfig:
    agent_id: str
    role: str  # "keeper" / "scout" / "queen"
    system_prompt: str
    scope: AgentScope
    memory_config: MemoryConfig
    llm: LLMConfig
    tools: list[str]
    skills: list[str] = field(default_factory=list)


def build_keeper_config(project_id: str, project_config: dict) -> AgentConfig:
    """Build Keeper AgentConfig from project configuration."""
    # TODO: implement
    raise NotImplementedError


def build_scout_config(project_id: str, group_id: str, group_config: dict) -> AgentConfig:
    """Build Scout AgentConfig from group configuration."""
    # TODO: implement
    raise NotImplementedError
