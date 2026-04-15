"""Add encrypted provider secret storage metadata.

Revision ID: 0035_provider_secret_storage
Revises: 0034_llm_provider_catalog
Create Date: 2026-04-15
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0035_provider_secret_storage"
down_revision = "0034_llm_provider_catalog"
branch_labels = None
depends_on = None

_PROVIDER_TABLE = "llm_provider_catalog"


def _existing_columns(inspector, table_name: str) -> set[str]:
    return {column["name"] for column in inspector.get_columns(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_PROVIDER_TABLE):
        return

    columns = _existing_columns(inspector, _PROVIDER_TABLE)
    if "api_key_secret_enc" not in columns:
        op.add_column(_PROVIDER_TABLE, sa.Column("api_key_secret_enc", sa.Text(), nullable=True))
    if "secret_last_rotated_at" not in columns:
        op.add_column(_PROVIDER_TABLE, sa.Column("secret_last_rotated_at", sa.DateTime(), nullable=True))
    if "secret_last_rotated_by" not in columns:
        op.add_column(_PROVIDER_TABLE, sa.Column("secret_last_rotated_by", sa.String(length=128), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_PROVIDER_TABLE):
        return

    columns = _existing_columns(inspector, _PROVIDER_TABLE)
    if "secret_last_rotated_by" in columns:
        op.drop_column(_PROVIDER_TABLE, "secret_last_rotated_by")
    if "secret_last_rotated_at" in columns:
        op.drop_column(_PROVIDER_TABLE, "secret_last_rotated_at")
    if "api_key_secret_enc" in columns:
        op.drop_column(_PROVIDER_TABLE, "api_key_secret_enc")
