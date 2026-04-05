"""Add agent_memory_entries for durable-memory provenance.

Revision ID: 0024_agent_memory_entries
Revises: 0023_tool_artifacts
Create Date: 2026-04-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0024_agent_memory_entries"
down_revision = "0023_tool_artifacts"
branch_labels = None
depends_on = None


def _has_index(inspector: Inspector, *, table_name: str, index_name: str) -> bool:
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def _create_index_if_missing(
    inspector: Inspector,
    *,
    index_name: str,
    table_name: str,
    columns: Sequence[str],
) -> None:
    if _has_index(inspector, table_name=table_name, index_name=index_name):
        return
    op.create_index(index_name, table_name, list(columns))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("agent_memory_entries"):
        op.create_table(
            "agent_memory_entries",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("agent_id", sa.String(length=128), nullable=False),
            sa.Column("run_id", sa.String(length=64), nullable=True),
            sa.Column("session_id", sa.String(length=64), nullable=True),
            sa.Column("trace_id", sa.String(length=32), server_default=sa.text("''"), nullable=False),
            sa.Column("source_event", sa.String(length=32), nullable=False),
            sa.Column("storage_path", sa.Text(), nullable=False),
            sa.Column("content_text", sa.Text(), nullable=False),
            sa.Column("content_hash", sa.String(length=64), nullable=False),
            sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb")),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        inspector = sa.inspect(bind)

    _create_index_if_missing(
        inspector,
        index_name="idx_agent_memory_entries_project_agent_created",
        table_name="agent_memory_entries",
        columns=("project_id", "agent_id", "created_at"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_agent_memory_entries_run_created",
        table_name="agent_memory_entries",
        columns=("run_id", "created_at"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_agent_memory_entries_session_created",
        table_name="agent_memory_entries",
        columns=("session_id", "created_at"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_agent_memory_entries_trace",
        table_name="agent_memory_entries",
        columns=("trace_id",),
    )


def downgrade() -> None:
    op.drop_index("idx_agent_memory_entries_trace", table_name="agent_memory_entries")
    op.drop_index("idx_agent_memory_entries_session_created", table_name="agent_memory_entries")
    op.drop_index("idx_agent_memory_entries_run_created", table_name="agent_memory_entries")
    op.drop_index("idx_agent_memory_entries_project_agent_created", table_name="agent_memory_entries")
    op.drop_table("agent_memory_entries")
