#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from _shared.document_readers import build_document_response, extract_xlsx_text, resolve_document_path


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        path = resolve_document_path(payload, kind="xlsx")
        text, metadata = extract_xlsx_text(path)
        json.dump(build_document_response(path=path, kind="xlsx", text=text, metadata=metadata), sys.stdout)
        return 0
    except Exception as exc:
        json.dump({"result": None, "error": str(exc)}, sys.stdout)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
