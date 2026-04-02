"""Add agent_runs / agent_run_events and link runtime observability to run_id.

Revision ID: 0019
Revises: 0018
Create Date: 2026-04-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0019"
down_revision: str = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("llm_usage", sa.Column("run_id", sa.String(length=64), nullable=True))
    op.add_column("execution_spans", sa.Column("run_id", sa.String(length=64), nullable=True))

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
    op.create_index("idx_agent_runs_project_started", "agent_runs", ["project_id", "started_at"])
    op.create_index("idx_agent_runs_agent_started", "agent_runs", ["agent_id", "started_at"])
    op.create_index("idx_agent_runs_trace", "agent_runs", ["trace_id"])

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
    op.create_index("idx_agent_run_events_run_sequence", "agent_run_events", ["run_id", "sequence_no"])
    op.create_index("idx_agent_run_events_project_created", "agent_run_events", ["project_id", "created_at"])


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
