#!/usr/bin/env python3
"""Judge benchmark outputs against both text answers and tool-usage contracts."""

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
    tool_contract = _tool_contract(case)
    tool_summary = _tool_summary(output)

    failures: list[str] = []
    if isinstance(reference, str) and reference:
        normalized_reference = _normalize(reference)
        normalized_actual = _normalize(actual)
        text_passed = (
            normalized_actual == normalized_reference
            if mode == "exact"
            else normalized_reference in normalized_actual
        )
        if not text_passed:
            failures.append("reference_answer_mismatch")
    elif not actual:
        failures.append("missing_actual_text")

    if tool_contract:
        min_tool_calls = _non_negative_int(tool_contract.get("min_tool_calls"), default=0)
        if tool_summary["total_tool_calls"] < min_tool_calls:
            failures.append("tool_call_count_too_low")

        expected_tools = _string_list(tool_contract.get("expected_tools"))
        missing_tools = [name for name in expected_tools if tool_summary["tool_counts"].get(name, 0) <= 0]
        if missing_tools:
            failures.append("missing_expected_tools")

        required_invocations = _tool_invocation_requirements(tool_contract.get("required_tool_invocations"))
        under_invoked = {
            name: minimum
            for name, minimum in required_invocations.items()
            if tool_summary["tool_counts"].get(name, 0) < minimum
        }
        if under_invoked:
            failures.append("required_tool_invocations_not_met")
    elif not actual:
        failures.append("missing_tool_contract_and_actual_text")

    result = {
        "status": "passed" if not failures else "failed",
        "mode": mode,
        "reference_answer": reference,
        "actual_text": actual,
        "tool_contract": tool_contract,
        "tool_summary": tool_summary,
        "failures": failures,
    }
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return result


def _tool_contract(case: dict[str, Any]) -> dict[str, Any]:
    direct = case.get("tool_contract")
    if isinstance(direct, dict):
        return direct
    source_record = case.get("source_record")
    if isinstance(source_record, dict):
        nested = source_record.get("tool_contract")
        if isinstance(nested, dict):
            return nested
    return {}


def _tool_summary(output: dict[str, Any]) -> dict[str, Any]:
    run_details = _collect_run_details(output)
    trace_details = _collect_trace_details(output)
    tool_counts: dict[str, int] = {}

    for trace_detail in trace_details:
        spans = trace_detail.get("spans")
        if not isinstance(spans, list):
            continue
        for span in spans:
            if not isinstance(span, dict):
                continue
            if span.get("operation") != "tool.execute":
                continue
            attributes = span.get("attributes")
            if not isinstance(attributes, dict):
                continue
            tool_name = attributes.get("tool_name")
            if not isinstance(tool_name, str) or not tool_name:
                continue
            tool_counts[tool_name] = tool_counts.get(tool_name, 0) + 1

    trace_total_tool_calls = sum(tool_counts.values())
    total_tool_calls = 0
    for run_detail in run_details:
        raw_total = run_detail.get("tool_calls")
        if isinstance(raw_total, int) and raw_total >= 0:
            total_tool_calls += raw_total
    total_tool_calls = max(total_tool_calls, trace_total_tool_calls)

    return {
        "total_tool_calls": total_tool_calls,
        "tool_counts": tool_counts,
        "has_run_detail": bool(run_details),
        "has_trace_detail": bool(trace_details),
        "run_detail_count": len(run_details),
        "trace_detail_count": len(trace_details),
    }


def _collect_run_details(output: dict[str, Any]) -> list[dict[str, Any]]:
    turn_results = output.get("conversation_turns")
    if isinstance(turn_results, list):
        details = [
            detail
            for detail in (
                _extract_dict(turn.get("run_detail"))
                for turn in turn_results
                if isinstance(turn, dict)
            )
            if detail
        ]
        if details:
            return details
    detail = _extract_dict(output.get("run_detail"))
    return [detail] if detail else []


def _collect_trace_details(output: dict[str, Any]) -> list[dict[str, Any]]:
    turn_results = output.get("conversation_turns")
    if isinstance(turn_results, list):
        details = [
            detail
            for detail in (
                _extract_dict(turn.get("trace_detail"))
                for turn in turn_results
                if isinstance(turn, dict)
            )
            if detail
        ]
        if details:
            return details
    detail = _extract_dict(output.get("trace_detail"))
    return [detail] if detail else []


def _extract_dict(value: Any) -> dict[str, Any] | None:
    return value if isinstance(value, dict) else None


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


def _non_negative_int(value: Any, *, default: int) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int) and value >= 0:
        return value
    return default


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item]


def _tool_invocation_requirements(value: Any) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    result: dict[str, int] = {}
    for key, raw_minimum in value.items():
        if not isinstance(key, str) or not key:
            continue
        minimum = _non_negative_int(raw_minimum, default=-1)
        if minimum >= 0:
            result[key] = minimum
    return result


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
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
