#!/usr/bin/env python3
"""Run one benchmark prompt through a live OpenHive Local Chat room."""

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
    room_id: str | None,
    room_name: str,
    sender_id: str,
    sender_name: str,
    timeout_sec: float,
) -> dict[str, Any]:
    case = json.loads(case_file.read_text(encoding="utf-8"))
    effective_timeout_sec = _effective_timeout_sec(case=case, default_timeout_sec=timeout_sec)
    client = LiveApiClient(
        base_url=api_base_url,
        username=username,
        password=password,
        timeout_sec=effective_timeout_sec,
    )
    client.login()
    effective_room_id = room_id
    created_room = None
    if not effective_room_id:
        created_room = expect_success(
            request_json_with_retry(
                client,
                "POST",
                f"/api/projects/{project_id}/local-chat/rooms",
                payload={"room_name": room_name},
                context="create local chat room",
            ),
            context="create local chat room",
        )
        effective_room_id = _require_string(created_room.get("room_id"), "room_id")

    turn_results: list[dict[str, Any]] = []
    room_detail: dict[str, Any] | None = None
    for turn in _conversation_turns(
        case=case,
        default_sender_id=sender_id,
        default_sender_name=sender_name,
    ):
        room_detail = expect_success(
            request_json_with_retry(
                client,
                "POST",
                f"/api/projects/{project_id}/local-chat/rooms/{effective_room_id}/messages",
                payload=turn,
                context="post local chat room message",
            ),
            context="post local chat room message",
        )
        turn_results.append(
            {
                "request": turn,
                "message_count": room_detail.get("message_count"),
                "latest_reply": _latest_reply(room_detail.get("messages", [])),
            }
        )

    if room_detail is None:
        raise RuntimeError("Local chat runner expected at least one conversation turn.")
    messages = room_detail.get("messages", [])
    latest_reply = _latest_reply(messages)
    payload = {
        "benchmark": case.get("benchmark"),
        "benchmark_case_id": case.get("benchmark_case_id"),
        "project_id": project_id,
        "room_id": effective_room_id,
        "created_room": created_room,
        "conversation_turns": turn_results,
        "transcript_session_id": room_detail.get("transcript_session_id"),
        "latest_reply": latest_reply,
        "message_count": room_detail.get("message_count"),
        "messages": messages,
    }
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
    return payload


def _conversation_turns(
    *,
    case: dict[str, Any],
    default_sender_id: str,
    default_sender_name: str,
) -> list[dict[str, str]]:
    raw_turns = case.get("conversation")
    if not isinstance(raw_turns, list):
        source_record = case.get("source_record")
        if isinstance(source_record, dict):
            raw_turns = source_record.get("conversation")
    if not isinstance(raw_turns, list) or not raw_turns:
        return [
            {
                "sender_id": default_sender_id,
                "sender_name": default_sender_name,
                "content_text": _require_string(case.get("prompt"), "prompt"),
            }
        ]

    turns: list[dict[str, str]] = []
    for index, raw_turn in enumerate(raw_turns, start=1):
        if isinstance(raw_turn, str):
            turns.append(
                {
                    "sender_id": default_sender_id,
                    "sender_name": default_sender_name,
                    "content_text": _require_string(raw_turn, f"conversation[{index}]"),
                }
            )
            continue
        if not isinstance(raw_turn, dict):
            raise RuntimeError(f"Expected string or object for conversation[{index}]")
        turns.append(
            {
                "sender_id": _require_string(
                    raw_turn.get("sender_id", default_sender_id),
                    f"conversation[{index}].sender_id",
                ),
                "sender_name": _require_string(
                    raw_turn.get("sender_name", default_sender_name),
                    f"conversation[{index}].sender_name",
                ),
                "content_text": _require_string(raw_turn.get("content_text"), f"conversation[{index}].content_text"),
            }
        )
    return turns


def _latest_reply(messages: Any) -> dict[str, Any] | None:
    if not isinstance(messages, list):
        return None
    for message in reversed(messages):
        if isinstance(message, dict) and message.get("role") in {"assistant", "tool"}:
            return message
    return None


def _require_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise RuntimeError(f"Expected non-empty string for {field_name}")
    return value


def _effective_timeout_sec(*, case: dict[str, Any], default_timeout_sec: float) -> float:
    raw_timeout = case.get("timeout_sec")
    if isinstance(raw_timeout, (int, float)) and raw_timeout > 0:
        return max(default_timeout_sec, float(raw_timeout))
    return default_timeout_sec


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
    parser.add_argument("--room-id", default=os.environ.get("HIVE_EVAL_LOCAL_CHAT_ROOM_ID", ""))
    parser.add_argument("--room-name", default=os.environ.get("HIVE_EVAL_LOCAL_CHAT_ROOM_NAME", "Benchmark Eval"))
    parser.add_argument("--sender-id", default=os.environ.get("HIVE_EVAL_SENDER_ID", "benchmark-runner"))
    parser.add_argument("--sender-name", default=os.environ.get("HIVE_EVAL_SENDER_NAME", "Benchmark Runner"))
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
        room_id=args.room_id or None,
        room_name=args.room_name,
        sender_id=args.sender_id,
        sender_name=args.sender_name,
        timeout_sec=args.timeout_sec,
    )
    print(json.dumps(payload, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
