"""Helpers for runtime workspace paths, seeds, and local migration."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path
from string import Template

import structlog
from dotenv import dotenv_values, load_dotenv
from sqlalchemy.engine import make_url

logger = structlog.get_logger("hive.runtime_workspace")


def _resolve_repo_root(module_path: Path) -> Path:
    """Resolve the repo root for both source and container-image layouts."""
    resolved = module_path.resolve()
    for candidate in resolved.parents:
        if (candidate / "server" / "runtime-seeds").exists():
            return candidate
    return resolved.parents[2]


_REPO_ROOT = _resolve_repo_root(Path(__file__))
_RUNTIME_SEEDS_ROOT = _REPO_ROOT / "server" / "runtime-seeds"
_LEGACY_PROJECTS_ROOT = _REPO_ROOT / "server" / "projects"
_LEGACY_EXTENSIONS_ROOT = _REPO_ROOT / "server" / "extensions"
_REPO_ENV_PATH_ENV = "OPENHIVE_REPO_ENV_PATH"


def projects_root_from_workspace_root(workspace_root: Path | None) -> Path:
    """Resolve the runtime `projects/` directory from a workspace root."""
    repo_root = _REPO_ROOT
    if workspace_root is not None and not workspace_root.is_absolute():
        loaded_repo_root = _resolve_loaded_repo_root(repo_root)
        if loaded_repo_root is not None:
            repo_root = loaded_repo_root
    return _projects_root_from_workspace_root(workspace_root, repo_root=repo_root)


def _projects_root_from_workspace_root(workspace_root: Path | None, *, repo_root: Path) -> Path:
    """Resolve the runtime `projects/` directory from a workspace root and repo base."""
    if workspace_root is None:
        return repo_root / "projects"
    if workspace_root == Path("projects"):
        return repo_root / "projects"
    normalized_root = workspace_root if workspace_root.is_absolute() else repo_root / workspace_root
    return normalized_root / "projects"


def default_projects_root() -> Path:
    """Return the effective runtime projects root for the current process."""
    raw_workspace = os.getenv("HIVE_WORKSPACE", "").strip()
    workspace_repo_root = _REPO_ROOT
    if raw_workspace:
        loaded_repo_root = _resolve_loaded_repo_root(workspace_repo_root)
        if loaded_repo_root is not None:
            workspace_repo_root = loaded_repo_root
    else:
        env_path = resolve_repo_env_path()
        if env_path is not None:
            raw_workspace = str(dotenv_values(env_path).get("HIVE_WORKSPACE", "") or "").strip()
            workspace_repo_root = env_path.parent
    workspace_root = Path(raw_workspace) if raw_workspace else None
    return _projects_root_from_workspace_root(workspace_root, repo_root=workspace_repo_root)


def resolve_repo_env_path(repo_root: Path | None = None) -> Path | None:
    """Return the most relevant repo `.env`, falling back across sibling worktrees."""
    base = _REPO_ROOT if repo_root is None else repo_root
    candidate = base / ".env"
    if candidate.exists():
        return candidate

    for worktree_root in _git_worktree_roots(base):
        sibling_env = worktree_root / ".env"
        if sibling_env.exists():
            return sibling_env
    return None


def load_repo_env(repo_root: Path | None = None, *, override: bool = False) -> Path | None:
    """Load the repo `.env` into `os.environ`, including sibling-worktree fallback."""
    env_path = resolve_repo_env_path(repo_root)
    if env_path is None:
        return None
    load_dotenv(env_path, override=override)
    os.environ[_REPO_ENV_PATH_ENV] = str(env_path)
    return env_path


def default_runtime_root() -> Path:
    """Return the effective runtime workspace root for the current process."""
    return runtime_root_from_projects_root(default_projects_root())


def resolve_runtime_path(path: str | Path, *, projects_root: Path | None = None) -> Path:
    """Resolve a runtime-relative path to an on-disk path.

    Internal agent/runtime configs often store logical paths like
    ``projects/<id>/MEMORY.md``. This helper maps those logical paths onto the
    configured runtime workspace root (for example ``.runtime/projects`` in
    source-based local development).
    """
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate

    if candidate.parts and candidate.parts[0] == "projects":
        root = projects_root or default_projects_root()
        return root / Path(*candidate.parts[1:])

    if candidate.parts and candidate.parts[0] == "extensions":
        root = extensions_root_from_projects_root(projects_root or default_projects_root())
        return root / Path(*candidate.parts[1:])

    return _REPO_ROOT / candidate


def runtime_root_from_projects_root(projects_root: Path) -> Path:
    """Return the owning runtime root for a resolved `projects/` path."""
    return projects_root.parent


def runtime_db_root_from_projects_root(projects_root: Path) -> Path:
    """Return the sibling `db/` directory for a projects root."""
    return runtime_root_from_projects_root(projects_root) / "db"


def extensions_root_from_projects_root(projects_root: Path) -> Path:
    """Return the sibling `extensions/` directory for a projects root."""
    return runtime_root_from_projects_root(projects_root) / "extensions"


def resolve_runtime_database_url(database_url: str, *, runtime_root: Path | None = None) -> str:
    """Map relative SQLite database files into the runtime workspace `db/` directory."""
    normalized = database_url.strip()
    if not normalized:
        return normalized

    url = make_url(normalized)
    if not url.drivername.startswith("sqlite"):
        return normalized

    database = (url.database or "").strip()
    if not database or database == ":memory:":
        return normalized

    database_path = Path(database)
    if database_path.is_absolute():
        return normalized

    sanitized_relative = _sanitize_runtime_relative_path(database_path)
    projects_root = (runtime_root / "projects") if runtime_root is not None else default_projects_root()
    db_root = runtime_db_root_from_projects_root(projects_root)
    target_path = db_root / sanitized_relative
    _migrate_legacy_repo_local_db(sanitized_relative, target_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    return url.set(database=str(target_path)).render_as_string(hide_password=False)


def bootstrap_runtime_workspace(projects_root: Path) -> None:
    """Create the runtime workspace, migrate legacy local paths, and seed defaults."""
    runtime_root = runtime_root_from_projects_root(projects_root)
    runtime_root.mkdir(parents=True, exist_ok=True)
    projects_root.mkdir(parents=True, exist_ok=True)
    runtime_db_root_from_projects_root(projects_root).mkdir(parents=True, exist_ok=True)
    _migrate_legacy_repo_local_runtime(runtime_root, projects_root)
    _copy_tree_if_missing(_RUNTIME_SEEDS_ROOT / "projects", projects_root)


def render_runtime_template(template_name: str, substitutions: Mapping[str, str] | None = None) -> str:
    """Render a versioned runtime template to text."""
    template_path = _RUNTIME_SEEDS_ROOT / "templates" / template_name
    raw = template_path.read_text(encoding="utf-8")
    return Template(raw).safe_substitute(dict(substitutions or {}))


def _migrate_legacy_repo_local_runtime(runtime_root: Path, projects_root: Path) -> None:
    expected_runtime_root = _REPO_ROOT / ".runtime"
    try:
        is_repo_local_runtime = runtime_root.resolve() == expected_runtime_root.resolve()
    except OSError:
        is_repo_local_runtime = False
    if not is_repo_local_runtime:
        return

    extensions_root = extensions_root_from_projects_root(projects_root)
    migrated_any = False

    if _LEGACY_PROJECTS_ROOT.exists() and not any(projects_root.iterdir()):
        _copy_tree_if_missing(_LEGACY_PROJECTS_ROOT, projects_root)
        migrated_any = True

    if _LEGACY_EXTENSIONS_ROOT.exists() and not extensions_root.exists():
        _copy_tree_if_missing(_LEGACY_EXTENSIONS_ROOT, extensions_root)
        migrated_any = True

    if migrated_any:
        logger.info(
            "runtime_workspace.legacy_repo_local_runtime_migrated",
            legacy_projects=str(_LEGACY_PROJECTS_ROOT),
            legacy_extensions=str(_LEGACY_EXTENSIONS_ROOT),
            runtime_root=str(runtime_root),
        )


def _sanitize_runtime_relative_path(relative_path: Path) -> Path:
    clean_parts = [part for part in relative_path.parts if part not in {"", "."}]
    if not clean_parts:
        return Path("openhive.db")
    if ".." in clean_parts:
        return Path(relative_path.name or "openhive.db")
    return Path(*clean_parts)


def _migrate_legacy_repo_local_db(relative_path: Path, target_path: Path) -> None:
    legacy_path = (_REPO_ROOT / "server" / relative_path).resolve()
    if not legacy_path.exists() or target_path.exists():
        return

    target_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(legacy_path), str(target_path))
    logger.info(
        "runtime_workspace.legacy_repo_local_db_migrated",
        legacy_db=str(legacy_path),
        runtime_db=str(target_path),
    )


def _copy_tree_if_missing(source_root: Path, target_root: Path) -> None:
    if not source_root.exists():
        return

    for source_path in sorted(source_root.rglob("*")):
        relative = source_path.relative_to(source_root)
        target_path = target_root / relative
        if source_path.is_dir():
            target_path.mkdir(parents=True, exist_ok=True)
            continue
        target_path.parent.mkdir(parents=True, exist_ok=True)
        if target_path.exists():
            continue
        shutil.copy2(source_path, target_path)


def _resolve_loaded_repo_root(repo_root: Path) -> Path | None:
    """Return the loaded repo root when it still matches the current repo family."""
    loaded_env_path = os.getenv(_REPO_ENV_PATH_ENV, "").strip()
    if not loaded_env_path:
        return None

    loaded_repo_root = Path(loaded_env_path).parent
    if _repo_roots_match(repo_root, loaded_repo_root):
        return loaded_repo_root
    return None


def _repo_roots_match(repo_root: Path, loaded_repo_root: Path) -> bool:
    """Check whether two repo roots refer to the same checkout family."""
    try:
        resolved_repo_root = repo_root.resolve()
    except OSError:
        resolved_repo_root = repo_root

    try:
        resolved_loaded_root = loaded_repo_root.resolve()
    except OSError:
        resolved_loaded_root = loaded_repo_root

    if resolved_repo_root == resolved_loaded_root:
        return True
    if loaded_repo_root.joinpath(".env").exists() and resolved_repo_root.parent == resolved_loaded_root.parent:
        return True

    worktree_roots = {resolved_repo_root}
    for candidate in _git_worktree_roots(resolved_repo_root):
        try:
            worktree_roots.add(candidate.resolve())
        except OSError:
            worktree_roots.add(candidate)
    return resolved_loaded_root in worktree_roots


def _git_worktree_roots(repo_root: Path) -> list[Path]:
    """Return sibling worktree roots for the same git checkout, excluding *repo_root*."""
    try:
        completed = subprocess.run(
            ["git", "worktree", "list", "--porcelain"],
            cwd=repo_root,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return []
    if completed.returncode != 0:
        return []

    roots: list[Path] = []
    normalized_repo_root = repo_root.resolve()
    for line in completed.stdout.splitlines():
        if not line.startswith("worktree "):
            continue
        raw_path = line.removeprefix("worktree ").strip()
        if not raw_path:
            continue
        candidate = Path(raw_path).resolve()
        if candidate == normalized_repo_root:
            continue
        roots.append(candidate)
    return roots
