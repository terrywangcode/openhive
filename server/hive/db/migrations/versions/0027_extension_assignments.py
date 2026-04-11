"""Add extension assignment persistence for local marketplace APIs.

Revision ID: 0027_extension_assignments
Revises: 0026_dev_task_recipes
Create Date: 2026-04-11
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.engine.reflection import Inspector

revision = "0027_extension_assignments"
down_revision = "0026_dev_task_recipes"
branch_labels = None
depends_on = None


def _has_index(inspector: Inspector, *, table_name: str, index_name: str) -> bool:
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("extension_assignments"):
        op.create_table(
            "extension_assignments",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("extension_id", sa.String(length=120), nullable=False),
            sa.Column("version", sa.String(length=64), nullable=False),
            sa.Column("assignment_type", sa.String(length=32), nullable=False),
            sa.Column("agent_id", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("assigned_by", sa.String(length=128), nullable=False),
            sa.Column("assigned_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint(
                "project_id",
                "extension_id",
                "assignment_type",
                "agent_id",
                name="uq_extension_assignments_target",
            ),
        )
        inspector = sa.inspect(bind)

    if not _has_index(
        inspector,
        table_name="extension_assignments",
        index_name="idx_extension_assignments_project_assigned",
    ):
        op.create_index(
            "idx_extension_assignments_project_assigned",
            "extension_assignments",
            ["project_id", "assigned_at"],
        )
        inspector = sa.inspect(bind)

    if not _has_index(
        inspector,
        table_name="extension_assignments",
        index_name="idx_extension_assignments_agent_assigned",
    ):
        op.create_index(
            "idx_extension_assignments_agent_assigned",
            "extension_assignments",
            ["agent_id", "assigned_at"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("extension_assignments"):
        return

    if _has_index(
        inspector,
        table_name="extension_assignments",
        index_name="idx_extension_assignments_agent_assigned",
    ):
        op.drop_index("idx_extension_assignments_agent_assigned", table_name="extension_assignments")
        inspector = sa.inspect(bind)

    if _has_index(
        inspector,
        table_name="extension_assignments",
        index_name="idx_extension_assignments_project_assigned",
    ):
        op.drop_index("idx_extension_assignments_project_assigned", table_name="extension_assignments")
        inspector = sa.inspect(bind)

    op.drop_table("extension_assignments")
