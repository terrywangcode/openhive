"""Tests for the post_run_review_candidates Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0037_post_run_review_candidates")


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def test_upgrade_creates_post_run_review_candidates_table_and_indexes() -> None:
    inspector = _build_inspector(tables=set(), indexes={"post_run_review_candidates": set()})

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", side_effect=[inspector, inspector]),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_create_table.assert_called_once()
    created_indexes = [
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    ]
    assert created_indexes == [
        (
            "idx_post_run_review_candidates_project_status_created",
            "post_run_review_candidates",
            ("project_id", "status", "created_at"),
        ),
        (
            "idx_post_run_review_candidates_run_created",
            "post_run_review_candidates",
            ("run_id", "created_at"),
        ),
        ("idx_post_run_review_candidates_trace", "post_run_review_candidates", ("trace_id",)),
    ]


def test_upgrade_skips_existing_post_run_review_candidates_table() -> None:
    inspector = _build_inspector(
        tables={"post_run_review_candidates"},
        indexes={
            "post_run_review_candidates": {
                "idx_post_run_review_candidates_project_status_created",
                "idx_post_run_review_candidates_run_created",
                "idx_post_run_review_candidates_trace",
            }
        },
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_create_table.assert_not_called()
    mock_create_index.assert_not_called()
