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

from common import resolve_live_runtime_projects_root  # noqa: E402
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
    template_context = _template_context()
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
    _sync_room_extension_state(
        client=client,
        case=case,
        project_id=project_id,
        room_id=effective_room_id,
    )
    _sync_room_skill_state(
        case=case,
        project_id=project_id,
        room_id=effective_room_id,
    )

    turn_results: list[dict[str, Any]] = []
    room_detail: dict[str, Any] | None = None
    for turn in _conversation_turns(
        case=case,
        default_sender_id=sender_id,
        default_sender_name=sender_name,
        template_context=template_context,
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
        latest_reply = _latest_reply(room_detail.get("messages", []))
        turn_results.append(
            {
                "request": turn,
                "message_count": room_detail.get("message_count"),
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
        )

    if room_detail is None:
        raise RuntimeError("Local chat runner expected at least one conversation turn.")
    messages = room_detail.get("messages", [])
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
        "room_id": effective_room_id,
        "created_room": created_room,
        "conversation_turns": turn_results,
        "transcript_session_id": room_detail.get("transcript_session_id"),
        "latest_reply": latest_reply,
        "message_count": room_detail.get("message_count"),
        "messages": messages,
        "run_detail": run_detail,
        "trace_detail": trace_detail,
    }
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
    return payload


def _conversation_turns(
    *,
    case: dict[str, Any],
    default_sender_id: str,
    default_sender_name: str,
    template_context: dict[str, str],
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
                "content_text": _render_case_string(_require_string(case.get("prompt"), "prompt"), template_context),
            }
        ]

    turns: list[dict[str, str]] = []
    for index, raw_turn in enumerate(raw_turns, start=1):
        if isinstance(raw_turn, str):
            turns.append(
                {
                    "sender_id": default_sender_id,
                    "sender_name": default_sender_name,
                    "content_text": _render_case_string(
                        _require_string(raw_turn, f"conversation[{index}]"),
                        template_context,
                    ),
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
                "content_text": _render_case_string(
                    _require_string(raw_turn.get("content_text"), f"conversation[{index}].content_text"),
                    template_context,
                ),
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


def _sync_room_skill_state(*, case: dict[str, Any], project_id: str, room_id: str) -> None:
    config_path = resolve_live_runtime_projects_root(root=Path(__file__).resolve().parents[3]) / project_id / "groups" / f"webgrp:{room_id}" / "config.yaml"
    if not config_path.exists():
        return

    try:
        import yaml
    except Exception as exc:  # pragma: no cover - yaml is a project dependency
        raise RuntimeError("PyYAML is required to normalize Local Chat room skill state.") from exc

    raw_skills = case.get("scout_installed_skills")
    if not isinstance(raw_skills, list):
        source_record = case.get("source_record")
        if isinstance(source_record, dict):
            raw_skills = source_record.get("scout_installed_skills")
    skill_entries = _normalized_room_skill_entries(raw_skills)

    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(config, dict):
        raise RuntimeError(f"Expected mapping in Local Chat room config: {config_path}")
    config["installed_skills"] = skill_entries
    config_path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")


def _sync_room_extension_state(
    *,
    client: LiveApiClient,
    case: dict[str, Any],
    project_id: str,
    room_id: str,
) -> None:
    if _case_requires_tool(case, "search_live"):
        _ensure_builtin_extension_active_for_room(
            client=client,
            project_id=project_id,
            room_id=room_id,
            extension_id="plugin.live.search",
        )
        return
    if not _room_has_enabled_extension(project_id=project_id, room_id=room_id, extension_id="plugin.live.search"):
        return
    _revoke_builtin_extension_for_room(
        client=client,
        project_id=project_id,
        room_id=room_id,
        extension_id="plugin.live.search",
    )


def _case_requires_tool(case: dict[str, Any], tool_name: str) -> bool:
    tool_contract = case.get("tool_contract")
    if not isinstance(tool_contract, dict):
        source_record = case.get("source_record")
        if isinstance(source_record, dict):
            tool_contract = source_record.get("tool_contract")
    if not isinstance(tool_contract, dict):
        return False

    expected_tools = tool_contract.get("expected_tools")
    if isinstance(expected_tools, list) and tool_name in expected_tools:
        return True
    required_invocations = tool_contract.get("required_tool_invocations")
    return isinstance(required_invocations, dict) and tool_name in required_invocations


def _room_has_enabled_extension(*, project_id: str, room_id: str, extension_id: str) -> bool:
    config_path = resolve_live_runtime_projects_root(root=Path(__file__).resolve().parents[3]) / project_id / "groups" / f"webgrp:{room_id}" / "config.yaml"
    if not config_path.exists():
        return False

    try:
        import yaml
    except Exception as exc:  # pragma: no cover - yaml is a project dependency
        raise RuntimeError("PyYAML is required to inspect Local Chat room extension state.") from exc

    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(config, dict):
        return False
    enabled_extensions = config.get("enabled_extensions", [])
    if not isinstance(enabled_extensions, list):
        return False
    return extension_id in enabled_extensions


def _ensure_builtin_extension_active_for_room(
    *,
    client: LiveApiClient,
    project_id: str,
    room_id: str,
    extension_id: str,
) -> None:
    catalog_response = expect_success(
        request_json_with_retry(
            client,
            "GET",
            f"/api/extensions/catalog?q={extension_id}",
            context=f"resolve builtin extension {extension_id}",
        ),
        context=f"resolve builtin extension {extension_id}",
    )
    items = catalog_response.get("items")
    if not isinstance(items, list):
        raise RuntimeError(f"Extension catalog response for {extension_id!r} did not include an items list.")
    catalog_entry = next(
        (
            item
            for item in items
            if isinstance(item, dict)
            and item.get("extension_id") == extension_id
            and item.get("source_id") == "builtin"
        ),
        None,
    )
    if catalog_entry is None:
        raise RuntimeError(f"Built-in extension {extension_id!r} was not found in the local catalog.")

    version = catalog_entry.get("version")
    if not isinstance(version, str) or not version:
        raise RuntimeError(f"Built-in extension {extension_id!r} did not expose a catalog version.")

    expect_success(
        request_json_with_retry(
            client,
            "POST",
            "/api/extensions/install",
            payload={
                "source_id": "builtin",
                "extension_id": extension_id,
                "version": version,
            },
            context=f"install builtin extension {extension_id}",
        ),
        context=f"install builtin extension {extension_id}",
    )
    expect_success(
        request_json_with_retry(
            client,
            "POST",
            f"/api/extensions/{extension_id}/enable",
            payload={"enabled": True},
            context=f"enable builtin extension {extension_id}",
        ),
        context=f"enable builtin extension {extension_id}",
    )
    expect_success(
        request_json_with_retry(
            client,
            "POST",
            "/api/extensions/assign",
            payload={
                "project_id": project_id,
                "extension_id": extension_id,
                "version": version,
                "assignment_type": "agent",
                "agent_id": f"scout:{project_id}:{room_id}",
            },
            context=f"assign builtin extension {extension_id} to scout room",
        ),
        context=f"assign builtin extension {extension_id} to scout room",
    )


def _revoke_builtin_extension_for_room(
    *,
    client: LiveApiClient,
    project_id: str,
    room_id: str,
    extension_id: str,
) -> None:
    response = request_json_with_retry(
        client,
        "POST",
        "/api/extensions/unassign",
        payload={
            "project_id": project_id,
            "extension_id": extension_id,
            "assignment_type": "agent",
            "agent_id": f"scout:{project_id}:{room_id}",
        },
        context=f"unassign builtin extension {extension_id} from scout room",
    )
    if response.status == 404:
        return
    expect_success(
        response,
        context=f"unassign builtin extension {extension_id} from scout room",
    )


def _normalized_room_skill_entries(raw_skills: object) -> list[dict[str, str]]:
    if not isinstance(raw_skills, list):
        return []

    normalized: list[dict[str, str]] = []
    for entry in raw_skills:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if not isinstance(name, str) or not name:
            continue
        normalized_entry: dict[str, str] = {"name": name}
        for key in ("version", "source", "template_name"):
            value = entry.get(key)
            if isinstance(value, str) and value:
                normalized_entry[key] = value
        normalized.append(normalized_entry)
    return normalized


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
