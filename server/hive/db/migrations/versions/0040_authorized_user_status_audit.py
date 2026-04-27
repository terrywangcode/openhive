"""Add lifecycle audit fields to platform_authorized_users.

Revision ID: 0040_auth_user_status_audit
Revises: 0039_project_extension_authz
Create Date: 2026-04-27
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0040_auth_user_status_audit"
down_revision = "0039_project_extension_authz"
branch_labels = None
depends_on = None

_TABLE_NAME = "platform_authorized_users"
_NEW_COLUMNS: tuple[str, ...] = ("status_changed_at", "status_changed_by")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE_NAME):
        return

    existing_columns = {column["name"] for column in inspector.get_columns(_TABLE_NAME)}
    if "status_changed_at" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("status_changed_at", sa.DateTime(), nullable=True))
    if "status_changed_by" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("status_changed_by", sa.String(length=128), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE_NAME):
        return

    existing_columns = {column["name"] for column in inspector.get_columns(_TABLE_NAME)}
    for name in reversed(_NEW_COLUMNS):
        if name in existing_columns:
            op.drop_column(_TABLE_NAME, name)
