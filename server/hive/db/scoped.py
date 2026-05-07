"""ScopedDB — scope-enforced database access layer.

All DB operations are automatically filtered by project_id (and group_id for Scouts).
Raw SQL without scope filtering is forbidden per architecture red lines.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import structlog
from sqlalchemy import delete as sql_delete
from sqlalchemy import select, text
from sqlalchemy import update as sql_update
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from hive.agent.scope import AgentScope
from hive.db.models import (
    Agent,
    AgentChange,
    AgentCheckpoint,
    AgentMemoryEntry,
    AgentMetric,
    AgentRun,
    AgentRunEvent,
    AgentRunState,
    CapabilityBundleAssignment,
    ConnectorInstallation,
    ConnectorTargetBinding,
    DevTask,
    DevTaskEvent,
    ExtensionAssignment,
    Group,
    InviteCode,
    LlmUsage,
    MemoryChunk,
    NormalizedSourceEvent,
    OperationalActionAuditEvent,
    OperationalActionExecution,
    OperationalActionOutcome,
    OperationalActionProposal,
    OperationalFinding,
    OperationalPackInstallation,
    OperationalSignalPackRun,
    PlatformAuthorizedUser,
    PlatformExtensionEntitlement,
    PlatformExtensionGovernance,
    PostRunReviewCandidate,
    Project,
    ProjectEntity,
    ProjectEntityAlias,
    ProjectExtensionAuthorization,
    ScoutTask,
    SignalQueue,
    SourceBinding,
    TokenUsageRollup,
    ToolArtifact,
)
from hive.db.queries import record_llm_usage
from hive.errors import NotFoundError, ScopeViolationError

logger = structlog.get_logger("hive.db")

# Map table name → ORM model
_TABLE_MAP: dict[str, Any] = {
    "projects": Project,
    "agents": Agent,
    "groups": Group,
    "scout_tasks": ScoutTask,
    "signal_queue": SignalQueue,
    "source_bindings": SourceBinding,
    "normalized_source_events": NormalizedSourceEvent,
    "connector_installations": ConnectorInstallation,
    "connector_target_bindings": ConnectorTargetBinding,
    "project_entities": ProjectEntity,
    "project_entity_aliases": ProjectEntityAlias,
    "agent_changes": AgentChange,
    "agent_memory_entries": AgentMemoryEntry,
    "post_run_review_candidates": PostRunReviewCandidate,
    "agent_metrics": AgentMetric,
    "agent_runs": AgentRun,
    "agent_run_events": AgentRunEvent,
    "agent_run_states": AgentRunState,
    "tool_artifacts": ToolArtifact,
    "agent_checkpoints": AgentCheckpoint,
    "dev_tasks": DevTask,
    "dev_task_events": DevTaskEvent,
    "capability_bundle_assignments": CapabilityBundleAssignment,
    "extension_assignments": ExtensionAssignment,
    "project_extension_authorizations": ProjectExtensionAuthorization,
    "llm_usage": LlmUsage,
    "memory_chunks": MemoryChunk,
    "platform_authorized_users": PlatformAuthorizedUser,
    "platform_extension_governance": PlatformExtensionGovernance,
    "platform_extension_entitlements": PlatformExtensionEntitlement,
    "invite_codes": InviteCode,
    "token_usage_rollups": TokenUsageRollup,
    "operational_findings": OperationalFinding,
    "operational_action_proposals": OperationalActionProposal,
    "operational_action_executions": OperationalActionExecution,
    "operational_action_audit_events": OperationalActionAuditEvent,
    "operational_action_outcomes": OperationalActionOutcome,
    "operational_signal_pack_runs": OperationalSignalPackRun,
    "operational_pack_installations": OperationalPackInstallation,
}

# Tables that are scoped by project_id
_PROJECT_SCOPED = {
    "agents",
    "groups",
    "scout_tasks",
    "signal_queue",
    "source_bindings",
    "normalized_source_events",
    "connector_installations",
    "connector_target_bindings",
    "project_entities",
    "project_entity_aliases",
    "agent_changes",
    "agent_memory_entries",
    "post_run_review_candidates",
    "dev_tasks",
    "dev_task_events",
    "agent_runs",
    "agent_run_events",
    "agent_run_states",
    "tool_artifacts",
    "llm_usage",
    "memory_chunks",
    "capability_bundle_assignments",
    "extension_assignments",
    "project_extension_authorizations",
    "operational_findings",
    "operational_action_proposals",
    "operational_action_executions",
    "operational_action_audit_events",
    "operational_action_outcomes",
    "operational_signal_pack_runs",
    "operational_pack_installations",
}

# Tables that are additionally scoped by group_id (Scout-level isolation)
_GROUP_SCOPED = {"scout_tasks", "signal_queue"}

# Tables with soft-delete support (deleted_at column; query() auto-filters active rows)
_SOFT_DELETE_TABLES = {
    "projects",
    "agents",
    "groups",
    "signal_queue",
    "source_bindings",
    "normalized_source_events",
    "connector_installations",
    "connector_target_bindings",
    "project_entities",
    "project_entity_aliases",
    "operational_findings",
    "operational_pack_installations",
}


class ScopedDB:
    """Scope-enforced async database operations.

    All mutating operations inject project_id (and group_id where applicable) from
    the bound AgentScope.  Read operations automatically filter on the same scope.
    Attempting to bypass the scope raises ScopeViolationError.
    """

    def __init__(self, scope: AgentScope, session_factory=None):
        self.scope = scope
        # session_factory: () -> AsyncSession (injected at runtime; None during testing)
        self._session_factory = session_factory
        self._memory_vector_search_enabled = True

    def _get_session(self) -> AsyncSession:
        if self._session_factory is None:
            raise RuntimeError(
                "ScopedDB has no session_factory. "
                "Wire it via the application startup (hive.main)."
            )
        return self._session_factory()

    # ----------------------------------------------------------------
    # Query helpers
    # ----------------------------------------------------------------

    async def query(self, table: str, **filters) -> list[dict]:
        """SELECT rows from *table* that match *filters* AND the agent's scope.

        Args:
            table: ORM table name (e.g. ``"signal_queue"``).
            **filters: Additional column=value equality filters.

        Returns:
            List of row dicts (column name → value).
        """
        model = self._resolve_model(table)
        scoped_filters = self._apply_scope(table, filters)

        stmt = select(model)
        for col, val in scoped_filters.items():
            stmt = stmt.where(getattr(model, col) == val)

        # Soft-delete filter: exclude rows where deleted_at IS NOT NULL
        if table in _SOFT_DELETE_TABLES and hasattr(model, "deleted_at"):
            stmt = stmt.where(model.deleted_at.is_(None))

        async with self._get_session() as session:
            result = await session.execute(stmt)
            return [row.__dict__ for row in result.scalars().all()]

    async def insert(self, table: str, **data) -> dict:
        """INSERT a row into *table*, auto-injecting scope columns.

        Args:
            table: ORM table name.
            **data: Column values (scope columns may be overridden by scope).

        Returns:
            The inserted row as a dict.
        """
        model = self._resolve_model(table)
        row_data = {**data, **self._scope_columns(table)}

        async with self._get_session() as session:
            row = model(**row_data)
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return row.__dict__

    async def upsert(self, table: str, pk_col: str = "agent_id", **data) -> None:
        """INSERT or UPDATE a row using PostgreSQL ON CONFLICT DO UPDATE.

        Intended for checkpoint-style tables (e.g. agent_checkpoints) that use
        agent_id as the primary key and need idempotent upserts.

        Args:
            table:  ORM table name.
            pk_col: Column name of the primary key (default: "agent_id").
            **data: Column values to write.
        """
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        model = self._resolve_model(table)
        async with self._get_session() as session:
            stmt = pg_insert(model).values(**data)
            update_cols = {k: v for k, v in data.items() if k != pk_col}
            stmt = stmt.on_conflict_do_update(
                index_elements=[pk_col],
                set_=update_cols,
            )
            await session.execute(stmt)
            await session.commit()

    async def record_llm_usage(self, **data) -> dict:
        """Persist one llm_usage row and matching rollups within this scope."""
        if self._session_factory is None:
            raise RuntimeError(
                "ScopedDB has no session_factory. "
                "Wire it via the application startup (hive.main)."
            )
        row_data = {**data, **self._scope_columns("llm_usage")}
        async with self._get_session() as session:
            row = await record_llm_usage(session, **row_data)
            await session.commit()
            return dict(row.__dict__)

    async def update_one(self, table: str, row_id: Any, **data) -> None:
        """UPDATE a single row identified by *row_id*, enforcing scope ownership."""
        model = self._resolve_model(table)
        scoped_filters = self._apply_scope(table, {"id": row_id})

        stmt = select(model)
        for col, val in scoped_filters.items():
            stmt = stmt.where(getattr(model, col) == val)

        async with self._get_session() as session:
            result = await session.execute(stmt)
            row = result.scalars().first()
            if row is None:
                raise NotFoundError(
                    f"Row id={row_id!r} not found in {table!r} within scope {self.scope!r}"
                )
            for col, val in data.items():
                setattr(row, col, val)
            await session.commit()

    async def compare_and_update_one(
        self,
        table: str,
        row_id: Any,
        *,
        expected: dict[str, Any],
        data: dict[str, Any],
    ) -> bool:
        """Atomically update one scoped row only when expected columns still match."""
        model = self._resolve_model(table)
        scoped_filters = self._apply_scope(table, {"id": row_id, **expected})

        stmt = sql_update(model).values(**data)
        for col, val in scoped_filters.items():
            stmt = stmt.where(getattr(model, col) == val)

        async with self._get_session() as session:
            result = await session.execute(stmt)
            await session.commit()
            return bool(getattr(result, "rowcount", 0) == 1)

    async def delete(self, table: str, row_id: Any) -> None:
        """Soft-delete a row by setting ``deleted_at = now()``.

        For tables in ``_SOFT_DELETE_TABLES`` this is a soft delete (sets
        ``deleted_at``).  For all other tables it raises NotImplementedError.
        Scope enforcement still applies — the row must belong to this agent's scope.
        """
        from datetime import UTC, datetime

        if table not in _SOFT_DELETE_TABLES:
            raise NotImplementedError(
                f"Soft delete is not enabled for table {table!r}. "
                f"Supported: {sorted(_SOFT_DELETE_TABLES)}"
            )

        model = self._resolve_model(table)
        scoped_filters = self._apply_scope(table, {"id": row_id})

        stmt = select(model)
        for col, val in scoped_filters.items():
            stmt = stmt.where(getattr(model, col) == val)

        async with self._get_session() as session:
            result = await session.execute(stmt)
            row = result.scalars().first()
            if row is None:
                raise NotFoundError(
                    f"Row id={row_id!r} not found in {table!r} within scope {self.scope!r}"
                )
            row.deleted_at = datetime.now(UTC)
            await session.commit()
            logger.info("db.soft_deleted", table=table, row_id=row_id)

    async def get_by_id(self, table: str, row_id: Any) -> dict | None:
        """Fetch a single row by primary key, returning None if out of scope or absent."""
        model = self._resolve_model(table)
        scoped_filters = self._apply_scope(table, {"id": row_id})

        stmt = select(model)
        for col, val in scoped_filters.items():
            stmt = stmt.where(getattr(model, col) == val)

        async with self._get_session() as session:
            result = await session.execute(stmt)
            row = result.scalars().first()
            return row.__dict__ if row else None

    async def replace_memory_chunks(
        self,
        *,
        agent_id: str,
        source_file: str,
        chunks: list[dict],
    ) -> None:
        if self._session_factory is None:
            raise RuntimeError(
                "ScopedDB has no session_factory. "
                "Wire it via the application startup (hive.main)."
            )
        async with self._get_session() as session:
            await session.execute(
                sql_delete(MemoryChunk).where(
                    MemoryChunk.project_id == self.scope.project_id,
                    MemoryChunk.agent_id == agent_id,
                    MemoryChunk.source_file == source_file,
                )
            )
            for chunk in chunks:
                session.add(MemoryChunk(project_id=self.scope.project_id, **chunk))
            await session.commit()

    async def delete_memory_chunks_not_in_sources(
        self,
        *,
        agent_id: str,
        keep_sources: list[str],
    ) -> None:
        if self._session_factory is None:
            raise RuntimeError(
                "ScopedDB has no session_factory. "
                "Wire it via the application startup (hive.main)."
            )
        async with self._get_session() as session:
            stmt = sql_delete(MemoryChunk).where(
                MemoryChunk.project_id == self.scope.project_id,
                MemoryChunk.agent_id == agent_id,
            )
            if keep_sources:
                stmt = stmt.where(MemoryChunk.source_file.not_in(keep_sources))
            await session.execute(stmt)
            await session.commit()

    async def fetch_memory_chunks(self, agent_id: str) -> list[dict]:
        stmt = (
            select(MemoryChunk)
            .where(
                MemoryChunk.project_id == self.scope.project_id,
                MemoryChunk.agent_id == agent_id,
            )
            .order_by(MemoryChunk.source_file, MemoryChunk.chunk_index)
        )
        async with self._get_session() as session:
            result = await session.execute(stmt)
            return [dict(row.__dict__) for row in result.scalars().all()]

    async def hybrid_search_memory_chunks(
        self,
        *,
        agent_id: str,
        query: str,
        embedding: list[float],
        top_k: int,
    ) -> list[dict]:
        if self._session_factory is None:
            raise RuntimeError(
                "ScopedDB has no session_factory. "
                "Wire it via the application startup (hive.main)."
            )
        embedding_literal = "[" + ",".join(str(float(item)) for item in embedding) + "]"
        vector_stmt = text(
            """
            SELECT source_file, chunk_text, 1 - (embedding <=> CAST(:embedding AS public.vector)) AS score
            FROM memory_chunks
            WHERE project_id = :project_id AND agent_id = :agent_id
            ORDER BY embedding <=> CAST(:embedding AS public.vector)
            LIMIT :limit
            """
        )
        bm25_stmt = text(
            """
            SELECT source_file, chunk_text, ts_rank(tsv, plainto_tsquery('simple', :query)) AS score
            FROM memory_chunks
            WHERE project_id = :project_id
              AND agent_id = :agent_id
              AND tsv @@ plainto_tsquery('simple', :query)
            ORDER BY score DESC
            LIMIT :limit
            """
        )
        async with self._get_session() as session:
            vector_rows: Sequence[RowMapping] = ()
            if self._memory_vector_search_enabled:
                try:
                    vector_rows = (
                        await session.execute(
                            vector_stmt,
                            {
                                "project_id": self.scope.project_id,
                                "agent_id": agent_id,
                                "embedding": embedding_literal,
                                "limit": top_k * 4,
                            },
                        )
                    ).mappings().all()
                except DBAPIError as exc:
                    if not _is_pgvector_lookup_error(exc):
                        raise
                    self._memory_vector_search_enabled = False
                    await session.rollback()
                    logger.warning(
                        "db.memory_chunks_vector_search_disabled",
                        project_id=self.scope.project_id,
                        agent_id=agent_id,
                        error=str(getattr(exc, "orig", exc)),
                    )
            bm25_rows = (
                await session.execute(
                    bm25_stmt,
                    {
                        "project_id": self.scope.project_id,
                        "agent_id": agent_id,
                        "query": query,
                        "limit": top_k * 4,
                    },
                )
            ).mappings().all()

        merged: dict[tuple[str, str], dict] = {}
        for row in vector_rows:
            key = (row["source_file"], row["chunk_text"])
            merged[key] = {
                "source_file": row["source_file"],
                "chunk_text": row["chunk_text"],
                "vector_score": float(row["score"] or 0.0),
                "bm25_score": 0.0,
            }
        for row in bm25_rows:
            key = (row["source_file"], row["chunk_text"])
            item = merged.setdefault(
                key,
                {
                    "source_file": row["source_file"],
                    "chunk_text": row["chunk_text"],
                    "vector_score": 0.0,
                    "bm25_score": 0.0,
                },
            )
            item["bm25_score"] = float(row["score"] or 0.0)
        return list(merged.values())

    # ----------------------------------------------------------------
    # Scope enforcement
    # ----------------------------------------------------------------

    def _apply_scope(self, table: str, filters: dict) -> dict:
        """Merge scope columns into *filters*, raising on scope violation."""
        merged = {**filters}

        if table in _PROJECT_SCOPED:
            if "project_id" in merged and merged["project_id"] != self.scope.project_id:
                raise ScopeViolationError(
                    f"project_id mismatch: scope={self.scope.project_id!r}, "
                    f"requested={merged['project_id']!r}"
                )
            merged["project_id"] = self.scope.project_id

        if table in _GROUP_SCOPED and self.scope.group_id is not None:
            if "group_id" in merged and merged["group_id"] != self.scope.group_id:
                raise ScopeViolationError(
                    f"group_id mismatch: scope={self.scope.group_id!r}, "
                    f"requested={merged['group_id']!r}"
                )
            merged["group_id"] = self.scope.group_id

        return merged

    def _scope_columns(self, table: str) -> dict:
        """Return the scope columns that must be injected on insert."""
        cols: dict = {}
        if table in _PROJECT_SCOPED:
            cols["project_id"] = self.scope.project_id
        if table in _GROUP_SCOPED and self.scope.group_id is not None:
            cols["group_id"] = self.scope.group_id
        return cols

    def _resolve_model(self, table: str) -> Any:
        model = _TABLE_MAP.get(table)
        if model is None:
            raise ValueError(f"Unknown table: {table!r}. Known: {list(_TABLE_MAP)}")
        return model


def _is_pgvector_lookup_error(exc: DBAPIError) -> bool:
    message = str(getattr(exc, "orig", exc)).lower()
    return "vector" in message and "does not exist" in message
