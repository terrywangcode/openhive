#!/usr/bin/env python3
"""Shared helpers for the OpenHive evaluation harness."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def utc_now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()  # noqa: UP017 - keep Python 3.8 compatibility for repo-root scripts


@dataclass(frozen=True)
class EvalPack:
    pack_id: str
    display_name: str
    description: str
    dataset_path: str
    default_timeout_sec: int = 600
    record_root: str = ".artifacts/evals"


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    title: str
    role: str
    lane: str
    summary: str
    cwd: str
    command: tuple[str, ...]
    tags: tuple[str, ...] = ()
    timeout_sec: int | None = None
    required_env: tuple[str, ...] = ()
    env: dict[str, str] = field(default_factory=dict)
    expected_exit_code: int = 0


def resolve_repo_path(raw_path: str | Path, *, root: Path | None = None) -> Path:
    base = repo_root() if root is None else root
    path = Path(raw_path)
    if path.is_absolute():
        return path
    return base / path


def resolve_repo_env_path(*, root: Path | None = None) -> Path | None:
    """Return the most relevant repo `.env`, falling back across sibling worktrees."""
    base = repo_root() if root is None else root
    candidate = base / ".env"
    if candidate.exists():
        return candidate

    for worktree_root in _git_worktree_roots(base):
        sibling_env = worktree_root / ".env"
        if sibling_env.exists():
            return sibling_env
    return None


def resolve_live_runtime_root(*, root: Path | None = None) -> Path:
    """Resolve the runtime root used by the live backend, even from a fresh worktree."""
    base = repo_root() if root is None else root
    raw_workspace = os.environ.get("HIVE_WORKSPACE", "").strip()
    if raw_workspace:
        return _workspace_root_from_value(raw_workspace, repo_base=base)

    env_path = resolve_repo_env_path(root=base)
    if env_path is not None:
        raw_workspace = _read_env_value(env_path, "HIVE_WORKSPACE")
        if raw_workspace:
            return _workspace_root_from_value(raw_workspace, repo_base=env_path.parent)

    return base / ".runtime"


def resolve_live_runtime_projects_root(*, root: Path | None = None) -> Path:
    """Resolve the live backend runtime `projects/` directory."""
    workspace_root = resolve_live_runtime_root(root=root)
    if workspace_root.name == "projects":
        return workspace_root
    return workspace_root / "projects"


def load_pack(pack_path: Path, *, root: Path | None = None) -> EvalPack:
    base = repo_root() if root is None else root
    payload = json.loads(pack_path.read_text(encoding="utf-8"))
    required = {"pack_id", "display_name", "description", "dataset_path"}
    missing = sorted(required - payload.keys())
    if missing:
        raise ValueError(f"Pack {pack_path} is missing required fields: {', '.join(missing)}")
    pack = EvalPack(
        pack_id=_as_non_empty_string(payload["pack_id"], "pack_id"),
        display_name=_as_non_empty_string(payload["display_name"], "display_name"),
        description=_as_non_empty_string(payload["description"], "description"),
        dataset_path=_as_non_empty_string(payload["dataset_path"], "dataset_path"),
        default_timeout_sec=_as_positive_int(payload.get("default_timeout_sec", 600), "default_timeout_sec"),
        record_root=_as_non_empty_string(payload.get("record_root", ".artifacts/evals"), "record_root"),
    )
    dataset_path = resolve_repo_path(pack.dataset_path, root=base)
    if not dataset_path.exists():
        raise ValueError(f"Pack {pack.pack_id} points to missing dataset: {dataset_path}")
    return pack


def load_cases(pack: EvalPack, *, root: Path | None = None) -> list[EvalCase]:
    base = repo_root() if root is None else root
    dataset_path = resolve_repo_path(pack.dataset_path, root=base)
    cases: list[EvalCase] = []
    seen_ids: set[str] = set()
    for line_number, line in enumerate(dataset_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        payload = json.loads(line)
        case = EvalCase(
            case_id=_as_non_empty_string(payload.get("id"), "id"),
            title=_as_non_empty_string(payload.get("title"), "title"),
            role=_as_non_empty_string(payload.get("role"), "role"),
            lane=_as_non_empty_string(payload.get("lane"), "lane"),
            summary=_as_non_empty_string(payload.get("summary"), "summary"),
            cwd=_as_non_empty_string(payload.get("cwd"), "cwd"),
            command=_as_string_tuple(payload.get("command"), "command"),
            tags=_as_string_tuple(payload.get("tags", []), "tags"),
            timeout_sec=_as_optional_positive_int(payload.get("timeout_sec"), "timeout_sec"),
            required_env=_as_string_tuple(payload.get("required_env", []), "required_env"),
            env=_as_string_map(payload.get("env", {}), "env"),
            expected_exit_code=_as_int(payload.get("expected_exit_code", 0), "expected_exit_code"),
        )
        if case.case_id in seen_ids:
            raise ValueError(
                f"Duplicate case id '{case.case_id}' in {dataset_path}:{line_number}"
            )
        seen_ids.add(case.case_id)
        cases.append(case)
    if not cases:
        raise ValueError(f"Dataset {dataset_path} does not contain any cases")
    return cases


def ensure_directory(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def slugify(value: str) -> str:
    allowed = []
    for char in value.lower():
        if char.isalnum():
            allowed.append(char)
        elif char in {"-", "_"}:
            allowed.append(char)
        else:
            allowed.append("-")
    collapsed = "".join(allowed)
    while "--" in collapsed:
        collapsed = collapsed.replace("--", "-")
    return collapsed.strip("-") or "run"


def git_metadata(*, root: Path | None = None) -> dict[str, Any]:
    base = repo_root() if root is None else root
    commit = _git_command(["git", "rev-parse", "HEAD"], cwd=base)
    branch = _git_command(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=base)
    dirty_raw = _git_command(["git", "status", "--porcelain", "--untracked-files=no"], cwd=base)
    return {
        "commit": commit,
        "branch": branch,
        "dirty": bool(dirty_raw.strip()) if dirty_raw is not None else None,
    }


def append_history(history_path: Path, payload: dict[str, Any]) -> None:
    ensure_directory(history_path.parent)
    with history_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=True, sort_keys=True))
        handle.write("\n")


def read_history(history_path: Path) -> list[dict[str, Any]]:
    if not history_path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in history_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def parse_metadata(items: list[str]) -> dict[str, str]:
    metadata: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"Invalid metadata '{item}'. Use key=value.")
        key, value = item.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key or not value:
            raise ValueError(f"Invalid metadata '{item}'. Use key=value.")
        metadata[key] = value
    return metadata


def display_path(path: Path, *, root: Path | None = None) -> str:
    base = repo_root() if root is None else root
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def _git_command(command: list[str], *, cwd: Path) -> str | None:
    completed = subprocess.run(
        command,
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        return None
    return completed.stdout.strip()


def _git_worktree_roots(repo_root: Path) -> list[Path]:
    completed = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=repo_root,
        check=False,
        capture_output=True,
        text=True,
    )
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


def _read_env_value(env_path: Path, key: str) -> str:
    prefix = f"{key}="
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#") or not stripped.startswith(prefix):
            continue
        value = stripped[len(prefix) :].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            return value[1:-1]
        return value
    return ""


def _workspace_root_from_value(raw_workspace: str, *, repo_base: Path) -> Path:
    workspace_path = Path(raw_workspace)
    if workspace_path.is_absolute():
        return workspace_path
    if workspace_path == Path("projects"):
        return repo_base / "projects"
    return repo_base / workspace_path


def _as_non_empty_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected non-empty string for {field_name}")
    return value


def _as_string_tuple(value: Any, field_name: str) -> tuple[str, ...]:
    if not isinstance(value, list) and not isinstance(value, tuple):
        raise ValueError(f"Expected list of strings for {field_name}")
    items: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item:
            raise ValueError(f"Expected non-empty string items for {field_name}")
        items.append(item)
    return tuple(items)


def _as_string_map(value: Any, field_name: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValueError(f"Expected object for {field_name}")
    result: dict[str, str] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key:
            raise ValueError(f"Expected non-empty string keys for {field_name}")
        if not isinstance(item, str):
            raise ValueError(f"Expected string values for {field_name}")
        result[key] = item
    return result


def _as_positive_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or value <= 0:
        raise ValueError(f"Expected positive integer for {field_name}")
    return value


def _as_optional_positive_int(value: Any, field_name: str) -> int | None:
    if value is None:
        return None
    return _as_positive_int(value, field_name)


def _as_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int):
        raise ValueError(f"Expected integer for {field_name}")
    return value
