"""Make agent_changes.project_id nullable for platform-level audit events.

Platform-level events (invite-code redemption, channel credential updates,
admin user creation) don't belong to any project.  Allowing project_id=NULL
lets these events share the agent_changes audit table without requiring a
separate platform_audit_events table (Option 1 from issue #40).

Revision ID: 0006
Revises: 0005
Create Date: 2026-03-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "agent_changes",
        "project_id",
        existing_type=sa.String(64),
        nullable=True,
    )


def downgrade() -> None:
    # Rows with project_id=NULL will violate NOT NULL; drop them first.
    op.execute("DELETE FROM agent_changes WHERE project_id IS NULL")
    op.alter_column(
        "agent_changes",
        "project_id",
        existing_type=sa.String(64),
        nullable=False,
    )
