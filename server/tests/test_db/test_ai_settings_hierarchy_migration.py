"""Tests for the AI settings hierarchy Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module(
    "hive.db.migrations.versions.0030_ai_settings_hierarchy"
)


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def test_upgrade_creates_ai_settings_tables_and_index_when_missing() -> None:
    inspector = _build_inspector(tables=set(), indexes={})

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    created_tables = [call.args[0] for call in mock_create_table.call_args_list]
    assert created_tables == ["platform_ai_config", "agent_ai_overrides"]
    mock_create_index.assert_called_once_with(
        "idx_agent_ai_overrides_project",
        "agent_ai_overrides",
        ["project_id", "updated_at"],
    )


def test_upgrade_backfills_missing_index_without_recreating_tables() -> None:
    inspector = _build_inspector(
        tables={"platform_ai_config", "agent_ai_overrides"},
        indexes={"agent_ai_overrides": set()},
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_create_table.assert_not_called()
    mock_create_index.assert_called_once()
