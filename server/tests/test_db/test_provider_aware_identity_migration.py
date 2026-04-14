"""Tests for the provider-aware identity Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0032_provider_aware_identity_bindings")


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


def test_upgrade_adds_provider_aware_identity_columns_and_backfills() -> None:
    inspector = _build_inspector(
        tables={"platform_authorized_users", "project_pm_bindings", "keeper_pairing_codes"},
        columns={
            "platform_authorized_users": {"username", "feishu_user_id"},
            "project_pm_bindings": {"project_id", "username", "feishu_user_id"},
            "keeper_pairing_codes": {"code", "used_by_feishu_user_id"},
        },
        indexes={
            "platform_authorized_users": {"idx_auth_users_activation_token"},
            "project_pm_bindings": {"idx_project_pm_bindings_username", "idx_project_pm_bindings_feishu"},
            "keeper_pairing_codes": {"idx_keeper_pairing_project_created", "idx_keeper_pairing_username_created"},
        },
        uniques={
            "platform_authorized_users": {"uq_auth_users_username"},
            "project_pm_bindings": set(),
            "keeper_pairing_codes": set(),
        },
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "add_column") as mock_add_column,
        patch.object(migration.op, "create_index") as mock_create_index,
        patch.object(migration.op, "create_unique_constraint") as mock_create_unique,
        patch.object(migration.op, "execute") as mock_execute,
    ):
        migration.upgrade()

    added = [(call.args[0], call.args[1].name) for call in mock_add_column.call_args_list]
    assert added == [
        ("platform_authorized_users", "external_identity_provider"),
        ("platform_authorized_users", "external_user_id"),
        ("project_pm_bindings", "provider"),
        ("project_pm_bindings", "external_user_id"),
        ("keeper_pairing_codes", "used_by_provider"),
        ("keeper_pairing_codes", "used_by_external_user_id"),
    ]
    mock_create_unique.assert_called_once_with(
        "uq_auth_users_external_identity",
        "platform_authorized_users",
        ["external_identity_provider", "external_user_id"],
    )
    created_indexes = [call.args[0] for call in mock_create_index.call_args_list]
    assert created_indexes == [
        "idx_project_pm_bindings_identity",
        "idx_keeper_pairing_used_identity",
    ]
    assert mock_execute.call_count == 3


def test_upgrade_skips_existing_identity_artifacts() -> None:
    inspector = _build_inspector(
        tables={"platform_authorized_users", "project_pm_bindings", "keeper_pairing_codes"},
        columns={
            "platform_authorized_users": {
                "username",
                "feishu_user_id",
                "external_identity_provider",
                "external_user_id",
            },
            "project_pm_bindings": {"project_id", "username", "feishu_user_id", "provider", "external_user_id"},
            "keeper_pairing_codes": {
                "code",
                "used_by_feishu_user_id",
                "used_by_provider",
                "used_by_external_user_id",
            },
        },
        indexes={
            "project_pm_bindings": {"idx_project_pm_bindings_identity"},
            "keeper_pairing_codes": {"idx_keeper_pairing_used_identity"},
        },
        uniques={
            "platform_authorized_users": {"uq_auth_users_external_identity"},
            "project_pm_bindings": set(),
            "keeper_pairing_codes": set(),
        },
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "add_column") as mock_add_column,
        patch.object(migration.op, "create_index") as mock_create_index,
        patch.object(migration.op, "create_unique_constraint") as mock_create_unique,
        patch.object(migration.op, "execute") as mock_execute,
    ):
        migration.upgrade()

    mock_add_column.assert_not_called()
    mock_create_index.assert_not_called()
    mock_create_unique.assert_not_called()
    assert mock_execute.call_count == 3
