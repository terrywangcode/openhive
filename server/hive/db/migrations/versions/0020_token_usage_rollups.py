"""Add token usage rollups and session/cache linkage (#95).

Revision ID: 0020_token_usage_rollups
Revises: 0019
Create Date: 2026-04-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.engine.reflection import Inspector

revision = "0020_token_usage_rollups"
down_revision = "0019"
branch_labels = None
depends_on = None


def _has_column(inspector: Inspector, *, table_name: str, column_name: str) -> bool:
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))


def _add_column_if_missing(
    inspector: Inspector,
    *,
    table_name: str,
    column_name: str,
    column: sa.Column,
) -> None:
    if _has_column(inspector, table_name=table_name, column_name=column_name):
        return
    op.add_column(table_name, column)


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


def _has_unique_constraint(inspector: Inspector, *, table_name: str, constraint_name: str) -> bool:
    return any(
        constraint["name"] == constraint_name
        for constraint in inspector.get_unique_constraints(table_name)
    )


def _create_unique_constraint_if_missing(
    inspector: Inspector,
    *,
    table_name: str,
    constraint_name: str,
    columns: Sequence[str],
) -> None:
    if _has_unique_constraint(inspector, table_name=table_name, constraint_name=constraint_name):
        return
    op.create_unique_constraint(constraint_name, table_name, list(columns))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    _add_column_if_missing(
        inspector,
        table_name="llm_usage",
        column_name="session_id",
        column=sa.Column("session_id", sa.String(length=64), nullable=True),
    )
    _add_column_if_missing(
        inspector,
        table_name="llm_usage",
        column_name="cache_read_tokens",
        column=sa.Column("cache_read_tokens", sa.BigInteger(), nullable=False, server_default="0"),
    )
    _add_column_if_missing(
        inspector,
        table_name="llm_usage",
        column_name="cache_write_tokens",
        column=sa.Column("cache_write_tokens", sa.BigInteger(), nullable=False, server_default="0"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_llm_usage_session",
        table_name="llm_usage",
        columns=("session_id", "created_at"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_llm_usage_trace",
        table_name="llm_usage",
        columns=("trace_id",),
    )

    if not inspector.has_table("token_usage_rollups"):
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
        inspector = sa.inspect(bind)

    _create_unique_constraint_if_missing(
        inspector,
        table_name="token_usage_rollups",
        constraint_name="uq_token_usage_rollups_bucket_scope_model",
        columns=("bucket_granularity", "bucket_start", "scope_type", "scope_id", "model"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_token_usage_rollups_project_bucket",
        table_name="token_usage_rollups",
        columns=("project_id", "bucket_start"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_token_usage_rollups_scope_bucket",
        table_name="token_usage_rollups",
        columns=("scope_type", "scope_id", "bucket_start"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_token_usage_rollups_session_bucket",
        table_name="token_usage_rollups",
        columns=("session_id", "bucket_start"),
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
