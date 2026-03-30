"""Add message_inbox table for write-ahead log / crash recovery.

Revision ID: 0011
Revises: 0010
Create Date: 2026-03-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "message_inbox",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("feishu_message_id", sa.String(128), nullable=False),
        sa.Column("chat_id", sa.String(128), nullable=False),
        sa.Column("sender_id", sa.String(128), nullable=True),
        sa.Column("sender_name", sa.String(128), nullable=True),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("is_private", sa.Boolean, nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("project_id", sa.String(64), nullable=False),
        sa.Column("group_id", sa.String(128), nullable=True),
        sa.Column("state", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime, nullable=True),
    )
    op.create_unique_constraint("uq_inbox_feishu_message_id", "message_inbox", ["feishu_message_id"])
    op.create_index("idx_inbox_state_created", "message_inbox", ["state", "created_at"])
    op.create_index("idx_inbox_project", "message_inbox", ["project_id", "state"])


def downgrade() -> None:
    op.drop_index("idx_inbox_project", table_name="message_inbox")
    op.drop_index("idx_inbox_state_created", table_name="message_inbox")
    op.drop_constraint("uq_inbox_feishu_message_id", "message_inbox", type_="unique")
    op.drop_table("message_inbox")
