#!/usr/bin/env python3
"""Run one benchmark prompt through the live OpenHive sandbox dev-task API."""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import shutil
import sys
import tarfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

SCRIPT_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from live_api import LiveApiClient, expect_list, expect_success, request_json_with_retry  # noqa: E402,I001
from workspace_map import resolve_workspace_spec  # noqa: E402


TERMINAL_STATUSES = {"applied", "rejected", "failed", "completed", "cancelled"}


def run_case(
    *,
    case_file: Path,
    output_file: Path,
    api_base_url: str,
    username: str,
    password: str,
    project_id: str,
    backend: str,
    network_mode: str,
    auto_approve: bool,
    requested_by: str,
    requested_via_agent_id: str,
    timeout_sec: float,
    poll_interval_sec: float,
    workspace_root: str | None,
    workspace_map_path: str | None,
    upload_workspace_archive: bool,
) -> dict[str, Any]:
    case = json.loads(case_file.read_text(encoding="utf-8"))
    client = LiveApiClient(
        base_url=api_base_url,
        username=username,
        password=password,
        timeout_sec=timeout_sec,
    )
    client.login()

    workspace_spec = resolve_workspace_spec(
        case=case,
        workspace_root=workspace_root,
        workspace_map_path=workspace_map_path,
    )
    workspace_path = _string_or_none(workspace_spec.get("workspace_path"))
    staged_workspace_path = _stage_workspace_copy(
        source_workspace_path=workspace_path,
        output_file=output_file,
    )
    task_workspace_path = staged_workspace_path or workspace_path
    create_payload: dict[str, Any] = {
        "project_id": project_id,
        "requested_by": requested_by,
        "requested_via_agent_id": requested_via_agent_id,
        "backend": backend,
        "task_type": "modify_project_asset",
        "network_mode": network_mode,
        "target_paths": workspace_spec.get("target_paths") or _target_paths(case),
        "prompt": _require_string(case.get("prompt"), "prompt"),
        "acceptance_criteria": workspace_spec.get("acceptance_criteria") or _acceptance_criteria(case),
    }
    if task_workspace_path:
        create_payload["workspace_path"] = task_workspace_path
        should_upload_workspace = upload_workspace_archive or bool(workspace_spec.get("upload_workspace_archive"))
        if should_upload_workspace:
            create_payload["workspace_archive_b64"] = _workspace_archive_b64(Path(task_workspace_path))

    created = expect_success(
        request_json_with_retry(
            client,
            "POST",
            f"/api/projects/{project_id}/dev-tasks",
            payload=create_payload,
            context="create dev task",
        ),
        context="create dev task",
    )
    task_id = _require_string(created.get("id"), "task id")
    current = created
    started_at = time.monotonic()
    while current.get("status") not in TERMINAL_STATUSES and current.get("status") != "awaiting_approval":
        if time.monotonic() - started_at > timeout_sec:
            raise RuntimeError(f"Task {task_id} timed out before reaching a terminal status.")
        time.sleep(poll_interval_sec)
        current = expect_success(
            request_json_with_retry(
                client,
                "GET",
                f"/api/projects/{project_id}/dev-tasks/{task_id}",
                context="fetch dev task",
            ),
            context="fetch dev task",
        )

    approval_result = None
    approval_decision = _approval_decision(case=case, auto_approve=auto_approve)
    if current.get("status") == "awaiting_approval" and approval_decision is not None:
        approval_result = expect_success(
            request_json_with_retry(
                client,
                "POST",
                f"/api/projects/{project_id}/dev-tasks/{task_id}/approval",
                payload={
                    "approved": approval_decision,
                    "approved_by": requested_by,
                    "comment": "benchmark auto-approval" if approval_decision else "benchmark auto-rejection",
                },
                context="approve dev task" if approval_decision else "reject dev task",
            ),
            context="approve dev task" if approval_decision else "reject dev task",
        )
        current = approval_result

    artifacts = expect_list(
        request_json_with_retry(
            client,
            "GET",
            f"/api/projects/{project_id}/dev-tasks/{task_id}/artifacts",
            context="list dev task artifacts",
        ),
        context="list dev task artifacts",
    )
    artifact_contents = _artifact_contents(
        client=client,
        project_id=project_id,
        task_id=task_id,
        artifacts=artifacts,
    )
    runtime_events = expect_success(
        request_json_with_retry(
            client,
            "GET",
            f"/api/projects/{project_id}/dev-tasks/{task_id}/runtime-events",
            context="list dev task runtime events",
        ),
        context="list dev task runtime events",
    )
    payload = {
        "benchmark": case.get("benchmark"),
        "benchmark_case_id": case.get("benchmark_case_id"),
        "project_id": project_id,
        "task_id": task_id,
        "workspace_path": workspace_path,
        "requested_workspace_path": task_workspace_path,
        "workspace_source": workspace_spec.get("source"),
        "workspace_checkout_ref": workspace_spec.get("checkout_ref"),
        "created": created,
        "final": current,
        "approval_result": approval_result,
        "artifacts": artifacts,
        "artifact_contents": artifact_contents,
        "runtime_events": runtime_events,
    }
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
    return payload


def _approval_decision(*, case: dict[str, Any], auto_approve: bool) -> bool | None:
    explicit = _optional_bool(_case_setting(case, "auto_approve"))
    if explicit is not None:
        return explicit
    decision = _case_setting(case, "approval_decision")
    if isinstance(decision, str):
        normalized = decision.strip().lower()
        if normalized in {"approve", "approved", "apply"}:
            return True
        if normalized in {"reject", "rejected"}:
            return False
        if normalized in {"manual", "none"}:
            return None
    return True if auto_approve else None


def _case_setting(case: dict[str, Any], key: str) -> Any:
    for container_name in ("metadata", "source_record"):
        container = case.get(container_name)
        if isinstance(container, dict) and key in container:
            return container.get(key)
    return case.get(key)


def _optional_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes"}:
            return True
        if normalized in {"false", "0", "no"}:
            return False
    return None


def _target_paths(case: dict[str, Any]) -> list[str]:
    source_record = case.get("source_record")
    if isinstance(source_record, dict):
        value = source_record.get("target_paths")
        if isinstance(value, list):
            return [item for item in value if isinstance(item, str)]
    return []


def _acceptance_criteria(case: dict[str, Any]) -> list[str]:
    source_record = case.get("source_record")
    if isinstance(source_record, dict):
        value = source_record.get("acceptance_criteria")
        if isinstance(value, list):
            criteria = [item for item in value if isinstance(item, str)]
            if criteria:
                return criteria
    reference = case.get("reference_answer")
    if isinstance(reference, str) and reference:
        return [reference]
    return ["Benchmark task completes successfully."]


def _workspace_archive_b64(workspace_path: Path) -> str:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        archive.add(workspace_path, arcname=".")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _stage_workspace_copy(*, source_workspace_path: str | None, output_file: Path) -> str | None:
    if not source_workspace_path:
        return None
    source = Path(source_workspace_path)
    if not source.exists():
        return source_workspace_path
    staged_root = output_file.parent / "workspace"
    if staged_root.exists():
        shutil.rmtree(staged_root)
    shutil.copytree(source, staged_root)
    return str(staged_root)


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


def _require_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise RuntimeError(f"Expected non-empty string for {field_name}")
    return value


def _string_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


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
    parser.add_argument("--backend", default=os.environ.get("HIVE_EVAL_SANDBOX_BACKEND", "codex"))
    parser.add_argument("--network-mode", default=os.environ.get("HIVE_EVAL_SANDBOX_NETWORK_MODE", "disabled"))
    parser.add_argument("--requested-by", default=os.environ.get("HIVE_EVAL_REQUESTED_BY", "benchmark-runner"))
    parser.add_argument("--requested-via-agent-id", default=os.environ.get("HIVE_EVAL_AGENT_ID", ""))
    parser.add_argument("--workspace-root", default=os.environ.get("HIVE_BENCH_WORKSPACE_ROOT", ""))
    parser.add_argument("--workspace-map", default=os.environ.get("HIVE_BENCH_WORKSPACE_MAP", ""))
    parser.add_argument(
        "--timeout-sec",
        type=float,
        default=float(os.environ.get("HIVE_EVAL_SANDBOX_TIMEOUT_SEC", "1800")),
    )
    parser.add_argument(
        "--poll-interval-sec",
        type=float,
        default=float(os.environ.get("HIVE_EVAL_SANDBOX_POLL_INTERVAL_SEC", "2")),
    )
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        default=os.environ.get("HIVE_EVAL_SANDBOX_AUTO_APPROVE", "1") not in {"0", "false", "False"},
    )
    parser.add_argument(
        "--upload-workspace-archive",
        action="store_true",
        default=os.environ.get("HIVE_EVAL_UPLOAD_WORKSPACE_ARCHIVE", "0") in {"1", "true", "True"},
    )
    args = parser.parse_args(argv)

    if not args.project_id:
        raise SystemExit("--project-id or HIVE_EVAL_PROJECT_ID is required")
    agent_id = args.requested_via_agent_id or f"keeper:{args.project_id}"

    payload = run_case(
        case_file=Path(args.case_file),
        output_file=Path(args.output_file),
        api_base_url=args.api_base_url,
        username=args.username,
        password=args.password,
        project_id=args.project_id,
        backend=args.backend,
        network_mode=args.network_mode,
        auto_approve=bool(args.auto_approve),
        requested_by=args.requested_by,
        requested_via_agent_id=agent_id,
        timeout_sec=args.timeout_sec,
        poll_interval_sec=args.poll_interval_sec,
        workspace_root=args.workspace_root or None,
        workspace_map_path=args.workspace_map or None,
        upload_workspace_archive=bool(args.upload_workspace_archive),
    )
    print(json.dumps(payload, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
