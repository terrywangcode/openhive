"""MemorySystem — storage-backed agent memory with layered loading and date-log writing."""

from __future__ import annotations

import asyncio
import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import structlog

from hive.agent.config import MemoryConfig
from hive.agent.memory_store import FileMemoryStore, MemoryStore
from hive.agent.runtime_policy import MemoryRuntimePolicy, RuntimePolicy, build_runtime_policy
from hive.db.scoped import ScopedDB

if TYPE_CHECKING:
    from hive.agent.providers.base import LLMResponse
    from hive.agent.scope import AgentScope

logger = structlog.get_logger("hive.agent.memory")
_MEMORY_ENTRY_LINE_RE = re.compile(r"^\s*(?:[-*]|\d+[.)])\s+")


@dataclass(slots=True)
class MemoryLayer:
    name: str
    title: str
    content: str
    token_cost: int
    budgeted: bool = True

    def render(self) -> str:
        return f"{self.title}\n{self.content}"


@dataclass(slots=True)
class MemoryEntryProvenance:
    run_ids: list[str]
    session_ids: list[str]
    trace_ids: list[str]
    message_count: int


class MemoryLoader:
    name: str
    title: str
    minimum_budget: int = 0

    def load(self, memory: MemorySystem, remaining_budget: int) -> MemoryLayer | None:  # type: ignore[name-defined]
        raise NotImplementedError


class IdentityMemoryLoader(MemoryLoader):
    name = "identity"
    title = "## Agent Identity"

    def load(self, memory: MemorySystem, remaining_budget: int) -> MemoryLayer | None:  # type: ignore[name-defined]
        identity_path = memory.project_dir / "IDENTITY.md"
        identity_content = memory._read_file(identity_path)
        if not identity_content:
            return None
        return MemoryLayer(
            name=self.name,
            title=self.title,
            content=identity_content,
            token_cost=memory._estimate_tokens(identity_content),
            budgeted=False,
        )


class DurableProjectMemoryLoader(MemoryLoader):
    name = "project_memory"
    title = "## Project Memory"

    def load(self, memory: MemorySystem, remaining_budget: int) -> MemoryLayer | None:  # type: ignore[name-defined]
        content = memory._read_file(memory.path)
        if not content:
            return None
        return MemoryLayer(
            name=self.name,
            title=self.title,
            content=content,
            token_cost=memory._estimate_tokens(content),
        )


class PersistedSessionSummaryLoader(MemoryLoader):
    name = "persisted_session_summary"
    title = "## Persisted Session Summary"
    minimum_budget = 120

    def load(self, memory: MemorySystem, remaining_budget: int) -> MemoryLayer | None:  # type: ignore[name-defined]
        if not memory._persisted_session_summary or remaining_budget <= self.minimum_budget:
            return None
        return MemoryLayer(
            name=self.name,
            title=self.title,
            content=memory._persisted_session_summary,
            token_cost=memory._estimate_tokens(memory._persisted_session_summary),
        )


class SessionScratchLoader(MemoryLoader):
    name = "session_scratch"
    title = "## Session Scratch"
    minimum_budget = 100

    def load(self, memory: MemorySystem, remaining_budget: int) -> MemoryLayer | None:  # type: ignore[name-defined]
        if not memory._session_scratch or remaining_budget <= self.minimum_budget:
            return None
        scratch_max_chars = memory.memory_policy.session_scratch_max_tokens * 3
        content = memory._session_scratch[:scratch_max_chars]
        return MemoryLayer(
            name=self.name,
            title=self.title,
            content=content,
            token_cost=memory._estimate_tokens(content),
        )


class RoleFileMemoryLoader(MemoryLoader):
    name = "role_files"
    title = "## Role Files"
    minimum_budget = 200

    def load(self, memory: MemorySystem, remaining_budget: int) -> MemoryLayer | None:  # type: ignore[name-defined]
        if not memory.memory_policy.compact_enabled or remaining_budget <= self.minimum_budget:
            return None
        contents: list[str] = []
        total_tokens = 0
        for filename in ("SCOUTS_REGISTRY.md", "HEARTBEAT.md"):
            filepath = memory.project_dir / filename
            content = memory._read_file(filepath)
            if not content:
                continue
            contents.append(f"### {filename.removesuffix('.md')}\n{content}")
            total_tokens += memory._estimate_tokens(content)
        if not contents:
            return None
        return MemoryLayer(
            name=self.name,
            title=self.title,
            content="\n\n".join(contents),
            token_cost=total_tokens,
        )


class RecentLogsMemoryLoader(MemoryLoader):
    name = "recent_logs"
    title = "## Recent Logs"
    minimum_budget = 500

    def load(self, memory: MemorySystem, remaining_budget: int) -> MemoryLayer | None:  # type: ignore[name-defined]
        if not memory.memory_policy.compact_enabled or remaining_budget <= self.minimum_budget:
            return None
        content = memory._load_date_logs(remaining_budget)
        if not content:
            return None
        return MemoryLayer(
            name=self.name,
            title=self.title,
            content=content,
            token_cost=memory._estimate_tokens(content),
        )


class GlobalMemoryLoader(MemoryLoader):
    name = "global_memory"
    title = "## Global Knowledge"
    minimum_budget = 300

    def load(self, memory: MemorySystem, remaining_budget: int) -> MemoryLayer | None:  # type: ignore[name-defined]
        if remaining_budget <= self.minimum_budget:
            return None
        global_path = memory.project_dir.parent / "GLOBAL.md"
        global_content = memory._read_file(global_path)
        if not global_content:
            return None
        max_chars = remaining_budget * 3
        content = global_content[:max_chars]
        return MemoryLayer(
            name=self.name,
            title=self.title,
            content=content,
            token_cost=memory._estimate_tokens(content),
        )


class MemorySystem:
    """Generic memory system shared by Keeper and Scout.

    Differences are controlled by ``MemoryConfig`` (compact toggle, token budget, etc.).

    Memory layers (highest priority first):
    1. MEMORY.md — permanent project facts (always loaded)
    2. Role files: SCOUTS_REGISTRY.md, HEARTBEAT.md (Keeper only)
    3. Date logs — recent 7 days, time-decayed (Keeper only)
    4. GLOBAL.md — cross-project knowledge (if budget allows)
    """

    def __init__(
        self,
        config: MemoryConfig,
        vector_store=None,
        llm_client=None,
        runtime_policy: RuntimePolicy | None = None,
        scope: AgentScope | None = None,
        session_factory=None,
        store: MemoryStore | None = None,
    ):
        self.config = config
        self.runtime_policy = runtime_policy or build_runtime_policy(memory_config=config)
        self.memory_policy: MemoryRuntimePolicy = self.runtime_policy.memory
        self.path = Path(config.path)
        self.project_dir = self.path.parent  # projects/{project_id}/
        self.vector_store = vector_store  # Phase 2: PgVectorStore; MVP: None
        self._llm_client = llm_client    # injected by HiveAgent for compact support
        self._scope = scope
        self._session_factory = session_factory
        self.store = store or FileMemoryStore()
        self._session_scratch = ""
        self._persisted_session_summary = ""
        self._session_scratch_message_count = 0

    def load_session_scratch(self) -> str:
        """Return the current in-memory session scratch summary."""
        return self._session_scratch

    def restore_session_scratch(self, summary: str | None) -> None:
        """Restore session scratch from checkpoint state without promoting it to durable memory."""
        self._session_scratch = (summary or "").strip()
        self._session_scratch_message_count = 0

    def set_persisted_session_summary(self, summary: str | None) -> None:
        """Set the dedicated persisted session summary loaded from the database."""
        self._persisted_session_summary = (summary or "").strip()

    def _loaders(self) -> list[MemoryLoader]:
        loader_map: dict[str, MemoryLoader] = {
            "identity": IdentityMemoryLoader(),
            "project_memory": DurableProjectMemoryLoader(),
            "persisted_session_summary": PersistedSessionSummaryLoader(),
            "session_scratch": SessionScratchLoader(),
            "role_files": RoleFileMemoryLoader(),
            "recent_logs": RecentLogsMemoryLoader(),
            "global_memory": GlobalMemoryLoader(),
        }
        return [
            loader_map[name]
            for name in self.memory_policy.loader_order
            if name in loader_map
        ]

    async def load_layers(self) -> list[MemoryLayer]:
        """Return structured memory layers in prompt-injection order."""
        budget = self.config.max_tokens
        layers: list[MemoryLayer] = []

        if self.memory_policy.compact_enabled:
            created_stub = False
            hb_path = self.project_dir / "HEARTBEAT.md"
            if not self._exists(hb_path):
                self._ensure_heartbeat_md(hb_path)
                created_stub = True
            identity_path = self.project_dir / "IDENTITY.md"
            if not self._exists(identity_path):
                self._ensure_identity_md(identity_path)
                created_stub = True
            if created_stub:
                await self.store.persist_pending()

        for loader in self._loaders():
            layer = loader.load(self, budget)
            if layer is None:
                continue
            layers.append(layer)
            if layer.budgeted:
                budget -= layer.token_cost

        return layers

    async def load(self) -> str:
        """Build the memory context string injected into the system prompt."""
        layers = await self.load_layers()
        return "\n\n".join(layer.render() for layer in layers)

    def _load_date_logs(self, budget: int) -> str:
        """Load up to 7 days of date logs with time-decay truncation."""
        parts: list[str] = []
        used = 0
        today = date.today()

        for days_ago in range(7):
            d = today - timedelta(days=days_ago)
            log_file = self.project_dir / "memory" / f"{d.isoformat()}.md"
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
        if self.memory_policy.compact_enabled:
            await self._write_date_log(input_msg, response)

        # Phase 2: async vector-store indexing
        if self.vector_store:
            import asyncio

            asyncio.create_task(self._index_to_vector_store(input_msg, response))

    async def refresh_session_scratch(
        self,
        messages: list[dict],
        *,
        force: bool = False,
    ) -> bool:
        """Refresh session-local working memory without touching durable memory."""
        if not self.memory_policy.session_scratch_enabled:
            return False
        if self._llm_client is None:
            return False
        if len(messages) < self.memory_policy.session_scratch_min_messages:
            return False
        if (
            not force
            and len(messages) - self._session_scratch_message_count
            < self.memory_policy.session_scratch_message_delta
        ):
            return False

        recent_messages = messages[-16:]
        conversation_text = "\n".join(
            f"[{m['role']}] {str(m.get('content', ''))[:500]}"
            for m in recent_messages
            if m.get("content")
        )
        prior_scratch = self._session_scratch or "<empty>"
        try:
            resp = await self._llm_client.chat(
                [
                    {
                        "role": "system",
                        "content": (
                            "You maintain SESSION-LOCAL working memory for an active agent session. "
                            "Refresh the scratch summary using the prior scratch summary and the "
                            "recent conversation below.\n"
                            "Keep only transient but useful context: active goals, pending tasks, "
                            "recent tool findings, unresolved questions, file paths, IDs, and short-lived "
                            "constraints that help the current session survive trimming.\n"
                            "Do NOT store durable preferences, long-term project facts, or anything that "
                            "belongs in MEMORY.md.\n"
                            "Output the full refreshed scratch summary as bullet points. "
                            "Reply exactly 'NONE' if the scratch summary should be empty."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Prior scratch summary:\n{prior_scratch}\n\n"
                            f"Recent conversation:\n{conversation_text}"
                        ),
                    },
                ]
            )
        except Exception as exc:
            logger.warning("memory.session_scratch_refresh_failed", error=str(exc))
            return False

        text = resp.text.strip()
        self._session_scratch = "" if text.upper() == "NONE" else text
        self._session_scratch_message_count = len(messages)
        logger.info(
            "memory.session_scratch_refreshed",
            message_count=len(messages),
            scratch_chars=len(self._session_scratch),
        )
        return True

    async def _write_date_log(self, input_msg: str, response: LLMResponse) -> None:
        # Escape embedded newlines so each log entry is exactly one line
        safe_input = input_msg[:200].replace("\n", " ").replace("\r", "")
        safe_reply = response.text[:500].replace("\n", " ").replace("\r", "")
        summary_line = f"- {safe_input} → {safe_reply}\n"
        await self._append_document(self._today_log_path(), summary_line)

    async def save_on_release(self, recent_messages: list[dict] | None = None) -> None:
        """Extract durable facts from the last session before the agent is released.

        Called by LocalAgentPool just before evicting an idle agent.  Any facts
        learned during the session that were NOT already written to MEMORY.md
        or date logs are preserved here so they survive the next cold-start.

        Args:
            recent_messages: Last N messages from the agent's run() session.
                Skip extraction when None or fewer than 3 messages.
        """
        if not recent_messages or len(recent_messages) < 3:
            return
        if self._llm_client is None:
            return

        conversation_text = "\n".join(
            f"[{m['role']}] {str(m.get('content', ''))[:400]}"
            for m in recent_messages[-20:]
            if m.get("content")
        )
        try:
            resp = await self._llm_client.chat(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a memory extraction assistant. "
                            "Review this conversation and extract DURABLE FACTS that should "
                            "persist across sessions:\n"
                            "- Customer preferences and behavioural rules\n"
                            "- Decisions made and their rationale\n"
                            "- Deadlines, schedules, recurring patterns\n"
                            "- Configuration changes\n\n"
                            "Do NOT include: greetings, debugging steps, transient status.\n"
                            "Output: bullet-point list. Reply exactly 'NONE' if nothing is worth preserving."
                        ),
                    },
                    {"role": "user", "content": conversation_text},
                ]
            )
            text = resp.text.strip()
            if text.upper() == "NONE" or not text:
                return

            today_log = self._today_log_path()
            await self._append_document(today_log, f"\n<!-- save_on_release -->\n{text}\n")
            entries = self._split_memory_entries(text)
            await self._persist_memory_entries(
                entries,
                storage_path=today_log,
                provenance=self._extract_provenance(recent_messages),
                source_event="save_on_release",
            )

            logger.info("memory.save_on_release_done", log=str(today_log))
        except Exception as exc:
            logger.warning("memory.save_on_release_failed", error=str(exc))

    @staticmethod
    def _split_memory_entries(text: str) -> list[str]:
        entries: list[str] = []
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            normalized = _MEMORY_ENTRY_LINE_RE.sub("", line, count=1).strip()
            if normalized:
                entries.append(normalized)
        if entries:
            return entries
        stripped = text.strip()
        return [stripped] if stripped else []

    @staticmethod
    def _extract_provenance(recent_messages: list[dict]) -> MemoryEntryProvenance:
        def _collect(key: str) -> list[str]:
            values: list[str] = []
            seen: set[str] = set()
            for message in recent_messages:
                raw_value = message.get(key)
                if not raw_value:
                    continue
                value = str(raw_value)
                if value in seen:
                    continue
                seen.add(value)
                values.append(value)
            return values

        return MemoryEntryProvenance(
            run_ids=_collect("_run_id"),
            session_ids=_collect("_session_id"),
            trace_ids=_collect("_trace_id"),
            message_count=len(recent_messages),
        )

    async def _persist_memory_entries(
        self,
        entries: list[str],
        *,
        storage_path: Path,
        provenance: MemoryEntryProvenance,
        source_event: str,
    ) -> None:
        if not entries or self._scope is None or self._session_factory is None:
            return

        db = ScopedDB(self._scope, self._session_factory)
        for index, entry in enumerate(entries):
            await db.insert(
                "agent_memory_entries",
                id=uuid.uuid4().hex,
                agent_id=self._scope.agent_id,
                run_id=provenance.run_ids[-1] if provenance.run_ids else None,
                session_id=provenance.session_ids[-1] if provenance.session_ids else None,
                trace_id=provenance.trace_ids[-1] if provenance.trace_ids else "",
                source_event=source_event,
                storage_path=str(storage_path),
                content_text=entry,
                content_hash=hashlib.sha256(entry.encode("utf-8")).hexdigest(),
                extra={
                    "entry_index": index,
                    "entry_count": len(entries),
                    "message_count": provenance.message_count,
                    "source_run_ids": list(provenance.run_ids),
                    "source_session_ids": list(provenance.session_ids),
                    "source_trace_ids": list(provenance.trace_ids),
                },
            )

    async def maybe_compact(self) -> bool:
        """Keeper only: compact MEMORY.md if it exceeds the token threshold.

        Returns True if compaction was triggered.
        """
        if not self.memory_policy.compact_enabled:
            return False

        content = self._read_file(self.path)
        if not content:
            return False

        tokens = self._estimate_tokens(content)
        if tokens < self.config.max_tokens * self.memory_policy.compact_threshold:
            return False

        logger.info(
            "memory.compact_triggered",
            path=str(self.path),
            tokens=tokens,
            threshold=int(self.config.max_tokens * self.memory_policy.compact_threshold),
        )
        await self._compact_memory_md(content)
        return True

    async def _compact_memory_md(self, content: str) -> None:
        """Invoke the LLM to compress MEMORY.md to its key facts.

        Keeps the file under ``max_tokens * compact_threshold`` by replacing verbose
        prose with a tight bullet-point summary.  A backup is written first so the
        original is never lost.
        """
        if self._llm_client is None:
            logger.warning("memory.compact_skipped_no_llm", path=str(self.path))
            return

        # Dual-track: write full original to MEMORY-FULL.md (local audit only)
        full_path = self.project_dir / "MEMORY-FULL.md"
        self.store.write_text(full_path, content)

        # Legacy .bak backup (kept for backwards compatibility)
        backup_path = self.path.with_suffix(".md.bak")
        self.store.write_text(backup_path, content)
        await self.store.persist_pending()

        try:
            resp = await self._llm_client.chat(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a memory compaction assistant. "
                            "Compress the following MEMORY.md file into a concise bullet-point summary. "
                            "Rules:\n"
                            "- MUST keep: key decisions, user preferences, project constraints, action items\n"
                            "- MUST keep: agent personality traits, communication style preferences, "
                            "behavioural rules\n"
                            "- MUST keep: all identifiers exactly as written — project IDs, group IDs, user IDs, "
                            "URLs, file paths, commit hashes (never paraphrase or abbreviate these)\n"
                            "- MUST keep: customer-specific context (company name, team structure, "
                            "reporting preferences)\n"
                            "- MAY drop: verbose explanations, redundant history, resolved tasks, "
                            "intermediate reasoning\n"
                            "- Output: valid Markdown with clear section headers\n"
                            "- Target length: under half the original"
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Please compact this MEMORY.md:\n\n{content}",
                    },
                ]
            )
            compacted = resp.text.strip()
            if compacted:
                # Sanitize before writing to MEMORY.md (cloud-safe version)
                from hive.security.memory_sanitizer import MemorySanitizer
                sanitized = MemorySanitizer().sanitize(compacted)
                self.store.write_text(self.path, sanitized)
                await self.store.persist_pending()
                logger.info(
                    "memory.compact_done",
                    path=str(self.path),
                    original_tokens=self._estimate_tokens(content),
                    compacted_tokens=self._estimate_tokens(compacted),
                )
        except Exception as exc:
            logger.error("memory.compact_failed", path=str(self.path), error=str(exc))
            # Restore from backup on failure
            self.store.write_text(self.path, content)
            await self.store.persist_pending()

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

    def _ensure_heartbeat_md(self, path: Path) -> None:
        """Write a default HEARTBEAT.md inspection checklist if it doesn't exist.

        The PM edits this file to customise proactive health checks.
        The scheduler reads it as a prompt_file every 30 minutes.
        """
        stub = (
            "# Inspection Checklist\n\n"
            "> Keeper runs this checklist every 30 minutes automatically.\n"
            "> Edit the items below to customise what Keeper monitors.\n\n"
            "- [ ] Check all Scouts responded within the last hour\n"
            "- [ ] Check `feedback_queue` for unprocessed urgent items\n"
            "- [ ] Verify last Forager pipeline execution succeeded\n"
            "- [ ] If anomalies found, notify PM with a brief summary\n"
        )
        try:
            self.store.write_text(path, stub)
            logger.info("memory.heartbeat_md_created", path=str(path))
        except OSError as exc:
            logger.warning("memory.heartbeat_md_create_failed", path=str(path), error=str(exc))

    def _ensure_identity_md(self, path: Path) -> None:
        """Write a minimal IDENTITY.md stub if it does not already exist.

        The PM is expected to customise this file.  We write a safe default so
        agents always have a Layer 0 section even on a fresh project.
        """
        project_name = self.project_dir.name  # best guess from directory name
        stub = (
            f"# Agent Identity\n\n"
            f"**Project**: {project_name}\n"
            f"**Role**: Keeper (PM Agent)\n"
            f"**Style**: Professional, concise, data-driven\n\n"
            f"> Edit this file to customise the agent's name, personality, and key context.\n"
            f"> This file is never compacted — all content here persists permanently.\n"
        )
        try:
            self.store.write_text(path, stub)
            logger.info("memory.identity_md_created", path=str(path))
        except OSError as exc:
            logger.warning("memory.identity_md_create_failed", path=str(path), error=str(exc))

    def _today_log_path(self) -> Path:
        return self.project_dir / "memory" / f"{date.today().isoformat()}.md"

    async def append_log_block(self, content: str, *, marker: str | None = None) -> Path:
        today_log = self._today_log_path()
        block = content
        if marker:
            block = f"\n<!-- {marker} -->\n{content}\n"
        await self._append_document(today_log, block)
        return today_log

    async def _append_document(self, path: Path, content: str) -> None:
        if isinstance(self.store, FileMemoryStore):
            await asyncio.to_thread(self.store.append_text, path, content)
        else:
            self.store.append_text(path, content)
        await self.store.persist_pending()

    def _exists(self, path: Path) -> bool:
        return self.store.exists(path)

    def _read_file(self, path: Path) -> str:
        return self.store.read_text(path)

    def _estimate_tokens(self, text: str) -> int:
        """Rough token estimate with 1.2x safety margin.

        Base rate: ~3 chars per token for mixed Chinese/English.
        Margin accounts for undercounting in JSON, code blocks, and dense text.
        """
        return int(len(text) / 3 * 1.2)
