#!/usr/bin/env python3
"""Judge dev-task runner output by final task status."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def judge(*, output_file: Path, allowed_statuses: set[str]) -> dict[str, Any]:
    output = json.loads(output_file.read_text(encoding="utf-8"))
    final = output.get("final")
    if not isinstance(final, dict):
        result = {"status": "failed", "reason": "Runner output did not include a final task payload."}
    else:
        final_status = final.get("status")
        result = {
            "status": "passed" if final_status in allowed_statuses else "failed",
            "final_status": final_status,
            "allowed_statuses": sorted(allowed_statuses),
        }
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-file", required=True)
    parser.add_argument(
        "--allow-status",
        action="append",
        dest="allow_statuses",
        default=[],
        help="Allowed final status. Repeatable.",
    )
    args = parser.parse_args(argv)

    allowed = set(args.allow_statuses or ["applied"])
    result = judge(output_file=Path(args.output_file), allowed_statuses=allowed)
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
