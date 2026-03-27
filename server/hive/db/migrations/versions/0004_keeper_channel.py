"""Add is_keeper column to project_channels.

Designates exactly one channel per project as the Keeper channel.
Private messages sent to the Keeper channel are routed to the Keeper agent.
Private messages on other channels (Scout-only channels) are silently ignored.

Revision ID: 0004
Revises: 0003
Create Date: 2026-03-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Add is_keeper column (default False — no channel is the keeper channel until explicitly set)
    op.add_column(
        "project_channels",
        sa.Column("is_keeper", sa.Boolean, nullable=False, server_default="false"),
    )

    # For projects with exactly one channel, auto-designate it as the keeper channel
    # so existing deployments don't break.
    op.execute(
        """
        UPDATE project_channels pc
        SET is_keeper = true
        WHERE (
            SELECT COUNT(*) FROM project_channels pc2
            WHERE pc2.project_id = pc.project_id
        ) = 1
        """
    )


def downgrade() -> None:
    op.drop_column("project_channels", "is_keeper")
