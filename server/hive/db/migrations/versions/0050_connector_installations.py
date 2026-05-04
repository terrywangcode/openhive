"""Add connector installations and target bindings.

Revision ID: 0050_connector_installations
Revises: 0049_operational_outcomes
Create Date: 2026-05-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0050_connector_installations"
down_revision = "0049_operational_outcomes"
branch_labels = None
depends_on = None


def _has_index(inspector: Inspector, *, table_name: str, index_name: str) -> bool:
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def _create_index_if_missing(inspector: Inspector, *, index_name: str, table_name: str, columns: list[str]) -> None:
    if _has_index(inspector, table_name=table_name, index_name=index_name):
        return
    op.create_index(index_name, table_name, columns)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("connector_installations"):
        op.create_table(
            "connector_installations",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("connector_id", sa.String(length=128), nullable=False),
            sa.Column("version", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("installed_by", sa.String(length=128), nullable=True),
            sa.Column("installed_at", sa.DateTime(), nullable=False),
            sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("deleted_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "connector_id", name="uq_connector_installations_project_connector"),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_connector_installations_project_status",
        table_name="connector_installations",
        columns=["project_id", "status"],
    )

    if not inspector.has_table("connector_target_bindings"):
        op.create_table(
            "connector_target_bindings",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("connector_id", sa.String(length=128), nullable=False),
            sa.Column("capability_id", sa.String(length=128), nullable=False),
            sa.Column("target_type", sa.String(length=64), nullable=False),
            sa.Column("target_ref", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("display_name", sa.String(length=128), nullable=False),
            sa.Column("allowed_actions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("credential_ref", sa.String(length=160), nullable=True),
            sa.Column("approval_policy", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("deleted_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_connector_target_bindings_project_connector",
        table_name="connector_target_bindings",
        columns=["project_id", "connector_id"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_connector_target_bindings_project_capability",
        table_name="connector_target_bindings",
        columns=["project_id", "capability_id"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_connector_target_bindings_project_enabled",
        table_name="connector_target_bindings",
        columns=["project_id", "enabled"],
    )


def downgrade() -> None:
    op.drop_index("idx_connector_target_bindings_project_enabled", table_name="connector_target_bindings")
    op.drop_index("idx_connector_target_bindings_project_capability", table_name="connector_target_bindings")
    op.drop_index("idx_connector_target_bindings_project_connector", table_name="connector_target_bindings")
    op.drop_table("connector_target_bindings")
    op.drop_index("idx_connector_installations_project_status", table_name="connector_installations")
    op.drop_table("connector_installations")
