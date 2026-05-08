"""Add durable dev task checkpoints.

Revision ID: 0055_dev_task_checkpoints
Revises: 0054_platform_skill_user_grants
Create Date: 2026-05-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0055_dev_task_checkpoints"
down_revision = "0054_platform_skill_user_grants"
branch_labels = None
depends_on = None


def _has_index(inspector: Inspector, *, table_name: str, index_name: str) -> bool:
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("dev_task_checkpoints"):
        op.create_table(
            "dev_task_checkpoints",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("task_id", sa.String(length=64), sa.ForeignKey("dev_tasks.id"), nullable=False),
            sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("sequence_no", sa.BigInteger(), nullable=False),
            sa.Column("phase", sa.String(length=64), nullable=False),
            sa.Column("phase_label", sa.String(length=160), nullable=False),
            sa.Column("progress_percent", sa.BigInteger(), nullable=True),
            sa.Column(
                "payload",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        )
        inspector = sa.inspect(bind)

    for index_name, columns in (
        ("idx_dev_task_checkpoints_task_sequence", ["task_id", "sequence_no"]),
        ("idx_dev_task_checkpoints_task_created", ["task_id", "created_at"]),
        ("idx_dev_task_checkpoints_project_created", ["project_id", "created_at"]),
    ):
        if not _has_index(inspector, table_name="dev_task_checkpoints", index_name=index_name):
            op.create_index(index_name, "dev_task_checkpoints", columns)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("dev_task_checkpoints"):
        return
    for index_name in (
        "idx_dev_task_checkpoints_project_created",
        "idx_dev_task_checkpoints_task_created",
        "idx_dev_task_checkpoints_task_sequence",
    ):
        if _has_index(inspector, table_name="dev_task_checkpoints", index_name=index_name):
            op.drop_index(index_name, table_name="dev_task_checkpoints")
    op.drop_table("dev_task_checkpoints")
