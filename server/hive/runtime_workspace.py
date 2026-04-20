"""Helpers for runtime workspace paths, seeds, and local migration."""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from pathlib import Path
from string import Template

import structlog
from dotenv import dotenv_values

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


def projects_root_from_workspace_root(workspace_root: Path | None) -> Path:
    """Resolve the runtime `projects/` directory from a workspace root."""
    if workspace_root is None:
        return _REPO_ROOT / "projects"
    if workspace_root == Path("projects"):
        return _REPO_ROOT / "projects"
    normalized_root = workspace_root if workspace_root.is_absolute() else _REPO_ROOT / workspace_root
    return normalized_root / "projects"


def default_projects_root() -> Path:
    """Return the effective runtime projects root for the current process."""
    raw_workspace = os.getenv("HIVE_WORKSPACE", "").strip()
    if not raw_workspace:
        env_path = _REPO_ROOT / ".env"
        if env_path.exists():
            raw_workspace = str(dotenv_values(env_path).get("HIVE_WORKSPACE", "") or "").strip()
    workspace_root = Path(raw_workspace) if raw_workspace else None
    return projects_root_from_workspace_root(workspace_root)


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


def extensions_root_from_projects_root(projects_root: Path) -> Path:
    """Return the sibling `extensions/` directory for a projects root."""
    return runtime_root_from_projects_root(projects_root) / "extensions"


def bootstrap_runtime_workspace(projects_root: Path) -> None:
    """Create the runtime workspace, migrate legacy local paths, and seed defaults."""
    runtime_root = runtime_root_from_projects_root(projects_root)
    runtime_root.mkdir(parents=True, exist_ok=True)
    projects_root.mkdir(parents=True, exist_ok=True)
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
