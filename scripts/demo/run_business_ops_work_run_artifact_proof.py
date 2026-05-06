#!/usr/bin/env python3
"""Run a live local Work Run artifact proof through Gateway and Sandbox.

The proof is intentionally narrow: it verifies that an authenticated Gateway
Work Run request reaches the configured sandbox, produces reviewable artifact
metadata, and saves a sanitized evidence file. It does not claim external
connector writeback or tenant outcome sync.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = REPO_ROOT / ".artifacts" / "business-operations-platform-live-proof" / "work-run-artifact.json"
PROOF_LANE_ID = "work_run_artifact"
TERMINAL_STATUSES = {"applied", "rejected", "failed", "completed", "cancelled"}
SECRET_PATTERN = re.compile(
    r"(?i)(sk-[a-z0-9_-]+|session_token=[^;\s]+|eyJ[a-z0-9_-]+\.[a-f0-9]{32,})"
)


ProofStatus = Literal["succeeded", "blocked_by_environment"]


@dataclass(frozen=True)
class HttpResponse:
    """Small response boundary for proof-script API calls."""

    status: int
    body: object


class ProofBlockedError(RuntimeError):
    """Raised when the live proof path is reachable but not proof-complete."""

    def __init__(
        self,
        message: str,
        *,
        work_run_id: str | None = None,
        final_status: str | None = None,
        runtime_event_count: int = 0,
    ) -> None:
        super().__init__(message)
        self.work_run_id = work_run_id
        self.final_status = final_status
        self.runtime_event_count = runtime_event_count


@dataclass(frozen=True)
class WorkRunArtifactProof:
    """Sanitized proof artifact persisted under .artifacts."""

    proof_lane_id: str
    proof_level: str
    status: ProofStatus
    generated_at: str
    project_id: str | None
    work_run_id: str | None
    final_status: str | None
    artifact_count: int
    artifact_ids: tuple[str, ...]
    artifact_content_sha256: tuple[str, ...]
    runtime_event_count: int
    blocker: str | None
    claim_boundary: str


RequestFn = Callable[[str, str, str, Mapping[str, object] | None], HttpResponse]


def run_work_run_artifact_proof(
    *,
    server_url: str,
    admin_token: str,
    username: str = "",
    password: str = "",
    project_id: str,
    output: Path = DEFAULT_OUTPUT,
    timeout_sec: float = 600.0,
    poll_interval_sec: float = 2.0,
    request_fn: RequestFn | None = None,
) -> WorkRunArtifactProof:
    """Run the proof and write a sanitized artifact regardless of outcome."""
    request = request_fn or request_json
    effective_token = admin_token
    secret_values = (admin_token, password)
    try:
        if not effective_token:
            effective_token = login_for_session_token(
                server_url=server_url.rstrip("/"),
                username=username,
                password=password,
            )
            secret_values = (effective_token, password)
        proof = _run_work_run_artifact_proof(
            server_url=server_url.rstrip("/"),
            admin_token=effective_token,
            project_id=project_id,
            timeout_sec=timeout_sec,
            poll_interval_sec=poll_interval_sec,
            request_fn=request,
        )
    except Exception as exc:  # noqa: BLE001 - proof artifacts must preserve sanitized blockers.
        proof = WorkRunArtifactProof(
            proof_lane_id=PROOF_LANE_ID,
            proof_level="blocked_by_environment",
            status="blocked_by_environment",
            generated_at=_now_iso(),
            project_id=project_id or None,
            work_run_id=getattr(exc, "work_run_id", None),
            final_status=getattr(exc, "final_status", None),
            artifact_count=0,
            artifact_ids=(),
            artifact_content_sha256=(),
            runtime_event_count=int(getattr(exc, "runtime_event_count", 0) or 0),
            blocker=_sanitize_text(str(exc), secrets=secret_values),
            claim_boundary=_claim_boundary(),
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(asdict(proof), indent=2, sort_keys=True), encoding="utf-8")
    return proof


def login_for_session_token(*, server_url: str, username: str, password: str) -> str:
    """Authenticate to the local Gateway and return a session token without printing it."""
    if not username:
        raise RuntimeError("HIVE_ADMIN_USERNAME or TEST_ADMIN_TOKEN is required.")
    if not password:
        raise RuntimeError("HIVE_ADMIN_PASSWORD or TEST_ADMIN_TOKEN is required.")
    payload = json.dumps({"username": username, "password": password}).encode("utf-8")
    request = urllib.request.Request(
        f"{server_url}/api/auth/login",
        data=payload,
        headers={"Accept": "application/json", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            cookie = response.headers.get("set-cookie", "")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Gateway login failed with HTTP {exc.code}.") from exc
    token = _session_token_from_cookie(cookie)
    if not token:
        raise RuntimeError("Gateway login did not return a session token.")
    return token


def _session_token_from_cookie(cookie: str) -> str | None:
    for part in cookie.split(";"):
        stripped = part.strip()
        if stripped.startswith("session_token="):
            token = stripped.removeprefix("session_token=").strip()
            return token or None
    return None


def request_json(
    method: str,
    url: str,
    admin_token: str,
    payload: Mapping[str, object] | None = None,
) -> HttpResponse:
    """Issue one JSON request with the dashboard session token as an HttpOnly cookie."""
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Cookie": f"session_token={admin_token}",
        },
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
            return HttpResponse(status=response.status, body=json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            parsed: object = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = raw
        return HttpResponse(status=exc.code, body=parsed)


def _run_work_run_artifact_proof(
    *,
    server_url: str,
    admin_token: str,
    project_id: str,
    timeout_sec: float,
    poll_interval_sec: float,
    request_fn: RequestFn,
) -> WorkRunArtifactProof:
    if not server_url:
        raise RuntimeError("SERVER_URL is required.")
    if not admin_token:
        raise RuntimeError("TEST_ADMIN_TOKEN is required.")
    if not project_id:
        raise RuntimeError("BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID is required.")

    created = _expect_mapping(
        request_fn(
            "POST",
            f"{server_url}/api/projects/{urllib.parse.quote(project_id)}/work-runs",
            admin_token,
            _work_run_payload(project_id),
        ),
        context="create Work Run",
    )
    work_run_id = _require_string(created.get("work_run_id"), "work_run_id")
    current = created
    started = time.monotonic()
    while str(current.get("status") or "") not in TERMINAL_STATUSES and current.get("status") != "awaiting_approval":
        if time.monotonic() - started > timeout_sec:
            raise RuntimeError(f"Work Run {work_run_id} timed out before artifact review.")
        time.sleep(poll_interval_sec)
        current = _expect_mapping(
            request_fn(
                "GET",
                f"{server_url}/api/projects/{urllib.parse.quote(project_id)}/work-runs/{urllib.parse.quote(work_run_id)}",
                admin_token,
                None,
            ),
            context="poll Work Run",
        )

    if current.get("status") == "awaiting_approval":
        current = _expect_mapping(
            request_fn(
                "POST",
                (
                    f"{server_url}/api/projects/{urllib.parse.quote(project_id)}"
                    f"/work-runs/{urllib.parse.quote(work_run_id)}/review"
                ),
                admin_token,
                {
                    "action": "apply_patch",
                    "reviewed_by": "business-ops-proof",
                    "comment": "Business Ops Work Run artifact proof approval.",
                },
            ),
            context="approve Work Run",
        )

    final_status = str(current.get("status") or "")
    if final_status in {"failed", "cancelled", "rejected"}:
        summary = current.get("summary") or current.get("result_summary") or current.get("status")
        event_count, event_summary = _runtime_event_failure_summary(
            server_url=server_url,
            admin_token=admin_token,
            project_id=project_id,
            work_run_id=work_run_id,
            request_fn=request_fn,
        )
        detail = f": {event_summary}" if event_summary else ""
        raise ProofBlockedError(
            f"Work Run {work_run_id} ended with non-proof status {final_status}: {summary}{detail}",
            work_run_id=work_run_id,
            final_status=final_status,
            runtime_event_count=event_count,
        )

    artifacts = _expect_list(
        request_fn(
            "GET",
            f"{server_url}/api/projects/{urllib.parse.quote(project_id)}/work-runs/{urllib.parse.quote(work_run_id)}/artifacts",
            admin_token,
            None,
        ),
        context="list Work Run artifacts",
    )
    content_hashes = tuple(
        _artifact_content_hash(
            server_url=server_url,
            admin_token=admin_token,
            project_id=project_id,
            work_run_id=work_run_id,
            artifact=artifact,
            request_fn=request_fn,
        )
        for artifact in artifacts[:3]
        if isinstance(artifact, Mapping)
    )
    events = _expect_mapping(
        request_fn(
            "GET",
            (
                f"{server_url}/api/projects/{urllib.parse.quote(project_id)}"
                f"/work-runs/{urllib.parse.quote(work_run_id)}/runtime-events"
            ),
            admin_token,
            None,
        ),
        context="list Work Run runtime events",
    )
    runtime_items = events.get("items")
    runtime_event_count = len(runtime_items) if isinstance(runtime_items, list) else 0
    artifact_ids = tuple(
        str(item.get("artifact_id"))
        for item in artifacts
        if isinstance(item, Mapping) and isinstance(item.get("artifact_id"), str)
    )
    if not artifact_ids:
        raise RuntimeError(f"Work Run {work_run_id} completed without dashboard-visible artifacts.")

    return WorkRunArtifactProof(
        proof_lane_id=PROOF_LANE_ID,
        proof_level="live_proven",
        status="succeeded",
        generated_at=_now_iso(),
        project_id=project_id,
        work_run_id=work_run_id,
        final_status=final_status,
        artifact_count=len(artifact_ids),
        artifact_ids=artifact_ids,
        artifact_content_sha256=content_hashes,
        runtime_event_count=runtime_event_count,
        blocker=None,
        claim_boundary=_claim_boundary(),
    )


def _work_run_payload(project_id: str) -> dict[str, object]:
    return {
        "project_id": project_id,
        "requested_by": "business-ops-proof",
        "requested_via_agent_id": f"keeper:{project_id}",
        "backend": "codex",
        "run_kind": "artifact_draft",
        "network_mode": "disabled",
        "target_paths": ["business_ops_work_run_proof.md"],
        "prompt": (
            "Create or update business_ops_work_run_proof.md with a five-line Business Operations "
            "Work Run proof note. Keep it local; do not publish or call external services."
        ),
        "acceptance_criteria": [
            "business_ops_work_run_proof.md exists.",
            "The note states this is a local sandbox Work Run artifact proof.",
            "No external service is contacted or written.",
        ],
        "workspace_archive_b64": _workspace_archive_b64(),
    }


def _workspace_archive_b64() -> str:
    buffer = io.BytesIO()
    payload = b"# Business Ops Work Run Proof\n\nInitial local sandbox workspace.\n"
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        info = tarfile.TarInfo("business_ops_work_run_proof.md")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _artifact_content_hash(
    *,
    server_url: str,
    admin_token: str,
    project_id: str,
    work_run_id: str,
    artifact: Mapping[str, object],
    request_fn: RequestFn,
) -> str:
    artifact_id = artifact.get("artifact_id")
    if not isinstance(artifact_id, str) or not artifact_id:
        return ""
    response = request_fn(
        "GET",
        (
            f"{server_url}/api/projects/{urllib.parse.quote(project_id)}"
            f"/work-runs/{urllib.parse.quote(work_run_id)}/artifacts/content"
            f"?artifact_id={urllib.parse.quote(artifact_id)}"
        ),
        admin_token,
        None,
    )
    if response.status < 200 or response.status >= 300:
        return ""
    return hashlib.sha256(json.dumps(response.body, sort_keys=True).encode("utf-8")).hexdigest()


def _runtime_event_failure_summary(
    *,
    server_url: str,
    admin_token: str,
    project_id: str,
    work_run_id: str,
    request_fn: RequestFn,
) -> tuple[int, str | None]:
    response = request_fn(
        "GET",
        (
            f"{server_url}/api/projects/{urllib.parse.quote(project_id)}"
            f"/work-runs/{urllib.parse.quote(work_run_id)}/runtime-events"
        ),
        admin_token,
        None,
    )
    if response.status < 200 or response.status >= 300 or not isinstance(response.body, Mapping):
        return 0, f"runtime event fetch failed with HTTP {response.status}"
    items = response.body.get("items")
    if not isinstance(items, list):
        return 0, None
    summary = _last_runtime_error_summary(items)
    return len(items), summary


def _last_runtime_error_summary(items: Sequence[object]) -> str | None:
    for item in reversed(items):
        if not isinstance(item, Mapping):
            continue
        payload = item.get("payload")
        if not isinstance(payload, Mapping):
            continue
        error = payload.get("error")
        if isinstance(error, str) and error:
            return error[:600]
        line = payload.get("line")
        if isinstance(line, str) and line:
            return line[:600]
    return None


def _expect_mapping(response: HttpResponse, *, context: str) -> Mapping[str, object]:
    if response.status < 200 or response.status >= 300 or not isinstance(response.body, Mapping):
        raise RuntimeError(f"{context} failed with HTTP {response.status}: {_bounded_body(response.body)}")
    return response.body


def _expect_list(response: HttpResponse, *, context: str) -> list[object]:
    if response.status < 200 or response.status >= 300 or not isinstance(response.body, list):
        raise RuntimeError(f"{context} failed with HTTP {response.status}: {_bounded_body(response.body)}")
    return response.body


def _bounded_body(value: object) -> str:
    text = json.dumps(value, sort_keys=True) if isinstance(value, (dict, list)) else str(value)
    return text[:600]


def _require_string(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise RuntimeError(f"Expected non-empty string for {field_name}.")
    return value


def _sanitize_text(value: str, *, secrets: Sequence[str]) -> str:
    sanitized = value
    for secret in secrets:
        if secret:
            sanitized = sanitized.replace(secret, "[redacted]")
    return SECRET_PATTERN.sub("[redacted]", sanitized)


def _claim_boundary() -> str:
    return (
        "Live local Gateway-to-Sandbox Work Run artifact proof only; does not claim external connector "
        "writeback, tenant writeback, or outcome sync."
    )


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server-url", default=os.environ.get("SERVER_URL") or os.environ.get("HIVE_API_BASE_URL", ""))
    parser.add_argument("--admin-token", default=os.environ.get("TEST_ADMIN_TOKEN", ""))
    parser.add_argument(
        "--username",
        default=(
            os.environ.get("HIVE_LIVE_ACCEPTANCE_ADMIN_USERNAME")
            or os.environ.get("HIVE_ADMIN_USERNAME")
            or "admin"
        ),
        help="Admin username used only when --admin-token / TEST_ADMIN_TOKEN is absent.",
    )
    parser.add_argument(
        "--password",
        default=(
            os.environ.get("HIVE_LIVE_ACCEPTANCE_ADMIN_PASSWORD")
            or os.environ.get("HIVE_ADMIN_PASSWORD")
            or "admin123"
        ),
        help="Admin password used only when --admin-token / TEST_ADMIN_TOKEN is absent.",
    )
    parser.add_argument("--project-id", default=os.environ.get("BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID", ""))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--timeout-sec",
        type=float,
        default=float(os.environ.get("BUSINESS_OPS_WORK_RUN_TIMEOUT_SEC", "600")),
    )
    parser.add_argument(
        "--poll-interval-sec",
        type=float,
        default=float(os.environ.get("BUSINESS_OPS_WORK_RUN_POLL_INTERVAL_SEC", "2")),
    )
    args = parser.parse_args(argv)

    proof = run_work_run_artifact_proof(
        server_url=args.server_url.strip(),
        admin_token=args.admin_token.strip(),
        username=args.username.strip(),
        password=args.password.strip(),
        project_id=args.project_id.strip(),
        output=args.output,
        timeout_sec=args.timeout_sec,
        poll_interval_sec=args.poll_interval_sec,
    )
    print(json.dumps(asdict(proof), indent=2, sort_keys=True))
    return 0 if proof.status == "succeeded" else 2


if __name__ == "__main__":
    raise SystemExit(main())
