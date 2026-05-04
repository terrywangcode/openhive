"""Add operational action outcomes.

Revision ID: 0049_operational_outcomes
Revises: 0048_project_entities
Create Date: 2026-05-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0049_operational_outcomes"
down_revision = "0048_project_entities"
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

    if not inspector.has_table("operational_action_outcomes"):
        op.create_table(
            "operational_action_outcomes",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("proposal_id", sa.BigInteger(), nullable=True),
            sa.Column("execution_id", sa.BigInteger(), nullable=True),
            sa.Column("connector_id", sa.String(length=128), nullable=True),
            sa.Column("outcome_key", sa.String(length=160), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("observed_by", sa.String(length=128), nullable=True),
            sa.Column("observed_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(length=64), nullable=False),
            sa.Column("external_ref", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("sync_status", sa.String(length=32), nullable=False),
            sa.Column("sync_error", sa.Text(), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(), nullable=True),
            sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.ForeignKeyConstraint(["execution_id"], ["operational_action_executions.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.ForeignKeyConstraint(["proposal_id"], ["operational_action_proposals.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "outcome_key", name="uq_operational_action_outcomes_project_key"),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_outcomes_project_status_created",
        table_name="operational_action_outcomes",
        columns=["project_id", "status", "created_at"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_outcomes_project_connector",
        table_name="operational_action_outcomes",
        columns=["project_id", "connector_id"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_outcomes_project_execution",
        table_name="operational_action_outcomes",
        columns=["project_id", "execution_id"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_outcomes_project_proposal",
        table_name="operational_action_outcomes",
        columns=["project_id", "proposal_id"],
    )


def downgrade() -> None:
    op.drop_index("idx_operational_action_outcomes_project_proposal", table_name="operational_action_outcomes")
    op.drop_index("idx_operational_action_outcomes_project_execution", table_name="operational_action_outcomes")
    op.drop_index("idx_operational_action_outcomes_project_connector", table_name="operational_action_outcomes")
    op.drop_index("idx_operational_action_outcomes_project_status_created", table_name="operational_action_outcomes")
    op.drop_table("operational_action_outcomes")
