"""Tests for ScopedDB — scope enforcement and cross-project isolation."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import ProgrammingError

from hive.agent.scope import AgentScope
from hive.db.scoped import ScopedDB
from hive.errors import ScopeViolationError


def _db(project_id: str, group_id: str | None = None) -> ScopedDB:
    scope = AgentScope(project_id=project_id, group_id=group_id)
    return ScopedDB(scope)


def test_apply_scope_injects_project_id():
    db = _db("project_alpha")
    result = db._apply_scope("signal_queue", {"raw_content": "test"})
    assert result["project_id"] == "project_alpha"


def test_apply_scope_injects_group_id_for_scout():
    db = _db("project_alpha", group_id="group_001")
    result = db._apply_scope("signal_queue", {})
    assert result["project_id"] == "project_alpha"
    assert result["group_id"] == "group_001"


def test_apply_scope_raises_on_project_id_mismatch():
    db = _db("project_alpha")
    with pytest.raises(ScopeViolationError):
        db._apply_scope("signal_queue", {"project_id": "byd"})


def test_apply_scope_raises_on_group_id_mismatch():
    db = _db("project_alpha", group_id="group_001")
    with pytest.raises(ScopeViolationError):
        db._apply_scope("signal_queue", {"group_id": "group_002"})


def test_apply_scope_no_group_injection_for_keeper():
    """Keeper scope (no group_id) must NOT inject group_id filter."""
    db = _db("project_alpha")  # no group_id
    result = db._apply_scope("scout_tasks", {})
    assert "group_id" not in result


def test_unscoped_table_not_filtered():
    """Tables without project scope (e.g. invite_codes) are not filtered."""
    db = _db("project_alpha")
    result = db._apply_scope("invite_codes", {"code": "ABC123"})
    assert "project_id" not in result


def test_dev_tasks_are_project_scoped():
    """Dev tasks must inherit project scope for cross-project isolation."""
    db = _db("project_alpha")
    result = db._apply_scope("dev_tasks", {"backend": "codex"})
    assert result["project_id"] == "project_alpha"


def test_dev_task_events_are_project_scoped():
    """Task event reads must stay inside the owning project scope."""
    db = _db("project_alpha")
    result = db._apply_scope("dev_task_events", {"task_id": "task_1"})
    assert result["project_id"] == "project_alpha"


def test_extension_assignments_are_project_scoped():
    """Extension assignments must stay inside the owning project scope."""
    db = _db("project_alpha")
    result = db._apply_scope("extension_assignments", {"extension_id": "plugin.alpha"})
    assert result["project_id"] == "project_alpha"


def test_capability_bundle_assignments_are_project_scoped():
    """Capability bundle assignments must stay inside the owning project scope."""
    db = _db("project_alpha")
    result = db._apply_scope(
        "capability_bundle_assignments",
        {"bundle_id": "bundle.prompt.eval"},
    )
    assert result["project_id"] == "project_alpha"


@pytest.mark.parametrize(
    "table",
    [
        "operational_findings",
        "operational_action_proposals",
        "operational_action_executions",
        "operational_action_audit_events",
        "operational_action_outcomes",
        "operational_signal_pack_runs",
        "operational_pack_installations",
        "source_bindings",
        "normalized_source_events",
        "connector_installations",
        "connector_target_bindings",
        "project_entities",
        "project_entity_aliases",
    ],
)
def test_business_operations_tables_are_project_scoped(table: str):
    """Business operations product records must stay inside project scope."""
    db = _db("project_alpha")
    result = db._apply_scope(table, {})
    assert result["project_id"] == "project_alpha"
    with pytest.raises(ScopeViolationError):
        db._apply_scope(table, {"project_id": "project_beta"})


def test_resolve_model_unknown_table_raises():
    db = _db("test")
    with pytest.raises(ValueError, match="Unknown table"):
        db._resolve_model("nonexistent_table")


@pytest.mark.asyncio
async def test_query_without_session_factory_raises():
    db = _db("test")
    with pytest.raises(RuntimeError, match="session_factory"):
        await db.query("signal_queue")


@pytest.mark.asyncio
async def test_scope_prevents_cross_project_query_logic():
    """Isolation test: ScopedDB for project A must not expose project B data.

    This test uses the _apply_scope logic to verify that the scope filter
    would be enforced even if we cannot run a real DB.
    """
    scope_a = AgentScope(project_id="project_alpha")
    scope_b = AgentScope(project_id="byd")
    db_a = ScopedDB(scope_a)
    db_b = ScopedDB(scope_b)

    # db_b must inject byd's project_id, not project_alpha's
    filter_a = db_a._apply_scope("signal_queue", {})
    filter_b = db_b._apply_scope("signal_queue", {})

    assert filter_a["project_id"] == "project_alpha"
    assert filter_b["project_id"] == "byd"
    assert filter_a != filter_b


@pytest.mark.asyncio
async def test_scope_prevents_cross_group_query_logic():
    """Isolation test: Scout A-1 scope must not expose Scout A-2 data."""
    scope_1 = AgentScope(project_id="project_alpha", group_id="group_1")
    scope_2 = AgentScope(project_id="project_alpha", group_id="group_2")

    db_1 = ScopedDB(scope_1)
    db_2 = ScopedDB(scope_2)

    filter_1 = db_1._apply_scope("scout_tasks", {})
    filter_2 = db_2._apply_scope("scout_tasks", {})

    assert filter_1["group_id"] == "group_1"
    assert filter_2["group_id"] == "group_2"
    assert filter_1 != filter_2


def _session_factory(session):
    @asynccontextmanager
    async def _factory():
        yield session

    return _factory


@pytest.mark.asyncio
async def test_hybrid_search_memory_chunks_uses_schema_qualified_vector_cast():
    scope = AgentScope(project_id="project_alpha", agent_id="keeper:project_alpha")
    session = MagicMock()
    session.rollback = AsyncMock()

    vector_result = MagicMock()
    vector_result.mappings.return_value.all.return_value = []
    bm25_result = MagicMock()
    bm25_result.mappings.return_value.all.return_value = []
    session.execute = AsyncMock(side_effect=[vector_result, bm25_result])

    db = ScopedDB(scope, session_factory=_session_factory(session))

    await db.hybrid_search_memory_chunks(
        agent_id="keeper:project_alpha",
        query="install skills",
        embedding=[0.1, 0.2],
        top_k=2,
    )

    vector_stmt = session.execute.await_args_list[0].args[0]
    assert "CAST(:embedding AS public.vector)" in vector_stmt.text


@pytest.mark.asyncio
async def test_compare_and_update_one_commits_only_matching_scoped_row():
    scope = AgentScope(project_id="project_alpha", agent_id="keeper:project_alpha")
    session = MagicMock()
    session.execute = AsyncMock(return_value=MagicMock(rowcount=1))
    session.commit = AsyncMock()
    db = ScopedDB(scope, session_factory=_session_factory(session))

    updated = await db.compare_and_update_one(
        "agent_run_states",
        "run_1",
        expected={"status": "awaiting_approval"},
        data={"status": "running"},
    )

    assert updated is True
    session.execute.assert_awaited_once()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_compare_and_update_one_returns_false_when_expected_state_changed():
    scope = AgentScope(project_id="project_alpha", agent_id="keeper:project_alpha")
    session = MagicMock()
    session.execute = AsyncMock(return_value=MagicMock(rowcount=0))
    session.commit = AsyncMock()
    db = ScopedDB(scope, session_factory=_session_factory(session))

    updated = await db.compare_and_update_one(
        "agent_run_states",
        "run_1",
        expected={"status": "awaiting_approval"},
        data={"status": "running"},
    )

    assert updated is False
    session.execute.assert_awaited_once()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_hybrid_search_memory_chunks_falls_back_to_bm25_when_pgvector_is_unavailable():
    scope = AgentScope(project_id="project_alpha", agent_id="keeper:project_alpha")
    session = MagicMock()
    session.rollback = AsyncMock()

    vector_exc = ProgrammingError(
        "SELECT ...",
        {"embedding": "[0.1,0.2]"},
        Exception('type "vector" does not exist'),
    )
    bm25_result = MagicMock()
    bm25_result.mappings.return_value.all.return_value = [
        {
            "source_file": "MEMORY.md",
            "chunk_text": "skills live under server/skills",
            "score": 0.75,
        }
    ]
    session.execute = AsyncMock(side_effect=[vector_exc, bm25_result, bm25_result])

    db = ScopedDB(scope, session_factory=_session_factory(session))

    first = await db.hybrid_search_memory_chunks(
        agent_id="keeper:project_alpha",
        query="install skills",
        embedding=[0.1, 0.2],
        top_k=2,
    )
    second = await db.hybrid_search_memory_chunks(
        agent_id="keeper:project_alpha",
        query="install skills",
        embedding=[0.1, 0.2],
        top_k=2,
    )

    assert first == [
        {
            "source_file": "MEMORY.md",
            "chunk_text": "skills live under server/skills",
            "vector_score": 0.0,
            "bm25_score": 0.75,
        }
    ]
    assert second == first
    session.rollback.assert_awaited_once()
    assert session.execute.await_count == 3
