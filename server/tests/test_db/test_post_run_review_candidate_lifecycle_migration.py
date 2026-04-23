"""Tests for the post_run_review_candidates lifecycle Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0038_post_run_review_candidate_lifecycle")


def _build_inspector(*, tables: set[str], columns: dict[str, set[str]], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_columns.side_effect = lambda table_name: [
        {"name": column_name} for column_name in sorted(columns.get(table_name, set()))
    ]
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def test_upgrade_adds_lifecycle_columns_and_index() -> None:
    inspector = _build_inspector(
        tables={"post_run_review_candidates"},
        columns={"post_run_review_candidates": set()},
        indexes={"post_run_review_candidates": set()},
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "add_column") as mock_add_column,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    assert [call.args[1].name for call in mock_add_column.call_args_list] == [
        "review_count",
        "last_reviewed_at",
        "expires_at",
        "expired_at",
    ]
    mock_create_index.assert_called_once_with(
        "idx_post_run_review_candidates_status_expires",
        "post_run_review_candidates",
        ["status", "expires_at"],
        unique=False,
    )


def test_upgrade_skips_existing_lifecycle_columns_and_index() -> None:
    inspector = _build_inspector(
        tables={"post_run_review_candidates"},
        columns={
            "post_run_review_candidates": {"review_count", "last_reviewed_at", "expires_at", "expired_at"}
        },
        indexes={"post_run_review_candidates": {"idx_post_run_review_candidates_status_expires"}},
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "add_column") as mock_add_column,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_add_column.assert_not_called()
    mock_create_index.assert_not_called()
