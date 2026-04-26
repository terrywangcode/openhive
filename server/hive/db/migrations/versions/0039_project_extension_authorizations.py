"""Add project-scoped extension authorization persistence.

Revision ID: 0039_project_extension_authorizations
Revises: 0038_post_run_review_candidate_lifecycle
Create Date: 2026-04-26
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.engine.reflection import Inspector

revision = "0039_project_extension_authorizations"
down_revision = "0038_post_run_review_candidate_lifecycle"
branch_labels = None
depends_on = None


def _has_index(inspector: Inspector, *, table_name: str, index_name: str) -> bool:
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("project_extension_authorizations"):
        op.create_table(
            "project_extension_authorizations",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("extension_id", sa.String(length=120), nullable=False),
            sa.Column("operator_user_id", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("can_assign", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("can_edit_local_copy", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("can_pin_version", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("can_upgrade_version", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("can_override_source", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("can_promote_shared", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_by", sa.String(length=128), nullable=False),
            sa.UniqueConstraint(
                "project_id",
                "extension_id",
                "operator_user_id",
                name="uq_project_extension_authorizations_scope",
            ),
        )
        inspector = sa.inspect(bind)

    if not _has_index(
        inspector,
        table_name="project_extension_authorizations",
        index_name="idx_project_extension_authorizations_project_updated",
    ):
        op.create_index(
            "idx_project_extension_authorizations_project_updated",
            "project_extension_authorizations",
            ["project_id", "updated_at"],
        )
        inspector = sa.inspect(bind)

    if not _has_index(
        inspector,
        table_name="project_extension_authorizations",
        index_name="idx_project_extension_authorizations_operator_updated",
    ):
        op.create_index(
            "idx_project_extension_authorizations_operator_updated",
            "project_extension_authorizations",
            ["operator_user_id", "updated_at"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("project_extension_authorizations"):
        return

    if _has_index(
        inspector,
        table_name="project_extension_authorizations",
        index_name="idx_project_extension_authorizations_operator_updated",
    ):
        op.drop_index(
            "idx_project_extension_authorizations_operator_updated",
            table_name="project_extension_authorizations",
        )
        inspector = sa.inspect(bind)

    if _has_index(
        inspector,
        table_name="project_extension_authorizations",
        index_name="idx_project_extension_authorizations_project_updated",
    ):
        op.drop_index(
            "idx_project_extension_authorizations_project_updated",
            table_name="project_extension_authorizations",
        )
        inspector = sa.inspect(bind)

    op.drop_table("project_extension_authorizations")
