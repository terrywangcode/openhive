#!/usr/bin/env python3
"""Helpers for resolving the OpenHive KB location."""

from __future__ import annotations

import os
from pathlib import Path


def default_kb_root(repo_root: Path) -> Path:
    """Resolve the default KB root for the current workstation layout."""
    explicit_kb_root = os.environ.get("OPENHIVE_KB_ROOT")
    if explicit_kb_root:
        return Path(explicit_kb_root).expanduser()

    explicit_internal_docs_root = os.environ.get("OPENHIVE_INTERNAL_DOCS_ROOT")
    if explicit_internal_docs_root:
        return Path(explicit_internal_docs_root).expanduser() / "kb"

    candidates = [
        repo_root.parent / "openhive-internal-docs" / "kb",
        repo_root / "internal-docs" / "kb",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]
