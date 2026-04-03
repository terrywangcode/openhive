"""Add agent_session_summaries for persisted session continuity.

Revision ID: 0022_agent_session_summaries
Revises: 0021_sandbox_runs
Create Date: 2026-04-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.engine.reflection import Inspector

revision = "0022_agent_session_summaries"
down_revision = "0021_sandbox_runs"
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

    if not inspector.has_table("agent_session_summaries"):
        op.create_table(
            "agent_session_summaries",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("session_id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("agent_id", sa.String(length=128), nullable=False),
            sa.Column("summary_text", sa.Text(), nullable=False),
            sa.Column("message_count", sa.BigInteger(), server_default="0", nullable=False),
            sa.Column("refreshed_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.ForeignKeyConstraint(["session_id"], ["conversation_sessions.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "session_id",
                "agent_id",
                name="uq_agent_session_summary_session_agent",
            ),
        )
        inspector = sa.inspect(bind)

    _create_index_if_missing(
        inspector,
        index_name="idx_agent_session_summaries_project_refreshed",
        table_name="agent_session_summaries",
        columns=("project_id", "refreshed_at"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_agent_session_summaries_session_refreshed",
        table_name="agent_session_summaries",
        columns=("session_id", "refreshed_at"),
    )


def downgrade() -> None:
    op.drop_index("idx_agent_session_summaries_session_refreshed", table_name="agent_session_summaries")
    op.drop_index("idx_agent_session_summaries_project_refreshed", table_name="agent_session_summaries")
    op.drop_table("agent_session_summaries")
