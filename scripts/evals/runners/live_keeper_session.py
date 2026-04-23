#!/usr/bin/env python3
"""Run one benchmark prompt through a live OpenHive Keeper web-direct session."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from live_api import LiveApiClient, expect_success, request_json_with_retry  # noqa: E402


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

    turn_results: list[dict[str, Any]] = [
        _build_turn_result(
            request_text=turns[0],
            session_detail=created_session,
            client=client,
            project_id=project_id,
        )
    ]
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
        turn_results.append(
            _build_turn_result(
                request_text=turn,
                session_detail=session_detail,
                client=client,
                project_id=project_id,
            )
        )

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


def _require_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise RuntimeError(f"Expected non-empty string for {field_name}")
    return value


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
