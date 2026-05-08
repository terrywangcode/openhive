"""Tests for Dashboard admin API endpoints."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.gateway.api.admin import (
    get_credential_proxy,
    get_current_user,
    get_dashboard_base_url,
    get_db_session,
    get_encryption_key,
    get_pool,
    get_projects_root,
    router,
)
from hive.gateway.crypto import encrypt_secret

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_user(username: str = "ou_pm1", role: str = "pm"):
    u = MagicMock()
    u.username = username
    u.name = None
    u.feishu_user_id = None
    u.external_identity_provider = None
    u.external_user_id = None
    u.role = role
    u.status = "active"
    u.activation_expires_at = None
    u.activation_token = None
    u.status_changed_at = None
    u.status_changed_by = None
    u.invited_by = None
    u.created_at = datetime(2026, 1, 1)
    return u


def _make_skill_user_grant(
    *,
    operator_user_id: str = "ou_pm1",
    target_agent_role: str = "keeper",
    allow_any: bool = False,
    allow_override: bool = False,
    allowed_skills: list[str] | None = None,
):
    row = MagicMock()
    row.operator_user_id = operator_user_id
    row.target_agent_role = target_agent_role
    row.allow_any = allow_any
    row.allow_override = allow_override
    row.allowed_skills = allowed_skills or []
    row.updated_by = "ou_admin"
    row.updated_at = datetime(2026, 1, 1)
    return row


def _make_invite_code(
    code: str = "TESTCODE1234",
    created_by: str = "ou_admin",
    expires_at: datetime | None = None,
):
    c = MagicMock()
    c.code = code
    c.created_by = created_by
    c.used_by = None
    c.used_at = None
    c.expires_at = expires_at or (datetime.now(UTC).replace(tzinfo=None) + timedelta(days=3))
    c.created_at = datetime(2026, 1, 1)
    return c


def _make_run(
    run_id: str = "queen-run-1",
    status: str = "completed",
    started_at: datetime | None = None,
    finished_at: datetime | None = None,
):
    row = MagicMock()
    row.id = run_id
    row.trace_id = "trace-queen-1"
    row.project_id = "__platform__"
    row.agent_id = "queen:__platform__"
    row.role = "queen"
    row.invocation_source = "scheduler"
    row.sender_name = "Scheduler"
    row.status = status
    row.llm_calls = 1
    row.tool_calls = 3
    row.total_input_tokens = 120
    row.total_output_tokens = 80
    row.duration_ms = 6400
    row.error_message = None if status == "completed" else "scheduler failed"
    row.started_at = started_at or datetime(2026, 4, 8, 9, 7, 0)
    row.finished_at = finished_at or datetime(2026, 4, 8, 9, 7, 6)
    return row


def _make_project(
    project_id: str,
    *,
    config_path: str | None = None,
    created_at: datetime | None = None,
    pm_user_id: str | None = "ou_admin",
):
    row = MagicMock()
    row.id = project_id
    row.name = project_id.replace("_", " ").title()
    row.status = "active"
    row.pm_user_id = pm_user_id
    row.config_path = config_path or f"projects/{project_id}/config.yaml"
    row.created_at = created_at or datetime(2026, 4, 8, 9, 7, 0)
    return row


def _make_change(
    description: str = "Queen restarted Keeper",
    diff_content: str = "event=restart_keeper\nrun_id=queen-run-1\ntrace_id=trace-queen-1",
):
    row = MagicMock()
    row.id = 1
    row.project_id = None
    row.agent_id = "queen:__platform__"
    row.change_type = "manual"
    row.description = description
    row.triggered_by = "system"
    row.status = "applied"
    row.diff_content = diff_content
    row.created_at = datetime(2026, 4, 8, 9, 7, 5)
    return row


def _scalar_result(items: list):
    result = MagicMock()
    scalars = MagicMock()
    scalars.all.return_value = items
    scalars.first.return_value = items[0] if items else None
    result.scalars.return_value = scalars
    return result


def _scalar_single(value):
    result = MagicMock()
    result.scalar.return_value = value
    return result


def _async_gen(session):
    async def dep():
        yield session

    return dep


def _provider_catalog_payload() -> dict:
    return {
        "providers": [
            {
                "provider_id": "anthropic",
                "enabled": True,
                "display_name": "Anthropic",
                "base_url_override": None,
                "models": [
                    {
                        "model_id": "claude-haiku-4-5-20251001",
                        "enabled": True,
                        "display_name": "Claude Haiku 4.5",
                    },
                    {
                        "model_id": "claude-sonnet-4-6",
                        "enabled": True,
                        "display_name": "Claude Sonnet 4.6",
                    },
                ],
            },
            {
                "provider_id": "openai",
                "enabled": False,
                "display_name": "OpenAI",
                "base_url_override": "https://proxy.example/v1",
                "models": [],
            },
            {
                "provider_id": "deepseek",
                "enabled": True,
                "display_name": "DeepSeek",
                "base_url_override": None,
                "models": [
                    {
                        "model_id": "deepseek-chat",
                        "enabled": False,
                        "display_name": "DeepSeek Chat",
                    }
                ],
            },
            {
                "provider_id": "qwen",
                "enabled": True,
                "display_name": "Qwen",
                "base_url_override": None,
                "models": [
                    {"model_id": "MiniMax-M2.5", "enabled": False, "display_name": "MiniMax M2.5"},
                    {"model_id": "qwen-plus", "enabled": True, "display_name": "Qwen Plus"},
                    {"model_id": "qwen3-max", "enabled": True, "display_name": "Qwen 3 Max"},
                    {"model_id": "qwen3.5-plus", "enabled": True, "display_name": "Qwen 3.5 Plus"},
                ],
            },
            {
                "provider_id": "ollama",
                "enabled": True,
                "display_name": "Ollama",
                "base_url_override": None,
                "models": [
                    {
                        "model_id": "ollama/qwen2.5:14b",
                        "enabled": True,
                        "display_name": "Ollama Qwen 2.5 14B",
                    }
                ],
            },
        ]
    }


def _build_app(role: str = "admin") -> tuple[FastAPI, AsyncMock]:
    app = FastAPI()
    app.include_router(router)
    session = AsyncMock()
    session.execute.return_value = _scalar_result([])
    pool = AsyncMock()
    app.state.test_pool = pool
    user = {"user_id": "ou_admin", "role": role}
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_pool] = lambda: app.state.test_pool
    app.dependency_overrides[get_dashboard_base_url] = lambda: "http://localhost:3000"
    app.dependency_overrides[get_encryption_key] = lambda: "test-admin-encryption-key"
    app.dependency_overrides[get_credential_proxy] = lambda: app.state.test_credential_proxy
    app.state.test_credential_proxy = MagicMock()
    return app, session


# ---------------------------------------------------------------------------
# Authorization enforcement
# ---------------------------------------------------------------------------


def test_list_users_rejects_non_admin():
    """Non-admin user gets 403."""
    app, session = _build_app(role="pm")
    client = TestClient(app)
    resp = client.get("/api/admin/users")
    assert resp.status_code == 403


def test_list_invite_codes_rejects_non_admin():
    """Non-admin user gets 403 on invite codes endpoint."""
    app, session = _build_app(role="pm")
    client = TestClient(app)
    resp = client.get("/api/admin/invite-codes")
    assert resp.status_code == 403


def test_add_user_rejects_non_admin():
    """Non-admin user gets 403 when trying to add a user."""
    app, session = _build_app(role="pm")
    client = TestClient(app)
    resp = client.post(
        "/api/admin/users",
        json={"username": "ou_new", "password": "secret123", "role": "pm"},
    )
    assert resp.status_code == 403


def test_get_skill_user_policy_returns_pm_user_grants():
    app, session = _build_app(role="admin")
    session.execute.side_effect = [
        _scalar_result([_make_user(username="ou_pm1", role="pm")]),
        _scalar_result([
            _make_skill_user_grant(
                operator_user_id="ou_pm1",
                target_agent_role="keeper",
                allowed_skills=["project-planner"],
            )
        ]),
        _scalar_result([
            _make_skill_user_grant(
                operator_user_id="ou_pm1",
                target_agent_role="scout",
                allow_any=True,
                allow_override=True,
            )
        ]),
    ]

    client = TestClient(app)
    resp = client.get("/api/admin/skill-governance/users/ou_pm1")

    assert resp.status_code == 200
    data = resp.json()
    assert data["operator_user_id"] == "ou_pm1"
    assert data["install_grants"]["keeper"]["allowed_skills"] == ["project-planner"]
    assert data["install_grants"]["scout"]["allow_any"] is True
    assert "catalog" in data


def test_get_skill_user_policy_rejects_admin_target_user():
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([_make_user(username="ou_admin2", role="admin")])

    client = TestClient(app)
    resp = client.get("/api/admin/skill-governance/users/ou_admin2")

    assert resp.status_code == 400
    assert "PM users" in resp.json()["detail"]


def test_update_skill_user_policy_upserts_grants_and_audits():
    app, session = _build_app(role="admin")
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([_make_user(username="ou_pm1", role="pm")]),
        _scalar_result([]),
        _scalar_result([]),
    ]

    client = TestClient(app)
    resp = client.put(
        "/api/admin/skill-governance/users/ou_pm1",
        json={
            "install_grants": {
                "keeper": {
                    "allow_any": False,
                    "allow_override": False,
                    "allowed_skills": [" project-planner ", "project-planner"],
                },
                "scout": {
                    "allow_any": True,
                    "allow_override": True,
                    "allowed_skills": [],
                },
            }
        },
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["install_grants"]["keeper"]["allowed_skills"] == ["project-planner"]
    assert data["install_grants"]["scout"]["allow_any"] is True
    session.commit.assert_awaited_once()
    added_rows = [call.args[0] for call in session.add.call_args_list]
    assert sum(1 for row in added_rows if getattr(row, "target_agent_role", None) in {"keeper", "scout"}) == 2
    audit_row = added_rows[-1]
    assert audit_row.agent_id == "gateway:admin-skill-governance"
    assert audit_row.project_id is None
    assert audit_row.status == "applied"
    assert "platform_skill_user_grants" in audit_row.diff_content


def test_list_ai_models_returns_catalog():
    app, session = _build_app(role="admin")
    provider_row = MagicMock()
    provider_row.provider_id = "qwen"
    provider_row.adapter_type = "openai_compatible"
    provider_row.enabled = False
    provider_row.display_name = "Qwen"
    provider_row.base_url_override = None
    provider_row.secret_binding_mode = "env"
    provider_row.secret_binding_status = "unknown"
    provider_row.secret_binding_error = None
    provider_row.secret_last_checked_at = None
    provider_row.updated_at = None
    provider_row.updated_by = None
    model_row = MagicMock()
    model_row.provider_id = "qwen"
    model_row.model_id = "qwen3-max"
    model_row.enabled = True
    model_row.display_name = "Qwen 3 Max"
    model_row.updated_at = None
    model_row.updated_by = None
    session.execute.side_effect = [_scalar_result([provider_row]), _scalar_result([model_row])]

    client = TestClient(app)
    resp = client.get("/api/admin/ai/models")

    assert resp.status_code == 200
    data = resp.json()
    qwen_model = next(item for item in data if item["model_id"] == "qwen3-max")
    assert qwen_model["provider"] == "qwen"
    assert qwen_model["enabled"] is True
    assert qwen_model["provider_enabled"] is False


def test_list_ai_providers_returns_default_catalog():
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([])

    client = TestClient(app)
    resp = client.get("/api/admin/ai/providers")

    assert resp.status_code == 200
    data = resp.json()
    assert any(provider["provider_id"] == "anthropic" for provider in data["providers"])
    assert any(provider["provider_id"] == "qwen" for provider in data["providers"])


def test_list_ai_providers_masks_gateway_managed_secret_metadata():
    app, session = _build_app(role="admin")
    provider_row = MagicMock()
    provider_row.provider_id = "qwen"
    provider_row.adapter_type = "openai_compatible"
    provider_row.enabled = True
    provider_row.display_name = "Qwen"
    provider_row.base_url_override = "https://proxy.example/v1"
    provider_row.secret_binding_mode = "gateway_managed"
    provider_row.secret_binding_status = "configured"
    provider_row.secret_binding_error = None
    provider_row.secret_last_checked_at = datetime(2026, 4, 15, 12, 0, 0)
    provider_row.secret_last_rotated_at = datetime(2026, 4, 15, 11, 45, 0)
    provider_row.secret_last_rotated_by = "ou_admin"
    provider_row.api_key_secret_enc = encrypt_secret("qwen-secret-value", "test-admin-encryption-key")
    provider_row.updated_at = datetime(2026, 4, 15, 12, 1, 0)
    provider_row.updated_by = "ou_admin"
    model_row = MagicMock()
    model_row.provider_id = "qwen"
    model_row.model_id = "qwen3-max"
    model_row.enabled = True
    model_row.display_name = "Qwen 3 Max"
    model_row.updated_at = datetime(2026, 4, 15, 12, 2, 0)
    model_row.updated_by = "ou_admin"
    session.execute.side_effect = [_scalar_result([provider_row]), _scalar_result([model_row])]

    client = TestClient(app)
    resp = client.get("/api/admin/ai/providers")

    assert resp.status_code == 200
    provider = resp.json()["providers"][0]
    assert provider["provider_id"] == "qwen"
    assert provider["secret_binding_mode"] == "gateway_managed"
    assert provider["secret_binding_status"] == "configured"
    assert provider["secret_masked_value"] == "********"
    assert provider["secret_last_rotated_at"] == "2026-04-15T11:45:00Z"
    assert provider["secret_last_rotated_by"] == "ou_admin"
    assert "qwen-secret-value" not in resp.text
    assert "secret_binding_error" not in provider


def test_update_ai_providers_persists_catalog_and_audits_change():
    app, session = _build_app(role="admin")
    session.commit = AsyncMock()
    session.flush = AsyncMock()
    session.add = MagicMock()
    session.execute.side_effect = [_scalar_result([]), _scalar_result([])]

    client = TestClient(app)
    resp = client.put("/api/admin/ai/providers", json=_provider_catalog_payload())

    assert resp.status_code == 200
    data = resp.json()
    qwen_provider = next(provider for provider in data["providers"] if provider["provider_id"] == "qwen")
    assert qwen_provider["models"][2]["model_id"] == "qwen3-max"
    assert qwen_provider["models"][2]["enabled"] is True
    assert session.commit.await_count == 1
    assert session.add.call_count >= 1


def test_update_ai_providers_rejects_missing_builtin_model_entries():
    app, session = _build_app(role="admin")
    session.flush = AsyncMock()
    session.add = MagicMock()
    session.execute.side_effect = [_scalar_result([]), _scalar_result([])]
    payload = _provider_catalog_payload()
    payload["providers"][3]["models"] = payload["providers"][3]["models"][:-1]

    client = TestClient(app)
    resp = client.put("/api/admin/ai/providers", json=payload)

    assert resp.status_code == 400
    assert "must include exactly the built-in models for qwen" in resp.json()["detail"]


def test_set_ai_provider_secret_encrypts_value_and_redacts_audit():
    app, session = _build_app(role="admin")
    provider_row = MagicMock()
    provider_row.provider_id = "qwen"
    provider_row.adapter_type = "openai_compatible"
    provider_row.enabled = True
    provider_row.display_name = "Qwen"
    provider_row.base_url_override = "https://proxy.example/v1"
    provider_row.secret_binding_mode = "env"
    provider_row.secret_binding_status = "missing"
    provider_row.secret_binding_error = None
    provider_row.secret_last_checked_at = None
    provider_row.secret_last_rotated_at = None
    provider_row.secret_last_rotated_by = None
    provider_row.api_key_secret_enc = None
    provider_row.updated_at = None
    provider_row.updated_by = None
    model_row = MagicMock()
    model_row.provider_id = "qwen"
    model_row.model_id = "qwen3-max"
    model_row.enabled = True
    model_row.display_name = "Qwen 3 Max"
    model_row.updated_at = None
    model_row.updated_by = None
    session.get = AsyncMock(return_value=provider_row)
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.add = MagicMock()
    session.execute.side_effect = [_scalar_result([provider_row]), _scalar_result([model_row])]

    client = TestClient(app)
    resp = client.put(
        "/api/admin/ai/providers/qwen/secret",
        json={"secret": "qwen-secret-value"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["provider_id"] == "qwen"
    assert data["secret_binding_mode"] == "gateway_managed"
    assert data["secret_binding_status"] == "configured"
    assert data["secret_masked_value"] == "********"
    assert data["secret_last_rotated_by"] == "ou_admin"
    assert "qwen-secret-value" not in resp.text
    assert provider_row.api_key_secret_enc is not None
    assert provider_row.api_key_secret_enc != "qwen-secret-value"
    assert provider_row.secret_binding_mode == "gateway_managed"
    assert provider_row.secret_binding_status == "configured"
    assert provider_row.secret_last_rotated_by == "ou_admin"
    audit_rows = [call.args[0] for call in session.add.call_args_list if hasattr(call.args[0], "diff_content")]
    assert audit_rows
    assert all("qwen-secret-value" not in row.diff_content for row in audit_rows)
    assert any("secret=********" in row.diff_content for row in audit_rows)


def test_clear_ai_provider_secret_falls_back_to_env_binding_status():
    app, session = _build_app(role="admin")
    app.state.test_credential_proxy.resolve_sync.return_value = "env-fallback-secret"
    provider_row = MagicMock()
    provider_row.provider_id = "qwen"
    provider_row.adapter_type = "openai_compatible"
    provider_row.enabled = True
    provider_row.display_name = "Qwen"
    provider_row.base_url_override = None
    provider_row.secret_binding_mode = "gateway_managed"
    provider_row.secret_binding_status = "configured"
    provider_row.secret_binding_error = None
    provider_row.secret_last_checked_at = datetime(2026, 4, 15, 12, 0, 0)
    provider_row.secret_last_rotated_at = datetime(2026, 4, 15, 11, 45, 0)
    provider_row.secret_last_rotated_by = "ou_admin"
    provider_row.api_key_secret_enc = encrypt_secret("old-secret-value", "test-admin-encryption-key")
    provider_row.updated_at = datetime(2026, 4, 15, 12, 1, 0)
    provider_row.updated_by = "ou_admin"
    model_row = MagicMock()
    model_row.provider_id = "qwen"
    model_row.model_id = "qwen3-max"
    model_row.enabled = True
    model_row.display_name = "Qwen 3 Max"
    model_row.updated_at = None
    model_row.updated_by = None
    session.get = AsyncMock(return_value=provider_row)
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.add = MagicMock()
    session.execute.side_effect = [_scalar_result([provider_row]), _scalar_result([model_row])]

    client = TestClient(app)
    resp = client.delete("/api/admin/ai/providers/qwen/secret")

    assert resp.status_code == 200
    data = resp.json()
    assert data["secret_binding_mode"] == "env"
    assert data["secret_binding_status"] == "bound"
    assert data["secret_masked_value"] is None
    assert provider_row.api_key_secret_enc is None
    assert provider_row.secret_binding_mode == "env"
    assert provider_row.secret_binding_status == "bound"


def test_get_ai_settings_returns_defaults_when_db_row_missing():
    app, session = _build_app(role="admin")
    session.get = AsyncMock(return_value=None)

    client = TestClient(app)
    resp = client.get("/api/admin/ai/settings")

    assert resp.status_code == 200
    data = resp.json()
    assert data["default_profile"] == "balanced"
    assert data["profiles"]["premium"]["model"] == "claude-sonnet-4-6"


def test_update_ai_settings_persists_singleton_row():
    app, session = _build_app(role="admin")
    saved_row = MagicMock()
    saved_row.default_profile = "premium"
    saved_row.role_defaults = {
        "keeper": {"profile": "premium"},
        "scout": {"profile": "economy"},
    }
    saved_row.profiles = {
        "economy": {
            "model": "qwen-plus",
            "max_tokens": 4096,
            "temperature": 0.2,
        },
        "premium": {
            "model": "claude-sonnet-4-6",
            "max_tokens": 8192,
            "temperature": 0.2,
        },
    }
    saved_row.updated_at = datetime(2026, 4, 12, 10, 0, 0)
    saved_row.updated_by = "ou_admin"
    session.get = AsyncMock(side_effect=[None, saved_row])
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.add = MagicMock()

    async def _refresh(_obj):
        return None

    session.refresh = _refresh

    client = TestClient(app)
    resp = client.put(
        "/api/admin/ai/settings",
        json={
            "default_profile": "premium",
            "role_defaults": {
                "keeper": {"profile": "premium"},
                "scout": {"profile": "economy"},
            },
            "profiles": {
                "economy": {
                    "model": "qwen-plus",
                    "max_tokens": 4096,
                    "temperature": 0.2,
                },
                "premium": {
                    "model": "claude-sonnet-4-6",
                    "max_tokens": 8192,
                    "temperature": 0.2,
                },
            },
        },
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["default_profile"] == "premium"
    assert data["role_defaults"]["keeper"]["profile"] == "premium"
    assert session.commit.await_count == 1


# ---------------------------------------------------------------------------
# orphaned project maintenance
# ---------------------------------------------------------------------------


def test_list_orphaned_projects_returns_only_missing_runtime_configs(tmp_path: Path):
    app, session = _build_app(role="admin")
    healthy_project = _make_project("healthy_proj")
    orphaned_project = _make_project("orphaned_proj", pm_user_id="ou_pm")
    healthy_dir = tmp_path / "healthy_proj"
    healthy_dir.mkdir()
    (healthy_dir / "config.yaml").write_text("project:\n  id: healthy_proj\n", encoding="utf-8")
    session.execute.return_value = _scalar_result([healthy_project, orphaned_project])
    app.dependency_overrides[get_projects_root] = lambda: tmp_path

    client = TestClient(app)
    resp = client.get("/api/admin/platform/orphaned-projects")

    assert resp.status_code == 200
    assert resp.json() == [{
        "project_id": "orphaned_proj",
        "project_name": "Orphaned Proj",
        "pm_user_id": "ou_pm",
        "config_path": "projects/orphaned_proj/config.yaml",
        "created_at": "2026-04-08T09:07:00Z",
    }]


def test_archive_orphaned_projects_archives_requested_ids_and_audits(tmp_path: Path):
    app, session = _build_app(role="admin")
    orphaned_project = _make_project("orphaned_proj")
    healthy_project = _make_project("healthy_proj")
    healthy_dir = tmp_path / "healthy_proj"
    healthy_dir.mkdir()
    (healthy_dir / "config.yaml").write_text("project:\n  id: healthy_proj\n", encoding="utf-8")
    session.execute.side_effect = [
        _scalar_result([orphaned_project, healthy_project]),
        _scalar_result([orphaned_project, healthy_project]),
    ]
    session.commit = AsyncMock()
    session.add = MagicMock()

    async def _flush():
        audit_row = session.add.call_args_list[-1].args[0]
        audit_row.id = 101

    session.flush = AsyncMock(side_effect=_flush)
    app.dependency_overrides[get_projects_root] = lambda: tmp_path

    client = TestClient(app)
    resp = client.post(
        "/api/admin/platform/orphaned-projects/archive",
        json={"project_ids": ["orphaned_proj", "healthy_proj", "missing_proj"]},
    )

    assert resp.status_code == 200
    assert resp.json() == {
        "archived_projects": [
            {
                "project_id": "orphaned_proj",
                "project_name": "Orphaned Proj",
            },
        ],
        "skipped_projects": [
            {
                "project_id": "healthy_proj",
                "project_name": "Healthy Proj",
                "reason": "runtime_config_present",
                "message": "Runtime config is present again, so archival is no longer required.",
            },
            {
                "project_id": "missing_proj",
                "project_name": None,
                "reason": "project_not_found",
                "message": "Project row no longer exists.",
            },
        ],
        "archived_project_ids": ["orphaned_proj"],
        "skipped_project_ids": ["healthy_proj", "missing_proj"],
        "audit_change_id": "101",
        "audit_agent_id": "gateway:admin-orphaned-projects",
    }
    assert orphaned_project.status == "archived"
    assert healthy_project.status == "active"
    assert session.flush.await_count == 1
    assert session.commit.await_count == 1
    audit_rows = [call.args[0] for call in session.add.call_args_list if hasattr(call.args[0], "diff_content")]
    assert audit_rows
    assert any("archived_project_ids=orphaned_proj" in row.diff_content for row in audit_rows)


# ---------------------------------------------------------------------------
# list_users
# ---------------------------------------------------------------------------


def test_list_users_returns_authorized_users():
    """Admin gets list of all authorized users."""
    user = _make_user()
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([user])

    client = TestClient(app)
    resp = client.get("/api/admin/users")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["username"] == "ou_pm1"
    assert data[0]["role"] == "pm"


def test_list_users_includes_activation_expiry_for_pending_users():
    """Pending users expose activation expiry metadata for admin recovery actions."""
    user = _make_user(username="pending_pm")
    user.status = "pending_activation"
    user.activation_expires_at = datetime(2026, 1, 2, 10, 0, 0)
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([user])

    client = TestClient(app)
    resp = client.get("/api/admin/users")
    assert resp.status_code == 200
    assert resp.json()[0]["activation_expires_at"] == "2026-01-02T10:00:00Z"


def test_list_users_empty_when_no_users():
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([])

    client = TestClient(app)
    resp = client.get("/api/admin/users")
    assert resp.status_code == 200
    assert resp.json() == []


# ---------------------------------------------------------------------------
# add_user
# ---------------------------------------------------------------------------


def test_add_user_success():
    """Admin can add a new user in pending activation state by default."""
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([])
    session.commit = AsyncMock()
    session.add = MagicMock()  # add() is synchronous in SQLAlchemy

    # session.refresh simulates DB reloading server-side defaults (created_at)
    async def _refresh(obj):
        obj.created_at = datetime(2026, 1, 1)

    session.refresh = _refresh

    client = TestClient(app)
    resp = client.post(
        "/api/admin/users",
        json={"username": "ou_new", "role": "pm"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["user"]["username"] == "ou_new"
    assert data["user"]["status"] == "pending_activation"
    assert "/activate?token=" in data["activation_url"]
    assert data["user"]["activation_expires_at"] is not None


def test_add_user_active_mode_requires_password():
    """Active-mode user creation must provide an initial password."""
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([])

    client = TestClient(app)
    resp = client.post(
        "/api/admin/users",
        json={"username": "ou_new", "role": "pm", "activation_mode": "active"},
    )
    assert resp.status_code == 400
    assert "password" in resp.json()["detail"].lower()


def test_add_user_active_mode_creates_active_user():
    """Admins can still opt into an immediate active account."""
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([])
    session.commit = AsyncMock()
    session.add = MagicMock()

    async def _refresh(obj):
        obj.created_at = datetime(2026, 1, 1)

    session.refresh = _refresh

    client = TestClient(app)
    resp = client.post(
        "/api/admin/users",
        json={
            "username": "ou_active",
            "password": "secret123",
            "role": "pm",
            "activation_mode": "active",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["user"]["status"] == "active"
    assert data["activation_url"] is None
    assert data["user"]["activation_expires_at"] is None


def test_reissue_activation_success():
    """Admins can generate a fresh activation link for pending users."""
    user = _make_user(username="pm_pending")
    user.status = "pending_activation"
    user.activation_token = "old-token"
    user.activation_expires_at = datetime(2026, 1, 1, 9, 0, 0)
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([user])
    session.commit = AsyncMock()

    async def _refresh(obj):
        return None

    session.refresh = _refresh

    client = TestClient(app)
    resp = client.post("/api/admin/users/pm_pending/reissue-activation")

    assert resp.status_code == 200
    data = resp.json()
    assert data["user"]["status"] == "pending_activation"
    assert data["activation_url"].startswith("http://localhost:3000/activate?token=")
    assert user.activation_token != "old-token"
    assert user.activation_expires_at is not None


def test_reissue_activation_rejects_active_user():
    """Only pending users can receive a fresh activation link."""
    user = _make_user(username="pm_active")
    user.status = "active"
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([user])

    client = TestClient(app)
    resp = client.post("/api/admin/users/pm_active/reissue-activation")
    assert resp.status_code == 409


def test_update_user_status_disables_user_and_clears_activation_metadata():
    user = _make_user(username="pm_active")
    user.status = "active"
    user.activation_token = "stale-token"
    user.activation_expires_at = datetime(2026, 1, 2, 10, 0, 0)
    app, session = _build_app(role="admin")
    session.execute.side_effect = [
        _scalar_result([user]),
        MagicMock(all=MagicMock(return_value=[])),
        _scalar_result(
            [
                _make_user(username="ou_admin", role="admin"),
                _make_user(username="ou_admin_2", role="admin"),
            ]
        ),
    ]
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()

    client = TestClient(app)
    resp = client.patch(
        "/api/admin/users/pm_active/status",
        json={"status": "disabled"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["user"]["status"] == "disabled"
    assert data["activation_url"] is None
    assert user.activation_token is None
    assert user.activation_expires_at is None
    assert user.status_changed_by == "ou_admin"
    session.add.assert_called_once()


def test_update_user_status_rejects_self_disable():
    user = _make_user(username="ou_admin", role="admin")
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([user])

    client = TestClient(app)
    resp = client.patch(
        "/api/admin/users/ou_admin/status",
        json={"status": "disabled"},
    )

    assert resp.status_code == 409
    assert "own account" in resp.json()["detail"].lower()


def test_update_user_status_blocks_disable_when_user_owns_active_projects():
    user = _make_user(username="pm_owner")
    app, session = _build_app(role="admin")
    session.execute.side_effect = [
        _scalar_result([user]),
        MagicMock(all=MagicMock(return_value=[("proj-001",)])),
    ]

    client = TestClient(app)
    resp = client.patch(
        "/api/admin/users/pm_owner/status",
        json={"status": "disabled"},
    )

    assert resp.status_code == 409
    assert "owns active projects" in resp.json()["detail"].lower()


def test_update_user_status_rejects_last_active_admin_disable():
    user = _make_user(username="ou_last_admin", role="admin")
    user.status = "active"
    app, session = _build_app(role="admin")
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "supervisor", "role": "admin"}
    session.execute.side_effect = [
        _scalar_result([user]),
        MagicMock(all=MagicMock(return_value=[])),
        _scalar_result([user]),
    ]

    client = TestClient(app)
    resp = client.patch(
        "/api/admin/users/ou_last_admin/status",
        json={"status": "disabled"},
    )

    assert resp.status_code == 409
    assert "last active admin" in resp.json()["detail"].lower()


def test_update_user_status_reenables_user_with_new_activation_link():
    user = _make_user(username="pm_disabled")
    user.status = "disabled"
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([user])
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()

    client = TestClient(app)
    resp = client.patch(
        "/api/admin/users/pm_disabled/status",
        json={"status": "pending_activation"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["user"]["status"] == "pending_activation"
    assert data["activation_url"].startswith("http://localhost:3000/activate?token=")
    assert user.activation_token is not None
    assert user.activation_expires_at is not None


def test_reset_password_rejects_disabled_user():
    """Disabled users must be re-enabled before password reset."""
    target = _make_user(username="ou_disabled", role="pm")
    target.status = "disabled"

    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([target])

    client = TestClient(app)
    resp = client.post(
        "/api/admin/users/ou_disabled/reset-password",
        json={"new_password": "newpassword123"},
    )
    assert resp.status_code == 409
    assert "re-enable" in resp.json()["detail"].lower()


def test_add_user_rejects_admin_role():
    """Cannot create additional admin users via the API."""
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([])

    client = TestClient(app)
    resp = client.post(
        "/api/admin/users",
        json={"username": "new_admin", "password": "secret123", "role": "admin"},
    )
    assert resp.status_code == 400
    assert "admin" in resp.json()["detail"].lower()


def test_add_user_conflict_when_already_exists():
    """Adding an existing user returns 400."""
    existing = _make_user(username="ou_existing")
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([existing])

    client = TestClient(app)
    resp = client.post(
        "/api/admin/users",
        json={"username": "ou_existing", "password": "secret123", "role": "pm"},
    )
    assert resp.status_code == 400


def test_update_user_feishu_binding_success():
    user = _make_user(username="pm_bob")
    app, session = _build_app(role="admin")
    session.execute.side_effect = [
        _scalar_result([user]),
        _scalar_result([]),
    ]
    session.commit = AsyncMock()

    async def _refresh(obj):
        return None

    session.refresh = _refresh

    client = TestClient(app)
    resp = client.patch(
        "/api/admin/users/pm_bob/feishu-binding",
        json={"feishu_user_id": "ou_pm_bob_real"},
    )

    assert resp.status_code == 200
    assert resp.json()["feishu_user_id"] == "ou_pm_bob_real"
    assert user.external_identity_provider == "feishu"
    assert user.external_user_id == "ou_pm_bob_real"


def test_update_user_feishu_binding_rejects_duplicate_binding():
    user = _make_user(username="pm_bob")
    duplicate = _make_user(username="pm_alice")
    duplicate.feishu_user_id = "ou_duplicate"
    app, session = _build_app(role="admin")
    session.execute.side_effect = [
        _scalar_result([user]),
        _scalar_result([duplicate]),
    ]

    client = TestClient(app)
    resp = client.patch(
        "/api/admin/users/pm_bob/feishu-binding",
        json={"feishu_user_id": "ou_duplicate"},
    )

    assert resp.status_code == 409
    assert "already bound" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# list_invite_codes
# ---------------------------------------------------------------------------


def test_list_invite_codes_returns_active_code():
    """Admin sees active invite codes."""
    code = _make_invite_code()
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([code])

    client = TestClient(app)
    resp = client.get("/api/admin/invite-codes")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["status"] == "active"
    assert data[0]["code"] == "TESTCODE1234"


def test_list_invite_codes_expired_status():
    """Expired codes show status='expired'."""
    code = _make_invite_code(
        expires_at=datetime(2020, 1, 1)  # past date
    )
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([code])

    client = TestClient(app)
    resp = client.get("/api/admin/invite-codes")
    assert resp.status_code == 200
    assert resp.json()[0]["status"] == "expired"


# ---------------------------------------------------------------------------
# create_invite_code
# ---------------------------------------------------------------------------


def test_create_invite_code_success():
    """Admin can generate a new invite code."""
    app, session = _build_app(role="admin")
    session.commit = AsyncMock()
    session.add = MagicMock()  # add() is synchronous in SQLAlchemy

    client = TestClient(app)
    resp = client.post(
        "/api/admin/invite-codes",
        json={"expires_in_hours": 72},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "active"
    assert data["created_by"] == "ou_admin"


def test_create_invite_code_validates_expires_hours():
    """expires_in_hours must be >= 1."""
    app, session = _build_app(role="admin")

    client = TestClient(app)
    resp = client.post(
        "/api/admin/invite-codes",
        json={"expires_in_hours": 0},
    )
    assert resp.status_code == 422


def test_list_invite_codes_used_status():
    """Used codes (used_by is set) show status='used' regardless of expiry."""
    code = _make_invite_code(
        expires_at=datetime(2020, 1, 1)  # expired, but used_by overrides
    )
    code.used_by = "ou_user123"
    code.used_at = datetime(2025, 6, 1)

    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([code])

    client = TestClient(app)
    resp = client.get("/api/admin/invite-codes")
    assert resp.status_code == 200
    data = resp.json()
    assert data[0]["status"] == "used"
    assert data[0]["used_by"] == "ou_user123"


def test_list_users_multiple_roles():
    """List includes both PM and admin users."""
    pm = _make_user(username="ou_pm1", role="pm")
    admin_user = _make_user(username="ou_admin1", role="admin")

    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([pm, admin_user])

    client = TestClient(app)
    resp = client.get("/api/admin/users")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    roles = {u["role"] for u in data}
    assert roles == {"pm", "admin"}


# ---------------------------------------------------------------------------
# Admin reset-password
# ---------------------------------------------------------------------------


def test_reset_password_success():
    """Admin can reset another user's password."""
    target = _make_user(username="ou_pm1", role="pm")

    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([target])

    client = TestClient(app)
    resp = client.post(
        "/api/admin/users/ou_pm1/reset-password",
        json={"new_password": "newpassword123"},
    )
    assert resp.status_code == 200
    assert "reset" in resp.json()["message"].lower()
    # password_hash must be updated on the user object
    assert target.password_hash is not None


def test_reset_password_rejects_non_admin():
    """Non-admin cannot reset passwords."""
    app, session = _build_app(role="pm")
    client = TestClient(app)
    resp = client.post(
        "/api/admin/users/someone/reset-password",
        json={"new_password": "newpassword123"},
    )
    assert resp.status_code == 403


def test_reset_password_user_not_found():
    """Returns 404 when target user doesn't exist."""
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([])

    client = TestClient(app)
    resp = client.post(
        "/api/admin/users/nonexistent/reset-password",
        json={"new_password": "newpassword123"},
    )
    assert resp.status_code == 404


def test_reset_password_rejects_short_password():
    """Password shorter than 8 chars is rejected by schema validation."""
    app, session = _build_app(role="admin")
    client = TestClient(app)
    resp = client.post(
        "/api/admin/users/ou_pm1/reset-password",
        json={"new_password": "short"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Queen monitor / platform audit
# ---------------------------------------------------------------------------


def test_get_queen_monitor_status_returns_summary():
    app, session = _build_app(role="admin")
    now = datetime.now(UTC).replace(tzinfo=None)
    latest_run = _make_run(
        started_at=now - timedelta(minutes=20),
        finished_at=now - timedelta(minutes=19),
    )
    failed_run = _make_run(
        run_id="queen-run-0",
        status="failed",
        started_at=now - timedelta(hours=1, minutes=20),
        finished_at=now - timedelta(hours=1, minutes=18),
    )
    session.execute.side_effect = [
        _scalar_result([latest_run, failed_run]),
        _scalar_result([latest_run]),
        _scalar_result([_make_change(), _make_change(diff_content="event=platform_health_alert")]),
    ]
    app.state.test_pool.list_agents = AsyncMock(
        return_value=[
            {"agent_id": "queen:__platform__", "role": "queen", "idle_seconds": 0, "is_idle": False},
            {"agent_id": "keeper:proj1", "role": "keeper", "idle_seconds": 2200, "is_idle": True},
        ]
    )

    client = TestClient(app)
    resp = client.get("/api/admin/platform/queen/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["agent_id"] == "queen:__platform__"
    assert data["current_status"] in {"healthy", "delayed", "running"}
    assert data["silent_keeper_count"] == 1
    assert data["restart_actions_in_latest_window"] == 1
    assert data["latest_trace_id"] == "trace-queen-1"
    assert data["failed_runs_last_12"] == 1
    assert data["consecutive_healthy_runs"] == 1
    assert data["last_non_healthy_at"] == f"{failed_run.started_at.isoformat()}Z"
    assert data["last_failed_at"] == f"{failed_run.started_at.isoformat()}Z"
    assert data["last_delayed_by_minutes"] is None
    assert data["missed_runs_last_24h"] == 22


def test_get_queen_monitor_status_reports_delay_window():
    app, session = _build_app(role="admin")
    now = datetime.now(UTC).replace(tzinfo=None)
    delayed_run = _make_run(
        run_id="queen-run-delayed",
        started_at=now - timedelta(hours=2, minutes=5),
        finished_at=now - timedelta(hours=2, minutes=4),
    )
    previous_success = _make_run(
        run_id="queen-run-ok",
        started_at=now - timedelta(hours=3, minutes=5),
        finished_at=now - timedelta(hours=3, minutes=4),
    )
    session.execute.side_effect = [
        _scalar_result([delayed_run, previous_success]),
        _scalar_result([delayed_run]),
        _scalar_result([]),
    ]
    app.state.test_pool.list_agents = AsyncMock(
        return_value=[
            {"agent_id": "queen:__platform__", "role": "queen", "idle_seconds": 0, "is_idle": False},
        ]
    )

    client = TestClient(app)
    resp = client.get("/api/admin/platform/queen/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["current_status"] == "delayed"
    assert data["failed_runs_last_12"] == 0
    assert data["consecutive_healthy_runs"] == 2
    assert data["last_non_healthy_at"] is None
    assert data["last_failed_at"] is None
    assert isinstance(data["last_delayed_by_minutes"], int)
    assert data["last_delayed_by_minutes"] > 0
    assert data["missed_runs_last_24h"] == 22


def test_list_queen_runs_returns_recent_heartbeat_runs():
    app, session = _build_app(role="admin")
    session.execute.return_value = _scalar_result([_make_run(run_id="queen-run-1"), _make_run(run_id="queen-run-0")])

    client = TestClient(app)
    resp = client.get("/api/admin/platform/queen/runs?limit=2")
    assert resp.status_code == 200
    data = resp.json()
    assert [row["run_id"] for row in data] == ["queen-run-1", "queen-run-0"]
    assert data[0]["project_id"] == "__platform__"


def test_get_queen_run_detail_returns_events_and_spans():
    app, session = _build_app(role="admin")
    run = _make_run(run_id="queen-run-1")
    event = MagicMock()
    event.sequence_no = 1
    event.category = "run"
    event.event_type = "run_started"
    event.payload = {"sender": "Scheduler"}
    event.created_at = datetime(2026, 4, 8, 9, 7, 0)
    span = MagicMock()
    span.span_id = "span-1"
    span.parent_span_id = None
    span.operation = "agent.run"
    span.status = "ok"
    span.start_time = datetime(2026, 4, 8, 9, 7, 0)
    span.duration_ms = 6400
    span.attributes = {}
    span.run_id = "queen-run-1"
    session.execute.side_effect = [
        _scalar_result([run]),
        _scalar_result([event]),
        _scalar_result([span]),
    ]

    client = TestClient(app)
    resp = client.get("/api/admin/platform/queen/runs/queen-run-1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["run_id"] == "queen-run-1"
    assert data["events"][0]["event_type"] == "run_started"
    assert data["spans"][0]["operation"] == "agent.run"


def test_list_platform_changes_filters_queen_events():
    app, session = _build_app(role="admin")
    session.execute.side_effect = [
        _scalar_single(1),
        _scalar_result([_make_change()]),
    ]

    client = TestClient(app)
    resp = client.get("/api/admin/platform/changes?agent_id=queen:__platform__")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_count"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["project_id"] is None
    assert data["items"][0]["agent_id"] == "queen:__platform__"
    assert data["items"][0]["related_run_id"] == "queen-run-1"


def test_list_platform_changes_serializes_naive_db_timestamps_as_utc():
    app, session = _build_app(role="admin")
    session.execute.side_effect = [
        _scalar_single(1),
        _scalar_result([_make_change()]),
    ]

    client = TestClient(app)
    resp = client.get("/api/admin/platform/changes")
    assert resp.status_code == 200
    created_at = resp.json()["items"][0]["created_at"]
    assert created_at.endswith("Z") or created_at.endswith("+00:00")
