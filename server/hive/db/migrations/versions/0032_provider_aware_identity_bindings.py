"""Add provider-aware external identity fields for PM bindings and pairing.

Revision ID: 0032_provider_identity_bindings
Revises: 0031_change_proposal_contract
Create Date: 2026-04-14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0032_provider_identity_bindings"
down_revision = "0031_change_proposal_contract"
branch_labels = None
depends_on = None


def _existing_columns(inspector, table_name: str) -> set[str]:
    return {column["name"] for column in inspector.get_columns(table_name)}


def _existing_indexes(inspector, table_name: str) -> set[str]:
    return {index["name"] for index in inspector.get_indexes(table_name)}


def _existing_uniques(inspector, table_name: str) -> set[str]:
    return {constraint["name"] for constraint in inspector.get_unique_constraints(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("platform_authorized_users"):
        existing_columns = _existing_columns(inspector, "platform_authorized_users")
        if "external_identity_provider" not in existing_columns:
            op.add_column(
                "platform_authorized_users",
                sa.Column("external_identity_provider", sa.String(length=64), nullable=True),
            )
        if "external_user_id" not in existing_columns:
            op.add_column(
                "platform_authorized_users",
                sa.Column("external_user_id", sa.String(length=160), nullable=True),
            )
        if "uq_auth_users_external_identity" not in _existing_uniques(inspector, "platform_authorized_users"):
            op.create_unique_constraint(
                "uq_auth_users_external_identity",
                "platform_authorized_users",
                ["external_identity_provider", "external_user_id"],
            )
        op.execute(
            sa.text(
                """
                UPDATE platform_authorized_users
                SET external_identity_provider = 'feishu',
                    external_user_id = feishu_user_id
                WHERE feishu_user_id IS NOT NULL
                  AND (external_identity_provider IS NULL OR external_user_id IS NULL)
                """
            )
        )

    if inspector.has_table("project_pm_bindings"):
        existing_columns = _existing_columns(inspector, "project_pm_bindings")
        if "provider" not in existing_columns:
            op.add_column("project_pm_bindings", sa.Column("provider", sa.String(length=64), nullable=True))
        if "external_user_id" not in existing_columns:
            op.add_column(
                "project_pm_bindings",
                sa.Column("external_user_id", sa.String(length=160), nullable=True),
            )
        if "idx_project_pm_bindings_identity" not in _existing_indexes(inspector, "project_pm_bindings"):
            op.create_index(
                "idx_project_pm_bindings_identity",
                "project_pm_bindings",
                ["provider", "external_user_id"],
            )
        op.execute(
            sa.text(
                """
                UPDATE project_pm_bindings
                SET provider = 'feishu',
                    external_user_id = feishu_user_id
                WHERE feishu_user_id IS NOT NULL
                  AND (provider IS NULL OR external_user_id IS NULL)
                """
            )
        )

    if inspector.has_table("keeper_pairing_codes"):
        existing_columns = _existing_columns(inspector, "keeper_pairing_codes")
        if "used_by_provider" not in existing_columns:
            op.add_column("keeper_pairing_codes", sa.Column("used_by_provider", sa.String(length=64), nullable=True))
        if "used_by_external_user_id" not in existing_columns:
            op.add_column(
                "keeper_pairing_codes",
                sa.Column("used_by_external_user_id", sa.String(length=160), nullable=True),
            )
        if "idx_keeper_pairing_used_identity" not in _existing_indexes(inspector, "keeper_pairing_codes"):
            op.create_index(
                "idx_keeper_pairing_used_identity",
                "keeper_pairing_codes",
                ["used_by_provider", "used_by_external_user_id"],
            )
        op.execute(
            sa.text(
                """
                UPDATE keeper_pairing_codes
                SET used_by_provider = 'feishu',
                    used_by_external_user_id = used_by_feishu_user_id
                WHERE used_by_feishu_user_id IS NOT NULL
                  AND (used_by_provider IS NULL OR used_by_external_user_id IS NULL)
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("keeper_pairing_codes"):
        existing_columns = _existing_columns(inspector, "keeper_pairing_codes")
        existing_indexes = _existing_indexes(inspector, "keeper_pairing_codes")
        if "idx_keeper_pairing_used_identity" in existing_indexes:
            op.drop_index("idx_keeper_pairing_used_identity", table_name="keeper_pairing_codes")
        if "used_by_external_user_id" in existing_columns:
            op.drop_column("keeper_pairing_codes", "used_by_external_user_id")
        if "used_by_provider" in existing_columns:
            op.drop_column("keeper_pairing_codes", "used_by_provider")

    if inspector.has_table("project_pm_bindings"):
        existing_columns = _existing_columns(inspector, "project_pm_bindings")
        existing_indexes = _existing_indexes(inspector, "project_pm_bindings")
        if "idx_project_pm_bindings_identity" in existing_indexes:
            op.drop_index("idx_project_pm_bindings_identity", table_name="project_pm_bindings")
        if "external_user_id" in existing_columns:
            op.drop_column("project_pm_bindings", "external_user_id")
        if "provider" in existing_columns:
            op.drop_column("project_pm_bindings", "provider")

    if inspector.has_table("platform_authorized_users"):
        existing_columns = _existing_columns(inspector, "platform_authorized_users")
        existing_uniques = _existing_uniques(inspector, "platform_authorized_users")
        if "uq_auth_users_external_identity" in existing_uniques:
            op.drop_constraint(
                "uq_auth_users_external_identity",
                "platform_authorized_users",
                type_="unique",
            )
        if "external_user_id" in existing_columns:
            op.drop_column("platform_authorized_users", "external_user_id")
        if "external_identity_provider" in existing_columns:
            op.drop_column("platform_authorized_users", "external_identity_provider")
