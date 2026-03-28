"""Add prompt_test_results table for shadow prompt A/B comparison.

Records the output diff between a production prompt and a candidate shadow
prompt run on the same Forager pipeline inputs.  PM can approve or reject
the shadow prompt via the Dashboard or Feishu.

Revision ID: 0009
Revises: 0008
Create Date: 2026-05-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "prompt_test_results",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("project_id", sa.String(64), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("forager_id", sa.String(128), nullable=False),
        sa.Column("run_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
        sa.Column("production_prompt", sa.Text, nullable=True),
        sa.Column("shadow_prompt", sa.Text, nullable=False),
        sa.Column("input_sample", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("production_output", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("shadow_output", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("diff_count", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("total_count", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index(
        "idx_prompt_tests_project_status",
        "prompt_test_results",
        ["project_id", "status"],
    )


def downgrade() -> None:
    op.drop_index("idx_prompt_tests_project_status", table_name="prompt_test_results")
    op.drop_table("prompt_test_results")
