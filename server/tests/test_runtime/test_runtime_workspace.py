from __future__ import annotations

from pathlib import Path

from hive import runtime_workspace


def test_projects_root_from_workspace_root_uses_projects_suffix() -> None:
    assert runtime_workspace.projects_root_from_workspace_root(Path(".runtime")) == Path(".runtime") / "projects"
    assert runtime_workspace.projects_root_from_workspace_root(None) == Path("projects")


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
