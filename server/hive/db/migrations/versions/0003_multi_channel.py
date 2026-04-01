"""Introduce project_channels table; refactor groups PK from chat_id to UUID.

Changes:
- Add project_channels table (N Feishu Apps per project)
- Migrate existing projects.feishu_app_id / feishu_app_secret_enc to project_channels
- Add groups.chat_id column (was groups.id)
- Change groups.id PK to UUID
- Add groups.channel_id FK → project_channels.id
- Backfill groups.channel_id from the migrated project channel
- Add UNIQUE(chat_id, channel_id) on groups
- Drop projects.feishu_app_id and projects.feishu_app_secret_enc

Revision ID: 0003
Revises: 0002
Create Date: 2026-03-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── 1. Create project_channels table (skip if already created by create_all) ──
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = inspector.get_table_names()
    project_columns = {column["name"] for column in inspector.get_columns("projects")}
    has_project_app_columns = {
        "feishu_app_id",
        "feishu_app_secret_enc",
    }.issubset(project_columns)

    if "project_channels" not in existing_tables:
        op.create_table(
            "project_channels",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("project_id", sa.String(64), sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("feishu_app_id", sa.String(128), nullable=False),
            sa.Column("feishu_app_secret_enc", sa.Text, nullable=False),
            sa.Column("label", sa.String(128), nullable=True),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        )
        op.create_unique_constraint(
            "uq_channel_project_app", "project_channels", ["project_id", "feishu_app_id"]
        )
        op.create_index("idx_channels_project", "project_channels", ["project_id"])
    else:
        # Table already exists (created by SQLAlchemy create_all) — ensure constraints exist
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("project_channels")}
        if "idx_channels_project" not in existing_indexes:
            op.create_index("idx_channels_project", "project_channels", ["project_id"])
        existing_constraints = {c["name"] for c in inspector.get_unique_constraints("project_channels")}
        if "uq_channel_project_app" not in existing_constraints:
            op.create_unique_constraint(
                "uq_channel_project_app", "project_channels", ["project_id", "feishu_app_id"]
            )

    # ── 2. Migrate existing per-project Feishu credentials ────────────────
    # Only migrate rows that don't already exist in project_channels (idempotent).
    if has_project_app_columns:
        op.execute(
            """
            INSERT INTO project_channels (id, project_id, feishu_app_id, feishu_app_secret_enc, label)
            SELECT
                gen_random_uuid()::text AS id,
                p.id AS project_id,
                p.feishu_app_id,
                p.feishu_app_secret_enc,
                'Default'
            FROM projects p
            WHERE p.feishu_app_id IS NOT NULL
              AND p.feishu_app_secret_enc IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM project_channels pc
                  WHERE pc.project_id = p.id AND pc.feishu_app_id = p.feishu_app_id
              )
            """
        )

    # ── 3. Add groups.chat_id — copy from current groups.id ───────────────
    op.add_column("groups", sa.Column("chat_id", sa.String(128), nullable=True))
    op.execute("UPDATE groups SET chat_id = id")
    op.alter_column("groups", "chat_id", nullable=False)

    # ── 4. Add groups.new_id — will become the new UUID primary key ────────
    op.add_column("groups", sa.Column("new_id", sa.String(64), nullable=True))
    # Reuse the existing chat_id value as the UUID for existing rows.
    # This keeps FK references stable for deployments where agents.group_id
    # stores the old group PK. New rows will use proper UUIDs via application code.
    op.execute("UPDATE groups SET new_id = id")
    op.alter_column("groups", "new_id", nullable=False)

    # ── 5. Add groups.channel_id FK (nullable during migration) ───────────
    op.add_column("groups", sa.Column("channel_id", sa.String(64), nullable=True))
    op.create_foreign_key(
        "fk_groups_channel",
        "groups",
        "project_channels",
        ["channel_id"],
        ["id"],
    )
    # Backfill: each group gets the channel whose project_id matches
    op.execute(
        """
        UPDATE groups g
        SET channel_id = pc.id
        FROM project_channels pc
        WHERE pc.project_id = g.project_id
        """
    )

    # ── 6. Swap the primary key: old id → chat_id, new_id → id ───────────
    # Drop the current PK constraint first
    op.drop_constraint("groups_pkey", "groups", type_="primary")

    # Rename: id → _old_id (temporary), new_id → id
    op.alter_column("groups", "id", new_column_name="_old_id")
    op.alter_column("groups", "new_id", new_column_name="id")

    # Create new PK on the renamed id column
    op.create_primary_key("groups_pkey", "groups", ["id"])

    # Drop the temporary column
    op.drop_column("groups", "_old_id")

    # ── 7. Add UNIQUE(chat_id, channel_id) ────────────────────────────────
    op.create_unique_constraint(
        "uq_group_chat_channel", "groups", ["chat_id", "channel_id"]
    )

    # ── 8. Drop deprecated columns from projects ──────────────────────────
    if "feishu_app_id" in project_columns:
        op.drop_column("projects", "feishu_app_id")
    if "feishu_app_secret_enc" in project_columns:
        op.drop_column("projects", "feishu_app_secret_enc")


def downgrade() -> None:
    # ── 8. Restore deprecated columns ──────────────────────────────────────
    op.add_column("projects", sa.Column("feishu_app_id", sa.String(128), nullable=True))
    op.add_column("projects", sa.Column("feishu_app_secret_enc", sa.Text, nullable=True))

    # Restore values from project_channels (take the first channel per project)
    op.execute(
        """
        UPDATE projects p
        SET feishu_app_id = pc.feishu_app_id,
            feishu_app_secret_enc = pc.feishu_app_secret_enc
        FROM (
            SELECT DISTINCT ON (project_id) project_id, feishu_app_id, feishu_app_secret_enc
            FROM project_channels
            ORDER BY project_id, created_at
        ) pc
        WHERE pc.project_id = p.id
        """
    )

    # ── 7. Drop unique constraint ──────────────────────────────────────────
    op.drop_constraint("uq_group_chat_channel", "groups", type_="unique")

    # ── 6. Restore old PK: id → new_id, chat_id → id ──────────────────────
    op.drop_constraint("groups_pkey", "groups", type_="primary")
    op.alter_column("groups", "id", new_column_name="new_id")
    op.alter_column("groups", "chat_id", new_column_name="id")
    op.create_primary_key("groups_pkey", "groups", ["id"])
    op.drop_column("groups", "new_id")

    # ── 5. Drop channel_id ─────────────────────────────────────────────────
    op.drop_constraint("fk_groups_channel", "groups", type_="foreignkey")
    op.drop_column("groups", "channel_id")

    # ── 3–4. Drop chat_id ──────────────────────────────────────────────────
    # (chat_id was the renamed old id, now restored above)

    # ── 1. Drop project_channels ───────────────────────────────────────────
    op.drop_index("idx_channels_project", table_name="project_channels")
    op.drop_constraint("uq_channel_project_app", "project_channels", type_="unique")
    op.drop_table("project_channels")
