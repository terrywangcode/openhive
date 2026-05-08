"""Add sandbox run attempts.

Revision ID: 0056_sandbox_run_attempts
Revises: 0055_dev_task_checkpoints
Create Date: 2026-05-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector

revision = "0056_sandbox_run_attempts"
down_revision = "0055_dev_task_checkpoints"
branch_labels = None
depends_on = None


def _has_index(inspector: Inspector, *, table_name: str, index_name: str) -> bool:
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def _has_unique_constraint(inspector: Inspector, *, table_name: str, constraint_name: str) -> bool:
    return any(
        constraint["name"] == constraint_name
        for constraint in inspector.get_unique_constraints(table_name)
    )


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("sandbox_run_attempts"):
        op.create_table(
            "sandbox_run_attempts",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("task_id", sa.String(length=64), sa.ForeignKey("dev_tasks.id"), nullable=False),
            sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("attempt_no", sa.BigInteger(), nullable=False),
            sa.Column("backend", sa.String(length=32), nullable=False),
            sa.Column("backend_run_id", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
            sa.Column("execution_class", sa.String(length=32), nullable=False, server_default="sandbox_local"),
            sa.Column("workspace_path", sa.Text(), nullable=True),
            sa.Column("scratch_path", sa.Text(), nullable=True),
            sa.Column("artifact_root", sa.Text(), nullable=True),
            sa.Column("log_root", sa.Text(), nullable=True),
            sa.Column("pid", sa.BigInteger(), nullable=True),
            sa.Column(
                "command_argv",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'[]'::jsonb"),
            ),
            sa.Column("result_path", sa.Text(), nullable=True),
            sa.Column("pid_path", sa.Text(), nullable=True),
            sa.Column("cancel_path", sa.Text(), nullable=True),
            sa.Column("last_heartbeat", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
        )
        inspector = sa.inspect(bind)

    if not _has_unique_constraint(
        inspector,
        table_name="sandbox_run_attempts",
        constraint_name="uq_sandbox_run_attempts_task_attempt",
    ):
        op.create_unique_constraint(
            "uq_sandbox_run_attempts_task_attempt",
            "sandbox_run_attempts",
            ["task_id", "attempt_no"],
        )
        inspector = sa.inspect(bind)

    for index_name, columns in (
        ("idx_sandbox_run_attempts_task_attempt", ["task_id", "attempt_no"]),
        ("idx_sandbox_run_attempts_project_status", ["project_id", "status"]),
        ("idx_sandbox_run_attempts_backend_run", ["backend", "backend_run_id"]),
    ):
        if not _has_index(inspector, table_name="sandbox_run_attempts", index_name=index_name):
            op.create_index(index_name, "sandbox_run_attempts", columns)

    if inspector.has_table("sandbox_runs"):
        op.execute(
            sa.text(
                """
                INSERT INTO sandbox_run_attempts (
                    task_id,
                    project_id,
                    attempt_no,
                    backend,
                    backend_run_id,
                    status,
                    execution_class,
                    workspace_path,
                    scratch_path,
                    artifact_root,
                    log_root,
                    pid,
                    command_argv,
                    result_path,
                    pid_path,
                    cancel_path,
                    last_heartbeat,
                    created_at,
                    started_at,
                    finished_at
                )
                SELECT
                    task_id,
                    project_id,
                    1,
                    backend,
                    backend_run_id,
                    status,
                    execution_class,
                    workspace_path,
                    scratch_path,
                    artifact_root,
                    log_root,
                    pid,
                    command_argv,
                    result_path,
                    pid_path,
                    cancel_path,
                    last_heartbeat,
                    created_at,
                    started_at,
                    finished_at
                FROM sandbox_runs
                ON CONFLICT ON CONSTRAINT uq_sandbox_run_attempts_task_attempt DO NOTHING
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("sandbox_run_attempts"):
        return
    for index_name in (
        "idx_sandbox_run_attempts_backend_run",
        "idx_sandbox_run_attempts_project_status",
        "idx_sandbox_run_attempts_task_attempt",
    ):
        if _has_index(inspector, table_name="sandbox_run_attempts", index_name=index_name):
            op.drop_index(index_name, table_name="sandbox_run_attempts")
    op.drop_table("sandbox_run_attempts")
