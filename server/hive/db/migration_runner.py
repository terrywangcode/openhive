"""Helpers for bringing the database schema to the current Alembic head."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config


def run_pending_migrations(database_url: str, *, alembic_ini_path: Path | None = None) -> None:
    """Upgrade the configured database to Alembic head.

    The server creates missing tables on startup, but additive schema changes for
    existing tables must still flow through Alembic. Running ``upgrade head`` at
    startup prevents code/schema drift on long-lived local databases.
    """

    server_dir = Path(__file__).resolve().parents[2]
    ini_path = alembic_ini_path or (server_dir / "alembic.ini")
    config = Config(str(ini_path))
    config.set_main_option("sqlalchemy.url", database_url)
    config.set_main_option(
        "script_location",
        str(server_dir / "hive" / "db" / "migrations"),
    )
    command.upgrade(config, "head")
