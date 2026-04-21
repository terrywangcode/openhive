#!/usr/bin/env python3
"""Workspace-resolution helpers for benchmark-backed eval runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def resolve_workspace_spec(
    *,
    case: dict[str, Any],
    workspace_root: str | None = None,
    workspace_map_path: str | None = None,
) -> dict[str, Any]:
    """Resolve benchmark case workspace settings from explicit paths, map files, and heuristics."""

    explicit = _extract_inline_workspace_spec(case)
    if explicit.get("workspace_path"):
        return explicit

    mapping = load_workspace_map(workspace_map_path)
    if mapping:
        resolved = _resolve_from_map(case=case, mapping=mapping)
        if resolved.get("workspace_path"):
            return resolved
        defaults = mapping.get("defaults", {})
        if isinstance(defaults, dict):
            default_root = defaults.get("workspace_root")
            if isinstance(default_root, str) and default_root:
                workspace_root = workspace_root or default_root

    heuristic = _resolve_from_workspace_root(case=case, workspace_root=workspace_root)
    if heuristic.get("workspace_path"):
        return heuristic
    return explicit


def load_workspace_map(workspace_map_path: str | None) -> dict[str, Any] | None:
    if not workspace_map_path:
        return None
    path = Path(workspace_map_path)
    if not path.exists():
        raise FileNotFoundError(f"Workspace map does not exist: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Workspace map must be a JSON object: {path}")
    return payload


def _resolve_from_map(*, case: dict[str, Any], mapping: dict[str, Any]) -> dict[str, Any]:
    benchmark_case_id = _string_or_none(case.get("benchmark_case_id"))
    source_record = case.get("source_record")
    repo = None
    if isinstance(source_record, dict):
        repo = _string_or_none(source_record.get("repo")) or _string_or_none(source_record.get("repository"))

    cases = mapping.get("cases", {})
    if isinstance(cases, dict) and benchmark_case_id and benchmark_case_id in cases:
        return _normalize_workspace_entry(cases[benchmark_case_id], source="case_map")

    repos = mapping.get("repos", {})
    if isinstance(repos, dict) and repo and repo in repos:
        return _normalize_workspace_entry(repos[repo], source="repo_map")

    aliases = mapping.get("repo_aliases", {})
    if isinstance(aliases, dict) and repo:
        for alias, entry in aliases.items():
            if isinstance(alias, str) and alias and alias in repo:
                return _normalize_workspace_entry(entry, source="repo_alias")

    return {}


def _extract_inline_workspace_spec(case: dict[str, Any]) -> dict[str, Any]:
    for container_name in ("metadata", "source_record"):
        container = case.get(container_name)
        if not isinstance(container, dict):
            continue
        workspace_path = (
            _string_or_none(container.get("workspace_path"))
            or _string_or_none(container.get("repo_path"))
            or _string_or_none(container.get("path"))
        )
        if workspace_path:
            return _normalize_workspace_entry(container, source=f"inline_{container_name}")
    return {}


def _resolve_from_workspace_root(*, case: dict[str, Any], workspace_root: str | None) -> dict[str, Any]:
    if not workspace_root:
        return {}
    source_record = case.get("source_record")
    if not isinstance(source_record, dict):
        return {}
    repo = _string_or_none(source_record.get("repo")) or _string_or_none(source_record.get("repository"))
    if not repo:
        return {}
    repo_suffix = repo.split("/")[-1]
    candidate = Path(workspace_root) / repo_suffix
    if candidate.exists():
        return {
            "workspace_path": str(candidate),
            "target_paths": _string_list_or_none(source_record.get("target_paths")),
            "acceptance_criteria": _string_list_or_none(source_record.get("acceptance_criteria")),
            "upload_workspace_archive": False,
            "source": "workspace_root",
        }
    return {}


def _normalize_workspace_entry(entry: Any, *, source: str) -> dict[str, Any]:
    if not isinstance(entry, dict):
        raise ValueError(f"Workspace map entry must be an object, got {type(entry).__name__}")
    workspace_path = _string_or_none(entry.get("workspace_path")) or _string_or_none(entry.get("repo_path"))
    if not workspace_path:
        return {}
    return {
        "workspace_path": workspace_path,
        "target_paths": _string_list_or_none(entry.get("target_paths")),
        "acceptance_criteria": _string_list_or_none(entry.get("acceptance_criteria")),
        "upload_workspace_archive": bool(entry.get("upload_workspace_archive", False)),
        "checkout_ref": _string_or_none(entry.get("checkout_ref")) or _string_or_none(entry.get("base_commit")),
        "source": source,
    }


def _string_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _string_list_or_none(value: Any) -> list[str] | None:
    if not isinstance(value, list):
        return None
    items = [item for item in value if isinstance(item, str) and item]
    return items or None

