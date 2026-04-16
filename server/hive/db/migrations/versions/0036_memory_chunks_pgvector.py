"""Repair memory_chunks pgvector schema drift.

Revision ID: 0036_memory_chunks_pgvector
Revises: 0035_provider_secret_storage
Create Date: 2026-04-16
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0036_memory_chunks_pgvector"
down_revision = "0035_provider_secret_storage"
branch_labels = None
depends_on = None

_TABLE_NAME = "memory_chunks"
_VECTOR_INDEX = "idx_memory_chunks_embedding"
_TSV_INDEX = "idx_memory_chunks_tsv"


def _existing_index_names(inspector, table_name: str) -> set[str]:
    return {item["name"] for item in inspector.get_indexes(table_name)}


def _column_udt_name(bind, *, table_name: str, column_name: str) -> str | None:
    row = bind.execute(
        sa.text(
            """
            SELECT udt_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = :table_name
              AND column_name = :column_name
            """
        ),
        {"table_name": table_name, "column_name": column_name},
    ).fetchone()
    if row is None or row[0] is None:
        return None
    return str(row[0]).lower()


def _generated_state(bind, *, table_name: str, column_name: str) -> str | None:
    row = bind.execute(
        sa.text(
            """
            SELECT is_generated
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = :table_name
              AND column_name = :column_name
            """
        ),
        {"table_name": table_name, "column_name": column_name},
    ).fetchone()
    if row is None or row[0] is None:
        return None
    return str(row[0]).upper()


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE_NAME):
        return

    embedding_udt = _column_udt_name(bind, table_name=_TABLE_NAME, column_name="embedding")
    if embedding_udt != "vector":
        op.execute(
            """
            ALTER TABLE public.memory_chunks
            ALTER COLUMN embedding TYPE public.vector(1536)
            USING translate(embedding::text, ' ', '')::public.vector(1536)
            """
        )

    tsv_generated = _generated_state(bind, table_name=_TABLE_NAME, column_name="tsv")
    if tsv_generated is None:
        op.execute(
            """
            ALTER TABLE public.memory_chunks
            ADD COLUMN IF NOT EXISTS tsv tsvector
            GENERATED ALWAYS AS (to_tsvector('simple', chunk_text)) STORED
            """
        )
    elif tsv_generated != "ALWAYS":
        op.execute(f"DROP INDEX IF EXISTS {_TSV_INDEX}")
        op.execute("ALTER TABLE public.memory_chunks DROP COLUMN tsv")
        op.execute(
            """
            ALTER TABLE public.memory_chunks
            ADD COLUMN tsv tsvector
            GENERATED ALWAYS AS (to_tsvector('simple', chunk_text)) STORED
            """
        )

    inspector = sa.inspect(bind)
    index_names = _existing_index_names(inspector, _TABLE_NAME)
    if _VECTOR_INDEX not in index_names:
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_memory_chunks_embedding
            ON public.memory_chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)
            """
        )
    if _TSV_INDEX not in index_names:
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_memory_chunks_tsv
            ON public.memory_chunks USING gin (tsv)
            """
        )


def downgrade() -> None:
    """No-op.

    This migration converges older drifted installs to the repo-canonical
    memory_chunks schema. Reversing it would require guessing a previously
    broken layout and can destroy data, so downgrade intentionally does
    nothing.
    """

