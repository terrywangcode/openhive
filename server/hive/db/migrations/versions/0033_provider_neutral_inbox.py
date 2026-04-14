"""Add provider-neutral message inbox identity fields.

Revision ID: 0033_provider_neutral_inbox
Revises: 0032_provider_identity_bindings
Create Date: 2026-04-14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0033_provider_neutral_inbox"
down_revision = "0032_provider_identity_bindings"
branch_labels = None
depends_on = None

_TABLE_NAME = "message_inbox"


def _existing_columns(inspector) -> set[str]:
    return {column["name"] for column in inspector.get_columns(_TABLE_NAME)}


def _existing_uniques(inspector) -> set[str]:
    return {constraint["name"] for constraint in inspector.get_unique_constraints(_TABLE_NAME)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE_NAME):
        return

    existing_columns = _existing_columns(inspector)
    if "provider" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("provider", sa.String(length=64), nullable=True))
    if "source" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("source", sa.String(length=64), nullable=True))
    if "message_source_id" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("message_source_id", sa.String(length=160), nullable=True))

    op.execute(
        sa.text(
            """
            UPDATE message_inbox
            SET provider = COALESCE(provider, 'feishu'),
                source = COALESCE(source, CASE WHEN is_private THEN 'feishu_private' ELSE 'feishu_group' END),
                message_source_id = COALESCE(message_source_id, feishu_message_id)
            """
        )
    )

    with op.batch_alter_table(_TABLE_NAME) as batch_op:
        batch_op.alter_column("provider", existing_type=sa.String(length=64), nullable=False)
        batch_op.alter_column("message_source_id", existing_type=sa.String(length=160), nullable=False)
        if "feishu_message_id" in existing_columns:
            batch_op.alter_column("feishu_message_id", existing_type=sa.String(length=128), nullable=True)

    existing_uniques = _existing_uniques(inspector)
    if "uq_inbox_feishu_message_id" in existing_uniques:
        op.drop_constraint("uq_inbox_feishu_message_id", _TABLE_NAME, type_="unique")
    if "uq_inbox_provider_message_source" not in existing_uniques:
        op.create_unique_constraint(
            "uq_inbox_provider_message_source",
            _TABLE_NAME,
            ["provider", "message_source_id"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE_NAME):
        return

    existing_columns = _existing_columns(inspector)
    existing_uniques = _existing_uniques(inspector)

    if "uq_inbox_provider_message_source" in existing_uniques:
        op.drop_constraint("uq_inbox_provider_message_source", _TABLE_NAME, type_="unique")
    if "uq_inbox_feishu_message_id" not in existing_uniques and "feishu_message_id" in existing_columns:
        op.create_unique_constraint("uq_inbox_feishu_message_id", _TABLE_NAME, ["feishu_message_id"])

    with op.batch_alter_table(_TABLE_NAME) as batch_op:
        if "feishu_message_id" in existing_columns:
            batch_op.alter_column("feishu_message_id", existing_type=sa.String(length=128), nullable=False)

    if "message_source_id" in existing_columns:
        op.drop_column(_TABLE_NAME, "message_source_id")
    if "source" in existing_columns:
        op.drop_column(_TABLE_NAME, "source")
    if "provider" in existing_columns:
        op.drop_column(_TABLE_NAME, "provider")
