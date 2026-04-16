#!/usr/bin/env python3
"""Validate the shared public-context source files."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from public_surfaces_common import issues_exit_code, repo_root, validate_public_context


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(repo_root()))
    except ValueError:
        return str(path)


def main() -> int:
    issues = validate_public_context()
    if not issues:
        print("public-context: OK")
        return 0

    for issue in issues:
        print(f"{issue.level}: {_display_path(issue.path)}: {issue.message}")
    return issues_exit_code(issues)


if __name__ == "__main__":
    raise SystemExit(main())
