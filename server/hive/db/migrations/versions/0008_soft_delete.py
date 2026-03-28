"""Add deleted_at column to core tables for soft delete.

Soft delete preserves the audit trail and enables recovery of accidentally
deleted records. ScopedDB.delete() sets deleted_at instead of hard-deleting.
ScopedDB queries auto-filter rows where deleted_at IS NOT NULL.

Partial unique indexes replace the existing constraints so uniqueness only
applies to active (non-deleted) records.

Revision ID: 0008
Revises: 0007
Create Date: 2026-05-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Add deleted_at to each core table
    for table in ("projects", "agents", "groups", "feedback_queue"):
        op.add_column(table, sa.Column("deleted_at", sa.DateTime, nullable=True))

    # Partial unique index for agents: unique (project_id, group_id) among active rows
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_agents_active
        ON agents (project_id, group_id)
        WHERE deleted_at IS NULL AND group_id IS NOT NULL
        """
    )

    # Partial unique index for groups: unique (chat_id, channel_id) among active rows
    # Drop old constraint first (if it exists), then recreate as partial
    try:
        op.drop_constraint("uq_group_chat_channel", "groups", type_="unique")
    except Exception:
        pass  # Constraint may not exist in all environments

    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_groups_active
        ON groups (chat_id, channel_id)
        WHERE deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_agents_active")
    op.execute("DROP INDEX IF EXISTS uq_groups_active")

    for table in ("projects", "agents", "groups", "feedback_queue"):
        op.drop_column(table, "deleted_at")
