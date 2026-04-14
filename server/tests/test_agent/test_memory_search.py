from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from hive.agent.memory_search import HybridMemorySearch, TextEmbedder
from hive.agent.scope import AgentScope


def _service(tmp_path: Path, *, group_id: str | None = None) -> HybridMemorySearch:
    scope = AgentScope(
        project_id="proj_mem",
        group_id=group_id,
        agent_id=f"{'scout' if group_id else 'keeper'}:proj_mem",
    )
    workspace = tmp_path / "projects"
    return HybridMemorySearch(scope, session_factory=object(), workspace=workspace)


@pytest.mark.asyncio
async def test_reindex_now_replaces_chunks_for_all_sources(tmp_path):
    root = tmp_path / "projects" / "proj_mem"
    (root / "memory").mkdir(parents=True)
    (root / "MEMORY.md").write_text("alpha beta gamma " * 50, encoding="utf-8")
    (root / "memory" / "2026-02-01.md").write_text("older historical note " * 30, encoding="utf-8")

    service = _service(tmp_path)
    service.db.replace_memory_chunks = AsyncMock()
    service.db.delete_memory_chunks_not_in_sources = AsyncMock()

    await service.reindex_now()

    replaced_sources = [call.kwargs["source_file"] for call in service.db.replace_memory_chunks.await_args_list]
    assert "MEMORY.md" in replaced_sources
    assert "memory/2026-02-01.md" in replaced_sources
    service.db.delete_memory_chunks_not_in_sources.assert_awaited_once()


@pytest.mark.asyncio
async def test_search_returns_older_matching_memory(tmp_path):
    service = _service(tmp_path)
    service.db.hybrid_search_memory_chunks = AsyncMock(
        return_value=[
            {
                "source_file": "memory/2026-01-01.md",
                "chunk_text": "brake gate incident and prompt adjustment history",
                "vector_score": 0.95,
                "bm25_score": 0.8,
            },
            {
                "source_file": "MEMORY.md",
                "chunk_text": "weekly summary with unrelated topics",
                "vector_score": 0.05,
                "bm25_score": 0.0,
            },
        ]
    )
    results = await service.search("brake gate prompt history", top_k=1)

    assert len(results) == 1
    assert results[0].source_file == "memory/2026-01-01.md"


@pytest.mark.asyncio
async def test_search_indexes_when_store_is_empty(tmp_path):
    service = _service(tmp_path)
    service.db.hybrid_search_memory_chunks = AsyncMock(side_effect=[[], [{
        "source_file": "MEMORY.md",
        "chunk_text": "indexed result",
        "vector_score": 1.0,
        "bm25_score": 1.0,
    }]])
    service.reindex_now = AsyncMock()

    results = await service.search("indexed", top_k=1)

    service.reindex_now.assert_awaited_once()
    assert results[0].chunk_text == "indexed result"


def test_schedule_reindex_runs_in_background(tmp_path):
    service = _service(tmp_path)
    created: list = []

    class DummyTask:
        def done(self) -> bool:
            return False

        def add_done_callback(self, callback) -> None:
            created.append(callback)

    def _fake_create_task(coro):
        coro.close()
        return DummyTask()

    with patch("hive.agent.memory_search.asyncio.create_task", side_effect=_fake_create_task) as create_task:
        service.schedule_reindex()

    create_task.assert_called_once()


@pytest.mark.asyncio
async def test_text_embedder_uses_fallback_without_reading_settings():
    embedder = TextEmbedder()

    first = await embedder.embed("release note memory")
    second = await embedder.embed("release note memory")

    assert first == second
    assert len(first) == 1536


@pytest.mark.asyncio
async def test_text_embedder_uses_injected_client_when_available():
    client = AsyncMock()
    client.embed.return_value = [0.25, 0.75]
    embedder = TextEmbedder(client=client)

    result = await embedder.embed("important memory")

    assert result == [0.25, 0.75]
    client.embed.assert_awaited_once_with("important memory")
