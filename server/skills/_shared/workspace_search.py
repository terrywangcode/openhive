"""Helpers for deterministic read-only workspace search skills."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_DEFAULT_LIMIT = 5
_MAX_LIMIT = 20
_SKIP_DIR_NAMES = {".git", ".venv", "__pycache__", "node_modules"}
_WORKSPACE_ROOT_RE = re.compile(r"workspace_root=([^\s'\"`]+)")
_QUERY_RE = re.compile(r"query=([^\s'\"`]+)")


def resolve_search_request(payload: dict[str, Any]) -> tuple[Path, str, int, str]:
    """Read workspace search inputs from skill context or config."""
    workspace_root = ""
    query = ""
    limit = _DEFAULT_LIMIT
    path_glob = "**/*"
    for container_name in ("context", "config"):
        container = payload.get(container_name)
        if not isinstance(container, dict):
            continue
        if not workspace_root:
            candidate_root = container.get("workspace_root")
            if isinstance(candidate_root, str) and candidate_root.strip():
                workspace_root = candidate_root.strip()
        if not query:
            candidate_query = container.get("query")
            if isinstance(candidate_query, str) and candidate_query.strip():
                query = candidate_query.strip()
        candidate_limit = container.get("limit")
        if isinstance(candidate_limit, int):
            limit = candidate_limit
        candidate_glob = container.get("path_glob")
        if isinstance(candidate_glob, str) and candidate_glob.strip():
            path_glob = candidate_glob.strip()

    if not workspace_root or not query:
        for text in _iter_strings(payload):
            if not workspace_root:
                match = _WORKSPACE_ROOT_RE.search(text)
                if match is not None:
                    workspace_root = match.group(1).strip()
            if not query:
                match = _QUERY_RE.search(text)
                if match is not None:
                    query = match.group(1).strip()

    if not workspace_root:
        raise ValueError("Provide context.workspace_root or config.workspace_root for workspace search.")
    if not query:
        raise ValueError("Provide context.query or config.query for workspace search.")

    root = Path(workspace_root).expanduser()
    if not root.is_absolute():
        root = root.resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"Workspace root does not exist: {root}")

    normalized_limit = max(1, min(limit, _MAX_LIMIT))
    return root, query, normalized_limit, path_glob


def search_workspace(*, root: Path, query: str, limit: int, path_glob: str) -> dict[str, Any]:
    """Return deterministic file hits for a case-insensitive local text search."""
    normalized_query = query.casefold()
    hits: list[dict[str, Any]] = []
    for path in sorted(root.glob(path_glob)):
        if len(hits) >= limit:
            break
        if not path.is_file():
            continue
        if any(part in _SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.stat().st_size > 200_000:
            continue
        lines = _read_lines(path)
        for line_number, line in enumerate(lines, start=1):
            if normalized_query not in line.casefold():
                continue
            hits.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "line_number": line_number,
                    "line": line.strip(),
                }
            )
            if len(hits) >= limit:
                break

    summary = f"Found {len(hits)} matching lines for query {query!r} under {root.name}."
    text = "\n".join(
        f"{item['path']}:{item['line_number']}: {item['line']}"
        for item in hits
    )
    if text:
        summary = f"{summary} Top hit: {text.splitlines()[0]}"
    return {
        "result": {
            "workspace_root": str(root),
            "query": query,
            "limit": limit,
            "hits": hits,
            "hit_count": len(hits),
        },
        "summary": summary,
        "text": text,
        "error": None,
    }


def _read_lines(path: Path) -> list[str]:
    for encoding in ("utf-8", "latin-1"):
        try:
            return path.read_text(encoding=encoding).splitlines()
        except UnicodeDecodeError:
            continue
    return []


def _iter_strings(value: object):
    if isinstance(value, str):
        yield value
        return
    if isinstance(value, dict):
        for nested in value.values():
            yield from _iter_strings(nested)
        return
    if isinstance(value, list):
        for nested in value:
            yield from _iter_strings(nested)
