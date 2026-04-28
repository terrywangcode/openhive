"""Add platform extension visibility governance.

Revision ID: 0041_platform_extension_governance
Revises: 0040_auth_user_status_audit
Create Date: 2026-04-28
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.engine.reflection import Inspector

revision = "0041_platform_extension_governance"
down_revision = "0040_auth_user_status_audit"
branch_labels = None
depends_on = None


def _has_index(inspector: Inspector, *, table_name: str, index_name: str) -> bool:
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("platform_extension_governance"):
        op.create_table(
            "platform_extension_governance",
            sa.Column("extension_id", sa.String(length=120), primary_key=True),
            sa.Column("visibility", sa.String(length=32), nullable=False, server_default="hidden"),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_by", sa.String(length=128), nullable=False),
        )
        inspector = sa.inspect(bind)

    if not _has_index(
        inspector,
        table_name="platform_extension_governance",
        index_name="idx_platform_extension_governance_visibility",
    ):
        op.create_index(
            "idx_platform_extension_governance_visibility",
            "platform_extension_governance",
            ["visibility", "updated_at"],
        )
        inspector = sa.inspect(bind)

    if not inspector.has_table("platform_extension_entitlements"):
        op.create_table(
            "platform_extension_entitlements",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "extension_id",
                sa.String(length=120),
                sa.ForeignKey("platform_extension_governance.extension_id"),
                nullable=False,
            ),
            sa.Column("operator_user_id", sa.String(length=128), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_by", sa.String(length=128), nullable=False),
            sa.UniqueConstraint(
                "extension_id",
                "operator_user_id",
                name="uq_platform_extension_entitlements_operator",
            ),
        )
        inspector = sa.inspect(bind)

    if not _has_index(
        inspector,
        table_name="platform_extension_entitlements",
        index_name="idx_platform_extension_entitlements_operator",
    ):
        op.create_index(
            "idx_platform_extension_entitlements_operator",
            "platform_extension_entitlements",
            ["operator_user_id", "extension_id"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("platform_extension_entitlements"):
        if _has_index(
            inspector,
            table_name="platform_extension_entitlements",
            index_name="idx_platform_extension_entitlements_operator",
        ):
            op.drop_index(
                "idx_platform_extension_entitlements_operator",
                table_name="platform_extension_entitlements",
            )
        op.drop_table("platform_extension_entitlements")
        inspector = sa.inspect(bind)

    if inspector.has_table("platform_extension_governance"):
        if _has_index(
            inspector,
            table_name="platform_extension_governance",
            index_name="idx_platform_extension_governance_visibility",
        ):
            op.drop_index(
                "idx_platform_extension_governance_visibility",
                table_name="platform_extension_governance",
            )
        op.drop_table("platform_extension_governance")
