"""Add post_run_review_candidates runtime continuity storage."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0037_post_run_review_candidates"
down_revision = "0036_memory_chunks_pgvector"
branch_labels = None
depends_on = None

_TABLE_NAME = "post_run_review_candidates"
_INDEXES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("idx_post_run_review_candidates_project_status_created", ("project_id", "status", "created_at")),
    ("idx_post_run_review_candidates_run_created", ("run_id", "created_at")),
    ("idx_post_run_review_candidates_trace", ("trace_id",)),
)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table(_TABLE_NAME):
        op.create_table(
            _TABLE_NAME,
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=False),
            sa.Column("agent_id", sa.String(length=128), nullable=False),
            sa.Column("run_id", sa.String(length=64), nullable=True),
            sa.Column("trace_id", sa.String(length=32), nullable=False, server_default=""),
            sa.Column("candidate_type", sa.String(length=32), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
            sa.Column(
                "state_classification",
                sa.String(length=32),
                nullable=False,
                server_default="runtime_continuity",
            ),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("rationale", sa.Text(), nullable=True),
            sa.Column(
                "evidence_refs",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'[]'::jsonb"),
            ),
            sa.Column("target_surface", sa.String(length=128), nullable=False),
            sa.Column("confidence", sa.Numeric(precision=4, scale=3), nullable=True),
            sa.Column("source_message_count", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("source_tool_result_count", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("detail_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("detail_payload_ref", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("id"),
        )

    existing_indexes = {item["name"] for item in inspector.get_indexes(_TABLE_NAME)}
    for name, columns in _INDEXES:
        if name in existing_indexes:
            continue
        op.create_index(name, _TABLE_NAME, list(columns), unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE_NAME):
        return
    for name, _columns in reversed(_INDEXES):
        op.drop_index(name, table_name=_TABLE_NAME)
    op.drop_table(_TABLE_NAME)
