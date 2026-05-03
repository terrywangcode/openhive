"""Add first-class operational action records.

Revision ID: 0046_operational_action_records
Revises: 0045_prompt_test_pipeline_id
Create Date: 2026-05-03
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0046_operational_action_records"
down_revision = "0045_prompt_test_pipeline_id"
branch_labels = None
depends_on = None


def _has_index(inspector: Inspector, *, table_name: str, index_name: str) -> bool:
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def _create_index_if_missing(
    inspector: Inspector,
    *,
    index_name: str,
    table_name: str,
    columns: list[str],
) -> None:
    if _has_index(inspector, table_name=table_name, index_name=index_name):
        return
    op.create_index(index_name, table_name, columns)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("operational_findings"):
        op.create_table(
            "operational_findings",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("finding_key", sa.String(length=128), nullable=False),
            sa.Column("source_pack_id", sa.String(length=128), nullable=True),
            sa.Column("rule_id", sa.String(length=128), nullable=True),
            sa.Column("title", sa.Text(), nullable=False),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("severity", sa.String(length=16), nullable=False),
            sa.Column("confidence", sa.Numeric(), nullable=True),
            sa.Column("subject_kind", sa.String(length=64), nullable=True),
            sa.Column("subject_label", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("deleted_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "finding_key", name="uq_operational_findings_project_key"),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_findings_project_status_created",
        table_name="operational_findings",
        columns=["project_id", "status", "created_at"],
    )

    if not inspector.has_table("operational_action_proposals"):
        op.create_table(
            "operational_action_proposals",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("finding_id", sa.BigInteger(), nullable=True),
            sa.Column("change_id", sa.BigInteger(), nullable=True),
            sa.Column("proposal_key", sa.String(length=128), nullable=False),
            sa.Column("action_type", sa.String(length=128), nullable=False),
            sa.Column("title", sa.Text(), nullable=False),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("target", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("approval_policy", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.ForeignKeyConstraint(["change_id"], ["agent_changes.id"]),
            sa.ForeignKeyConstraint(["finding_id"], ["operational_findings.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "proposal_key", name="uq_operational_action_proposals_project_key"),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_proposals_project_status_created",
        table_name="operational_action_proposals",
        columns=["project_id", "status", "created_at"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_proposals_project_change",
        table_name="operational_action_proposals",
        columns=["project_id", "change_id"],
    )

    if not inspector.has_table("operational_action_executions"):
        op.create_table(
            "operational_action_executions",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("proposal_id", sa.BigInteger(), nullable=False),
            sa.Column("change_id", sa.BigInteger(), nullable=True),
            sa.Column("connector_id", sa.String(length=128), nullable=False),
            sa.Column("idempotency_key", sa.String(length=256), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("dry_run_result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("external_ref", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("affected_paths", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("error_detail", sa.Text(), nullable=True),
            sa.Column("attempt_count", sa.BigInteger(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["change_id"], ["agent_changes.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.ForeignKeyConstraint(["proposal_id"], ["operational_action_proposals.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "project_id",
                "idempotency_key",
                name="uq_operational_action_executions_project_idempotency",
            ),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_executions_project_status_created",
        table_name="operational_action_executions",
        columns=["project_id", "status", "created_at"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_executions_project_proposal",
        table_name="operational_action_executions",
        columns=["project_id", "proposal_id"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_executions_project_change",
        table_name="operational_action_executions",
        columns=["project_id", "change_id"],
    )

    if not inspector.has_table("operational_action_audit_events"):
        op.create_table(
            "operational_action_audit_events",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("proposal_id", sa.BigInteger(), nullable=True),
            sa.Column("execution_id", sa.BigInteger(), nullable=True),
            sa.Column("change_id", sa.BigInteger(), nullable=True),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("actor_id", sa.String(length=128), nullable=True),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.ForeignKeyConstraint(["change_id"], ["agent_changes.id"]),
            sa.ForeignKeyConstraint(["execution_id"], ["operational_action_executions.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.ForeignKeyConstraint(["proposal_id"], ["operational_action_proposals.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_audit_events_project_created",
        table_name="operational_action_audit_events",
        columns=["project_id", "created_at"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_audit_events_project_proposal",
        table_name="operational_action_audit_events",
        columns=["project_id", "proposal_id"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_audit_events_project_execution",
        table_name="operational_action_audit_events",
        columns=["project_id", "execution_id"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_operational_action_audit_events_project_change",
        table_name="operational_action_audit_events",
        columns=["project_id", "change_id"],
    )


def downgrade() -> None:
    op.drop_index("idx_operational_action_audit_events_project_change", table_name="operational_action_audit_events")
    op.drop_index("idx_operational_action_audit_events_project_execution", table_name="operational_action_audit_events")
    op.drop_index("idx_operational_action_audit_events_project_proposal", table_name="operational_action_audit_events")
    op.drop_index("idx_operational_action_audit_events_project_created", table_name="operational_action_audit_events")
    op.drop_table("operational_action_audit_events")
    op.drop_index("idx_operational_action_executions_project_change", table_name="operational_action_executions")
    op.drop_index("idx_operational_action_executions_project_proposal", table_name="operational_action_executions")
    op.drop_index(
        "idx_operational_action_executions_project_status_created",
        table_name="operational_action_executions",
    )
    op.drop_table("operational_action_executions")
    op.drop_index("idx_operational_action_proposals_project_change", table_name="operational_action_proposals")
    op.drop_index("idx_operational_action_proposals_project_status_created", table_name="operational_action_proposals")
    op.drop_table("operational_action_proposals")
    op.drop_index("idx_operational_findings_project_status_created", table_name="operational_findings")
    op.drop_table("operational_findings")
