"""Add session_scratch_summary to agent_checkpoints.

Revision ID: 0018
Revises: 0017_dev_tasks
Create Date: 2026-04-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str = "0017_dev_tasks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("agent_checkpoints", sa.Column("session_scratch_summary", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_checkpoints", "session_scratch_summary")
