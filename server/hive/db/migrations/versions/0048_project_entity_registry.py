"""Add generic project entity registry.

Revision ID: 0048_project_entity_registry
Revises: 0047_deterministic_source_ingestion
Create Date: 2026-05-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0048_project_entity_registry"
down_revision = "0047_deterministic_source_ingestion"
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

    if not inspector.has_table("project_entities"):
        op.create_table(
            "project_entities",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("entity_type", sa.String(length=64), nullable=False),
            sa.Column("entity_key", sa.String(length=128), nullable=False),
            sa.Column("display_name", sa.Text(), nullable=False),
            sa.Column("attributes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("deleted_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "entity_type", "entity_key", name="uq_project_entities_project_type_key"),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_project_entities_project_type_status",
        table_name="project_entities",
        columns=["project_id", "entity_type", "status"],
    )

    if not inspector.has_table("project_entity_aliases"):
        op.create_table(
            "project_entity_aliases",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("entity_id", sa.String(length=64), nullable=False),
            sa.Column("alias", sa.Text(), nullable=False),
            sa.Column("locale", sa.String(length=32), nullable=True),
            sa.Column("source", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
            sa.Column("deleted_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["entity_id"], ["project_entities.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "project_id",
                "entity_id",
                "alias",
                name="uq_project_entity_aliases_project_entity_alias",
            ),
        )
        inspector = sa.inspect(bind)
    _create_index_if_missing(
        inspector,
        index_name="idx_project_entity_aliases_project_alias",
        table_name="project_entity_aliases",
        columns=["project_id", "alias"],
    )


def downgrade() -> None:
    op.drop_index("idx_project_entity_aliases_project_alias", table_name="project_entity_aliases")
    op.drop_table("project_entity_aliases")
    op.drop_index("idx_project_entities_project_type_status", table_name="project_entities")
    op.drop_table("project_entities")
