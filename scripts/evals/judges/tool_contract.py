#!/usr/bin/env python3
"""Judge benchmark outputs against both text answers and tool-usage contracts."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent


def _load_workspace_artifact_module():
    module_name = "_workspace_artifact_judge_for_tool_contract"
    spec = importlib.util.spec_from_file_location(module_name, _SCRIPT_DIR / "workspace_artifact.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("Failed to load workspace_artifact judge module.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_WORKSPACE_ARTIFACT = _load_workspace_artifact_module()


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
    dev_task_contract = _dev_task_contract(case)
    tool_summary = _tool_summary(output)
    run_event_summary = _run_event_summary(output)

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

        max_invocations = _tool_invocation_requirements(tool_contract.get("max_tool_invocations"))
        over_invoked = {
            name: maximum
            for name, maximum in max_invocations.items()
            if tool_summary["tool_counts"].get(name, 0) > maximum
        }
        if over_invoked:
            failures.append("max_tool_invocations_exceeded")

        required_run_events = _required_run_events(tool_contract.get("required_run_events"))
        if required_run_events:
            missing_run_events = [
                requirement
                for requirement in required_run_events
                if not _run_event_requirement_satisfied(
                    requirement=requirement,
                    events=run_event_summary["events"],
                )
            ]
            if missing_run_events:
                failures.append("required_run_events_not_met")
    elif not actual:
        failures.append("missing_tool_contract_and_actual_text")

    if dev_task_contract:
        failures.extend(_validate_dev_task_contract(output=output, contract=dev_task_contract))

    result = {
        "status": "passed" if not failures else "failed",
        "mode": mode,
        "reference_answer": reference,
        "actual_text": actual,
        "tool_contract": tool_contract,
        "dev_task_contract": dev_task_contract,
        "tool_summary": tool_summary,
        "run_event_summary": {
            "count": run_event_summary["count"],
            "event_types": run_event_summary["event_types"],
        },
        "dev_task_summary": _dev_task_summary(output),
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


def _dev_task_contract(case: dict[str, Any]) -> dict[str, Any]:
    direct = case.get("dev_task_contract")
    if isinstance(direct, dict):
        return direct
    source_record = case.get("source_record")
    if isinstance(source_record, dict):
        nested = source_record.get("dev_task_contract")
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


def _run_event_summary(output: dict[str, Any]) -> dict[str, Any]:
    events = _collect_run_events(output)
    event_types = [
        event_type
        for event_type in (
            _string_or_none(event.get("event_type")) if isinstance(event, dict) else None
            for event in events
        )
        if event_type
    ]
    return {
        "count": len(events),
        "event_types": event_types,
        "events": events,
    }


def _dev_task_summary(output: dict[str, Any]) -> dict[str, Any]:
    dev_tasks = output.get("dev_tasks")
    if not isinstance(dev_tasks, list):
        return {"count": 0, "task_ids": []}
    task_ids = [
        task_id
        for task_id in (
            _string_or_none(task.get("task_id")) if isinstance(task, dict) else None
            for task in dev_tasks
        )
        if task_id
    ]
    return {
        "count": len(task_ids),
        "task_ids": task_ids,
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


def _collect_run_events(output: dict[str, Any]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for run_detail in _collect_run_details(output):
        raw_events = run_detail.get("events")
        if not isinstance(raw_events, list):
            continue
        events.extend(event for event in raw_events if isinstance(event, dict))
    return events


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


def _validate_dev_task_contract(*, output: dict[str, Any], contract: dict[str, Any]) -> list[str]:
    dev_tasks = output.get("dev_tasks")
    if not isinstance(dev_tasks, list) or not dev_tasks:
        return ["missing_dev_tasks"]

    required_target_paths = _string_list(contract.get("required_target_paths"))
    task = _select_matching_dev_task(dev_tasks=dev_tasks, required_target_paths=required_target_paths)
    if task is None:
        return ["missing_matching_dev_task"]

    failures: list[str] = []
    final = _extract_dict(task.get("final")) or {}
    created = _extract_dict(task.get("created")) or {}
    actual_status = _string_or_none(final.get("status"))
    expected_status = _string_or_none(contract.get("expected_status"))
    if expected_status and actual_status != expected_status:
        failures.append("dev_task_status_mismatch")

    actual_target_paths = _string_list(task.get("target_paths")) or _string_list(created.get("target_paths"))
    if required_target_paths and not set(required_target_paths).issubset(set(actual_target_paths)):
        failures.append("dev_task_target_paths_mismatch")

    required_acceptance_criteria = _normalized_acceptance_criteria(contract.get("required_acceptance_criteria"))
    actual_acceptance_criteria = _normalized_acceptance_criteria(created.get("acceptance_criteria"))
    if required_acceptance_criteria and not set(required_acceptance_criteria).issubset(set(actual_acceptance_criteria)):
        failures.append("dev_task_acceptance_criteria_mismatch")

    artifacts = task.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        failures.append("dev_task_missing_artifacts")

    artifact_contents = task.get("artifact_contents")
    if not isinstance(artifact_contents, list) or not artifact_contents:
        failures.append("dev_task_missing_artifact_contents")

    workspace_path = _workspace_path_from_dev_task(task)
    if workspace_path is None or not workspace_path.exists():
        failures.append("dev_task_missing_workspace_path")
        return failures

    workspace_failures = _WORKSPACE_ARTIFACT._validate_workspace(  # noqa: SLF001
        case={
            "artifact_expectations": {
                "required_files": _string_list(contract.get("required_workspace_files")),
                "exact_files": _string_dict(contract.get("exact_files")),
                "json_files": _dict_dict(contract.get("json_files")),
                "yaml_files": _dict_dict(contract.get("yaml_files")),
                "pptx_expectations": _string_list_dict(contract.get("pptx_expectations")),
                "command_checks": _command_checks(contract.get("command_checks")),
            }
        },
        workspace_path=workspace_path,
    )
    failures.extend(f"workspace_{failure}" for failure in workspace_failures)
    return failures


def _select_matching_dev_task(
    *,
    dev_tasks: list[Any],
    required_target_paths: list[str],
) -> dict[str, Any] | None:
    for task in dev_tasks:
        if not isinstance(task, dict):
            continue
        target_paths = _string_list(task.get("target_paths"))
        if required_target_paths and not set(required_target_paths).issubset(set(target_paths)):
            continue
        return task
    return None


def _workspace_path_from_dev_task(task: dict[str, Any]) -> Path | None:
    for container_name in ("final", "created"):
        container = task.get(container_name)
        if isinstance(container, dict):
            value = container.get("workspace_path")
            if isinstance(value, str) and value:
                return Path(value)
    value = task.get("workspace_path")
    if isinstance(value, str) and value:
        return Path(value)
    return None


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


def _normalized_acceptance_criteria(value: Any) -> list[str]:
    return [_normalize_acceptance_criterion(item) for item in _string_list(value)]


def _normalize_acceptance_criterion(value: str) -> str:
    return value.strip().rstrip(".")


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


def _required_run_events(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _run_event_requirement_satisfied(*, requirement: dict[str, Any], events: list[dict[str, Any]]) -> bool:
    for event in events:
        if _event_matches_requirement(event=event, requirement=requirement):
            return True
    return False


def _event_matches_requirement(*, event: dict[str, Any], requirement: dict[str, Any]) -> bool:
    expected_event_type = requirement.get("event_type")
    if expected_event_type is not None and event.get("event_type") != expected_event_type:
        return False

    expected_category = requirement.get("category")
    if expected_category is not None and event.get("category") != expected_category:
        return False

    expected_payload = requirement.get("payload")
    if expected_payload is not None and not _json_subset_matches(expected_payload, event.get("payload")):
        return False

    return True


def _json_subset_matches(expected: Any, actual: Any) -> bool:
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        return all(
            isinstance(key, str) and key in actual and _json_subset_matches(value, actual[key])
            for key, value in expected.items()
        )
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) < len(expected):
            return False
        return all(_json_subset_matches(value, actual[index]) for index, value in enumerate(expected))
    return actual == expected


def _string_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _string_list_dict(value: Any) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        return {}
    result: dict[str, list[str]] = {}
    for key, raw_items in value.items():
        if not isinstance(key, str) or not key or not isinstance(raw_items, list):
            continue
        items = [item for item in raw_items if isinstance(item, str) and item]
        if items:
            result[key] = items
    return result


def _string_dict(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        key: item
        for key, item in value.items()
        if isinstance(key, str) and key and isinstance(item, str)
    }


def _dict_dict(value: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(value, dict):
        return {}
    return {
        key: item
        for key, item in value.items()
        if isinstance(key, str) and key and isinstance(item, dict)
    }


def _command_checks(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    normalized: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        command = item.get("command")
        if not isinstance(command, list) or not command or not all(isinstance(arg, str) and arg for arg in command):
            continue
        normalized.append(item)
    return normalized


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
