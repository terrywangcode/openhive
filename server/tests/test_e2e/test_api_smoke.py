"""End-to-end API smoke tests.

These tests run against a *live* server and require:
  - Server:   make run  (http://localhost:8080 or $SERVER_URL)
  - Database: docker compose up -d postgres

Run with:
    cd server && .venv/bin/python -m pytest tests/test_e2e/ -v --tb=short -m integration

Skipped by default in CI (no running server).
"""

from __future__ import annotations

import os
from uuid import uuid4

import httpx
import pytest

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

SERVER_URL = os.environ.get("SERVER_URL", "http://localhost:8080")
API_SMOKE_TIMEOUT_SECONDS = float(os.environ.get("HIVE_API_SMOKE_TIMEOUT", "30.0"))

# Generate a test token once:
#   cd server && .venv/bin/python -c "
#   import sys; sys.path.insert(0, '..')
#   from hive.gateway.middleware import encode_session_token
#   print(encode_session_token('ou_admin', 'admin', 'change-me-in-production'))
#   "
TEST_ADMIN_TOKEN = os.environ.get("TEST_ADMIN_TOKEN", "")
TEST_PM_TOKEN = os.environ.get("TEST_PM_TOKEN", "")
TEST_TELEGRAM_WEBHOOK_SECRET = os.environ.get("TEST_TELEGRAM_WEBHOOK_SECRET", "")
HTTP_LIMITS = httpx.Limits(max_connections=10, max_keepalive_connections=0)


def _build_client(*, session_token: str | None = None) -> httpx.Client:
    cookies = {"session_token": session_token} if session_token else None
    return httpx.Client(
        base_url=SERVER_URL,
        cookies=cookies,
        timeout=API_SMOKE_TIMEOUT_SECONDS,
        limits=HTTP_LIMITS,
    )


@pytest.fixture(scope="session")
def client() -> httpx.Client:
    return _build_client()


@pytest.fixture(scope="session")
def admin_client() -> httpx.Client:
    return _build_client(session_token=TEST_ADMIN_TOKEN)


@pytest.fixture(scope="session")
def pm_client() -> httpx.Client:
    return _build_client(session_token=TEST_PM_TOKEN)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_healthz(client: httpx.Client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# Auth — unauthenticated access
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize(
    "path",
    [
        "/api/projects",
        "/api/projects/nonexistent",
        "/api/extensions/catalog",
        "/api/extensions/installed",
        "/api/extensions/sources",
        "/api/admin/users",
        "/api/admin/invite-codes",
        "/api/auth/me",
    ],
)
def test_unauthenticated_returns_401(client: httpx.Client, path: str):
    resp = client.get(path)
    assert resp.status_code == 401, f"{path} should return 401, got {resp.status_code}"


@pytest.mark.integration
def test_unauthenticated_extension_assign_returns_401(client: httpx.Client):
    resp = client.post(
        "/api/extensions/assign",
        json={
            "project_id": "proj-001",
            "extension_id": "plugin.alpha",
            "version": "1.0.0",
            "assignment_type": "project",
        },
    )
    assert resp.status_code == 401


@pytest.mark.integration
def test_unauthenticated_capability_bundle_assign_returns_401(client: httpx.Client):
    resp = client.post(
        "/api/capabilities/bundles/assign",
        json={
            "project_id": "proj-001",
            "bundle_id": "bundle.prompt.eval",
            "assignment_type": "project",
        },
    )
    assert resp.status_code == 401


@pytest.mark.integration
def test_invalid_session_token_returns_401():
    bad_client = _build_client(session_token="tampered.invalidsig")
    resp = bad_client.get("/api/projects")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Auth — authenticated
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_auth_me_returns_admin_user(admin_client: httpx.Client):
    resp = admin_client.get("/api/auth/me")
    assert resp.status_code == 200
    data = resp.json()
    assert data["role"] == "admin"
    assert isinstance(data["projects"], list)


@pytest.mark.integration
def test_logout_clears_session(client: httpx.Client):
    resp = client.post("/api/auth/logout")
    assert resp.status_code == 200
    assert resp.json()["message"] == "Logged out successfully"


@pytest.mark.integration
@pytest.mark.skipif(not TEST_TELEGRAM_WEBHOOK_SECRET, reason="TEST_TELEGRAM_WEBHOOK_SECRET not set")
def test_telegram_webhook_rejects_invalid_secret(client: httpx.Client):
    resp = client.post(
        "/webhook/telegram",
        headers={"x-telegram-bot-api-secret-token": "wrong-secret"},
        json={"update_id": 1},
    )
    assert resp.status_code == 403


@pytest.mark.integration
@pytest.mark.skipif(not TEST_TELEGRAM_WEBHOOK_SECRET, reason="TEST_TELEGRAM_WEBHOOK_SECRET not set")
def test_telegram_webhook_accepts_ignored_update(client: httpx.Client):
    resp = client.post(
        "/webhook/telegram",
        headers={"x-telegram-bot-api-secret-token": TEST_TELEGRAM_WEBHOOK_SECRET},
        json={"update_id": 1},
    )
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


# ---------------------------------------------------------------------------
# Projects — admin authenticated
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_projects_list_returns_list(admin_client: httpx.Client):
    resp = admin_client.get("/api/projects")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_project_detail_404_for_nonexistent(admin_client: httpx.Client):
    resp = admin_client.get("/api/projects/no-such-project")
    assert resp.status_code == 404


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_project_metrics_404_for_nonexistent(admin_client: httpx.Client):
    resp = admin_client.get("/api/projects/no-such-project/metrics")
    assert resp.status_code == 404


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_project_changes_404_for_nonexistent(admin_client: httpx.Client):
    resp = admin_client.get("/api/projects/no-such-project/changes")
    assert resp.status_code == 404


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_project_signals_404_for_nonexistent(admin_client: httpx.Client):
    resp = admin_client.get("/api/projects/no-such-project/signals")
    assert resp.status_code == 404


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_project_skill_draft_eval_and_promote_round_trip(admin_client: httpx.Client):
    create_resp = admin_client.post(
        "/api/projects",
        json={
            "project_name": f"Skill Smoke {uuid4().hex[:8]}",
            "keywords": ["smoke"],
            "template_name": None,
        },
    )
    assert create_resp.status_code == 201
    project_id = create_resp.json()["project_id"]

    draft_resp = admin_client.put(
        f"/api/projects/{project_id}/skills/drafts/smoke-skill",
        json={
            "skill_markdown": (
                "---\nname: smoke-skill\nversion: 1.0.0\ndescription: Smoke skill\nskill_type: handler\n---\n"
            ),
            "script_content": 'print("ok")\n',
        },
    )
    assert draft_resp.status_code == 200
    assert draft_resp.json()["status"] == "draft"

    evaluate_resp = admin_client.post(f"/api/projects/{project_id}/skills/drafts/smoke-skill/evaluate")
    assert evaluate_resp.status_code == 200
    evaluate_payload = evaluate_resp.json()
    assert evaluate_payload["status"] == "ready"
    assert evaluate_payload["promotion_ready"] is True

    promote_resp = admin_client.post(f"/api/projects/{project_id}/skills/drafts/smoke-skill/promote")
    assert promote_resp.status_code == 200
    assert promote_resp.json()["status"] == "promoted"


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_installed_skill_local_copy_content_round_trip(admin_client: httpx.Client):
    create_resp = admin_client.post(
        "/api/projects",
        json={
            "project_name": f"Skill Local Edit {uuid4().hex[:8]}",
            "keywords": ["smoke"],
            "template_name": None,
        },
    )
    assert create_resp.status_code == 201
    project_id = create_resp.json()["project_id"]

    draft_resp = admin_client.put(
        f"/api/projects/{project_id}/skills/drafts/local-edit-skill",
        json={
            "skill_markdown": (
                "---\n"
                "name: local-edit-skill\n"
                "version: 1.0.0\n"
                "description: Local edit smoke skill\n"
                "skill_type: handler\n"
                "compatible_agent_roles:\n"
                "  - keeper\n"
                "---\n"
            ),
            "script_content": (
                "import json, sys\n"
                "json.load(sys.stdin)\n"
                'json.dump({"result": {"reply": "template"}, "error": None}, sys.stdout)\n'
            ),
        },
    )
    assert draft_resp.status_code == 200

    evaluate_resp = admin_client.post(f"/api/projects/{project_id}/skills/drafts/local-edit-skill/evaluate")
    assert evaluate_resp.status_code == 200
    promote_resp = admin_client.post(f"/api/projects/{project_id}/skills/drafts/local-edit-skill/promote")
    assert promote_resp.status_code == 200

    install_resp = admin_client.post(
        f"/api/projects/{project_id}/skills/install",
        json={
            "target_agent_role": "keeper",
            "skill_name": "local-edit-skill",
            "source": "project-local",
            "install_mode": "override",
            "override_reason": "API smoke install for local-copy edit path",
        },
    )
    assert install_resp.status_code == 200
    assert install_resp.json()["local_path"]

    read_resp = admin_client.get(
        f"/api/projects/{project_id}/skills/installed/local-edit-skill/content",
        params={"target_agent_id": f"keeper:{project_id}"},
    )
    assert read_resp.status_code == 200
    assert "template" in read_resp.json()["script_content"]

    update_resp = admin_client.put(
        f"/api/projects/{project_id}/skills/installed/local-edit-skill/content",
        json={
            "target_agent_id": f"keeper:{project_id}",
            "skill_markdown": read_resp.json()["skill_markdown"],
            "script_content": (
                "import json, sys\n"
                "json.load(sys.stdin)\n"
                'json.dump({"result": {"reply": "edited local copy"}, "error": None}, sys.stdout)\n'
            ),
        },
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["local_state"] == "dirty"


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_admin_users_returns_list(admin_client: httpx.Client):
    resp = admin_client.get("/api/admin/users")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_admin_invite_codes_returns_list(admin_client: httpx.Client):
    resp = admin_client.get("/api/admin/invite-codes")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_extensions_catalog_returns_object(admin_client: httpx.Client):
    resp = admin_client.get("/api/extensions/catalog")
    assert resp.status_code == 200
    payload = resp.json()
    assert isinstance(payload, dict)
    assert isinstance(payload["items"], list)
    assert isinstance(payload["total"], int)
    assert payload["total"] >= 1
    assert any(item.get("source_id") == "builtin" for item in payload["items"])


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_extensions_installed_returns_object(admin_client: httpx.Client):
    resp = admin_client.get("/api/extensions/installed")
    assert resp.status_code == 200
    payload = resp.json()
    assert isinstance(payload, dict)
    assert isinstance(payload["items"], list)


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_extensions_sources_returns_object(admin_client: httpx.Client):
    resp = admin_client.get("/api/extensions/sources")
    assert resp.status_code == 200
    payload = resp.json()
    assert isinstance(payload, dict)
    assert isinstance(payload["items"], list)


@pytest.mark.integration
@pytest.mark.skipif(not TEST_PM_TOKEN, reason="TEST_PM_TOKEN not set")
@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/extensions/catalog", None),
        ("GET", "/api/extensions/installed", None),
        ("GET", "/api/extensions/sources", None),
        ("POST", "/api/extensions/sources/builtin/sync", None),
        (
            "POST",
            "/api/extensions/install",
            {"source_id": "builtin", "extension_id": "bundle.prompt.eval", "version": "0.1.0"},
        ),
        ("POST", "/api/extensions/bundle.prompt.eval/enable", {"enabled": True}),
        ("DELETE", "/api/extensions/bundle.prompt.eval", None),
    ],
)
def test_pm_cannot_access_platform_extension_routes(
    pm_client: httpx.Client,
    method: str,
    path: str,
    payload: dict[str, object] | None,
):
    resp = pm_client.request(method, path, json=payload)
    assert resp.status_code == 403


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_extensions_install_enable_round_trip(admin_client: httpx.Client):
    catalog_resp = admin_client.get("/api/extensions/catalog")
    assert catalog_resp.status_code == 200
    catalog_items = catalog_resp.json()["items"]
    target = next((item for item in catalog_items if item.get("extension_id") == "bundle.prompt.eval"), None)
    assert target is not None
    assert target["source_id"] == "builtin"

    try:
        install_resp = admin_client.post(
            "/api/extensions/install",
            json={
                "source_id": target["source_id"],
                "extension_id": target["extension_id"],
                "version": target["version"],
            },
        )
        assert install_resp.status_code == 200
        assert install_resp.json() == {
            "extension_id": target["extension_id"],
            "version": target["version"],
            "install_state": "installed",
        }

        enable_resp = admin_client.post(
            f"/api/extensions/{target['extension_id']}/enable",
            json={"enabled": True},
        )
        assert enable_resp.status_code == 200
        assert enable_resp.json() == {
            "extension_id": target["extension_id"],
            "version": target["version"],
            "install_state": "installed",
            "enabled": True,
        }

        installed_resp = admin_client.get("/api/extensions/installed")
        assert installed_resp.status_code == 200
        installed_item = next(
            (item for item in installed_resp.json()["items"] if item.get("extension_id") == target["extension_id"]),
            None,
        )
        assert installed_item is not None
        assert installed_item["installed_from_source_id"] == "builtin"
        assert installed_item["enabled"] is True
    finally:
        admin_client.delete(f"/api/extensions/{target['extension_id']}")


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_curated_starter_extension_project_activation_round_trip(admin_client: httpx.Client):
    catalog_resp = admin_client.get("/api/extensions/catalog")
    assert catalog_resp.status_code == 200
    catalog_items = catalog_resp.json()["items"]
    target = next((item for item in catalog_items if item.get("extension_id") == "skill_pack.document.reader"), None)
    assert target is not None
    assert target["source_id"] == "builtin"

    create_resp = admin_client.post(
        "/api/projects",
        json={
            "project_name": f"Starter Smoke {uuid4().hex[:8]}",
            "keywords": ["starter", "documents"],
            "template_name": None,
        },
    )
    assert create_resp.status_code == 201
    project_id = create_resp.json()["project_id"]

    try:
        install_resp = admin_client.post(
            "/api/extensions/install",
            json={
                "source_id": target["source_id"],
                "extension_id": target["extension_id"],
                "version": target["version"],
            },
        )
        assert install_resp.status_code == 200

        enable_resp = admin_client.post(
            f"/api/extensions/{target['extension_id']}/enable",
            json={"enabled": True},
        )
        assert enable_resp.status_code == 200
        assert enable_resp.json()["enabled"] is True

        assign_resp = admin_client.post(
            "/api/extensions/assign",
            json={
                "project_id": project_id,
                "extension_id": target["extension_id"],
                "version": target["version"],
                "assignment_type": "project",
            },
        )
        assert assign_resp.status_code == 200

        detail_resp = admin_client.get(f"/api/projects/{project_id}")
        assert detail_resp.status_code == 200
        keeper_skill_names = {item["name"] for item in detail_resp.json().get("keeper_skill_assignments", [])}
        assert {
            "document-reader-pdf",
            "document-reader-docx",
            "document-reader-xlsx",
        }.issubset(keeper_skill_names)

        unassign_resp = admin_client.post(
            "/api/extensions/unassign",
            json={
                "project_id": project_id,
                "extension_id": target["extension_id"],
                "assignment_type": "project",
            },
        )
        assert unassign_resp.status_code == 200
        assert unassign_resp.json()["enabled"] is False

        disabled_detail_resp = admin_client.get(f"/api/projects/{project_id}")
        assert disabled_detail_resp.status_code == 200
        disabled_keeper_skill_names = {
            item["name"] for item in disabled_detail_resp.json().get("keeper_skill_assignments", [])
        }
        assert "document-reader-pdf" not in disabled_keeper_skill_names
        assert "document-reader-docx" not in disabled_keeper_skill_names
        assert "document-reader-xlsx" not in disabled_keeper_skill_names
    finally:
        admin_client.delete(f"/api/extensions/{target['extension_id']}")


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_pm_cannot_access_admin_users(client: httpx.Client):
    """Non-admin token must get 403 on admin endpoints."""
    pm_client = _build_client(session_token=TEST_PM_TOKEN or TEST_ADMIN_TOKEN)
    if TEST_PM_TOKEN:
        resp = pm_client.get("/api/admin/users")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Response schema validation (spot check)
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.skipif(not TEST_ADMIN_TOKEN, reason="TEST_ADMIN_TOKEN not set")
def test_projects_list_schema(admin_client: httpx.Client):
    """Each project in the list has required fields."""
    resp = admin_client.get("/api/projects")
    assert resp.status_code == 200
    for proj in resp.json():
        assert "project_id" in proj
        assert "project_name" in proj
        assert proj["status"] in ("active", "paused", "archived")
        assert proj["keeper_status"] in ("active", "idle", "error", "stopped")
        assert isinstance(proj["scout_count"], int)
        assert isinstance(proj["pending_signal_count"], int)
