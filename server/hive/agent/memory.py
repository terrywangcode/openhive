"""MemorySystem — file-based agent memory with layered loading and date-log writing."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import structlog

from hive.agent.config import MemoryConfig

if TYPE_CHECKING:
    from hive.agent.providers.base import LLMResponse

logger = structlog.get_logger("hive.agent.memory")


class MemorySystem:
    """Generic memory system shared by Keeper and Scout.

    Differences are controlled by ``MemoryConfig`` (compact toggle, token budget, etc.).

    Memory layers (highest priority first):
    1. MEMORY.md — permanent project facts (always loaded)
    2. Role files: SCOUTS_REGISTRY.md, HEARTBEAT.md (Keeper only)
    3. Date logs — recent 7 days, time-decayed (Keeper only)
    4. GLOBAL.md — cross-project knowledge (if budget allows)
    """

    def __init__(self, config: MemoryConfig, vector_store=None):
        self.config = config
        self.path = Path(config.path)
        self.project_dir = self.path.parent  # projects/{project_id}/
        self.vector_store = vector_store  # Phase 2: PgVectorStore; MVP: None

    async def load(self) -> str:
        """Build the memory context string injected into the system prompt."""
        budget = self.config.max_tokens
        sections: list[tuple[str, str]] = []

        # Layer 1: MEMORY.md (mandatory)
        memory_content = self._read_file(self.path)
        if memory_content:
            tokens = self._estimate_tokens(memory_content)
            sections.append(("## Project Memory", memory_content))
            budget -= tokens

        # Layer 2: Role files (Keeper only — compact_enabled acts as Keeper flag)
        if self.config.compact_enabled:
            for filename in ("SCOUTS_REGISTRY.md", "HEARTBEAT.md"):
                filepath = self.project_dir / filename
                content = self._read_file(filepath)
                if content and budget > 200:
                    sections.append((f"## {filename.removesuffix('.md')}", content))
                    budget -= self._estimate_tokens(content)

        # Layer 3: Date logs (Keeper only)
        if self.config.compact_enabled and budget > 500:
            date_content = self._load_date_logs(budget)
            if date_content:
                sections.append(("## Recent Logs", date_content))
                budget -= self._estimate_tokens(date_content)

        # Layer 4: GLOBAL.md (if budget remains)
        if budget > 300:
            global_path = self.project_dir.parent / "GLOBAL.md"
            global_content = self._read_file(global_path)
            if global_content:
                max_chars = budget * 3
                sections.append(("## Global Knowledge", global_content[:max_chars]))

        return "\n\n".join(f"{title}\n{content}" for title, content in sections)

    def _load_date_logs(self, budget: int) -> str:
        """Load up to 7 days of date logs with time-decay truncation."""
        logs_dir = self.project_dir / "memory"
        if not logs_dir.exists():
            return ""

        parts: list[str] = []
        used = 0
        today = date.today()

        for days_ago in range(7):
            d = today - timedelta(days=days_ago)
            log_file = logs_dir / f"{d.isoformat()}.md"
            content = self._read_file(log_file)
            if not content:
                continue

            # Time-decay: full text for today/yesterday, truncated for older entries
            if days_ago >= 2:
                content = content[:500] + "\n...(truncated)"

            tokens = self._estimate_tokens(content)
            if used + tokens > budget:
                break

            parts.append(f"### {d.isoformat()}\n{content}")
            used += tokens

        return "\n\n".join(parts)

    async def maybe_save(
        self,
        input_msg: str,
        response: LLMResponse,
        messages: list[dict],
    ) -> None:
        """Persist memory after a conversation turn.

        Keeper (compact_enabled): writes a one-line summary to today's date log.
        Scout: no-op in MVP (group memory updated manually by Keeper via create_scout).
        """
        if self.config.compact_enabled:
            await self._write_date_log(input_msg, response)

        # Phase 2: async vector-store indexing
        if self.vector_store:
            import asyncio

            asyncio.create_task(self._index_to_vector_store(input_msg, response))

    async def _write_date_log(self, input_msg: str, response: LLMResponse) -> None:
        today_log = self.project_dir / "memory" / f"{date.today().isoformat()}.md"
        today_log.parent.mkdir(parents=True, exist_ok=True)
        summary_line = f"- {input_msg[:100]} → {response.text[:200]}\n"
        with today_log.open("a", encoding="utf-8") as f:
            f.write(summary_line)

    async def save_on_release(self) -> None:
        """Called by AgentPool before releasing an agent. Ensures memory is flushed.

        MVP: date logs are already written in maybe_save; nothing extra needed.
        Phase 2: trigger MEMORY.md long-term fact extraction here.
        """

    async def maybe_compact(self) -> bool:
        """Keeper only: compact MEMORY.md if it exceeds the token threshold.

        Returns True if compaction was triggered.
        """
        if not self.config.compact_enabled:
            return False

        content = self._read_file(self.path)
        if not content:
            return False

        tokens = self._estimate_tokens(content)
        if tokens < self.config.max_tokens * self.config.compact_threshold:
            return False

        logger.info(
            "memory.compact_triggered",
            path=str(self.path),
            tokens=tokens,
            threshold=int(self.config.max_tokens * self.config.compact_threshold),
        )
        # TODO(week-2): invoke LLM to compress MEMORY.md — implement in Week 2
        return True

    async def _index_to_vector_store(self, input_msg: str, response: LLMResponse) -> None:
        """Phase 2: asynchronously index conversation into the vector store."""
        if len(input_msg) < 10 or len(response.text) < 20:
            return
        try:
            project_id = self.path.parts[1] if len(self.path.parts) > 1 else "unknown"
            await self.vector_store.upsert(
                text=f"User: {input_msg}\nReply: {response.text[:500]}",
                metadata={
                    "project_id": project_id,
                    "type": "conversation",
                    "date": date.today().isoformat(),
                    "input_tokens": response.usage.input_tokens,
                },
            )
        except Exception as exc:
            logger.warning("vector_store.index_failed", error=str(exc))

    def _read_file(self, path: Path) -> str:
        if path.exists():
            return path.read_text(encoding="utf-8")
        return ""

    def _estimate_tokens(self, text: str) -> int:
        """Rough token estimate: ~3 chars per token for mixed Chinese/English."""
        return len(text) // 3
