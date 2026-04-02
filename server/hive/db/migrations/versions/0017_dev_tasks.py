"""Add dev_tasks and dev_task_events tables.

Revision ID: 0017_dev_tasks
Revises: 0016_project_pm_bindings
Create Date: 2026-04-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0017_dev_tasks"
down_revision = "0016_project_pm_bindings"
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

    if not inspector.has_table("dev_tasks"):
        op.create_table(
            "dev_tasks",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("requested_by", sa.String(length=128), nullable=False),
            sa.Column("requested_via_agent_id", sa.String(length=128), nullable=False),
            sa.Column("backend", sa.String(length=32), nullable=False),
            sa.Column("task_type", sa.String(length=32), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("network_mode", sa.String(length=32), nullable=False),
            sa.Column("workspace_path", sa.Text(), nullable=True),
            sa.Column("target_paths", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("prompt", sa.Text(), nullable=False),
            sa.Column("acceptance_criteria", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("result_summary", sa.Text(), nullable=True),
            sa.Column("patch_manifest", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("test_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        inspector = sa.inspect(bind)

    _create_index_if_missing(
        inspector,
        index_name="idx_dev_tasks_project_created",
        table_name="dev_tasks",
        columns=("project_id", "created_at"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_dev_tasks_project_status",
        table_name="dev_tasks",
        columns=("project_id", "status"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_dev_tasks_agent_created",
        table_name="dev_tasks",
        columns=("requested_via_agent_id", "created_at"),
    )

    if not inspector.has_table("dev_task_events"):
        op.create_table(
            "dev_task_events",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("task_id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("event_type", sa.String(length=32), nullable=False),
            sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.ForeignKeyConstraint(["task_id"], ["dev_tasks.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        inspector = sa.inspect(bind)

    _create_index_if_missing(
        inspector,
        index_name="idx_dev_task_events_task_created",
        table_name="dev_task_events",
        columns=("task_id", "created_at"),
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_dev_task_events_project_created",
        table_name="dev_task_events",
        columns=("project_id", "created_at"),
    )


def downgrade() -> None:
    op.drop_index("idx_dev_task_events_project_created", table_name="dev_task_events")
    op.drop_index("idx_dev_task_events_task_created", table_name="dev_task_events")
    op.drop_table("dev_task_events")

    op.drop_index("idx_dev_tasks_agent_created", table_name="dev_tasks")
    op.drop_index("idx_dev_tasks_project_status", table_name="dev_tasks")
    op.drop_index("idx_dev_tasks_project_created", table_name="dev_tasks")
    op.drop_table("dev_tasks")
