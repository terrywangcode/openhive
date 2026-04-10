"""Add governed recipe fields to dev_tasks.

Revision ID: 0026_dev_task_recipes
Revises: 0025_auth_user_activation
Create Date: 2026-04-10
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.engine.reflection import Inspector

revision = "0026_dev_task_recipes"
down_revision = "0025_auth_user_activation"
branch_labels = None
depends_on = None


def _has_column(inspector: Inspector, *, table_name: str, column_name: str) -> bool:
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("dev_tasks"):
        return

    if not _has_column(inspector, table_name="dev_tasks", column_name="recipe_id"):
        op.add_column("dev_tasks", sa.Column("recipe_id", sa.String(length=120), nullable=True))
        inspector = sa.inspect(bind)

    if not _has_column(inspector, table_name="dev_tasks", column_name="execution_profile_id"):
        op.add_column(
            "dev_tasks",
            sa.Column("execution_profile_id", sa.String(length=120), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("dev_tasks"):
        return

    if _has_column(inspector, table_name="dev_tasks", column_name="execution_profile_id"):
        op.drop_column("dev_tasks", "execution_profile_id")
        inspector = sa.inspect(bind)
    if _has_column(inspector, table_name="dev_tasks", column_name="recipe_id"):
        op.drop_column("dev_tasks", "recipe_id")
