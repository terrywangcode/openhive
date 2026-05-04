"""Add deterministic source ingestion records.

Revision ID: 0047_source_ingestion
Revises: 0046_operational_action_records
Create Date: 2026-05-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0047_source_ingestion"
down_revision = "0046_operational_action_records"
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

    if not inspector.has_table("source_bindings"):
        op.create_table(
            "source_bindings",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("connector_id", sa.String(length=128), nullable=False),
            sa.Column("source_type", sa.String(length=64), nullable=False),
            sa.Column("external_ref", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("display_name", sa.String(length=128), nullable=False),
            sa.Column("pack_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("entity_hint_config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("deleted_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "project_id",
                "connector_id",
                "external_ref",
                name="uq_source_bindings_project_external",
            ),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_source_bindings_project_connector",
        table_name="source_bindings",
        columns=["project_id", "connector_id"],
    )

    if not inspector.has_table("normalized_source_events"):
        op.create_table(
            "normalized_source_events",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("source_binding_id", sa.String(length=64), nullable=True),
            sa.Column("signal_id", sa.BigInteger(), nullable=True),
            sa.Column("connector_id", sa.String(length=128), nullable=False),
            sa.Column("provider", sa.String(length=64), nullable=False),
            sa.Column("source_event_id", sa.String(length=160), nullable=False),
            sa.Column("source_thread_id", sa.String(length=160), nullable=True),
            sa.Column("source_url", sa.Text(), nullable=True),
            sa.Column("source_type", sa.String(length=64), nullable=False),
            sa.Column("occurred_at", sa.DateTime(), nullable=False),
            sa.Column("actor", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("conversation", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("raw_text", sa.Text(), nullable=False),
            sa.Column("normalized_text", sa.Text(), nullable=False),
            sa.Column("language", sa.String(length=32), nullable=True),
            sa.Column("entity_hints", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("labels", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("deleted_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.ForeignKeyConstraint(["source_binding_id"], ["source_bindings.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "connector_id", "source_event_id", name="uq_source_events_project_event"),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_source_events_project_binding_created",
        table_name="normalized_source_events",
        columns=["project_id", "source_binding_id", "created_at"],
    )
    _create_index_if_missing(
        inspector,
        index_name="idx_source_events_project_source_created",
        table_name="normalized_source_events",
        columns=["project_id", "source_type", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_source_events_project_source_created", table_name="normalized_source_events")
    op.drop_index("idx_source_events_project_binding_created", table_name="normalized_source_events")
    op.drop_table("normalized_source_events")
    op.drop_index("idx_source_bindings_project_connector", table_name="source_bindings")
    op.drop_table("source_bindings")
