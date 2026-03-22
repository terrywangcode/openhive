"""AgentScope — Agent permission boundary. Set at creation, immutable at runtime."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AgentScope:
    project_id: str
    group_id: str | None = None
    agent_id: str = ""

    @property
    def memory_path(self) -> Path:
        if self.group_id:
            return Path(f"projects/{self.project_id}/groups/{self.group_id}/MEMORY.md")
        return Path(f"projects/{self.project_id}/MEMORY.md")

    @property
    def is_platform_level(self) -> bool:
        return self.project_id == "__platform__"
