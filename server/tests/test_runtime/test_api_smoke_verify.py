"""Tests for the lightweight API smoke verifier."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_module():
    script_path = Path(__file__).resolve().parents[3] / "scripts" / "verify" / "api_smoke.py"
    spec = importlib.util.spec_from_file_location("api_smoke_verify", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


api_smoke = _load_module()


def test_evaluate_smoke_passes_without_admin_token():
    responses = {
        ("http://localhost:8080/healthz", None): (200, {"status": "ok"}),
        ("http://localhost:8080/api/auth/me", None): (401, {"detail": "Not authenticated"}),
    }

    issues = api_smoke.evaluate_smoke(
        server_url="http://localhost:8080",
        admin_token=None,
        request_fn=lambda url, token: responses[(url, token)],
    )

    assert issues == []


def test_evaluate_smoke_reports_bad_health_response():
    responses = {
        ("http://localhost:8080/healthz", None): (200, {"status": "degraded"}),
        ("http://localhost:8080/api/auth/me", None): (401, {"detail": "Not authenticated"}),
    }

    issues = api_smoke.evaluate_smoke(
        server_url="http://localhost:8080",
        admin_token=None,
        request_fn=lambda url, token: responses[(url, token)],
    )

    assert [issue.name for issue in issues] == ["healthz"]


def test_evaluate_smoke_includes_admin_checks_when_token_present():
    responses = {
        ("http://localhost:8080/healthz", None): (200, {"status": "ok"}),
        ("http://localhost:8080/api/auth/me", None): (401, {"detail": "Not authenticated"}),
        ("http://localhost:8080/api/auth/me", "admin-token"): (200, {"role": "admin"}),
        ("http://localhost:8080/api/projects", "admin-token"): (200, []),
        (
            "http://localhost:8080/api/extensions/catalog",
            "admin-token",
        ): (
            200,
            {
                "items": [
                    {
                        "extension_id": "bundle.trend.monitor",
                        "source_id": "builtin",
                    }
                ],
                "total": 1,
            },
        ),
        ("http://localhost:8080/api/extensions/installed", "admin-token"): (200, {"items": []}),
    }

    issues = api_smoke.evaluate_smoke(
        server_url="http://localhost:8080",
        admin_token="admin-token",
        request_fn=lambda url, token: responses[(url, token)],
    )

    assert issues == []
