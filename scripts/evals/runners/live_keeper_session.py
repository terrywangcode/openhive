#!/usr/bin/env python3
"""Run one benchmark prompt through a live OpenHive Keeper web-direct session."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

SCRIPT_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from live_api import expect_list, expect_success, request_json_with_retry, LiveApiClient  # noqa: E402,I001


_DEV_TASK_TERMINAL_STATUSES = {"applied", "rejected", "failed", "completed", "cancelled", "awaiting_approval"}


def run_case(
    *,
    case_file: Path,
    output_file: Path,
    api_base_url: str,
    username: str,
    password: str,
    project_id: str,
    timeout_sec: float,
) -> dict[str, Any]:
    case = json.loads(case_file.read_text(encoding="utf-8"))
    template_context = _template_context()
    effective_timeout_sec = _effective_timeout_sec(case=case, default_timeout_sec=timeout_sec)
    client = LiveApiClient(
        base_url=api_base_url,
        username=username,
        password=password,
        timeout_sec=effective_timeout_sec,
    )
    client.login()

    turns = _conversation_turns(case=case, template_context=template_context)
    if not turns:
        raise RuntimeError("Keeper session runner expected at least one conversation turn.")
    known_dev_task_ids = _maybe_list_dev_task_ids(client=client, project_id=project_id)
    captured_dev_task_ids: set[str] = set()
    dev_tasks: list[dict[str, Any]] = []

    created_session = expect_success(
        request_json_with_retry(
            client,
            "POST",
            f"/api/projects/{project_id}/keeper-sessions",
            payload={"content_text": turns[0]},
            context="create keeper web session",
        ),
        context="create keeper web session",
    )
    effective_session_id = _require_string(created_session.get("session_id"), "session_id")

    first_turn_result = _build_turn_result(
        request_text=turns[0],
        session_detail=created_session,
        client=client,
        project_id=project_id,
    )
    turn_results: list[dict[str, Any]] = [first_turn_result]
    captured_tasks, known_dev_task_ids = _capture_turn_dev_tasks(
        client=client,
        project_id=project_id,
        turn_result=first_turn_result,
        known_dev_task_ids=known_dev_task_ids,
        captured_dev_task_ids=captured_dev_task_ids,
        timeout_sec=effective_timeout_sec,
    )
    dev_tasks.extend(captured_tasks)
    session_detail = created_session
    for turn in turns[1:]:
        session_detail = expect_success(
            request_json_with_retry(
                client,
                "POST",
                f"/api/projects/{project_id}/sessions/{effective_session_id}/messages",
                payload={"content_text": turn},
                context="post keeper session message",
            ),
            context="post keeper session message",
        )
        turn_result = _build_turn_result(
            request_text=turn,
            session_detail=session_detail,
            client=client,
            project_id=project_id,
        )
        turn_results.append(turn_result)
        captured_tasks, known_dev_task_ids = _capture_turn_dev_tasks(
            client=client,
            project_id=project_id,
            turn_result=turn_result,
            known_dev_task_ids=known_dev_task_ids,
            captured_dev_task_ids=captured_dev_task_ids,
            timeout_sec=effective_timeout_sec,
        )
        dev_tasks.extend(captured_tasks)

    messages = session_detail.get("messages", [])
    latest_reply = _latest_reply(messages)
    run_detail = _maybe_fetch_run_detail(
        client=client,
        project_id=project_id,
        latest_reply=latest_reply,
    )
    trace_detail = _maybe_fetch_trace_detail(
        client=client,
        project_id=project_id,
        latest_reply=latest_reply,
    )
    payload = {
        "benchmark": case.get("benchmark"),
        "benchmark_case_id": case.get("benchmark_case_id"),
        "project_id": project_id,
        "session_id": effective_session_id,
        "created_session": created_session,
        "conversation_turns": turn_results,
        "latest_reply": latest_reply,
        "message_count": session_detail.get("message_count"),
        "messages": messages,
        "run_detail": run_detail,
        "trace_detail": trace_detail,
        "dev_tasks": dev_tasks,
    }
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
    return payload


def _conversation_turns(*, case: dict[str, Any], template_context: dict[str, str]) -> list[str]:
    raw_turns = case.get("conversation")
    if not isinstance(raw_turns, list):
        source_record = case.get("source_record")
        if isinstance(source_record, dict):
            raw_turns = source_record.get("conversation")
    if not isinstance(raw_turns, list) or not raw_turns:
        return [_render_case_string(_require_string(case.get("prompt"), "prompt"), template_context)]

    turns: list[str] = []
    for index, raw_turn in enumerate(raw_turns, start=1):
        if isinstance(raw_turn, str):
            turns.append(_render_case_string(_require_string(raw_turn, f"conversation[{index}]"), template_context))
            continue
        if not isinstance(raw_turn, dict):
            raise RuntimeError(f"Expected string or object for conversation[{index}]")
        turns.append(
            _render_case_string(
                _require_string(raw_turn.get("content_text"), f"conversation[{index}].content_text"),
                template_context,
            )
        )
    return turns


def _latest_reply(messages: Any) -> dict[str, Any] | None:
    if not isinstance(messages, list):
        return None
    for message in reversed(messages):
        if isinstance(message, dict) and message.get("role") in {"assistant", "tool"}:
            return message
    return None


def _build_turn_result(
    *,
    request_text: str,
    session_detail: dict[str, Any],
    client: LiveApiClient,
    project_id: str,
) -> dict[str, Any]:
    latest_reply = _latest_reply(session_detail.get("messages", []))
    return {
        "request": {"content_text": request_text},
        "message_count": session_detail.get("message_count"),
        "latest_reply": latest_reply,
        "run_detail": _maybe_fetch_run_detail(
            client=client,
            project_id=project_id,
            latest_reply=latest_reply,
        ),
        "trace_detail": _maybe_fetch_trace_detail(
            client=client,
            project_id=project_id,
            latest_reply=latest_reply,
        ),
    }


def _capture_turn_dev_tasks(
    *,
    client: LiveApiClient,
    project_id: str,
    turn_result: dict[str, Any],
    known_dev_task_ids: set[str] | None,
    captured_dev_task_ids: set[str],
    timeout_sec: float,
) -> tuple[list[dict[str, Any]], set[str] | None]:
    trace_detail = turn_result.get("trace_detail")
    if not _trace_has_tool(trace_detail, "start_dev_task"):
        return [], known_dev_task_ids

    current_tasks = _list_dev_tasks(client=client, project_id=project_id)
    current_ids = {
        task_id
        for task_id in (_string_or_none(item.get("id")) for item in current_tasks)
        if task_id
    }

    if known_dev_task_ids is None:
        new_tasks = [
            item
            for item in current_tasks
            if (task_id := _string_or_none(item.get("id"))) is not None and task_id not in captured_dev_task_ids
        ]
        if len(new_tasks) != 1:
            raise RuntimeError(
                "Keeper trace used start_dev_task, but the runner could not recover a unique dev task without a "
                "baseline task list."
            )
    else:
        new_tasks = [
            item
            for item in current_tasks
            if (task_id := _string_or_none(item.get("id"))) is not None
            and task_id not in known_dev_task_ids
            and task_id not in captured_dev_task_ids
        ]
    if not new_tasks:
        raise RuntimeError("Keeper trace used start_dev_task, but the runner could not recover a new dev task.")

    captured: list[dict[str, Any]] = []
    for task in new_tasks:
        task_id = _require_string(task.get("id"), "dev_task.id")
        captured_dev_task_ids.add(task_id)
        captured.append(
            _capture_dev_task(
                client=client,
                project_id=project_id,
                task_id=task_id,
                timeout_sec=timeout_sec,
            )
        )
    return captured, current_ids


def _require_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise RuntimeError(f"Expected non-empty string for {field_name}")
    return value


def _string_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _effective_timeout_sec(*, case: dict[str, Any], default_timeout_sec: float) -> float:
    raw_timeout = case.get("timeout_sec")
    if isinstance(raw_timeout, (int, float)) and raw_timeout > 0:
        return max(default_timeout_sec, float(raw_timeout))
    return default_timeout_sec


def _template_context() -> dict[str, str]:
    root = Path(__file__).resolve().parents[3]
    return {
        "repo_root": str(root),
        "artifacts_root": str(root / ".artifacts"),
    }


def _render_case_string(value: str, context: dict[str, str]) -> str:
    rendered = value
    for key, replacement in context.items():
        rendered = rendered.replace(f"{{{key}}}", replacement)
    return rendered


def _list_dev_task_ids(*, client: LiveApiClient, project_id: str) -> set[str]:
    tasks = _list_dev_tasks(client=client, project_id=project_id)
    return {task_id for task_id in (_string_or_none(item.get("id")) for item in tasks) if task_id}


def _maybe_list_dev_task_ids(*, client: LiveApiClient, project_id: str) -> set[str] | None:
    try:
        return _list_dev_task_ids(client=client, project_id=project_id)
    except Exception:
        return None


def _list_dev_tasks(*, client: LiveApiClient, project_id: str) -> list[dict[str, Any]]:
    return expect_list(
        request_json_with_retry(
            client,
            "GET",
            f"/api/projects/{project_id}/dev-tasks?limit=200",
            context="list project dev tasks",
        ),
        context="list project dev tasks",
    )


def _trace_has_tool(trace_detail: Any, tool_name: str) -> bool:
    if not isinstance(trace_detail, dict):
        return False
    spans = trace_detail.get("spans")
    if not isinstance(spans, list):
        return False
    for span in spans:
        if not isinstance(span, dict) or span.get("operation") != "tool.execute":
            continue
        attributes = span.get("attributes")
        if isinstance(attributes, dict) and attributes.get("tool_name") == tool_name:
            return True
    return False


def _capture_dev_task(
    *,
    client: LiveApiClient,
    project_id: str,
    task_id: str,
    timeout_sec: float,
) -> dict[str, Any]:
    created = expect_success(
        request_json_with_retry(
            client,
            "GET",
            f"/api/projects/{project_id}/dev-tasks/{task_id}",
            context=f"fetch dev task {task_id}",
        ),
        context=f"fetch dev task {task_id}",
    )
    current = created
    started_at = time.monotonic()
    while _string_or_none(current.get("status")) not in _DEV_TASK_TERMINAL_STATUSES:
        if time.monotonic() - started_at > timeout_sec:
            raise RuntimeError(f"Dev task {task_id} did not reach a reviewable status before the timeout.")
        time.sleep(1.0)
        current = expect_success(
            request_json_with_retry(
                client,
                "GET",
                f"/api/projects/{project_id}/dev-tasks/{task_id}",
                context=f"poll dev task {task_id}",
            ),
            context=f"poll dev task {task_id}",
        )

    artifacts = expect_list(
        request_json_with_retry(
            client,
            "GET",
            f"/api/projects/{project_id}/dev-tasks/{task_id}/artifacts",
            context=f"list dev task artifacts {task_id}",
        ),
        context=f"list dev task artifacts {task_id}",
    )
    runtime_events = expect_success(
        request_json_with_retry(
            client,
            "GET",
            f"/api/projects/{project_id}/dev-tasks/{task_id}/runtime-events",
            context=f"list dev task runtime events {task_id}",
        ),
        context=f"list dev task runtime events {task_id}",
    )
    return {
        "task_id": task_id,
        "created": created,
        "final": current,
        "artifacts": artifacts,
        "artifact_contents": _artifact_contents(
            client=client,
            project_id=project_id,
            task_id=task_id,
            artifacts=artifacts,
        ),
        "runtime_events": runtime_events,
        "workspace_path": (
            _string_or_none(current.get("workspace_path")) or _string_or_none(created.get("workspace_path"))
        ),
        "target_paths": _string_list(current.get("target_paths")) or _string_list(created.get("target_paths")),
    }


def _artifact_contents(
    *,
    client: LiveApiClient,
    project_id: str,
    task_id: str,
    artifacts: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    for artifact in artifacts:
        artifact_id = artifact.get("artifact_id")
        if not isinstance(artifact_id, str) or not artifact_id:
            continue
        response = request_json_with_retry(
            client,
            "GET",
            (
                f"/api/projects/{project_id}/dev-tasks/{task_id}/artifacts/content"
                f"?artifact_id={quote(artifact_id, safe='')}"
            ),
            context=f"read dev task artifact {artifact_id}",
        )
        if response.status < 200 or response.status >= 300 or not isinstance(response.body, dict):
            payloads.append(
                {
                    "artifact_id": artifact_id,
                    "error": f"artifact content fetch failed: {response.status}",
                    "body": response.body,
                }
            )
            continue
        payloads.append(response.body)
    return payloads


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item]


def _maybe_fetch_run_detail(
    *,
    client: LiveApiClient,
    project_id: str,
    latest_reply: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(latest_reply, dict):
        return None
    run_id = latest_reply.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        return None
    response = request_json_with_retry(
        client,
        "GET",
        f"/api/projects/{project_id}/runs/{run_id}",
        context="fetch run detail",
    )
    if response.status < 200 or response.status >= 300 or not isinstance(response.body, dict):
        return {
            "error": f"fetch run detail failed: {response.status}",
            "body": response.body,
        }
    return response.body


def _maybe_fetch_trace_detail(
    *,
    client: LiveApiClient,
    project_id: str,
    latest_reply: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(latest_reply, dict):
        return None
    trace_id = latest_reply.get("trace_id")
    if not isinstance(trace_id, str) or not trace_id:
        return None
    response = request_json_with_retry(
        client,
        "GET",
        f"/api/projects/{project_id}/traces/{trace_id}",
        context="fetch trace detail",
    )
    if response.status < 200 or response.status >= 300 or not isinstance(response.body, dict):
        return {
            "error": f"fetch trace detail failed: {response.status}",
            "body": response.body,
        }
    return response.body


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-file", required=True)
    parser.add_argument("--output-file", required=True)
    parser.add_argument("--api-base-url", default=os.environ.get("HIVE_API_BASE_URL", "http://127.0.0.1:8080"))
    default_username = (
        os.environ.get("HIVE_EVAL_USERNAME")
        or os.environ.get("HIVE_LIVE_ACCEPTANCE_ADMIN_USERNAME")
        or os.environ.get("HIVE_ADMIN_USERNAME")
        or "admin"
    )
    default_password = (
        os.environ.get("HIVE_EVAL_PASSWORD")
        or os.environ.get("HIVE_LIVE_ACCEPTANCE_ADMIN_PASSWORD")
        or os.environ.get("HIVE_ADMIN_PASSWORD")
        or "admin123"
    )
    parser.add_argument("--username", default=default_username)
    parser.add_argument("--password", default=default_password)
    parser.add_argument("--project-id", default=os.environ.get("HIVE_EVAL_PROJECT_ID", ""))
    parser.add_argument("--timeout-sec", type=float, default=float(os.environ.get("HIVE_EVAL_TIMEOUT_SEC", "15")))
    args = parser.parse_args(argv)

    if not args.project_id:
        raise SystemExit("--project-id or HIVE_EVAL_PROJECT_ID is required")

    payload = run_case(
        case_file=Path(args.case_file),
        output_file=Path(args.output_file),
        api_base_url=args.api_base_url,
        username=args.username,
        password=args.password,
        project_id=args.project_id,
        timeout_sec=args.timeout_sec,
    )
    print(json.dumps(payload, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
