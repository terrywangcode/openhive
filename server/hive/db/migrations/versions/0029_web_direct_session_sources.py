"""Migrate legacy web transcript sources to explicit direct-chat values.

Revision ID: 0029_web_direct_sources
Revises: 0028_capability_bundles
Create Date: 2026-04-11
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0029_web_direct_sources"
down_revision = "0028_capability_bundles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("conversation_sessions"):
        return

    op.execute(
        sa.text(
            """
            UPDATE conversation_sessions
            SET source = 'web_direct'
            WHERE source = 'web'
            """
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("conversation_sessions"):
        return

    op.execute(
        sa.text(
            """
            UPDATE conversation_sessions
            SET source = 'web'
            WHERE source = 'web_direct'
            """
        )
    )
