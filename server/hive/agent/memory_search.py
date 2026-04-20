"""Hybrid long-term memory search built on persisted chunk rows.

This is a pragmatic Phase 2 implementation that stores chunk embeddings in the
database and combines deterministic vector similarity, lexical overlap, and
temporal decay when serving ``recall_memory`` queries.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import structlog

from hive.agent.scope import AgentScope
from hive.db.scoped import ScopedDB
from hive.runtime_workspace import default_projects_root

logger = structlog.get_logger("hive.agent.memory_search")

_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")
_DATE_LOG_RE = re.compile(r"memory/(\d{4}-\d{2}-\d{2})\.md$")


@dataclass(frozen=True)
class MemorySearchResult:
    source_file: str
    chunk_text: str
    score: float


class EmbeddingClient(Protocol):
    """Trusted embedding client interface for optional remote embeddings."""

    async def embed(self, text: str) -> list[float]: ...


class HybridMemorySearch:
    """Persisted chunk index plus hybrid ranking for one scope."""

    _background_tasks: dict[str, asyncio.Task[None]] = {}

    def __init__(
        self,
        scope: AgentScope,
        session_factory=None,
        workspace: Path | None = None,
        embedder: TextEmbedder | None = None,
    ) -> None:
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)
        self._workspace = workspace or default_projects_root()
        self._embedder = embedder or TextEmbedder()

    async def search(self, query: str, top_k: int = 5) -> list[MemorySearchResult]:
        query_embedding = await self._embedder.embed(query)
        chunks = await self.db.hybrid_search_memory_chunks(
            agent_id=self.scope.agent_id,
            query=query,
            embedding=query_embedding,
            top_k=top_k,
        )
        if not chunks:
            await self.reindex_now()
            chunks = await self.db.hybrid_search_memory_chunks(
                agent_id=self.scope.agent_id,
                query=query,
                embedding=query_embedding,
                top_k=top_k,
            )
        else:
            self.schedule_reindex()

        if not chunks:
            return []

        ranked: list[MemorySearchResult] = []
        for chunk in chunks:
            vector_score = float(chunk.get("vector_score", 0.0))
            lexical_score = float(chunk.get("bm25_score", 0.0))
            decay = _temporal_decay(chunk.get("source_file", ""))
            score = (0.7 * vector_score) + (0.3 * lexical_score)
            score *= decay
            ranked.append(
                MemorySearchResult(
                    source_file=chunk["source_file"],
                    chunk_text=chunk["chunk_text"],
                    score=score,
                )
            )
        ranked.sort(key=lambda item: item.score, reverse=True)
        return ranked[:top_k]

    def schedule_reindex(self) -> None:
        existing = self._background_tasks.get(self.scope.agent_id)
        if existing is not None and not existing.done():
            return
        task = asyncio.create_task(self.reindex_now())
        task.add_done_callback(lambda _: self._background_tasks.pop(self.scope.agent_id, None))
        self._background_tasks[self.scope.agent_id] = task

    async def reindex_now(self) -> None:
        source_dir = self._memory_root()
        source_files = self._source_files(source_dir)
        keep_sources: list[str] = []
        for source_file in source_files:
            relative_source = source_file.relative_to(source_dir).as_posix()
            keep_sources.append(relative_source)
            content = source_file.read_text(encoding="utf-8")
            chunks = [
                {
                    "agent_id": self.scope.agent_id,
                    "source_file": relative_source,
                    "chunk_index": idx,
                    "chunk_text": chunk,
                    "content_hash": hashlib.sha256(chunk.encode("utf-8")).hexdigest(),
                    "embedding": await self._embedder.embed(chunk),
                }
                for idx, chunk in enumerate(_chunk_text(content))
            ]
            await self.db.replace_memory_chunks(
                agent_id=self.scope.agent_id,
                source_file=relative_source,
                chunks=chunks,
            )
        await self.db.delete_memory_chunks_not_in_sources(
            agent_id=self.scope.agent_id,
            keep_sources=keep_sources,
        )
        logger.info(
            "memory_search.reindexed",
            agent_id=self.scope.agent_id,
            source_count=len(keep_sources),
        )

    def _memory_root(self) -> Path:
        if self.scope.group_id:
            return self._workspace / self.scope.project_id / "groups" / self.scope.group_id
        return self._workspace / self.scope.project_id

    @staticmethod
    def _source_files(root: Path) -> list[Path]:
        files: list[Path] = []
        memory_md = root / "MEMORY.md"
        if memory_md.exists():
            files.append(memory_md)
        memory_dir = root / "memory"
        if memory_dir.exists():
            files.extend(sorted(memory_dir.glob("*.md")))
        return files


def _chunk_text(text: str, max_tokens: int = 400, overlap: int = 80) -> list[str]:
    words = text.split()
    if not words:
        return []
    if len(words) <= max_tokens:
        return [" ".join(words)]

    chunks: list[str] = []
    step = max_tokens - overlap
    for start in range(0, len(words), step):
        window = words[start:start + max_tokens]
        if not window:
            break
        chunks.append(" ".join(window))
        if start + max_tokens >= len(words):
            break
    return chunks


def _tokenize(text: str) -> list[str]:
    return [token.lower() for token in _TOKEN_RE.findall(text)]


def _embed_text(text: str, dimensions: int = 1536) -> list[float]:
    vector = [0.0] * dimensions
    for token in _tokenize(text):
        token_hash = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(token_hash[:2], "big") % dimensions
        sign = 1.0 if token_hash[2] % 2 == 0 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [value / norm for value in vector]


class TextEmbedder:
    """Embed text via an injected trusted client or deterministic fallback."""

    def __init__(self, client: EmbeddingClient | None = None) -> None:
        self._client = client

    async def embed(self, text: str) -> list[float]:
        if self._client is None:
            return _embed_text(text)
        try:
            values = await self._client.embed(text)
            return [float(value) for value in values]
        except Exception as exc:
            logger.warning("memory_search.embed_fallback", error=str(exc))
            return _embed_text(text)


def _temporal_decay(source_file: str) -> float:
    match = _DATE_LOG_RE.search(source_file)
    if not match:
        return 1.0
    try:
        log_date = datetime.fromisoformat(match.group(1)).replace(tzinfo=UTC)
    except ValueError:
        return 1.0
    age_days = max((datetime.now(UTC) - log_date).days, 0)
    return 0.5 ** (age_days / 30.0)
