"""Add agent-declared execution intent to dev tasks.

Revision ID: 0053_dev_task_execution_intent
Revises: 0052_op_pack_installs
Create Date: 2026-05-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0053_dev_task_execution_intent"
down_revision = "0052_op_pack_installs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("dev_tasks")}
    if "execution_intent" in columns:
        return
    op.add_column(
        "dev_tasks",
        sa.Column(
            "execution_intent",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.alter_column("dev_tasks", "execution_intent", server_default=None)


def downgrade() -> None:
    op.drop_column("dev_tasks", "execution_intent")
