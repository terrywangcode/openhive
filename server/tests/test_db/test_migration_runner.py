"""Tests for startup migration runner."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import MagicMock, patch

from alembic.config import Config
from alembic.script import ScriptDirectory

from hive.db.migration_runner import (
    _repair_legacy_revision_aliases,
    _resolve_legacy_revision_target,
    build_alembic_config,
    get_repo_migration_heads,
    repair_legacy_revision_aliases_for_sync_connection,
    run_pending_migrations,
)


def test_build_alembic_config_uses_repo_ini_and_script_location() -> None:
    config = build_alembic_config("postgresql+asyncpg://hive:hive@localhost:5432/hive")

    ini_path = Path(config.config_file_name or "")
    assert ini_path.name == "alembic.ini"
    assert ini_path.parent.name == "server"
    assert config.get_main_option("script_location").endswith("hive/db/migrations")
    assert config.get_main_option("sqlalchemy.url") == "postgresql+asyncpg://hive:hive@localhost:5432/hive"


def test_get_repo_migration_heads_returns_current_repo_heads() -> None:
    heads = get_repo_migration_heads()

    assert heads


def test_run_pending_migrations_uses_repo_alembic_config() -> None:
    database_url = "postgresql+asyncpg://hive:hive@localhost:5432/hive"

    with (
        patch("hive.db.migration_runner.Config") as mock_config_cls,
        patch("hive.db.migration_runner.asyncio.run") as mock_asyncio_run,
        patch("hive.db.migration_runner.command.upgrade") as mock_upgrade,
    ):
        config = MagicMock()
        mock_config_cls.return_value = config

        run_pending_migrations(database_url)

    ini_path = Path(mock_config_cls.call_args.args[0])
    assert ini_path.name == "alembic.ini"
    assert ini_path.parent.name == "server"
    config.set_main_option.assert_any_call("sqlalchemy.url", database_url)
    script_location = Path(
        next(
            value
            for key, value in (call.args for call in config.set_main_option.call_args_list)
            if key == "script_location"
        )
    )
    assert script_location.name == "migrations"
    assert script_location.parent.name == "db"
    assert mock_asyncio_run.call_count == 1
    repair_coro = mock_asyncio_run.call_args.args[0]
    assert asyncio.iscoroutine(repair_coro)
    repair_coro.close()
    mock_upgrade.assert_called_once_with(config, "head")


def test_run_pending_migrations_allows_custom_ini_path(tmp_path: Path) -> None:
    custom_ini = tmp_path / "custom.ini"
    custom_ini.write_text("[alembic]\n", encoding="utf-8")

    with (
        patch("hive.db.migration_runner.Config") as mock_config_cls,
        patch("hive.db.migration_runner.asyncio.run") as mock_asyncio_run,
        patch("hive.db.migration_runner.command.upgrade"),
    ):
        config = MagicMock()
        mock_config_cls.return_value = config

        run_pending_migrations("sqlite+aiosqlite:///tmp/test.db", alembic_ini_path=custom_ini)

    assert mock_config_cls.call_args.args[0] == str(custom_ini)
    config.set_main_option.assert_any_call(
        "sqlalchemy.url",
        "sqlite+aiosqlite:///tmp/test.db",
    )
    repair_coro = mock_asyncio_run.call_args.args[0]
    assert asyncio.iscoroutine(repair_coro)
    repair_coro.close()


def test_repo_migrations_form_a_resolvable_revision_chain() -> None:
    server_dir = Path(__file__).resolve().parents[2]
    config = Config(str(server_dir / "alembic.ini"))
    config.set_main_option(
        "script_location",
        str(server_dir / "hive" / "db" / "migrations"),
    )

    script_directory = ScriptDirectory.from_config(config)
    head_revision = script_directory.get_current_head()
    head = script_directory.get_revision(head_revision)

    assert head is not None


def test_repo_migration_revision_ids_fit_postgres_alembic_version_column() -> None:
    server_dir = Path(__file__).resolve().parents[2]
    config = Config(str(server_dir / "alembic.ini"))
    config.set_main_option(
        "script_location",
        str(server_dir / "hive" / "db" / "migrations"),
    )

    script_directory = ScriptDirectory.from_config(config)
    too_long = [
        revision.revision
        for revision in script_directory.walk_revisions()
        if revision.revision is not None and len(revision.revision) > 32
    ]

    assert too_long == []


def test_resolve_legacy_revision_target_uses_canonical_revision_when_schema_matches() -> None:
    sync_connection = object()
    inspector = MagicMock()
    inspector.has_table.return_value = True
    inspector.get_columns.return_value = [
        {"name": "review_count"},
        {"name": "last_reviewed_at"},
        {"name": "expires_at"},
        {"name": "expired_at"},
    ]
    inspector.get_indexes.return_value = [{"name": "idx_post_run_review_candidates_status_expires"}]

    with patch("hive.db.migration_runner.sa.inspect", return_value=inspector):
        target = _resolve_legacy_revision_target(sync_connection, "0038_post_run_review_candidate_lifecycle")

    assert target == "0038_post_run_review_lifecycle"


def test_resolve_legacy_revision_target_falls_back_when_schema_is_incomplete() -> None:
    sync_connection = object()
    inspector = MagicMock()
    inspector.has_table.return_value = True
    inspector.get_columns.return_value = [{"name": "review_count"}]
    inspector.get_indexes.return_value = []

    with patch("hive.db.migration_runner.sa.inspect", return_value=inspector):
        target = _resolve_legacy_revision_target(sync_connection, "0038_post_run_review_candidate_lifecycle")

    assert target == "0037_post_run_review_candidates"


def test_resolve_platform_extension_rights_legacy_revision_uses_canonical_when_schema_matches() -> None:
    sync_connection = object()
    inspector = MagicMock()
    inspector.has_table.return_value = True
    inspector.get_columns.return_value = [
        {"name": "can_assign"},
        {"name": "can_edit_local_copy"},
        {"name": "can_pin_version"},
        {"name": "can_upgrade_version"},
        {"name": "can_override_source"},
        {"name": "can_promote_shared"},
    ]
    inspector.get_indexes.return_value = []

    with patch("hive.db.migration_runner.sa.inspect", return_value=inspector):
        target = _resolve_legacy_revision_target(
            sync_connection,
            "0042_platform_extension_entitlement_rights",
        )

    assert target == "0042_extension_entitlements"


def test_resolve_platform_extension_rights_legacy_revision_falls_back_when_schema_is_incomplete() -> None:
    sync_connection = object()
    inspector = MagicMock()
    inspector.has_table.return_value = True
    inspector.get_columns.return_value = [{"name": "can_assign"}]
    inspector.get_indexes.return_value = []

    with patch("hive.db.migration_runner.sa.inspect", return_value=inspector):
        target = _resolve_legacy_revision_target(
            sync_connection,
            "0042_platform_extension_entitlement_rights",
        )

    assert target == "0041_extension_governance"


def test_resolve_project_entity_registry_legacy_revision_uses_canonical_when_schema_matches() -> None:
    sync_connection = object()
    inspector = MagicMock()
    inspector.has_table.return_value = True
    inspector.get_columns.side_effect = [
        [
            {"name": "entity_type"},
            {"name": "entity_key"},
            {"name": "display_name"},
            {"name": "attributes"},
            {"name": "status"},
        ],
        [
            {"name": "entity_id"},
            {"name": "alias"},
            {"name": "locale"},
            {"name": "source"},
        ],
    ]
    inspector.get_indexes.side_effect = [
        [{"name": "idx_project_entities_project_type_status"}],
        [{"name": "idx_project_entity_aliases_project_alias"}],
    ]

    with patch("hive.db.migration_runner.sa.inspect", return_value=inspector):
        target = _resolve_legacy_revision_target(sync_connection, "0048_project_entity_registry")

    assert target == "0048_project_entities"


def test_resolve_project_entity_registry_legacy_revision_falls_back_when_aliases_missing() -> None:
    sync_connection = object()
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name == "project_entities"
    inspector.get_columns.return_value = [
        {"name": "entity_type"},
        {"name": "entity_key"},
        {"name": "display_name"},
        {"name": "attributes"},
        {"name": "status"},
    ]
    inspector.get_indexes.return_value = [{"name": "idx_project_entities_project_type_status"}]

    with patch("hive.db.migration_runner.sa.inspect", return_value=inspector):
        target = _resolve_legacy_revision_target(sync_connection, "0048_project_entity_registry")

    assert target == "0047_source_ingestion"


def test_resolve_operational_signal_pack_runs_legacy_revision_uses_canonical_when_schema_matches() -> None:
    sync_connection = object()
    inspector = MagicMock()
    inspector.has_table.return_value = True
    inspector.get_columns.return_value = [
        {"name": "signal_id"},
        {"name": "source_event_id"},
        {"name": "source_binding_id"},
        {"name": "pack_id"},
        {"name": "ledger_key"},
        {"name": "dedupe_key"},
        {"name": "proposal_id"},
        {"name": "change_id"},
    ]
    inspector.get_indexes.return_value = [
        {"name": "idx_operational_signal_pack_runs_project_pack_status"},
        {"name": "idx_operational_signal_pack_runs_project_signal"},
    ]

    with patch("hive.db.migration_runner.sa.inspect", return_value=inspector):
        target = _resolve_legacy_revision_target(sync_connection, "0051_operational_signal_pack_runs")

    assert target == "0051_signal_pack_runs"


def test_resolve_operational_pack_installations_legacy_revision_uses_canonical_when_schema_matches() -> None:
    sync_connection = object()
    inspector = MagicMock()
    inspector.has_table.return_value = True
    inspector.get_columns.return_value = [
        {"name": "id"},
        {"name": "project_id"},
        {"name": "pack_id"},
        {"name": "version"},
        {"name": "source"},
        {"name": "display_name"},
        {"name": "config"},
        {"name": "installed_by"},
        {"name": "installed_at"},
        {"name": "enabled"},
    ]
    inspector.get_indexes.return_value = [
        {"name": "idx_operational_pack_installations_project_enabled"},
        {"name": "idx_operational_pack_installations_project_source"},
    ]

    with patch("hive.db.migration_runner.sa.inspect", return_value=inspector):
        target = _resolve_legacy_revision_target(sync_connection, "0052_operational_pack_installations")

    assert target == "0052_op_pack_installs"


def test_resolve_operational_pack_installations_legacy_revision_falls_back_when_schema_is_incomplete() -> None:
    sync_connection = object()
    inspector = MagicMock()
    inspector.has_table.return_value = True
    inspector.get_columns.return_value = [{"name": "id"}, {"name": "project_id"}]
    inspector.get_indexes.return_value = []

    with patch("hive.db.migration_runner.sa.inspect", return_value=inspector):
        target = _resolve_legacy_revision_target(sync_connection, "0052_operational_pack_installations")

    assert target == "0051_signal_pack_runs"


def test_repair_legacy_revision_aliases_updates_alembic_version() -> None:
    execute_result = [("0038_post_run_review_candidate_lifecycle",)]
    executed_statements: list[tuple[str, dict[str, str] | None]] = []

    class _FakeSyncConnection:
        def execute(self, statement, params=None):
            compiled = str(statement)
            executed_statements.append((compiled, params))
            if "SELECT version_num FROM alembic_version" in compiled:
                return execute_result
            return None

    fake_sync_connection = _FakeSyncConnection()

    class _FakeConnection:
        async def run_sync(self, fn, *args):
            return fn(fake_sync_connection, *args)

    class _FakeBeginContext:
        async def __aenter__(self):
            return _FakeConnection()

        async def __aexit__(self, exc_type, exc, tb):
            return None

    class _FakeEngine:
        def begin(self):
            return _FakeBeginContext()

        async def dispose(self):
            return None

    with (
        patch("hive.db.migration_runner.create_async_engine", return_value=_FakeEngine()),
        patch(
            "hive.db.migration_runner._resolve_legacy_revision_target",
            return_value="0038_post_run_review_lifecycle",
        ),
    ):
        asyncio.run(
            _repair_legacy_revision_aliases("postgresql+asyncpg://hive:hive@localhost:5432/hive")
        )

    assert executed_statements[0][0] == "SELECT version_num FROM alembic_version"
    assert executed_statements[1][0] == (
        "UPDATE alembic_version SET version_num = :target_revision WHERE version_num = :current_revision"
    )
    assert executed_statements[1][1] == {
        "target_revision": "0038_post_run_review_lifecycle",
        "current_revision": "0038_post_run_review_candidate_lifecycle",
    }


def test_repair_legacy_revision_aliases_for_sync_connection_updates_alembic_version() -> None:
    executed_statements: list[tuple[str, dict[str, str] | None]] = []

    class _FakeSyncConnection:
        def execute(self, statement, params=None):
            compiled = str(statement)
            executed_statements.append((compiled, params))
            if "SELECT version_num FROM alembic_version" in compiled:
                return [("0042_platform_extension_entitlement_rights",)]
            return None

    with patch(
        "hive.db.migration_runner._resolve_legacy_revision_target",
        return_value="0042_extension_entitlements",
    ):
        repair_legacy_revision_aliases_for_sync_connection(_FakeSyncConnection())

    assert executed_statements[0][0] == "SELECT version_num FROM alembic_version"
    assert executed_statements[1][0] == (
        "UPDATE alembic_version SET version_num = :target_revision WHERE version_num = :current_revision"
    )
    assert executed_statements[1][1] == {
        "target_revision": "0042_extension_entitlements",
        "current_revision": "0042_platform_extension_entitlement_rights",
    }
