"""Tests for startup migration runner."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from alembic.config import Config
from alembic.script import ScriptDirectory

from hive.db.migration_runner import build_alembic_config, get_repo_migration_heads, run_pending_migrations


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
    mock_upgrade.assert_called_once_with(config, "head")


def test_run_pending_migrations_allows_custom_ini_path(tmp_path: Path) -> None:
    custom_ini = tmp_path / "custom.ini"
    custom_ini.write_text("[alembic]\n", encoding="utf-8")

    with (
        patch("hive.db.migration_runner.Config") as mock_config_cls,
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
