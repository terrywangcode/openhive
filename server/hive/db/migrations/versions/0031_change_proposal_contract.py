"""Add structured proposal fields to agent_changes.

Revision ID: 0031_change_proposal_contract
Revises: 0030_ai_settings_hierarchy
Create Date: 2026-04-13
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0031_change_proposal_contract"
down_revision = "0030_ai_settings_hierarchy"
branch_labels = None
depends_on = None

_TABLE_NAME = "agent_changes"


def _existing_columns(inspector) -> set[str]:
    return {column["name"] for column in inspector.get_columns(_TABLE_NAME)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE_NAME):
        return

    existing_columns = _existing_columns(inspector)

    if "proposal_risk_level" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("proposal_risk_level", sa.String(length=16), nullable=True))
    if "proposal_auto_apply" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("proposal_auto_apply", sa.Boolean(), nullable=True))
    if "proposal_application_safe" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("proposal_application_safe", sa.Boolean(), nullable=True))
    if "proposal_metadata" not in existing_columns:
        op.add_column(
            _TABLE_NAME,
            sa.Column("proposal_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        )
    if "shadow_test_result" not in existing_columns:
        op.add_column(
            _TABLE_NAME,
            sa.Column("shadow_test_result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE_NAME):
        return

    existing_columns = _existing_columns(inspector)

    for column_name in (
        "shadow_test_result",
        "proposal_metadata",
        "proposal_application_safe",
        "proposal_auto_apply",
        "proposal_risk_level",
    ):
        if column_name in existing_columns:
            op.drop_column(_TABLE_NAME, column_name)
