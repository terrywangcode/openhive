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

from _shared.document_readers import build_document_response, extract_html_text, resolve_document_path  # noqa: E402


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        path = resolve_document_path(payload, kind="html")
        text, metadata = extract_html_text(path)
        json.dump(build_document_response(path=path, kind="html", text=text, metadata=metadata), sys.stdout)
        return 0
    except Exception as exc:
        json.dump({"result": None, "error": str(exc)}, sys.stdout)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
