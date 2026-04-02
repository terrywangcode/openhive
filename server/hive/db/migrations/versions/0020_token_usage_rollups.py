"""Add token usage rollups and session/cache linkage (#95).

Revision ID: 0020_token_usage_rollups
Revises: 0019_agent_runs_execution_spine
Create Date: 2026-04-02
"""

import sqlalchemy as sa
from alembic import op

revision = "0020_token_usage_rollups"
down_revision = "0019_agent_runs_execution_spine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("llm_usage", sa.Column("session_id", sa.String(length=64), nullable=True))
    op.add_column(
        "llm_usage",
        sa.Column("cache_read_tokens", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "llm_usage",
        sa.Column("cache_write_tokens", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.create_index("idx_llm_usage_session", "llm_usage", ["session_id", "created_at"])
    op.create_index("idx_llm_usage_trace", "llm_usage", ["trace_id"])

    op.create_table(
        "token_usage_rollups",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("bucket_granularity", sa.String(length=16), nullable=False, server_default="day"),
        sa.Column("bucket_start", sa.DateTime(), nullable=False),
        sa.Column("scope_type", sa.String(length=16), nullable=False),
        sa.Column("scope_id", sa.String(length=128), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("agent_id", sa.String(length=128), nullable=True),
        sa.Column("session_id", sa.String(length=64), nullable=True),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("input_tokens", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("cache_read_tokens", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("cache_write_tokens", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("request_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("error_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Numeric(12, 6), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint(
            "bucket_granularity",
            "bucket_start",
            "scope_type",
            "scope_id",
            "model",
            name="uq_token_usage_rollups_bucket_scope_model",
        ),
    )
    op.create_index(
        "idx_token_usage_rollups_project_bucket",
        "token_usage_rollups",
        ["project_id", "bucket_start"],
    )
    op.create_index(
        "idx_token_usage_rollups_scope_bucket",
        "token_usage_rollups",
        ["scope_type", "scope_id", "bucket_start"],
    )
    op.create_index(
        "idx_token_usage_rollups_session_bucket",
        "token_usage_rollups",
        ["session_id", "bucket_start"],
    )


def downgrade() -> None:
    op.drop_index("idx_token_usage_rollups_session_bucket", table_name="token_usage_rollups")
    op.drop_index("idx_token_usage_rollups_scope_bucket", table_name="token_usage_rollups")
    op.drop_index("idx_token_usage_rollups_project_bucket", table_name="token_usage_rollups")
    op.drop_table("token_usage_rollups")

    op.drop_index("idx_llm_usage_trace", table_name="llm_usage")
    op.drop_index("idx_llm_usage_session", table_name="llm_usage")
    op.drop_column("llm_usage", "cache_write_tokens")
    op.drop_column("llm_usage", "cache_read_tokens")
    op.drop_column("llm_usage", "session_id")
