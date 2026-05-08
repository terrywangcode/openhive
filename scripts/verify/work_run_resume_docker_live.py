#!/usr/bin/env python3
"""Prove Docker-backed Work Run resume against a live sandbox API.

This proof expects the sandbox container to run with
``HIVE_SANDBOX_CODING_BACKEND=deterministic_proof`` so the run is deterministic
and does not depend on a live LLM provider.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
SERVER_ROOT = ROOT / "server"
for item in (ROOT, SERVER_ROOT):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from hive.config import get_settings  # noqa: E402


@dataclass(frozen=True)
class ProofConfig:
    sandbox_url: str
    database_url: str
    project_id: str
    output_dir: Path
    keep_records: bool
    timeout_seconds: int


def _utc_stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _request_json(
    method: str,
    url: str,
    *,
    project_id: str | None = None,
    payload: dict[str, Any] | None = None,
    timeout_seconds: int = 30,
) -> dict[str, Any]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if project_id is not None:
        headers["X-Project-Id"] = project_id
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {url} failed with HTTP {exc.code}: {detail}") from exc


def _run_git(repo: Path, *args: str) -> None:
    completed = subprocess.run(
        ["git", *args],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {completed.stderr.strip()}")


def _workspace_archive_b64(output_dir: Path) -> str:
    workspace = output_dir / "source-workspace"
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    _run_git(workspace, "init", "-q")
    _run_git(workspace, "config", "user.name", "OpenHive Proof")
    _run_git(workspace, "config", "user.email", "proof@example.com")
    (workspace / "tracked.txt").write_text("before\n", encoding="utf-8")
    _run_git(workspace, "add", "tracked.txt")
    _run_git(workspace, "commit", "-qm", "proof baseline")
    with tempfile.NamedTemporaryFile(suffix=".tar.gz") as archive_file:
        with tarfile.open(archive_file.name, mode="w:gz") as archive:
            archive.add(workspace, arcname=".")
        return base64.b64encode(Path(archive_file.name).read_bytes()).decode("ascii")


async def _ensure_project(config: ProofConfig) -> None:
    engine = create_async_engine(config.database_url)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    INSERT INTO projects (id, name, status, pm_user_id, config_path)
                    VALUES (:id, :name, 'active', :pm_user_id, :config_path)
                    ON CONFLICT (id) DO UPDATE
                    SET status = 'active',
                        deleted_at = NULL,
                        updated_at = now()
                    """
                ),
                {
                    "id": config.project_id,
                    "name": "Docker Work Run Resume Proof",
                    "pm_user_id": "proof-operator",
                    "config_path": str(config.output_dir / "project.yaml"),
                },
            )
    finally:
        await engine.dispose()


async def _force_task_stale(config: ProofConfig, *, task_id: str) -> None:
    engine = create_async_engine(config.database_url)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    UPDATE dev_tasks
                    SET status = 'stale',
                        result_summary = 'Docker proof forced a stale worker heartbeat.',
                        finished_at = now()
                    WHERE id = :task_id AND project_id = :project_id
                    """
                ),
                {"task_id": task_id, "project_id": config.project_id},
            )
            await conn.execute(
                text(
                    """
                    UPDATE sandbox_runs
                    SET status = 'stale',
                        last_heartbeat = now() - interval '1 hour',
                        finished_at = now()
                    WHERE task_id = :task_id AND project_id = :project_id
                    """
                ),
                {"task_id": task_id, "project_id": config.project_id},
            )
    finally:
        await engine.dispose()


async def _attempt_summary(config: ProofConfig, *, task_id: str) -> dict[str, int]:
    engine = create_async_engine(config.database_url)
    try:
        async with engine.begin() as conn:
            row = (
                await conn.execute(
                    text(
                        """
                        SELECT count(*) AS attempt_count, coalesce(max(attempt_no), 0) AS latest_attempt_no
                        FROM sandbox_run_attempts
                        WHERE task_id = :task_id AND project_id = :project_id
                        """
                    ),
                    {"task_id": task_id, "project_id": config.project_id},
                )
            ).mappings().one()
            return {
                "attempt_count": int(row["attempt_count"]),
                "latest_attempt_no": int(row["latest_attempt_no"]),
            }
    finally:
        await engine.dispose()


async def _cleanup_records(config: ProofConfig, *, task_id: str) -> None:
    if config.keep_records:
        return
    engine = create_async_engine(config.database_url)
    try:
        async with engine.begin() as conn:
            task_scoped_tables = (
                "sandbox_run_attempts",
                "sandbox_runs",
                "dev_task_checkpoints",
                "dev_task_events",
            )
            for table in task_scoped_tables:
                await conn.execute(
                    text(f"DELETE FROM {table} WHERE task_id = :task_id AND project_id = :project_id"),
                    {"task_id": task_id, "project_id": config.project_id},
                )
            await conn.execute(
                text("DELETE FROM dev_tasks WHERE id = :task_id AND project_id = :project_id"),
                {"task_id": task_id, "project_id": config.project_id},
            )
            await conn.execute(
                text("DELETE FROM projects WHERE id = :project_id"),
                {"project_id": config.project_id},
            )
    finally:
        await engine.dispose()


def _wait_for_status(config: ProofConfig, *, task_id: str, status: str) -> dict[str, Any]:
    deadline = time.monotonic() + config.timeout_seconds
    last_payload: dict[str, Any] = {}
    while time.monotonic() < deadline:
        last_payload = _request_json(
            "GET",
            f"{config.sandbox_url}/dev-tasks/{task_id}",
            project_id=config.project_id,
        )
        if last_payload.get("status") == status:
            return last_payload
        if last_payload.get("status") == "failed":
            raise RuntimeError(f"Task {task_id} failed while waiting for {status}: {last_payload}")
        time.sleep(0.5)
    raise TimeoutError(f"Task {task_id} did not reach {status}; last payload: {last_payload}")


def _artifact_text(config: ProofConfig, *, task_id: str, artifact_id: str) -> str:
    query = urlencode({"artifact_id": artifact_id})
    payload = _request_json(
        "GET",
        f"{config.sandbox_url}/dev-tasks/{task_id}/artifacts/content?{query}",
        project_id=config.project_id,
    )
    content = payload.get("content")
    if not isinstance(content, str):
        raise RuntimeError(f"Artifact {artifact_id} did not return text content.")
    return content


def _wait_for_health(config: ProofConfig) -> dict[str, Any]:
    deadline = time.monotonic() + config.timeout_seconds
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            health = _request_json("GET", f"{config.sandbox_url}/healthz", timeout_seconds=5)
            if health.get("status") == "ok":
                return health
            last_error = RuntimeError(f"unexpected health payload: {health}")
        except Exception as exc:
            last_error = exc
        time.sleep(0.5)
    raise TimeoutError(f"Sandbox health check did not become ready: {last_error}")


async def run_proof(config: ProofConfig) -> dict[str, Any]:
    config.output_dir.mkdir(parents=True, exist_ok=True)
    _wait_for_health(config)

    await _ensure_project(config)
    task_id = ""
    proof_error: BaseException | None = None
    try:
        created = _request_json(
            "POST",
            f"{config.sandbox_url}/dev-tasks",
            project_id=config.project_id,
            payload={
                "project_id": config.project_id,
                "requested_by": "proof-operator",
                "requested_via_agent_id": f"keeper:{config.project_id}",
                "backend": "codex",
                "task_type": "modify_project_asset",
                "network_mode": "disabled",
                "target_paths": ["tracked.txt"],
                "prompt": "Update tracked.txt for the deterministic Docker resume proof.",
                "acceptance_criteria": ["tracked.txt contains deterministic proof output"],
                "execution_intent": {"runtime_budget_seconds": 60},
                "workspace_archive_b64": _workspace_archive_b64(config.output_dir),
            },
        )
        task_id = str(created["id"])

        checkpoint = _request_json(
            "POST",
            f"{config.sandbox_url}/dev-tasks/{task_id}/checkpoints",
            project_id=config.project_id,
            payload={
                "phase": "implement",
                "phase_label": "Implementing deterministic proof",
                "progress_percent": 45,
                "summary": "First Docker attempt made progress before forced stale recovery.",
                "payload": {"proof": "docker_resume"},
            },
        )
        if checkpoint.get("payload", {}).get("checkpoint_sequence_no") != 1:
            raise RuntimeError(f"Checkpoint metadata was not preserved: {checkpoint}")

        first_done = _wait_for_status(config, task_id=task_id, status="awaiting_approval")
        first_patch_id = first_done.get("patch_manifest", {}).get("patch_path")
        if not isinstance(first_patch_id, str) or not first_patch_id:
            raise RuntimeError(f"First attempt did not produce a patch: {first_done}")
        first_patch = _artifact_text(config, task_id=task_id, artifact_id=first_patch_id)
        if "deterministic proof attempt 1" not in first_patch:
            raise RuntimeError("Sandbox is not running the deterministic proof backend.")

        await _force_task_stale(config, task_id=task_id)
        resumed = _request_json(
            "POST",
            f"{config.sandbox_url}/dev-tasks/{task_id}/resume",
            project_id=config.project_id,
        )
        if resumed.get("id") != task_id:
            raise RuntimeError(f"Resume did not keep the same task id: {resumed}")

        final = _wait_for_status(config, task_id=task_id, status="awaiting_approval")
        final_patch_id = final.get("patch_manifest", {}).get("patch_path")
        if not isinstance(final_patch_id, str) or not final_patch_id:
            raise RuntimeError(f"Resumed attempt did not produce a patch: {final}")
        final_patch = _artifact_text(config, task_id=task_id, artifact_id=final_patch_id)
        if "deterministic proof attempt 2" not in final_patch:
            raise RuntimeError("Resumed attempt did not generate fresh attempt-2 proof output.")

        attempts = await _attempt_summary(config, task_id=task_id)
        if attempts != {"attempt_count": 2, "latest_attempt_no": 2}:
            raise RuntimeError(f"Unexpected persisted attempt summary: {attempts}")

        runtime_events = _request_json(
            "GET",
            f"{config.sandbox_url}/dev-tasks/{task_id}/runtime-events",
            project_id=config.project_id,
        )
        lifecycle_payloads = [
            item.get("payload", {})
            for item in runtime_events.get("items", [])
            if item.get("event_kind") == "lifecycle"
        ]
        if not any(payload.get("checkpoint_sequence_no") == 1 for payload in lifecycle_payloads):
            raise RuntimeError(f"Runtime events did not expose checkpoint metadata: {runtime_events}")

        proof = {
            "proved_at": datetime.now(UTC).isoformat(),
            "sandbox_url": config.sandbox_url,
            "project_id": config.project_id,
            "task_id": task_id,
            "first_status": first_done["status"],
            "resumed_status": final["status"],
            "attempts": attempts,
            "checkpoint_payload": checkpoint["payload"],
            "first_patch_contains": "deterministic proof attempt 1",
            "final_patch_contains": "deterministic proof attempt 2",
            "records_kept": config.keep_records,
        }
        proof_path = config.output_dir / "work-run-resume-docker-proof.json"
        proof_path.write_text(json.dumps(proof, ensure_ascii=True, indent=2), encoding="utf-8")
        return proof
    except BaseException as exc:
        proof_error = exc
        raise
    finally:
        if task_id:
            try:
                await _cleanup_records(config, task_id=task_id)
            except Exception as cleanup_exc:
                if proof_error is None:
                    raise
                print(f"warning: cleanup failed after proof error: {cleanup_exc}", file=sys.stderr)


def parse_args() -> ProofConfig:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sandbox-url", default="http://127.0.0.1:8091")
    parser.add_argument("--database-url", default="")
    parser.add_argument("--project-id", default=f"work-run-resume-proof-{_utc_stamp().lower()}")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / ".artifacts" / "work-run-resume-docker-live" / _utc_stamp(),
    )
    parser.add_argument("--keep-records", action="store_true")
    parser.add_argument("--timeout-seconds", type=int, default=60)
    args = parser.parse_args()
    database_url = args.database_url.strip() or get_settings().database_url
    return ProofConfig(
        sandbox_url=args.sandbox_url.rstrip("/"),
        database_url=database_url,
        project_id=args.project_id,
        output_dir=args.output_dir,
        keep_records=bool(args.keep_records),
        timeout_seconds=max(int(args.timeout_seconds), 5),
    )


def main() -> int:
    config = parse_args()
    proof = asyncio.run(run_proof(config))
    print(json.dumps(proof, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
