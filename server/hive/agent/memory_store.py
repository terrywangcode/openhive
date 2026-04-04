"""Storage backends for MemorySystem documents and logs."""

from __future__ import annotations

import hashlib
import uuid
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from hive.db.scoped import ScopedDB

if TYPE_CHECKING:
    from hive.agent.scope import AgentScope


@dataclass(slots=True)
class PendingMemoryWrite:
    source_event: str
    storage_path: str
    content_text: str


class MemoryStore(ABC):
    """Abstract document store used by MemorySystem."""

    @abstractmethod
    def read_text(self, path: Path) -> str:
        """Return the current text content for one logical memory document."""

    @abstractmethod
    def write_text(self, path: Path, content: str) -> None:
        """Replace the content for one logical memory document."""

    @abstractmethod
    def append_text(self, path: Path, content: str) -> None:
        """Append text to one logical memory document."""

    @abstractmethod
    def exists(self, path: Path) -> bool:
        """Return True when the logical document exists."""

    async def persist_pending(self) -> None:
        """Flush any deferred backend work."""


class FileMemoryStore(MemoryStore):
    """Filesystem-backed memory store preserving the current v1.x behavior."""

    def read_text(self, path: Path) -> str:
        if path.exists():
            return path.read_text(encoding="utf-8")
        return ""

    def write_text(self, path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def append_text(self, path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(content)

    def exists(self, path: Path) -> bool:
        return path.exists()


class DBMemoryStore(MemoryStore):
    """DB-backed compatibility store layered over `agent_memory_entries`.

    This is an abstraction adapter for the v2.0 path, not a full migration of all
    memory semantics. Reads are served from an in-memory document cache hydrated
    from structured DB rows; writes append compatibility rows that can later be
    replaced with a dedicated document table.
    """

    _WRITE_EVENT = "memory_store_write"
    _APPEND_EVENT = "memory_store_append"

    def __init__(
        self,
        *,
        scope: AgentScope,
        session_factory,
        seed_documents: dict[str, str] | None = None,
    ) -> None:
        self._scope = scope
        self._session_factory = session_factory
        self._documents: dict[str, str] = dict(seed_documents or {})
        self._pending: list[PendingMemoryWrite] = []

    @classmethod
    async def hydrate(
        cls,
        *,
        scope,
        session_factory,
        storage_paths: Sequence[Path] | None = None,
    ) -> DBMemoryStore:
        store = cls(scope=scope, session_factory=session_factory)
        db = ScopedDB(scope, session_factory)
        rows = await db.query("agent_memory_entries")
        allowed_paths = {str(path) for path in storage_paths} if storage_paths is not None else None
        by_path: dict[str, list[dict]] = {}
        for row in rows:
            source_event = str(row.get("source_event", ""))
            if source_event not in {cls._WRITE_EVENT, cls._APPEND_EVENT}:
                continue
            storage_path = str(row.get("storage_path", ""))
            if not storage_path:
                continue
            if allowed_paths is not None and storage_path not in allowed_paths:
                continue
            by_path.setdefault(storage_path, []).append(row)

        for storage_path, items in by_path.items():
            items.sort(
                key=lambda item: (
                    item.get("created_at") is None,
                    item.get("created_at"),
                    str(item.get("id", "")),
                )
            )
            content = ""
            for item in items:
                entry_text = str(item.get("content_text", ""))
                if item.get("source_event") == cls._WRITE_EVENT:
                    content = entry_text
                else:
                    content += entry_text
            store._documents[storage_path] = content
        return store

    def read_text(self, path: Path) -> str:
        return self._documents.get(str(path), "")

    def write_text(self, path: Path, content: str) -> None:
        path_key = str(path)
        self._documents[path_key] = content
        self._pending.append(
            PendingMemoryWrite(
                source_event=self._WRITE_EVENT,
                storage_path=path_key,
                content_text=content,
            )
        )

    def append_text(self, path: Path, content: str) -> None:
        path_key = str(path)
        self._documents[path_key] = self._documents.get(path_key, "") + content
        self._pending.append(
            PendingMemoryWrite(
                source_event=self._APPEND_EVENT,
                storage_path=path_key,
                content_text=content,
            )
        )

    def exists(self, path: Path) -> bool:
        return str(path) in self._documents

    async def persist_pending(self) -> None:
        if not self._pending:
            return
        db = ScopedDB(self._scope, self._session_factory)
        pending = list(self._pending)
        self._pending.clear()
        for item in pending:
            content_text = item.content_text
            await db.insert(
                "agent_memory_entries",
                id=uuid.uuid4().hex,
                agent_id=self._scope.agent_id,
                run_id=None,
                session_id=None,
                trace_id="",
                source_event=item.source_event,
                storage_path=item.storage_path,
                content_text=content_text,
                content_hash=hashlib.sha256(content_text.encode("utf-8")).hexdigest(),
                extra={"backend": "db_memory_store"},
            )
