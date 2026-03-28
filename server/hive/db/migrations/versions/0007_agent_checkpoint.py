"""Add agent_checkpoints table for crash-recovery state.

Stores the last N conversation turns and a MEMORY.md snapshot per agent.
On cold start, LocalAgentPool restores this state so agents survive process
restarts without losing the current session context.

Revision ID: 0007
Revises: 0006
Create Date: 2026-04-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0007"
down_revision: str = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_checkpoints",
        sa.Column("agent_id", sa.String(128), primary_key=True),
        sa.Column("conversation_jsonb", JSONB, nullable=False, server_default="[]"),
        sa.Column("memory_md_snapshot", sa.Text, nullable=True),
        sa.Column("saved_at", sa.DateTime, server_default=sa.func.now(), onupdate=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("agent_checkpoints")
