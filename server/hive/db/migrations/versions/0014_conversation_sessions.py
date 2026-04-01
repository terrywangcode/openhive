"""Add conversation_sessions and conversation_messages tables.

Revision ID: 0014_conversation_sessions
Revises: 0013
Create Date: 2026-04-01
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "0014_conversation_sessions"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "conversation_sessions",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("agent_id", sa.String(length=128), nullable=False),
        sa.Column("agent_role", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("counterparty_id", sa.String(length=128), nullable=True),
        sa.Column("counterparty_name", sa.String(length=128), nullable=True),
        sa.Column("group_id", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("message_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("last_message_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("last_trace_id", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=True, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_conversation_sessions_project_last",
        "conversation_sessions",
        ["project_id", "last_message_at"],
    )
    op.create_index(
        "idx_conversation_sessions_agent_last",
        "conversation_sessions",
        ["agent_id", "last_message_at"],
    )
    op.create_index(
        "idx_conversation_sessions_group_last",
        "conversation_sessions",
        ["group_id", "last_message_at"],
    )

    op.create_table(
        "conversation_messages",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("agent_id", sa.String(length=128), nullable=False),
        sa.Column("trace_id", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("sender_id", sa.String(length=128), nullable=True),
        sa.Column("sender_name", sa.String(length=128), nullable=True),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column("content_json", JSONB, nullable=True, server_default="{}"),
        sa.Column("message_source_id", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["session_id"], ["conversation_sessions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_conversation_messages_session_created",
        "conversation_messages",
        ["session_id", "created_at"],
    )
    op.create_index(
        "idx_conversation_messages_project_created",
        "conversation_messages",
        ["project_id", "created_at"],
    )
    op.create_index(
        "idx_conversation_messages_trace",
        "conversation_messages",
        ["trace_id"],
    )


def downgrade() -> None:
    op.drop_index("idx_conversation_messages_trace", table_name="conversation_messages")
    op.drop_index("idx_conversation_messages_project_created", table_name="conversation_messages")
    op.drop_index("idx_conversation_messages_session_created", table_name="conversation_messages")
    op.drop_table("conversation_messages")

    op.drop_index("idx_conversation_sessions_group_last", table_name="conversation_sessions")
    op.drop_index("idx_conversation_sessions_agent_last", table_name="conversation_sessions")
    op.drop_index("idx_conversation_sessions_project_last", table_name="conversation_sessions")
    op.drop_table("conversation_sessions")
