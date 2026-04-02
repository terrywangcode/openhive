"""Add dev_tasks and dev_task_events tables.

Revision ID: 0017_dev_tasks
Revises: 0016_project_pm_bindings
Create Date: 2026-04-02
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0017_dev_tasks"
down_revision = "0016_project_pm_bindings"
branch_labels = None
depends_on = None


def upgrade() -> None:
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
    op.create_index("idx_dev_tasks_project_created", "dev_tasks", ["project_id", "created_at"])
    op.create_index("idx_dev_tasks_project_status", "dev_tasks", ["project_id", "status"])
    op.create_index(
        "idx_dev_tasks_agent_created",
        "dev_tasks",
        ["requested_via_agent_id", "created_at"],
    )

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
    op.create_index(
        "idx_dev_task_events_task_created",
        "dev_task_events",
        ["task_id", "created_at"],
    )
    op.create_index(
        "idx_dev_task_events_project_created",
        "dev_task_events",
        ["project_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_dev_task_events_project_created", table_name="dev_task_events")
    op.drop_index("idx_dev_task_events_task_created", table_name="dev_task_events")
    op.drop_table("dev_task_events")

    op.drop_index("idx_dev_tasks_agent_created", table_name="dev_tasks")
    op.drop_index("idx_dev_tasks_project_status", table_name="dev_tasks")
    op.drop_index("idx_dev_tasks_project_created", table_name="dev_tasks")
    op.drop_table("dev_tasks")
