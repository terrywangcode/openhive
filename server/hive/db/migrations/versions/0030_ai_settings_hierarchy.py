"""Add platform AI settings and agent override tables.

Revision ID: 0030_ai_settings_hierarchy
Revises: 0029_web_direct_sources
Create Date: 2026-04-12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0030_ai_settings_hierarchy"
down_revision = "0029_web_direct_sources"
branch_labels = None
depends_on = None


_PLATFORM_AI_CONFIG_TABLE = "platform_ai_config"
_AGENT_AI_OVERRIDES_TABLE = "agent_ai_overrides"


def _existing_index_names(inspector, table_name: str) -> set[str]:
    return {item["name"] for item in inspector.get_indexes(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table(_PLATFORM_AI_CONFIG_TABLE):
        op.create_table(
            _PLATFORM_AI_CONFIG_TABLE,
            sa.Column("id", sa.String(length=32), primary_key=True),
            sa.Column("default_profile", sa.String(length=64), nullable=False),
            sa.Column("role_defaults", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("profiles", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("updated_by", sa.String(length=128), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True, server_default=sa.text("now()")),
            sa.Column("updated_at", sa.DateTime(), nullable=True, server_default=sa.text("now()")),
        )

    if not inspector.has_table(_AGENT_AI_OVERRIDES_TABLE):
        op.create_table(
            _AGENT_AI_OVERRIDES_TABLE,
            sa.Column("agent_id", sa.String(length=128), sa.ForeignKey("agents.id"), primary_key=True),
            sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("profile", sa.String(length=64), nullable=False),
            sa.Column("updated_by", sa.String(length=128), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True, server_default=sa.text("now()")),
            sa.Column("updated_at", sa.DateTime(), nullable=True, server_default=sa.text("now()")),
        )

    inspector = sa.inspect(bind)
    existing_indexes = _existing_index_names(inspector, _AGENT_AI_OVERRIDES_TABLE)
    if "idx_agent_ai_overrides_project" not in existing_indexes:
        op.create_index(
            "idx_agent_ai_overrides_project",
            _AGENT_AI_OVERRIDES_TABLE,
            ["project_id", "updated_at"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table(_AGENT_AI_OVERRIDES_TABLE):
        existing_indexes = _existing_index_names(inspector, _AGENT_AI_OVERRIDES_TABLE)
        if "idx_agent_ai_overrides_project" in existing_indexes:
            op.drop_index("idx_agent_ai_overrides_project", table_name=_AGENT_AI_OVERRIDES_TABLE)
        op.drop_table(_AGENT_AI_OVERRIDES_TABLE)

    if inspector.has_table(_PLATFORM_AI_CONFIG_TABLE):
        op.drop_table(_PLATFORM_AI_CONFIG_TABLE)
