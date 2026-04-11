"""Add capability bundle assignment persistence.

Revision ID: 0028_capability_bundle_assignments
Revises: 0027_extension_assignments
Create Date: 2026-04-11
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.engine.reflection import Inspector

revision = "0028_capability_bundle_assignments"
down_revision = "0027_extension_assignments"
branch_labels = None
depends_on = None


def _has_index(inspector: Inspector, *, table_name: str, index_name: str) -> bool:
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("capability_bundle_assignments"):
        op.create_table(
            "capability_bundle_assignments",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("bundle_id", sa.String(length=120), nullable=False),
            sa.Column("assignment_type", sa.String(length=32), nullable=False),
            sa.Column("agent_id", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("assigned_by", sa.String(length=128), nullable=False),
            sa.Column("assigned_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint(
                "project_id",
                "bundle_id",
                "assignment_type",
                "agent_id",
                name="uq_capability_bundle_assignments_target",
            ),
        )
        inspector = sa.inspect(bind)

    if not _has_index(
        inspector,
        table_name="capability_bundle_assignments",
        index_name="idx_capability_bundle_assignments_project_assigned",
    ):
        op.create_index(
            "idx_capability_bundle_assignments_project_assigned",
            "capability_bundle_assignments",
            ["project_id", "assigned_at"],
        )
        inspector = sa.inspect(bind)

    if not _has_index(
        inspector,
        table_name="capability_bundle_assignments",
        index_name="idx_capability_bundle_assignments_agent_assigned",
    ):
        op.create_index(
            "idx_capability_bundle_assignments_agent_assigned",
            "capability_bundle_assignments",
            ["agent_id", "assigned_at"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("capability_bundle_assignments"):
        return

    if _has_index(
        inspector,
        table_name="capability_bundle_assignments",
        index_name="idx_capability_bundle_assignments_agent_assigned",
    ):
        op.drop_index(
            "idx_capability_bundle_assignments_agent_assigned",
            table_name="capability_bundle_assignments",
        )
        inspector = sa.inspect(bind)

    if _has_index(
        inspector,
        table_name="capability_bundle_assignments",
        index_name="idx_capability_bundle_assignments_project_assigned",
    ):
        op.drop_index(
            "idx_capability_bundle_assignments_project_assigned",
            table_name="capability_bundle_assignments",
        )
        inspector = sa.inspect(bind)

    op.drop_table("capability_bundle_assignments")
