"""Add agent_runs / agent_run_events and link runtime observability to run_id.

Revision ID: 0019
Revises: 0018
Create Date: 2026-04-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine.reflection import Inspector

revision: str = "0019"
down_revision: str = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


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


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    _add_column_if_missing(
        inspector,
        table_name="llm_usage",
        column_name="run_id",
        column=sa.Column("run_id", sa.String(length=64), nullable=True),
    )
    _add_column_if_missing(
        inspector,
        table_name="execution_spans",
        column_name="run_id",
        column=sa.Column("run_id", sa.String(length=64), nullable=True),
    )

    if not inspector.has_table("agent_runs"):
        op.create_table(
            "agent_runs",
            sa.Column("id", sa.String(length=64), primary_key=True),
            sa.Column("trace_id", sa.String(length=32), nullable=False, server_default=""),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("agent_id", sa.String(length=128), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("invocation_source", sa.String(length=20), nullable=False, server_default="human"),
            sa.Column("sender_name", sa.String(length=128), nullable=True),
            sa.Column("input_preview", sa.Text(), nullable=False, server_default=""),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="running"),
            sa.Column("llm_calls", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("tool_calls", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("total_input_tokens", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("total_output_tokens", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("duration_ms", sa.BigInteger(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("started_at", sa.DateTime(), server_default=sa.func.now()),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
        )
        inspector = sa.inspect(bind)

    _create_index_if_missing(
        inspector,
        index_name="idx_agent_runs_project_started",
        table_name="agent_runs",
        columns=("project_id", "started_at"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_agent_runs_agent_started",
        table_name="agent_runs",
        columns=("agent_id", "started_at"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_agent_runs_trace",
        table_name="agent_runs",
        columns=("trace_id",),
    )

    if not inspector.has_table("agent_run_events"):
        op.create_table(
            "agent_run_events",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("run_id", sa.String(length=64), sa.ForeignKey("agent_runs.id"), nullable=False),
            sa.Column("trace_id", sa.String(length=32), nullable=False, server_default=""),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("agent_id", sa.String(length=128), nullable=False),
            sa.Column("sequence_no", sa.BigInteger(), nullable=False),
            sa.Column("category", sa.String(length=32), nullable=False),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("payload", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        )
        inspector = sa.inspect(bind)

    _create_index_if_missing(
        inspector,
        index_name="idx_agent_run_events_run_sequence",
        table_name="agent_run_events",
        columns=("run_id", "sequence_no"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_agent_run_events_project_created",
        table_name="agent_run_events",
        columns=("project_id", "created_at"),
    )


def downgrade() -> None:
    op.drop_index("idx_agent_run_events_project_created", table_name="agent_run_events")
    op.drop_index("idx_agent_run_events_run_sequence", table_name="agent_run_events")
    op.drop_table("agent_run_events")

    op.drop_index("idx_agent_runs_trace", table_name="agent_runs")
    op.drop_index("idx_agent_runs_agent_started", table_name="agent_runs")
    op.drop_index("idx_agent_runs_project_started", table_name="agent_runs")
    op.drop_table("agent_runs")

    op.drop_column("execution_spans", "run_id")
    op.drop_column("llm_usage", "run_id")
