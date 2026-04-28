"""Add PM usage rights to platform extension entitlements.

Revision ID: 0042_extension_entitlements
Revises: 0041_extension_governance
Create Date: 2026-04-28
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.engine.reflection import Inspector

revision = "0042_extension_entitlements"
down_revision = "0041_extension_governance"
branch_labels = None
depends_on = None


_RIGHT_COLUMNS: tuple[tuple[str, bool], ...] = (
    ("can_assign", True),
    ("can_edit_local_copy", True),
    ("can_pin_version", True),
    ("can_upgrade_version", True),
    ("can_override_source", False),
    ("can_promote_shared", False),
)


def _has_column(inspector: Inspector, *, table_name: str, column_name: str) -> bool:
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("platform_extension_entitlements"):
        return

    for column_name, default in _RIGHT_COLUMNS:
        if _has_column(inspector, table_name="platform_extension_entitlements", column_name=column_name):
            continue
        op.add_column(
            "platform_extension_entitlements",
            sa.Column(
                column_name,
                sa.Boolean(),
                nullable=False,
                server_default=sa.true() if default else sa.false(),
            ),
        )
        inspector = sa.inspect(bind)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("platform_extension_entitlements"):
        return

    for column_name, _default in reversed(_RIGHT_COLUMNS):
        if _has_column(inspector, table_name="platform_extension_entitlements", column_name=column_name):
            op.drop_column("platform_extension_entitlements", column_name)
