"""Tests for the provider-neutral inbox Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0033_provider_neutral_inbox")


def _build_inspector(
    *,
    tables: set[str],
    columns: dict[str, set[str]],
    indexes: dict[str, set[str]],
    uniques: dict[str, set[str]],
) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_columns.side_effect = lambda table_name: [
        {"name": column_name} for column_name in sorted(columns.get(table_name, set()))
    ]
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    inspector.get_unique_constraints.side_effect = lambda table_name: [
        {"name": constraint_name} for constraint_name in sorted(uniques.get(table_name, set()))
    ]
    return inspector


def test_upgrade_adds_provider_neutral_inbox_columns_and_unique_constraint() -> None:
    inspector = _build_inspector(
        tables={"message_inbox"},
        columns={"message_inbox": {"id", "feishu_message_id", "chat_id", "state"}},
        indexes={"message_inbox": {"idx_inbox_state_created", "idx_inbox_project"}},
        uniques={"message_inbox": {"uq_inbox_feishu_message_id"}},
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "add_column") as mock_add_column,
        patch.object(migration.op, "execute") as mock_execute,
        patch.object(migration.op, "drop_constraint") as mock_drop_constraint,
        patch.object(migration.op, "create_unique_constraint") as mock_create_unique,
        patch.object(migration.op, "batch_alter_table") as mock_batch_alter_table,
    ):
        batch = MagicMock()
        mock_batch_alter_table.return_value.__enter__.return_value = batch
        migration.upgrade()

    added = [(call.args[0], call.args[1].name) for call in mock_add_column.call_args_list]
    assert added == [
        ("message_inbox", "provider"),
        ("message_inbox", "source"),
        ("message_inbox", "message_source_id"),
    ]
    mock_execute.assert_called_once()
    mock_drop_constraint.assert_called_once_with(
        "uq_inbox_feishu_message_id",
        "message_inbox",
        type_="unique",
    )
    mock_create_unique.assert_called_once_with(
        "uq_inbox_provider_message_source",
        "message_inbox",
        ["provider", "message_source_id"],
    )
    assert batch.alter_column.call_count == 3


def test_upgrade_skips_existing_provider_neutral_inbox_artifacts() -> None:
    inspector = _build_inspector(
        tables={"message_inbox"},
        columns={
            "message_inbox": {
                "id",
                "feishu_message_id",
                "provider",
                "source",
                "message_source_id",
                "chat_id",
                "state",
            }
        },
        indexes={"message_inbox": {"idx_inbox_state_created", "idx_inbox_project"}},
        uniques={"message_inbox": {"uq_inbox_provider_message_source"}},
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "add_column") as mock_add_column,
        patch.object(migration.op, "execute") as mock_execute,
        patch.object(migration.op, "drop_constraint") as mock_drop_constraint,
        patch.object(migration.op, "create_unique_constraint") as mock_create_unique,
        patch.object(migration.op, "batch_alter_table") as mock_batch_alter_table,
    ):
        batch = MagicMock()
        mock_batch_alter_table.return_value.__enter__.return_value = batch
        migration.upgrade()

    mock_add_column.assert_not_called()
    mock_execute.assert_called_once()
    mock_drop_constraint.assert_not_called()
    mock_create_unique.assert_not_called()
    assert batch.alter_column.call_count == 3
