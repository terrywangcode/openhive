"""Tests for the Business Operations Work Run artifact proof script."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = REPO_ROOT / "scripts" / "demo" / "run_business_ops_work_run_artifact_proof.py"

_SPEC = importlib.util.spec_from_file_location("run_business_ops_work_run_artifact_proof", SCRIPT_PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
work_run_proof = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = work_run_proof
_SPEC.loader.exec_module(work_run_proof)


def test_work_run_artifact_proof_saves_sanitized_success_artifact(tmp_path: Path) -> None:
    calls: list[tuple[str, str, dict[str, object] | None]] = []

    def _request(
        method: str,
        url: str,
        admin_token: str,
        payload: dict[str, object] | None = None,
    ) -> work_run_proof.HttpResponse:
        calls.append((method, url, payload))
        if method == "POST" and url.endswith("/work-runs"):
            assert payload is not None
            assert payload["network_mode"] == "disabled"
            assert payload["workspace_archive_b64"]
            return work_run_proof.HttpResponse(201, {"work_run_id": "wr_1", "status": "awaiting_approval"})
        if method == "POST" and url.endswith("/work-runs/wr_1/review"):
            assert payload == {
                "action": "apply_patch",
                "reviewed_by": "business-ops-proof",
                "comment": "Business Ops Work Run artifact proof approval.",
            }
            return work_run_proof.HttpResponse(200, {"work_run_id": "wr_1", "status": "applied"})
        if method == "GET" and url.endswith("/work-runs/wr_1/artifacts"):
            return work_run_proof.HttpResponse(
                200,
                [{"artifact_id": "artifact_1", "artifact_kind": "report", "path": "business_ops_work_run_proof.md"}],
            )
        if method == "GET" and "/artifacts/content" in url:
            return work_run_proof.HttpResponse(200, {"artifact_id": "artifact_1", "content": "safe proof"})
        if method == "GET" and url.endswith("/work-runs/wr_1/runtime-events"):
            return work_run_proof.HttpResponse(200, {"items": [{"event_type": "created"}], "next_after": 1})
        raise AssertionError(f"Unexpected request: {method} {url}")

    output = tmp_path / "work-run-artifact.json"
    result = work_run_proof.run_work_run_artifact_proof(
        server_url="http://server.test",
        admin_token="session-token-SHOULD-NOT-LEAK",
        project_id="project_1",
        output=output,
        request_fn=_request,
        poll_interval_sec=0,
    )

    payload = json.loads(output.read_text(encoding="utf-8"))
    assert result.status == "succeeded"
    assert payload["proof_lane_id"] == "work_run_artifact"
    assert payload["proof_level"] == "live_proven"
    assert payload["artifact_ids"] == ["artifact_1"]
    assert payload["artifact_content_sha256"]
    assert "session-token-SHOULD-NOT-LEAK" not in output.read_text(encoding="utf-8")
    assert any(call[0] == "POST" and call[1].endswith("/work-runs/wr_1/review") for call in calls)


def test_work_run_artifact_proof_can_login_when_token_is_absent(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(work_run_proof, "login_for_session_token", lambda **_kwargs: "derived-token")
    seen_tokens: list[str] = []

    def _request(
        method: str,
        url: str,
        admin_token: str,
        payload: dict[str, object] | None = None,
    ) -> work_run_proof.HttpResponse:
        seen_tokens.append(admin_token)
        if method == "POST" and url.endswith("/work-runs"):
            return work_run_proof.HttpResponse(201, {"work_run_id": "wr_1", "status": "completed"})
        if method == "GET" and url.endswith("/work-runs/wr_1/artifacts"):
            return work_run_proof.HttpResponse(200, [{"artifact_id": "artifact_1"}])
        if method == "GET" and "/artifacts/content" in url:
            return work_run_proof.HttpResponse(200, {"content": "safe"})
        if method == "GET" and url.endswith("/work-runs/wr_1/runtime-events"):
            return work_run_proof.HttpResponse(200, {"items": []})
        raise AssertionError(f"Unexpected request: {method} {url}")

    result = work_run_proof.run_work_run_artifact_proof(
        server_url="http://server.test",
        admin_token="",
        username="admin",
        password="password-SHOULD-NOT-LEAK",
        project_id="project_1",
        output=tmp_path / "work-run-artifact.json",
        request_fn=_request,
    )

    assert result.status == "succeeded"
    assert seen_tokens and set(seen_tokens) == {"derived-token"}


def test_session_token_from_cookie() -> None:
    token = work_run_proof._session_token_from_cookie("session_token=abc.def; HttpOnly; Path=/")

    assert token == "abc.def"


def test_work_run_artifact_proof_redacts_blocker_secrets(tmp_path: Path) -> None:
    output = tmp_path / "work-run-artifact.json"

    result = work_run_proof.run_work_run_artifact_proof(
        server_url="http://server.test",
        admin_token="session-token-SHOULD-NOT-LEAK",
        password="password-SHOULD-NOT-LEAK",
        project_id="project_1",
        output=output,
        request_fn=lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("failed with session-token-SHOULD-NOT-LEAK password-SHOULD-NOT-LEAK and sk-live-secret")
        ),
    )

    text = output.read_text(encoding="utf-8")
    assert result.status == "blocked_by_environment"
    assert "session-token-SHOULD-NOT-LEAK" not in text
    assert "password-SHOULD-NOT-LEAK" not in text
    assert "sk-live-secret" not in text
    assert "[redacted]" in text


def test_work_run_artifact_proof_blocks_failed_work_run(tmp_path: Path) -> None:
    def _request(
        method: str,
        url: str,
        admin_token: str,
        payload: dict[str, object] | None = None,
    ) -> work_run_proof.HttpResponse:
        if method == "POST" and url.endswith("/work-runs"):
            return work_run_proof.HttpResponse(
                201,
                {"work_run_id": "wr_failed", "status": "failed", "result_summary": "provider unavailable"},
            )
        if method == "GET" and url.endswith("/work-runs/wr_failed/runtime-events"):
            return work_run_proof.HttpResponse(
                200,
                {"items": [{"payload": {"line": "relay failed with sk-live-secret"}}]},
            )
        raise AssertionError(f"Unexpected request: {method} {url}")

    output = tmp_path / "work-run-artifact.json"
    result = work_run_proof.run_work_run_artifact_proof(
        server_url="http://server.test",
        admin_token="safe-token",
        project_id="project_1",
        output=output,
        request_fn=_request,
    )

    payload = json.loads(output.read_text(encoding="utf-8"))
    assert result.status == "blocked_by_environment"
    assert payload["proof_level"] == "blocked_by_environment"
    assert payload["work_run_id"] == "wr_failed"
    assert payload["final_status"] == "failed"
    assert payload["runtime_event_count"] == 1
    assert "non-proof status failed" in payload["blocker"]
    assert "sk-live-secret" not in payload["blocker"]
    assert "[redacted]" in payload["blocker"]


def test_last_runtime_error_summary_prefers_terminal_error() -> None:
    summary = work_run_proof._last_runtime_error_summary(
        [
            {"payload": {"line": "first line"}},
            {"payload": {"error": "final error"}},
        ]
    )

    assert summary == "final error"
