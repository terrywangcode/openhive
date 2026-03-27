"""Add feishu_app_id to groups table.

Denormalises which Feishu App (bot) serves each group so Keeper can
include actionable bot-invite instructions in create_scout replies
without a secondary JOIN to project_channels.

Revision ID: 0005
Revises: 0004
Create Date: 2026-03-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column("feishu_app_id", sa.String(128), nullable=True),
    )

    # Backfill feishu_app_id from the linked project_channels row
    op.execute(
        """
        UPDATE groups g
        SET feishu_app_id = pc.feishu_app_id
        FROM project_channels pc
        WHERE g.channel_id = pc.id
          AND g.feishu_app_id IS NULL
        """
    )


def downgrade() -> None:
    op.drop_column("groups", "feishu_app_id")
