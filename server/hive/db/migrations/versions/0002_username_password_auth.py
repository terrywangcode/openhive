"""Add username/password auth, rename pm_feishu_user_id to pm_user_id.

Revision ID: 0002
Revises: 0001
Create Date: 2026-03-24

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Add username and password_hash columns to platform_authorized_users
    op.add_column(
        "platform_authorized_users",
        sa.Column("username", sa.String(128), nullable=True),
    )
    op.add_column(
        "platform_authorized_users",
        sa.Column("password_hash", sa.String(256), nullable=True),
    )

    # Migrate existing data: copy feishu_user_id → username
    op.execute(
        "UPDATE platform_authorized_users SET username = feishu_user_id WHERE username IS NULL"
    )
    # Set a placeholder password hash for existing rows (admin must reset)
    op.execute(
        "UPDATE platform_authorized_users SET password_hash = 'migrated:reset-required' WHERE password_hash IS NULL"
    )

    # Make columns NOT NULL after data migration
    op.alter_column("platform_authorized_users", "username", nullable=False)
    op.alter_column("platform_authorized_users", "password_hash", nullable=False)

    # Add unique constraint on username, drop any legacy feishu_user_id unique constraint
    op.create_unique_constraint("uq_auth_users_username", "platform_authorized_users", ["username"])
    op.execute(
        """
        DO $$
        DECLARE
            old_constraint_name text;
        BEGIN
            SELECT con.conname
            INTO old_constraint_name
            FROM pg_constraint con
            JOIN pg_class rel ON rel.oid = con.conrelid
            JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
            JOIN pg_attribute attr
              ON attr.attrelid = rel.oid
             AND attr.attnum = ANY(con.conkey)
            WHERE rel.relname = 'platform_authorized_users'
              AND nsp.nspname = current_schema()
              AND con.contype = 'u'
              AND array_length(con.conkey, 1) = 1
              AND attr.attname = 'feishu_user_id'
            LIMIT 1;

            IF old_constraint_name IS NOT NULL THEN
                EXECUTE format(
                    'ALTER TABLE platform_authorized_users DROP CONSTRAINT %I',
                    old_constraint_name
                );
            END IF;
        END
        $$;
        """
    )

    # Make feishu_user_id nullable (it's now optional — for bot binding only)
    op.alter_column("platform_authorized_users", "feishu_user_id", nullable=True)

    # Rename projects.pm_feishu_user_id → pm_user_id
    op.alter_column("projects", "pm_feishu_user_id", new_column_name="pm_user_id")


def downgrade() -> None:
    op.alter_column("projects", "pm_user_id", new_column_name="pm_feishu_user_id")
    op.alter_column("platform_authorized_users", "feishu_user_id", nullable=False)
    op.create_unique_constraint("uq_auth_users_feishu_id", "platform_authorized_users", ["feishu_user_id"])
    op.drop_constraint("uq_auth_users_username", "platform_authorized_users", type_="unique")
    op.drop_column("platform_authorized_users", "password_hash")
    op.drop_column("platform_authorized_users", "username")
