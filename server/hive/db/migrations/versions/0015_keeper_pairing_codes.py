"""Add keeper_pairing_codes table.

Revision ID: 0015_keeper_pairing_codes
Revises: 0014_conversation_sessions
Create Date: 2026-04-01
"""

from alembic import op
import sqlalchemy as sa


revision = "0015_keeper_pairing_codes"
down_revision = "0014_conversation_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "keeper_pairing_codes",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("username", sa.String(length=128), nullable=False),
        sa.Column("created_by", sa.String(length=128), nullable=False),
        sa.Column("used_by_feishu_user_id", sa.String(length=128), nullable=True),
        sa.Column("used_at", sa.DateTime(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("code"),
    )
    op.create_index(
        "idx_keeper_pairing_project_created",
        "keeper_pairing_codes",
        ["project_id", "created_at"],
    )
    op.create_index(
        "idx_keeper_pairing_username_created",
        "keeper_pairing_codes",
        ["username", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_keeper_pairing_username_created", table_name="keeper_pairing_codes")
    op.drop_index("idx_keeper_pairing_project_created", table_name="keeper_pairing_codes")
    op.drop_table("keeper_pairing_codes")
