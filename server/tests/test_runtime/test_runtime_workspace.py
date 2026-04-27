from __future__ import annotations

import subprocess
from pathlib import Path

from hive import runtime_workspace


def test_projects_root_from_workspace_root_uses_projects_suffix() -> None:
    repo_root = Path("/tmp/openhive-repo")
    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    try:
        assert (
            runtime_workspace.projects_root_from_workspace_root(Path(".runtime"))
            == repo_root / ".runtime" / "projects"
        )
        assert runtime_workspace.projects_root_from_workspace_root(Path("projects")) == repo_root / "projects"
        assert runtime_workspace.projects_root_from_workspace_root(None) == repo_root / "projects"
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_projects_root_from_workspace_root_honors_loaded_repo_env_path(monkeypatch, tmp_path: Path) -> None:
    repo_root = tmp_path / "worktree-a"
    sibling_root = tmp_path / "worktree-b"
    repo_root.mkdir(parents=True)
    sibling_root.mkdir(parents=True)
    (sibling_root / ".env").write_text("HIVE_WORKSPACE=.runtime\n", encoding="utf-8")
    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    monkeypatch.setenv(runtime_workspace._REPO_ENV_PATH_ENV, str(sibling_root / ".env"))
    try:
        assert (
            runtime_workspace.projects_root_from_workspace_root(Path(".runtime"))
            == sibling_root / ".runtime" / "projects"
        )
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_default_projects_root_honors_hive_workspace_env(monkeypatch) -> None:
    repo_root = Path("/tmp/openhive-repo")
    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    monkeypatch.setenv("HIVE_WORKSPACE", ".runtime")
    try:
        assert runtime_workspace.default_projects_root() == repo_root / ".runtime" / "projects"
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_default_projects_root_ignores_stale_loaded_repo_env_path(monkeypatch) -> None:
    repo_root = Path("/tmp/openhive-repo")
    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    monkeypatch.setenv("HIVE_WORKSPACE", ".runtime")
    monkeypatch.setenv(runtime_workspace._REPO_ENV_PATH_ENV, "/tmp/other-repo/.env")
    try:
        assert runtime_workspace.default_projects_root() == repo_root / ".runtime" / "projects"
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_default_projects_root_honors_loaded_repo_env_path_for_relative_workspace(monkeypatch, tmp_path: Path) -> None:
    repo_root = tmp_path / "worktree-a"
    sibling_root = tmp_path / "worktree-b"
    repo_root.mkdir(parents=True)
    sibling_root.mkdir(parents=True)
    (sibling_root / ".env").write_text("HIVE_WORKSPACE=.runtime\n", encoding="utf-8")
    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    monkeypatch.setenv("HIVE_WORKSPACE", ".runtime")
    monkeypatch.setenv(runtime_workspace._REPO_ENV_PATH_ENV, str(sibling_root / ".env"))
    try:
        assert runtime_workspace.default_projects_root() == sibling_root / ".runtime" / "projects"
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_default_projects_root_reads_repo_env_file_when_process_env_missing(monkeypatch, tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir(parents=True)
    (repo_root / ".env").write_text("HIVE_WORKSPACE=.runtime\n", encoding="utf-8")
    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    monkeypatch.delenv("HIVE_WORKSPACE", raising=False)
    try:
        assert runtime_workspace.default_projects_root() == repo_root / ".runtime" / "projects"
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_resolve_repo_env_path_falls_back_to_sibling_worktree(monkeypatch, tmp_path: Path) -> None:
    repo_root = tmp_path / "worktree-a"
    sibling_root = tmp_path / "worktree-b"
    repo_root.mkdir(parents=True)
    sibling_root.mkdir(parents=True)
    (sibling_root / ".env").write_text("HIVE_WORKSPACE=.runtime\n", encoding="utf-8")

    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root

    def _fake_run(command: list[str], **kwargs):
        assert command == ["git", "worktree", "list", "--porcelain"]
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                f"worktree {repo_root}\n"
                "HEAD abc\n"
                f"worktree {sibling_root}\n"
                "HEAD def\n"
            ),
            stderr="",
        )

    monkeypatch.setattr(runtime_workspace.subprocess, "run", _fake_run)
    try:
        assert runtime_workspace.resolve_repo_env_path() == sibling_root / ".env"
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_default_projects_root_reads_sibling_worktree_env_file_when_current_worktree_has_none(
    monkeypatch,
    tmp_path: Path,
) -> None:
    repo_root = tmp_path / "worktree-a"
    sibling_root = tmp_path / "worktree-b"
    repo_root.mkdir(parents=True)
    sibling_root.mkdir(parents=True)
    (sibling_root / ".env").write_text("HIVE_WORKSPACE=.runtime\n", encoding="utf-8")

    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    monkeypatch.delenv("HIVE_WORKSPACE", raising=False)

    def _fake_run(command: list[str], **kwargs):
        assert command == ["git", "worktree", "list", "--porcelain"]
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                f"worktree {repo_root}\n"
                "HEAD abc\n"
                f"worktree {sibling_root}\n"
                "HEAD def\n"
            ),
            stderr="",
        )

    monkeypatch.setattr(runtime_workspace.subprocess, "run", _fake_run)
    try:
        assert runtime_workspace.default_projects_root() == sibling_root / ".runtime" / "projects"
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_default_runtime_root_tracks_hive_workspace_env(monkeypatch) -> None:
    repo_root = Path("/tmp/openhive-repo")
    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    monkeypatch.setenv("HIVE_WORKSPACE", ".runtime")
    try:
        assert runtime_workspace.default_runtime_root() == repo_root / ".runtime"
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_resolve_runtime_path_maps_logical_projects_paths_into_workspace(monkeypatch) -> None:
    repo_root = Path("/tmp/openhive-repo")
    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    monkeypatch.setenv("HIVE_WORKSPACE", ".runtime")
    try:
        assert runtime_workspace.resolve_runtime_path("projects/demo/MEMORY.md") == (
            repo_root / ".runtime" / "projects" / "demo" / "MEMORY.md"
        )
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_resolve_runtime_database_url_maps_relative_sqlite_file_into_runtime_db_dir(
    monkeypatch,
    tmp_path: Path,
) -> None:
    repo_root = tmp_path / "repo"
    (repo_root / "server").mkdir(parents=True)
    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    monkeypatch.setenv("HIVE_WORKSPACE", ".runtime")
    try:
        assert runtime_workspace.resolve_runtime_database_url("sqlite+aiosqlite:///openhive.db") == (
            f"sqlite+aiosqlite:///{repo_root / '.runtime' / 'db' / 'openhive.db'}"
        )
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_resolve_runtime_database_url_migrates_legacy_server_sqlite_file(monkeypatch, tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    legacy_db = repo_root / "server" / "openhive.db"
    legacy_db.parent.mkdir(parents=True)
    legacy_db.write_bytes(b"sqlite-runtime-state")
    original_repo_root = runtime_workspace._REPO_ROOT
    runtime_workspace._REPO_ROOT = repo_root
    monkeypatch.setenv("HIVE_WORKSPACE", ".runtime")
    target_db = repo_root / ".runtime" / "db" / "openhive.db"
    try:
        resolved = runtime_workspace.resolve_runtime_database_url("sqlite+aiosqlite:///openhive.db")
        assert resolved == f"sqlite+aiosqlite:///{target_db}"
        assert target_db.read_bytes() == b"sqlite-runtime-state"
        assert not legacy_db.exists()
    finally:
        runtime_workspace._REPO_ROOT = original_repo_root


def test_resolve_repo_root_uses_checkout_layout_when_runtime_seeds_live_under_server(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    module_path = repo_root / "server" / "hive" / "runtime_workspace.py"
    module_path.parent.mkdir(parents=True)
    module_path.write_text("", encoding="utf-8")
    (repo_root / "server" / "runtime-seeds").mkdir(parents=True)

    assert runtime_workspace._resolve_repo_root(module_path) == repo_root


def test_resolve_repo_root_uses_container_image_layout_when_runtime_seeds_live_under_app(tmp_path: Path) -> None:
    app_root = tmp_path / "app"
    module_path = app_root / "hive" / "runtime_workspace.py"
    module_path.parent.mkdir(parents=True)
    module_path.write_text("", encoding="utf-8")
    (app_root / "server" / "runtime-seeds").mkdir(parents=True)

    assert runtime_workspace._resolve_repo_root(module_path) == app_root


def test_bootstrap_runtime_workspace_copies_seed_files(monkeypatch, tmp_path: Path) -> None:
    seeds_root = tmp_path / "runtime-seeds"
    (seeds_root / "projects" / "__platform__").mkdir(parents=True)
    (seeds_root / "projects" / "GLOBAL.md").write_text("global\n", encoding="utf-8")
    (seeds_root / "projects" / "__platform__" / "MEMORY.md").write_text("queen\n", encoding="utf-8")

    monkeypatch.setattr(runtime_workspace, "_RUNTIME_SEEDS_ROOT", seeds_root)
    monkeypatch.setattr(runtime_workspace, "_REPO_ROOT", tmp_path / "repo")
    monkeypatch.setattr(runtime_workspace, "_LEGACY_PROJECTS_ROOT", tmp_path / "repo" / "server" / "projects")
    monkeypatch.setattr(runtime_workspace, "_LEGACY_EXTENSIONS_ROOT", tmp_path / "repo" / "server" / "extensions")

    projects_root = tmp_path / ".runtime" / "projects"
    runtime_workspace.bootstrap_runtime_workspace(projects_root)

    assert (projects_root / "GLOBAL.md").read_text(encoding="utf-8") == "global\n"
    assert (projects_root / "__platform__" / "MEMORY.md").read_text(encoding="utf-8") == "queen\n"


def test_bootstrap_runtime_workspace_migrates_legacy_repo_local_state(monkeypatch, tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    legacy_projects_root = repo_root / "server" / "projects"
    legacy_extensions_root = repo_root / "server" / "extensions"
    seeds_root = repo_root / "server" / "runtime-seeds"

    (legacy_projects_root / "demo").mkdir(parents=True)
    (legacy_projects_root / "demo" / "MEMORY.md").write_text("legacy project\n", encoding="utf-8")
    legacy_extensions_root.mkdir(parents=True)
    (legacy_extensions_root / "installed.json").write_text("[]\n", encoding="utf-8")
    (seeds_root / "projects").mkdir(parents=True)
    (seeds_root / "projects" / "GLOBAL.md").write_text("seed global\n", encoding="utf-8")

    monkeypatch.setattr(runtime_workspace, "_REPO_ROOT", repo_root)
    monkeypatch.setattr(runtime_workspace, "_RUNTIME_SEEDS_ROOT", seeds_root)
    monkeypatch.setattr(runtime_workspace, "_LEGACY_PROJECTS_ROOT", legacy_projects_root)
    monkeypatch.setattr(runtime_workspace, "_LEGACY_EXTENSIONS_ROOT", legacy_extensions_root)

    projects_root = repo_root / ".runtime" / "projects"
    runtime_workspace.bootstrap_runtime_workspace(projects_root)

    assert (projects_root / "demo" / "MEMORY.md").read_text(encoding="utf-8") == "legacy project\n"
    assert (projects_root / "GLOBAL.md").read_text(encoding="utf-8") == "seed global\n"
    assert (repo_root / ".runtime" / "extensions" / "installed.json").read_text(encoding="utf-8") == "[]\n"
