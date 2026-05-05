"""Add pack-scoped operational signal processing ledger.

Revision ID: 0051_operational_signal_pack_runs
Revises: 0050_connector_installations
Create Date: 2026-05-05
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0051_operational_signal_pack_runs"
down_revision = "0050_connector_installations"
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

    if not inspector.has_table("operational_signal_pack_runs"):
        op.create_table(
            "operational_signal_pack_runs",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("signal_id", sa.BigInteger(), nullable=False),
            sa.Column("source_event_id", sa.BigInteger(), nullable=True),
            sa.Column("source_binding_id", sa.String(length=64), nullable=True),
            sa.Column("pack_id", sa.String(length=128), nullable=False),
            sa.Column("rule_id", sa.String(length=128), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("ledger_key", sa.String(length=256), nullable=False),
            sa.Column("dedupe_key", sa.String(length=256), nullable=True),
            sa.Column("proposal_id", sa.BigInteger(), nullable=True),
            sa.Column("change_id", sa.BigInteger(), nullable=True),
            sa.Column("error_detail", sa.Text(), nullable=True),
            sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "ledger_key", name="uq_operational_signal_pack_runs_project_key"),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_signal_pack_runs_project_pack_status",
        table_name="operational_signal_pack_runs",
        columns=["project_id", "pack_id", "status", "created_at"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_signal_pack_runs_project_signal",
        table_name="operational_signal_pack_runs",
        columns=["project_id", "signal_id"],
    )


def downgrade() -> None:
    op.drop_index("idx_operational_signal_pack_runs_project_signal", table_name="operational_signal_pack_runs")
    op.drop_index("idx_operational_signal_pack_runs_project_pack_status", table_name="operational_signal_pack_runs")
    op.drop_table("operational_signal_pack_runs")
