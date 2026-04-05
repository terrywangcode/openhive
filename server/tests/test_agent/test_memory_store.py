"""Tests for MemoryStore backends and MemorySystem store wiring."""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import MemoryConfig
from hive.agent.context import ContextManager
from hive.agent.memory import MemorySystem
from hive.agent.memory_store import DBMemoryStore, FileMemoryStore, MemoryStore
from hive.agent.providers.base import LLMResponse, TokenUsage
from hive.agent.scope import AgentScope


class RecordingMemoryStore(MemoryStore):
    def __init__(self, seed_documents: dict[str, str] | None = None) -> None:
        self.documents: dict[str, str] = dict(seed_documents or {})
        self.persist_calls = 0

    def read_text(self, path: Path) -> str:
        return self.documents.get(str(path), "")

    def write_text(self, path: Path, content: str) -> None:
        self.documents[str(path)] = content

    def append_text(self, path: Path, content: str) -> None:
        path_key = str(path)
        self.documents[path_key] = self.documents.get(path_key, "") + content

    def exists(self, path: Path) -> bool:
        return str(path) in self.documents

    async def persist_pending(self) -> None:
        self.persist_calls += 1


def _response(text: str) -> LLMResponse:
    return LLMResponse(
        text=text,
        tool_calls=None,
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        stop_reason="stop",
    )


def _scope() -> AgentScope:
    return AgentScope(project_id="proj_memory", agent_id="keeper:proj_memory")


def test_file_memory_store_reads_writes_and_appends(tmp_path):
    store = FileMemoryStore()
    path = tmp_path / "memory" / "2026-04-04.md"

    assert store.read_text(path) == ""
    assert store.exists(path) is False

    store.write_text(path, "alpha")
    store.append_text(path, "\nbeta")

    assert store.exists(path) is True
    assert store.read_text(path) == "alpha\nbeta"


@pytest.mark.asyncio
async def test_db_memory_store_hydrate_reconstructs_documents(tmp_path):
    path = tmp_path / "MEMORY.md"
    other_path = tmp_path / "OTHER.md"
    created = datetime(2026, 4, 4, tzinfo=UTC)

    rows = [
        {
            "id": "2",
            "source_event": "memory_store_append",
            "storage_path": str(path),
            "content_text": "\nsecond",
            "created_at": created + timedelta(seconds=1),
        },
        {
            "id": "1",
            "source_event": "memory_store_write",
            "storage_path": str(path),
            "content_text": "first",
            "created_at": created,
        },
        {
            "id": "3",
            "source_event": "save_on_release",
            "storage_path": str(path),
            "content_text": "ignored",
            "created_at": created + timedelta(seconds=2),
        },
        {
            "id": "4",
            "source_event": "memory_store_write",
            "storage_path": str(other_path),
            "content_text": "not loaded",
            "created_at": created,
        },
    ]

    with patch("hive.agent.memory_store.ScopedDB") as scoped_db_cls:
        db = AsyncMock()
        db.query = AsyncMock(return_value=rows)
        scoped_db_cls.return_value = db

        store = await DBMemoryStore.hydrate(
            scope=_scope(),
            session_factory=MagicMock(),
            storage_paths=[path],
        )

    assert store.read_text(path) == "first\nsecond"
    assert store.exists(path) is True
    assert store.read_text(other_path) == ""
    db.query.assert_awaited_once_with("agent_memory_entries")


@pytest.mark.asyncio
async def test_db_memory_store_persist_pending_writes_agent_memory_entries(tmp_path):
    path = tmp_path / "MEMORY.md"

    with patch("hive.agent.memory_store.ScopedDB") as scoped_db_cls:
        db = AsyncMock()
        scoped_db_cls.return_value = db

        store = DBMemoryStore(scope=_scope(), session_factory=MagicMock())
        store.write_text(path, "alpha")
        store.append_text(path, "\nbeta")

        await store.persist_pending()

    assert db.insert.await_count == 2
    first_insert = db.insert.await_args_list[0].kwargs
    second_insert = db.insert.await_args_list[1].kwargs

    assert first_insert["agent_id"] == "keeper:proj_memory"
    assert first_insert["source_event"] == "memory_store_write"
    assert first_insert["storage_path"] == str(path)
    assert first_insert["content_text"] == "alpha"
    assert first_insert["content_hash"] == hashlib.sha256(b"alpha").hexdigest()
    assert first_insert["extra"] == {"backend": "db_memory_store"}

    assert second_insert["source_event"] == "memory_store_append"
    assert second_insert["content_text"] == "\nbeta"
    assert second_insert["content_hash"] == hashlib.sha256(b"\nbeta").hexdigest()


@pytest.mark.asyncio
async def test_memory_system_writes_date_logs_through_store(tmp_path):
    memory_path = tmp_path / "MEMORY.md"
    store = RecordingMemoryStore({str(memory_path): "# Memory\n"})
    memory = MemorySystem(
        MemoryConfig(path=str(memory_path), max_tokens=4000, compact_enabled=True),
        store=store,
    )

    await memory.maybe_save("Need a weekly summary", _response("Sure, every Friday."), [])

    today_log = tmp_path / "memory" / f"{date.today().isoformat()}.md"
    assert "weekly summary" in store.read_text(today_log)
    assert "every Friday" in store.read_text(today_log)
    assert store.persist_calls == 1
    assert not today_log.exists()


@pytest.mark.asyncio
async def test_precompaction_flush_uses_memory_store_append(tmp_path):
    memory_path = tmp_path / "MEMORY.md"
    store = RecordingMemoryStore({str(memory_path): "# Memory\n"})
    memory = MemorySystem(
        MemoryConfig(path=str(memory_path), max_tokens=4000, compact_enabled=True),
        store=store,
    )

    llm = MagicMock()
    llm.context_window = 200_000
    llm.count_tokens = MagicMock(return_value=0)
    llm.chat = AsyncMock(return_value=MagicMock(text="- Preserve the April 30 deadline"))

    ctx = ContextManager(llm)
    memory._llm_client = llm

    await ctx._memory_flush(
        [
            {"role": "user", "content": "The deadline is April 30"},
            {"role": "assistant", "content": "Noted"},
        ],
        memory,
    )

    today_log = tmp_path / "memory" / f"{date.today().isoformat()}.md"
    content = store.read_text(today_log)

    assert "flush before compaction" in content
    assert "April 30 deadline" in content
    assert store.persist_calls == 1
    assert not today_log.exists()
