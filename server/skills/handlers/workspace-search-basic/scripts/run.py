#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path


def _bootstrap_skills_root() -> None:
    script_path = Path(__file__).resolve()
    for parent in script_path.parents:
        if (parent / "_shared").is_dir():
            sys.path.insert(0, str(parent))
            return
    raise RuntimeError(f"Unable to locate _shared skill helpers for {script_path}")


_bootstrap_skills_root()

from _shared.workspace_search import resolve_search_request, search_workspace  # noqa: E402


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        root, query, limit, path_glob = resolve_search_request(payload)
        json.dump(
            search_workspace(root=root, query=query, limit=limit, path_glob=path_glob),
            sys.stdout,
        )
        return 0
    except Exception as exc:
        json.dump({"result": None, "error": str(exc)}, sys.stdout)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
