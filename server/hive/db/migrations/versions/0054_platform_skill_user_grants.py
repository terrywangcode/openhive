"""Add PM user-level skill grants.

Revision ID: 0054_platform_skill_user_grants
Revises: 0053_dev_task_execution_intent
Create Date: 2026-05-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0054_platform_skill_user_grants"
down_revision = "0053_dev_task_execution_intent"
branch_labels = None
depends_on = None


def _has_index(inspector: Inspector, *, table_name: str, index_name: str) -> bool:
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("platform_skill_user_grants"):
        op.create_table(
            "platform_skill_user_grants",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("operator_user_id", sa.String(length=128), nullable=False),
            sa.Column("target_agent_role", sa.String(length=20), nullable=False),
            sa.Column("allow_any", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("allow_override", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column(
                "allowed_skills",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'[]'::jsonb"),
            ),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_by", sa.String(length=128), nullable=False, server_default=""),
            sa.UniqueConstraint(
                "operator_user_id",
                "target_agent_role",
                name="uq_platform_skill_user_grants_operator_target",
            ),
        )
        inspector = sa.inspect(bind)

    if not _has_index(
        inspector,
        table_name="platform_skill_user_grants",
        index_name="idx_platform_skill_user_grants_operator",
    ):
        op.create_index(
            "idx_platform_skill_user_grants_operator",
            "platform_skill_user_grants",
            ["operator_user_id"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("platform_skill_user_grants"):
        return
    if _has_index(
        inspector,
        table_name="platform_skill_user_grants",
        index_name="idx_platform_skill_user_grants_operator",
    ):
        op.drop_index("idx_platform_skill_user_grants_operator", table_name="platform_skill_user_grants")
    op.drop_table("platform_skill_user_grants")
