"""Add llm_usage table for per-call token cost tracking (#54).

Revision ID: 0010
Revises: 0009
Create Date: 2026-05-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "llm_usage",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("trace_id", sa.String(32), nullable=False, server_default=""),
        sa.Column("project_id", sa.String(64), nullable=False),
        sa.Column("agent_id", sa.String(128), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("input_tokens", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_llm_usage_project_created", "llm_usage", ["project_id", "created_at"])
    op.create_index("idx_llm_usage_agent", "llm_usage", ["agent_id", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_llm_usage_agent", table_name="llm_usage")
    op.drop_index("idx_llm_usage_project_created", table_name="llm_usage")
    op.drop_table("llm_usage")
