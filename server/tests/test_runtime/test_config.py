from __future__ import annotations

from pathlib import Path

from hive import runtime_workspace
from hive.config import HiveSettings


def test_hive_settings_maps_relative_sqlite_database_into_runtime_workspace(
    monkeypatch,
    tmp_path: Path,
) -> None:
    repo_root = tmp_path / "repo"
    (repo_root / "server").mkdir(parents=True)
    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    monkeypatch.setenv("HIVE_WORKSPACE", ".runtime")
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///openhive.db")
    try:
        settings = HiveSettings(_env_file=None)
        assert settings.database_url == (
            f"sqlite+aiosqlite:///{repo_root / '.runtime' / 'db' / 'openhive.db'}"
        )
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root
