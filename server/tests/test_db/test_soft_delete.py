"""Tests for soft delete — issue #32.

Core tables (Project, Agent, Group, FeedbackQueue) must have a deleted_at
column. ScopedDB.delete() sets deleted_at instead of hard-deleting. ScopedDB
queries auto-filter deleted rows.
"""

from __future__ import annotations

import pytest
from sqlalchemy import inspect


def _col(model_class, col_name: str):
    mapper = inspect(model_class)
    for col in mapper.columns:
        if col.key == col_name:
            return col
    return None


# ---------------------------------------------------------------------------
# #32-a — deleted_at column present on core tables
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("model_name", ["Project", "Agent", "Group", "FeedbackQueue"])
def test_core_table_has_deleted_at(model_name):
    """Core tables must have a nullable deleted_at column for soft delete."""
    import hive.db.models as models
    model_class = getattr(models, model_name)

    col = _col(model_class, "deleted_at")
    assert col is not None, (
        f"{model_name} is missing 'deleted_at' column. "
        "Add it per issue #32-a."
    )
    assert col.nullable, f"{model_name}.deleted_at must be nullable (NULL = active)"


# ---------------------------------------------------------------------------
# #32-c — ScopedDB.delete() sets deleted_at, query() filters deleted rows
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scoped_db_has_delete_method():
    """ScopedDB must have a delete() method (soft delete, not hard delete)."""
    from hive.db.scoped import ScopedDB
    assert hasattr(ScopedDB, "delete"), (
        "ScopedDB missing 'delete()' method — add soft-delete support (#32-c)"
    )


@pytest.mark.asyncio
async def test_scoped_db_delete_sets_deleted_at():
    """ScopedDB.delete() must UPDATE deleted_at rather than removing the row."""
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock, MagicMock, patch
    from hive.agent.scope import AgentScope
    from hive.db.scoped import ScopedDB

    scope = AgentScope(project_id="proj_sd", agent_id="keeper:proj_sd")
    mock_session = AsyncMock()

    # Simulate a found row
    mock_row = MagicMock()
    mock_row.deleted_at = None
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_row
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session.commit = AsyncMock()

    @asynccontextmanager
    async def factory():
        yield mock_session

    db = ScopedDB(scope, factory)
    await db.delete("agents", row_id="agent_test_id")

    # deleted_at must have been set on the row
    assert mock_row.deleted_at is not None, (
        "ScopedDB.delete() must set deleted_at on the row, not hard-delete it"
    )
    mock_session.commit.assert_awaited_once()
