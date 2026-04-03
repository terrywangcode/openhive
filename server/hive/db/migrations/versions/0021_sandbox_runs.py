"""Add sandbox_runs metadata for persisted sandbox runtime state.

Revision ID: 0021_sandbox_runs
Revises: 0020_token_usage_rollups
Create Date: 2026-04-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0021_sandbox_runs"
down_revision = "0020_token_usage_rollups"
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

    if not inspector.has_table("sandbox_runs"):
        op.create_table(
            "sandbox_runs",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("task_id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("backend", sa.String(length=32), nullable=False),
            sa.Column("backend_run_id", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("execution_class", sa.String(length=32), nullable=False),
            sa.Column("workspace_path", sa.Text(), nullable=True),
            sa.Column("scratch_path", sa.Text(), nullable=True),
            sa.Column("artifact_root", sa.Text(), nullable=True),
            sa.Column("log_root", sa.Text(), nullable=True),
            sa.Column("pid", sa.BigInteger(), nullable=True),
            sa.Column("command_argv", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("result_path", sa.Text(), nullable=True),
            sa.Column("pid_path", sa.Text(), nullable=True),
            sa.Column("cancel_path", sa.Text(), nullable=True),
            sa.Column("last_heartbeat", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.ForeignKeyConstraint(["task_id"], ["dev_tasks.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("task_id"),
        )
        inspector = sa.inspect(bind)

    _create_index_if_missing(
        inspector,
        index_name="idx_sandbox_runs_task",
        table_name="sandbox_runs",
        columns=("task_id",),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_sandbox_runs_project_status",
        table_name="sandbox_runs",
        columns=("project_id", "status"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_sandbox_runs_backend_run",
        table_name="sandbox_runs",
        columns=("backend", "backend_run_id"),
    )


def downgrade() -> None:
    op.drop_index("idx_sandbox_runs_backend_run", table_name="sandbox_runs")
    op.drop_index("idx_sandbox_runs_project_status", table_name="sandbox_runs")
    op.drop_index("idx_sandbox_runs_task", table_name="sandbox_runs")
    op.drop_table("sandbox_runs")
