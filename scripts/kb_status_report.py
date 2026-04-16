#!/usr/bin/env python3
"""OpenHive wrapper for the shared KB status report script."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from kb_path_utils import default_kb_root


def _codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))


def _shared_target() -> Path:
    return _codex_home() / "skills" / "llm-knowledge-base" / "scripts" / "kb_status_report.py"


def _vendored_target() -> Path:
    return Path(__file__).resolve().parent.parent / "tools" / "vendor" / "llm-knowledge-base" / "scripts" / "kb_status_report.py"


def _resolve_target() -> Path:
    # Prefer the repo vendored copy so OpenHive can pin wrapper behavior even
    # when a globally installed shared skill has drifted.
    for candidate in (_vendored_target(), _shared_target()):
        if candidate.exists():
            return candidate
    raise SystemExit(
        "Could not find kb_status_report.py in the shared Codex skill or the vendored fallback. "
        "Install `llm-knowledge-base` under $CODEX_HOME/skills or use the repo vendored copy."
    )


def _has_option(extra_args: list[str], name: str) -> bool:
    return any(arg == name or arg.startswith(f"{name}=") for arg in extra_args)


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    target = _resolve_target()
    extra_args = list(sys.argv[1:])
    if not _has_option(extra_args, "--repo-root"):
        extra_args.extend(["--repo-root", str(repo_root)])
    if not _has_option(extra_args, "--kb-root"):
        extra_args.extend(["--kb-root", str(default_kb_root(repo_root))])
    cmd = [
        sys.executable,
        str(target),
        *extra_args,
    ]
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
