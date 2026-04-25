"""Add lifecycle metadata to post_run_review_candidates."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

# Keep revision ids within Postgres alembic_version limits.
revision = "0038_post_run_review_lifecycle"
down_revision = "0037_post_run_review_candidates"
branch_labels = None
depends_on = None

_TABLE_NAME = "post_run_review_candidates"
_INDEX_NAME = "idx_post_run_review_candidates_status_expires"
_NEW_COLUMNS: tuple[str, ...] = ("review_count", "last_reviewed_at", "expires_at", "expired_at")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE_NAME):
        return

    existing_columns = {column["name"] for column in inspector.get_columns(_TABLE_NAME)}
    if "review_count" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("review_count", sa.BigInteger(), nullable=False, server_default="0"))
    if "last_reviewed_at" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("last_reviewed_at", sa.DateTime(), nullable=True))
    if "expires_at" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("expires_at", sa.DateTime(), nullable=True))
    if "expired_at" not in existing_columns:
        op.add_column(_TABLE_NAME, sa.Column("expired_at", sa.DateTime(), nullable=True))

    existing_indexes = {item["name"] for item in inspector.get_indexes(_TABLE_NAME)}
    if _INDEX_NAME not in existing_indexes:
        op.create_index(_INDEX_NAME, _TABLE_NAME, ["status", "expires_at"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE_NAME):
        return
    existing_indexes = {item["name"] for item in inspector.get_indexes(_TABLE_NAME)}
    if _INDEX_NAME in existing_indexes:
        op.drop_index(_INDEX_NAME, table_name=_TABLE_NAME)

    existing_columns = {column["name"] for column in inspector.get_columns(_TABLE_NAME)}
    for name in reversed(_NEW_COLUMNS):
        if name in existing_columns:
            op.drop_column(_TABLE_NAME, name)
