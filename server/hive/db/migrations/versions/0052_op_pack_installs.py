"""Add project-scoped operational pack installation lifecycle.

Revision ID: 0052_op_pack_installs
Revises: 0051_signal_pack_runs
Create Date: 2026-05-07
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0052_op_pack_installs"
down_revision = "0051_signal_pack_runs"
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

    if not inspector.has_table("operational_pack_installations"):
        op.create_table(
            "operational_pack_installations",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("pack_id", sa.String(length=128), nullable=False),
            sa.Column("version", sa.String(length=64), nullable=False),
            sa.Column("source", sa.String(length=64), nullable=False),
            sa.Column("display_name", sa.String(length=160), nullable=False),
            sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("installed_by", sa.String(length=128), nullable=True),
            sa.Column("installed_at", sa.DateTime(), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("deleted_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "pack_id", name="uq_operational_pack_installations_project_pack"),
        )
        inspector = sa.inspect(bind)

    _create_index_if_missing(
        inspector,
        index_name="idx_operational_pack_installations_project_enabled",
        table_name="operational_pack_installations",
        columns=["project_id", "enabled"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_pack_installations_project_source",
        table_name="operational_pack_installations",
        columns=["project_id", "source"],
    )


def downgrade() -> None:
    op.drop_index("idx_operational_pack_installations_project_source", table_name="operational_pack_installations")
    op.drop_index("idx_operational_pack_installations_project_enabled", table_name="operational_pack_installations")
    op.drop_table("operational_pack_installations")
