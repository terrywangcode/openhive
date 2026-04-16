"""Add execution_spans table for hierarchical span tracing.

Revision ID: 0012
Revises: 0011
Create Date: 2026-03-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0012"
down_revision: str = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "execution_spans",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("trace_id", sa.String(32), nullable=False),
        sa.Column("span_id", sa.String(32), nullable=False),
        sa.Column("parent_span_id", sa.String(32), nullable=True),
        sa.Column("project_id", sa.String(64), nullable=False),
        sa.Column("agent_id", sa.String(128), nullable=False),
        sa.Column("operation", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="ok"),
        sa.Column("start_time", sa.DateTime, nullable=False),
        sa.Column("duration_ms", sa.BigInteger, nullable=False),
        sa.Column("attributes", JSONB, default={}),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_spans_trace", "execution_spans", ["trace_id"])
    op.create_index("idx_spans_project_created", "execution_spans", ["project_id", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_spans_project_created", table_name="execution_spans")
    op.drop_index("idx_spans_trace", table_name="execution_spans")
    op.drop_table("execution_spans")
