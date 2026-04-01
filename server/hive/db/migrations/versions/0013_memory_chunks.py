"""Add memory_chunks table for pgvector hybrid memory search."""

from alembic import op
import sqlalchemy as sa


revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(
        """
        CREATE TABLE memory_chunks (
            id BIGSERIAL PRIMARY KEY,
            project_id VARCHAR(64) NOT NULL,
            agent_id VARCHAR(128) NOT NULL,
            source_file TEXT NOT NULL,
            chunk_text TEXT NOT NULL,
            chunk_index BIGINT NOT NULL,
            content_hash VARCHAR(64) NOT NULL,
            embedding vector(1536) NOT NULL,
            tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple', chunk_text)) STORED,
            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT now(),
            updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT now(),
            CONSTRAINT uq_memory_chunks_agent_source_idx UNIQUE (agent_id, source_file, chunk_index)
        )
        """
    )
    op.create_index(
        "idx_memory_chunks_project_agent",
        "memory_chunks",
        ["project_id", "agent_id"],
        unique=False,
    )
    op.execute(
        """
        CREATE INDEX idx_memory_chunks_embedding
        ON memory_chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)
        """
    )
    op.execute(
        """
        CREATE INDEX idx_memory_chunks_tsv
        ON memory_chunks USING gin (tsv)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_memory_chunks_tsv")
    op.execute("DROP INDEX IF EXISTS idx_memory_chunks_embedding")
    op.drop_index("idx_memory_chunks_project_agent", table_name="memory_chunks")
    op.drop_table("memory_chunks")
