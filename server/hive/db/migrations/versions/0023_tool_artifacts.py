"""Add tool_artifacts for oversized tool and skill output persistence.

Revision ID: 0023_tool_artifacts
Revises: 0022_agent_session_summaries
Create Date: 2026-04-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0023_tool_artifacts"
down_revision = "0022_agent_session_summaries"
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

    if not inspector.has_table("tool_artifacts"):
        op.create_table(
            "tool_artifacts",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("run_id", sa.String(length=64), nullable=False),
            sa.Column("trace_id", sa.String(length=32), server_default=sa.text("''"), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("agent_id", sa.String(length=128), nullable=False),
            sa.Column("tool_use_id", sa.String(length=128), nullable=True),
            sa.Column("tool_name", sa.String(length=128), nullable=False),
            sa.Column("execution_context", sa.String(length=32), server_default=sa.text("'tool'"), nullable=False),
            sa.Column("execution_name", sa.String(length=128), nullable=False),
            sa.Column("artifact_class", sa.String(length=32), nullable=False),
            sa.Column("summary_text", sa.Text(), nullable=False),
            sa.Column("full_content", sa.Text(), nullable=False),
            sa.Column("raw_size_chars", sa.BigInteger(), server_default="0", nullable=False),
            sa.Column("content_sha256", sa.String(length=64), nullable=False),
            sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb")),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.ForeignKeyConstraint(["run_id"], ["agent_runs.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        inspector = sa.inspect(bind)

    _create_index_if_missing(
        inspector,
        index_name="idx_tool_artifacts_run_created",
        table_name="tool_artifacts",
        columns=("run_id", "created_at"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_tool_artifacts_project_created",
        table_name="tool_artifacts",
        columns=("project_id", "created_at"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_tool_artifacts_context_tool_use",
        table_name="tool_artifacts",
        columns=("execution_context", "tool_use_id", "created_at"),
    )


def downgrade() -> None:
    op.drop_index("idx_tool_artifacts_context_tool_use", table_name="tool_artifacts")
    op.drop_index("idx_tool_artifacts_project_created", table_name="tool_artifacts")
    op.drop_index("idx_tool_artifacts_run_created", table_name="tool_artifacts")
    op.drop_table("tool_artifacts")
