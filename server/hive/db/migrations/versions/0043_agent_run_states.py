"""Add resumable per-run agent state.

Revision ID: 0043_agent_run_states
Revises: 0042_extension_entitlements
Create Date: 2026-04-28
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0043_agent_run_states"
down_revision = "0042_extension_entitlements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("agent_run_states"):
        return

    op.create_table(
        "agent_run_states",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("trace_id", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("agent_id", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="running"),
        sa.Column(
            "state_jsonb",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
        sa.ForeignKeyConstraint(["run_id"], ["agent_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", name="uq_agent_run_states_run_id"),
    )
    op.create_index(
        "idx_agent_run_states_project_status",
        "agent_run_states",
        ["project_id", "status", "updated_at"],
    )
    op.create_index(
        "idx_agent_run_states_agent_status",
        "agent_run_states",
        ["agent_id", "status", "updated_at"],
    )
    op.create_index("idx_agent_run_states_run", "agent_run_states", ["run_id"])
    op.create_index("idx_agent_run_states_expires", "agent_run_states", ["expires_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("agent_run_states"):
        return

    op.drop_index("idx_agent_run_states_expires", table_name="agent_run_states")
    op.drop_index("idx_agent_run_states_run", table_name="agent_run_states")
    op.drop_index("idx_agent_run_states_agent_status", table_name="agent_run_states")
    op.drop_index("idx_agent_run_states_project_status", table_name="agent_run_states")
    op.drop_table("agent_run_states")
