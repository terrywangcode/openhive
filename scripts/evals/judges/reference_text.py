#!/usr/bin/env python3
"""Simple text judge for benchmark outputs against a reference answer."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def judge(
    *,
    case_file: Path,
    output_file: Path,
    mode: str,
) -> dict[str, Any]:
    case = json.loads(case_file.read_text(encoding="utf-8"))
    output = json.loads(output_file.read_text(encoding="utf-8"))
    reference = case.get("reference_answer")
    actual = _extract_actual_text(output)
    if not isinstance(reference, str) or not reference:
        result = {"status": "skipped", "reason": "No reference_answer present."}
    elif not actual:
        result = {"status": "failed", "reason": "No actual text extracted from runner output."}
    else:
        normalized_reference = _normalize(reference)
        normalized_actual = _normalize(actual)
        passed = (
            normalized_actual == normalized_reference
            if mode == "exact"
            else normalized_reference in normalized_actual
        )
        result = {
            "status": "passed" if passed else "failed",
            "mode": mode,
            "reference_answer": reference,
            "actual_text": actual,
        }
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return result


def _extract_actual_text(output: dict[str, Any]) -> str:
    latest_reply = output.get("latest_reply")
    if isinstance(latest_reply, dict):
        value = latest_reply.get("content_text")
        if isinstance(value, str) and value:
            return value
    final = output.get("final")
    if isinstance(final, dict):
        value = final.get("result_summary")
        if isinstance(value, str) and value:
            return value
    return ""


def _normalize(value: str) -> str:
    return " ".join(value.strip().lower().split())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-file", required=True)
    parser.add_argument("--output-file", required=True)
    parser.add_argument("--mode", choices=("contains", "exact"), default="contains")
    args = parser.parse_args(argv)

    result = judge(
        case_file=Path(args.case_file),
        output_file=Path(args.output_file),
        mode=args.mode,
    )
    return 0 if result["status"] in {"passed", "skipped"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
