"""Add project_pm_bindings table for project-scoped Keeper Feishu pairing.

Revision ID: 0016_project_pm_bindings
Revises: 0015_keeper_pairing_codes
Create Date: 2026-04-01
"""

from alembic import op
import sqlalchemy as sa


revision = "0016_project_pm_bindings"
down_revision = "0015_keeper_pairing_codes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "project_pm_bindings",
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("username", sa.String(length=128), nullable=False),
        sa.Column("feishu_user_id", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("project_id"),
    )
    op.create_index(
        "idx_project_pm_bindings_username",
        "project_pm_bindings",
        ["username"],
    )
    op.create_index(
        "idx_project_pm_bindings_feishu",
        "project_pm_bindings",
        ["feishu_user_id"],
    )

    op.execute(
        """
        INSERT INTO project_pm_bindings (project_id, username, feishu_user_id)
        SELECT p.id, p.pm_user_id, u.feishu_user_id
        FROM projects p
        JOIN platform_authorized_users u
          ON u.username = p.pm_user_id
        WHERE p.pm_user_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_index("idx_project_pm_bindings_feishu", table_name="project_pm_bindings")
    op.drop_index("idx_project_pm_bindings_username", table_name="project_pm_bindings")
    op.drop_table("project_pm_bindings")
