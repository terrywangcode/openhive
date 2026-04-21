"""Initial schema — all Hive platform tables.

Revision ID: 0001
Revises:
Create Date: 2026-03-22

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # projects
    op.create_table(
        "projects",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("pm_feishu_user_id", sa.String(128), nullable=True),
        sa.Column("config_path", sa.Text, nullable=False),
        sa.Column("created_at", sa.TIMESTAMP, server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP, server_default=sa.func.now()),
    )

    # agents
    op.create_table(
        "agents",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("project_id", sa.String(64), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("group_id", sa.String(128), nullable=True),
        sa.Column("config_path", sa.Text, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.TIMESTAMP, server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP, server_default=sa.func.now()),
    )
    op.create_index("idx_agents_project", "agents", ["project_id"])
    op.create_index("idx_agents_group", "agents", ["group_id"])

    # groups
    op.create_table(
        "groups",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("project_id", sa.String(64), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("name", sa.String(128), nullable=True),
        sa.Column("group_type", sa.String(20), nullable=False, server_default="internal"),
        sa.Column("im_platform", sa.String(20), nullable=False, server_default="feishu"),
        sa.Column("config_path", sa.Text, nullable=False),
        sa.Column("created_at", sa.TIMESTAMP, server_default=sa.func.now()),
    )
    op.create_index("idx_groups_project", "groups", ["project_id"])

    # scout_tasks
    op.create_table(
        "scout_tasks",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("project_id", sa.String(64), nullable=False),
        sa.Column("group_id", sa.String(128), nullable=False),
        sa.Column("agent_id", sa.String(128), nullable=False),
        sa.Column("message_id", sa.String(128), nullable=False, unique=True),
        sa.Column("raw_message", sa.Text, nullable=False),
        sa.Column("sender_id", sa.String(128), nullable=True),
        sa.Column("sender_name", sa.String(128), nullable=True),
        sa.Column("state", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("result", postgresql.JSONB, server_default="{}"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("created_at", sa.TIMESTAMP, server_default=sa.func.now()),
        sa.Column("completed_at", sa.TIMESTAMP, nullable=True),
    )
    op.create_index("idx_scout_tasks_state", "scout_tasks", ["state"])
    op.create_index("idx_scout_tasks_project", "scout_tasks", ["project_id", "state"])
    op.create_index("idx_scout_tasks_group", "scout_tasks", ["group_id", "created_at"])

    # feedback_queue (legacy storage name retained for compatibility)
    op.create_table(
        "feedback_queue",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("project_id", sa.String(64), nullable=False),
        sa.Column("group_id", sa.String(128), nullable=False),
        sa.Column("agent_id", sa.String(128), nullable=True),
        sa.Column("sender_id", sa.String(128), nullable=True),
        sa.Column("sender_name", sa.String(128), nullable=True),
        sa.Column("raw_content", sa.Text, nullable=False),
        sa.Column("feedback_type", sa.String(32), nullable=True),
        sa.Column("severity", sa.String(16), nullable=True),
        sa.Column("metadata", postgresql.JSONB, server_default="{}"),
        sa.Column("processed", sa.Boolean, server_default="false"),
        sa.Column("processed_at", sa.TIMESTAMP, nullable=True),
        sa.Column("created_at", sa.TIMESTAMP, server_default=sa.func.now()),
    )
    op.create_index(
        "idx_feedback_project_processed", "feedback_queue", ["project_id", "processed"]
    )

    # agent_changes
    op.create_table(
        "agent_changes",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("project_id", sa.String(64), nullable=False),
        sa.Column("agent_id", sa.String(128), nullable=False),
        sa.Column("change_type", sa.String(32), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("diff_content", sa.Text, nullable=True),
        sa.Column("git_commit_hash", sa.String(64), nullable=True),
        sa.Column("triggered_by", sa.String(32), nullable=True),
        sa.Column("approved_by", sa.String(128), nullable=True),
        sa.Column("status", sa.String(20), server_default="applied"),
        sa.Column("created_at", sa.TIMESTAMP, server_default=sa.func.now()),
    )
    op.create_index(
        "idx_agent_changes_project", "agent_changes", ["project_id", "created_at"]
    )

    # agent_metrics
    op.create_table(
        "agent_metrics",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("agent_id", sa.String(128), nullable=False),
        sa.Column("metric_type", sa.String(32), nullable=False),
        sa.Column("value", postgresql.JSONB, server_default="{}"),
        sa.Column("created_at", sa.TIMESTAMP, server_default=sa.func.now()),
    )
    op.create_index(
        "idx_agent_metrics_agent", "agent_metrics", ["agent_id", "created_at"]
    )

    # platform_authorized_users
    op.create_table(
        "platform_authorized_users",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("feishu_user_id", sa.String(128), nullable=False, unique=True),
        sa.Column("name", sa.String(128), nullable=True),
        sa.Column("role", sa.String(20), nullable=False, server_default="pm"),
        sa.Column("invited_by", sa.String(128), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP, server_default=sa.func.now()),
    )

    # invite_codes
    op.create_table(
        "invite_codes",
        sa.Column("code", sa.String(32), primary_key=True),
        sa.Column("created_by", sa.String(128), nullable=False),
        sa.Column("used_by", sa.String(128), nullable=True),
        sa.Column("used_at", sa.TIMESTAMP, nullable=True),
        sa.Column("expires_at", sa.TIMESTAMP, nullable=False),
        sa.Column("created_at", sa.TIMESTAMP, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("invite_codes")
    op.drop_table("platform_authorized_users")
    op.drop_index("idx_agent_metrics_agent", table_name="agent_metrics")
    op.drop_table("agent_metrics")
    op.drop_index("idx_agent_changes_project", table_name="agent_changes")
    op.drop_table("agent_changes")
    op.drop_index("idx_feedback_project_processed", table_name="feedback_queue")
    op.drop_table("feedback_queue")
    op.drop_index("idx_scout_tasks_group", table_name="scout_tasks")
    op.drop_index("idx_scout_tasks_project", table_name="scout_tasks")
    op.drop_index("idx_scout_tasks_state", table_name="scout_tasks")
    op.drop_table("scout_tasks")
    op.drop_index("idx_groups_project", table_name="groups")
    op.drop_table("groups")
    op.drop_index("idx_agents_group", table_name="agents")
    op.drop_index("idx_agents_project", table_name="agents")
    op.drop_table("agents")
    op.drop_table("projects")
