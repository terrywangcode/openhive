"""Repair prompt test pipeline identifier column.

Revision ID: 0045_prompt_test_pipeline_id
Revises: 0044_llm_provider_model_pricing
Create Date: 2026-05-02
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0045_prompt_test_pipeline_id"
down_revision = "0044_llm_provider_model_pricing"
branch_labels = None
depends_on = None

_TABLE = "prompt_test_results"


def _column_names(inspector, table_name: str) -> set[str]:
    return {item["name"] for item in inspector.get_columns(table_name)}


def _index_names(inspector, table_name: str) -> set[str]:
    return {item["name"] for item in inspector.get_indexes(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        return

    columns = _column_names(inspector, _TABLE)
    if "pipeline_id" not in columns and "forager_id" in columns:
        op.alter_column(
            _TABLE,
            "forager_id",
            new_column_name="pipeline_id",
            existing_type=sa.String(length=128),
            existing_nullable=False,
        )
        columns = (columns - {"forager_id"}) | {"pipeline_id"}
    elif "pipeline_id" not in columns:
        op.add_column(_TABLE, sa.Column("pipeline_id", sa.String(length=128), nullable=True))
        op.execute(
            sa.text(
                "UPDATE prompt_test_results "
                "SET pipeline_id = 'pipeline:' || project_id "
                "WHERE pipeline_id IS NULL OR pipeline_id = ''"
            )
        )
        op.alter_column(
            _TABLE,
            "pipeline_id",
            existing_type=sa.String(length=128),
            nullable=False,
        )
        columns = columns | {"pipeline_id"}

    if "pipeline_id" in columns and "forager_id" in columns:
        op.execute(
            sa.text(
                "UPDATE prompt_test_results "
                "SET pipeline_id = COALESCE(NULLIF(forager_id, ''), 'pipeline:' || project_id) "
                "WHERE pipeline_id IS NULL OR pipeline_id = ''"
            )
        )

    inspector = sa.inspect(bind)
    if "idx_prompt_tests_project_status" not in _index_names(inspector, _TABLE):
        op.create_index("idx_prompt_tests_project_status", _TABLE, ["project_id", "status"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        return

    columns = _column_names(inspector, _TABLE)
    if "forager_id" not in columns and "pipeline_id" in columns:
        op.alter_column(
            _TABLE,
            "pipeline_id",
            new_column_name="forager_id",
            existing_type=sa.String(length=128),
            existing_nullable=False,
        )
