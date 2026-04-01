"""Tests for DB model schema definitions.

Verifies column presence and nullability expectations so that model changes
don't silently break routing or audit queries.
"""

from __future__ import annotations

from sqlalchemy import inspect


def _col(model_class, col_name: str):
    """Return the SQLAlchemy Column object for a model attribute, or None."""
    mapper = inspect(model_class)
    for col in mapper.columns:
        if col.key == col_name:
            return col
    return None


# ---------------------------------------------------------------------------
# Group model — #39-c
# ---------------------------------------------------------------------------


def test_group_model_has_feishu_app_id_column():
    """Group model must have a nullable feishu_app_id column (issue #39-c).

    feishu_app_id identifies which Feishu App (bot) is listening in the group
    so Keeper can include it in bot-invite instructions after create_scout.
    """
    from hive.db.models import Group

    col = _col(Group, "feishu_app_id")
    assert col is not None, (
        "Group model is missing 'feishu_app_id' column. "
        "Add it per issue #39-c and create migration 0005."
    )
    assert col.nullable, "feishu_app_id must be nullable (existing groups lack this field)"


# ---------------------------------------------------------------------------
# AgentChange model — #40-b
# ---------------------------------------------------------------------------


def test_agent_change_project_id_is_nullable():
    """agent_changes.project_id must be nullable (issue #40-b).

    Platform-level admin audit events (invite-code redemption, credential
    updates) don't belong to any project, so project_id=NULL must be allowed.
    """
    from hive.db.models import AgentChange

    col = _col(AgentChange, "project_id")
    assert col is not None, "AgentChange is missing 'project_id' column"
    assert col.nullable, (
        "agent_changes.project_id must be nullable for platform-level audit events. "
        "Make it nullable and create migration 0006."
    )


def test_memory_chunk_tsv_is_server_generated():
    """memory_chunks.tsv must be a generated column for live PG inserts.

    The Phase 2 hybrid-memory path relies on PostgreSQL maintaining the tsvector
    from chunk_text, so the ORM model must declare the computed column instead of
    treating it as a normal writable field.
    """
    from hive.db.models import MemoryChunk

    col = _col(MemoryChunk, "tsv")
    assert col is not None, "MemoryChunk is missing the 'tsv' column"
    assert col.computed is not None, (
        "memory_chunks.tsv must be declared as a computed/generated column so "
        "SQLAlchemy matches the live PostgreSQL schema."
    )
