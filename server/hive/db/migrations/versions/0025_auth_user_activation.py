"""Add activation fields to platform authorized users.

Revision ID: 0025_auth_user_activation
Revises: 0024_agent_memory_entries
Create Date: 2026-04-06
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0025_auth_user_activation"
down_revision = "0024_agent_memory_entries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "platform_authorized_users",
        sa.Column("status", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "platform_authorized_users",
        sa.Column("activation_token", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "platform_authorized_users",
        sa.Column("activation_expires_at", sa.DateTime(), nullable=True),
    )

    op.execute("UPDATE platform_authorized_users SET status = 'active' WHERE status IS NULL")
    op.alter_column("platform_authorized_users", "status", nullable=False)
    op.create_index(
        "idx_auth_users_activation_token",
        "platform_authorized_users",
        ["activation_token"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_auth_users_activation_token", table_name="platform_authorized_users")
    op.drop_column("platform_authorized_users", "activation_expires_at")
    op.drop_column("platform_authorized_users", "activation_token")
    op.drop_column("platform_authorized_users", "status")
