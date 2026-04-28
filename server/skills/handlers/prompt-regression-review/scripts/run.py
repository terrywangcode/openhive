#!/usr/bin/env python3
from __future__ import annotations

import json
import sys


def _nested(payload: dict[str, object], key: str) -> object:
    for container_name in ("context", "config"):
        container = payload.get(container_name)
        if isinstance(container, dict) and key in container:
            return container[key]
    return None


def _string(payload: dict[str, object], key: str) -> str:
    value = _nested(payload, key)
    return value.strip() if isinstance(value, str) else ""


def _strings(payload: dict[str, object], key: str) -> list[str]:
    value = _nested(payload, key)
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        baseline = _string(payload, "baseline_output")
        candidate = _string(payload, "candidate_output") or (
            payload.get("message").strip() if isinstance(payload.get("message"), str) else ""
        )
        expected_phrases = _strings(payload, "expected_phrases")
        forbidden_phrases = _strings(payload, "forbidden_phrases")

        findings: list[dict[str, str]] = []
        candidate_lower = candidate.lower()
        for phrase in expected_phrases:
            if phrase.lower() not in candidate_lower:
                findings.append({"severity": "fail", "message": f"Missing expected phrase: {phrase}"})
        for phrase in forbidden_phrases:
            if phrase.lower() in candidate_lower:
                findings.append({"severity": "fail", "message": f"Found forbidden phrase: {phrase}"})
        if baseline and candidate:
            baseline_len = len(baseline.split())
            candidate_len = len(candidate.split())
            if baseline_len and candidate_len < max(3, int(baseline_len * 0.5)):
                findings.append({"severity": "warn", "message": "Candidate is less than half the baseline length."})
            if baseline.strip() == candidate.strip():
                findings.append({"severity": "info", "message": "Candidate exactly matches the baseline output."})
        if not candidate:
            findings.append({"severity": "fail", "message": "No candidate output was provided."})

        failed = any(item["severity"] == "fail" for item in findings)
        summary = "Regression review failed." if failed else "Regression review passed with deterministic checks."
        json.dump(
            {
                "result": {
                    "passed": not failed,
                    "findings": findings,
                    "expected_phrases_checked": expected_phrases,
                    "forbidden_phrases_checked": forbidden_phrases,
                    "summary": summary,
                },
                "summary": summary,
                "error": None,
            },
            sys.stdout,
        )
        return 0
    except Exception as exc:
        json.dump({"result": None, "error": str(exc)}, sys.stdout)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
