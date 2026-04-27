"""Tests for Dashboard auth API endpoints and session token utilities."""

import time
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.gateway.api.auth import (
    get_current_user,
    get_dashboard_secret,
    get_db_session,
    router,
)
from hive.gateway.middleware import (
    decode_session_token,
    encode_session_token,
    make_get_current_user,
)
from hive.gateway.password import hash_password, verify_password

# ---------------------------------------------------------------------------
# Session token utilities
# ---------------------------------------------------------------------------


def test_encode_decode_roundtrip():
    """Encoded token decodes back to original values."""
    secret = "test-secret"
    token = encode_session_token("alice", "pm", secret)
    data = decode_session_token(token, secret)
    assert data is not None
    assert data["uid"] == "alice"
    assert data["role"] == "pm"


def test_decode_rejects_wrong_secret():
    """Token signed with wrong secret is rejected."""
    token = encode_session_token("alice", "pm", "correct-secret")
    assert decode_session_token(token, "wrong-secret") is None


def test_decode_rejects_tampered_payload():
    """Tampered payload (different user) is rejected."""
    import base64
    import json

    secret = "test-secret"
    token = encode_session_token("alice", "pm", secret)

    payload, sig = token.rsplit(".", 1)
    padding = 4 - len(payload) % 4
    data = json.loads(base64.urlsafe_b64decode(payload + "=" * padding).decode())
    data["uid"] = "attacker"
    new_payload = base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")
    tampered_token = f"{new_payload}.{sig}"

    assert decode_session_token(tampered_token, secret) is None


def test_decode_rejects_expired_token():
    """Token with past expiration is rejected."""
    import base64
    import hashlib
    import hmac
    import json

    secret = "test-secret"
    payload_data = {"uid": "alice", "role": "pm", "exp": time.time() - 100}
    payload = base64.urlsafe_b64encode(json.dumps(payload_data).encode()).decode().rstrip("=")
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    token = f"{payload}.{sig}"

    assert decode_session_token(token, secret) is None


def test_decode_rejects_malformed_token():
    """Malformed token (no dot separator) is rejected."""
    assert decode_session_token("notavalidtoken", "secret") is None


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------


def test_hash_and_verify_password():
    """Password can be hashed and verified."""
    hashed = hash_password("secret123")
    assert hashed.startswith("scrypt:")
    assert verify_password("secret123", hashed)


def test_verify_wrong_password():
    """Wrong password is rejected."""
    hashed = hash_password("correct")
    assert not verify_password("wrong", hashed)


def test_verify_malformed_hash():
    """Malformed hash string is rejected."""
    assert not verify_password("any", "not-a-valid-hash")


# ---------------------------------------------------------------------------
# /api/auth/me
# ---------------------------------------------------------------------------


def _row_result(rows: list):
    result = MagicMock()
    result.all.return_value = rows
    return result


def _async_gen(session):
    async def dep():
        yield session

    return dep


def test_get_me_returns_current_user_info():
    """GET /api/auth/me returns user info with project list."""
    session = AsyncMock()
    session.execute.return_value = _row_result([("proj1",), ("proj2",)])

    app = FastAPI()
    app.include_router(router)

    pm_user = {"user_id": "alice", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/auth/me")
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "alice"
    assert data["role"] == "pm"
    assert "proj1" in data["projects"]
    assert "proj2" in data["projects"]


def test_get_me_unauthenticated_raises_401():
    """GET /api/auth/me without session raises 401."""
    from fastapi import HTTPException

    app = FastAPI()
    app.include_router(router)
    session = AsyncMock()

    async def reject():
        raise HTTPException(status_code=401, detail="Not authenticated")

    app.dependency_overrides[get_current_user] = reject
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401


def test_get_me_admin_gets_all_projects():
    """Admin user's project list contains all active project IDs."""
    session = AsyncMock()
    session.execute.return_value = _row_result([("proj1",), ("proj2",), ("proj3",)])

    app = FastAPI()
    app.include_router(router)

    admin_user = {"user_id": "admin", "role": "admin"}
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/auth/me")
    assert resp.status_code == 200
    data = resp.json()
    assert data["role"] == "admin"
    assert set(data["projects"]) == {"proj1", "proj2", "proj3"}


# ---------------------------------------------------------------------------
# /api/auth/login
# ---------------------------------------------------------------------------


def _mock_db_user(username: str = "alice", password: str = "secret123", role: str = "pm"):
    """Create a mock PlatformAuthorizedUser."""
    user = MagicMock()
    user.username = username
    user.password_hash = hash_password(password)
    user.role = role
    user.status = "active"
    user.feishu_user_id = None
    user.external_identity_provider = None
    user.external_user_id = None
    user.activation_token = None
    user.activation_expires_at = None
    return user


def test_login_success():
    """Valid username/password → 200 with session cookie."""
    session = AsyncMock()
    db_user = _mock_db_user("alice", "secret123", "pm")
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = db_user
    session.execute.return_value = mock_result

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_dashboard_secret] = lambda: "test-secret"

    client = TestClient(app)
    resp = client.post("/api/auth/login", json={"username": "alice", "password": "secret123"})

    assert resp.status_code == 200
    assert "session_token" in resp.cookies
    cookie_header = resp.headers.get("set-cookie", "")
    assert "httponly" in cookie_header.lower()
    assert "secure" not in cookie_header.lower()

    # Verify the token is valid
    token = resp.cookies["session_token"]
    data = decode_session_token(token, "test-secret")
    assert data is not None
    assert data["uid"] == "alice"
    assert data["role"] == "pm"


def test_login_wrong_password():
    """Wrong password → 401."""
    session = AsyncMock()
    db_user = _mock_db_user("alice", "correct", "pm")
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = db_user
    session.execute.return_value = mock_result

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_dashboard_secret] = lambda: "test-secret"

    client = TestClient(app)
    resp = client.post("/api/auth/login", json={"username": "alice", "password": "wrong"})
    assert resp.status_code == 401


def test_login_unknown_user():
    """Non-existent username → 401."""
    session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    session.execute.return_value = mock_result

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_dashboard_secret] = lambda: "test-secret"

    client = TestClient(app)
    resp = client.post("/api/auth/login", json={"username": "nobody", "password": "any"})
    assert resp.status_code == 401


def test_login_pending_activation_user_gets_403():
    """Pending users must activate before standard login."""
    session = AsyncMock()
    db_user = _mock_db_user("alice", "secret123", "pm")
    db_user.status = "pending_activation"
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = db_user
    session.execute.return_value = mock_result

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_dashboard_secret] = lambda: "test-secret"

    client = TestClient(app)
    resp = client.post("/api/auth/login", json={"username": "alice", "password": "secret123"})
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# /api/auth/password (change password)
# ---------------------------------------------------------------------------


def test_change_password_success():
    """Valid current password + new password → 200."""
    session = AsyncMock()
    db_user = _mock_db_user("alice", "old_pass", "pm")
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = db_user
    session.execute.return_value = mock_result
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "alice", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.patch(
        "/api/auth/password",
        json={"current_password": "old_pass", "new_password": "new_pass_123"},
    )
    assert resp.status_code == 200
    assert "changed" in resp.json()["message"].lower()
    # Verify the hash was actually updated
    assert verify_password("new_pass_123", db_user.password_hash)


def test_change_password_wrong_current():
    """Wrong current password → 400."""
    session = AsyncMock()
    db_user = _mock_db_user("alice", "correct_pass", "pm")
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = db_user
    session.execute.return_value = mock_result

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "alice", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.patch(
        "/api/auth/password",
        json={"current_password": "wrong_pass", "new_password": "new_pass_123"},
    )
    assert resp.status_code == 400


def test_change_password_too_short():
    """New password below min length → 422."""
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "alice", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(AsyncMock())

    client = TestClient(app)
    resp = client.patch(
        "/api/auth/password",
        json={"current_password": "old_pass", "new_password": "short"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# /api/auth/activate
# ---------------------------------------------------------------------------


def test_activate_account_success():
    """Valid token activates the user and updates credentials."""
    session = AsyncMock()
    db_user = _mock_db_user("ou_temp", "placeholder", "pm")
    db_user.status = "pending_activation"
    db_user.activation_token = "token-123"
    db_user.activation_expires_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0) + timedelta(hours=1)
    db_user.id = 1

    token_result = MagicMock()
    token_result.scalar_one_or_none.return_value = db_user
    dup_result = MagicMock()
    dup_result.scalar_one_or_none.return_value = None
    session.execute = AsyncMock(side_effect=[token_result, dup_result])
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.post(
        "/api/auth/activate",
        json={
            "token": "token-123",
            "username": "alice",
            "password": "new_password_123",
            "name": "Alice",
        },
    )

    assert resp.status_code == 200
    assert resp.json()["username"] == "alice"
    assert db_user.status == "active"
    assert db_user.activation_token == "token-123"
    assert verify_password("new_password_123", db_user.password_hash)


def test_activation_status_pending_token():
    """Pending activation tokens should report a valid precheck state."""
    session = AsyncMock()
    db_user = _mock_db_user("ou_temp", "placeholder", "pm")
    db_user.status = "pending_activation"
    db_user.activation_token = "token-123"
    db_user.activation_expires_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0) + timedelta(hours=1)

    token_result = MagicMock()
    token_result.scalar_one_or_none.return_value = db_user
    session.execute = AsyncMock(return_value=token_result)

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/auth/activate/status", params={"token": "token-123"})

    assert resp.status_code == 200
    assert resp.json()["status"] == "pending_activation"


def test_activation_status_already_activated_token():
    """Tokens attached to active users should report already activated."""
    session = AsyncMock()
    db_user = _mock_db_user("alice", "placeholder", "pm")
    db_user.status = "active"
    db_user.activation_token = "token-123"
    db_user.activation_expires_at = None

    token_result = MagicMock()
    token_result.scalar_one_or_none.return_value = db_user
    session.execute = AsyncMock(return_value=token_result)

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/auth/activate/status", params={"token": "token-123"})

    assert resp.status_code == 200
    assert resp.json()["status"] == "already_activated"


def test_activation_status_invalid_token():
    """Unknown activation tokens should report invalid or expired."""
    session = AsyncMock()
    token_result = MagicMock()
    token_result.scalar_one_or_none.return_value = None
    session.execute = AsyncMock(return_value=token_result)

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/auth/activate/status", params={"token": "missing-token"})

    assert resp.status_code == 200
    assert resp.json()["status"] == "invalid_or_expired"


def test_activate_account_rejects_duplicate_username():
    """Activation must fail when the chosen username already exists."""
    session = AsyncMock()
    db_user = _mock_db_user("ou_temp", "placeholder", "pm")
    db_user.status = "pending_activation"
    db_user.activation_token = "token-123"
    db_user.activation_expires_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0) + timedelta(hours=1)
    db_user.id = 1

    token_result = MagicMock()
    token_result.scalar_one_or_none.return_value = db_user
    dup_result = MagicMock()
    dup_result.scalar_one_or_none.return_value = MagicMock()
    session.execute = AsyncMock(side_effect=[token_result, dup_result])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.post(
        "/api/auth/activate",
        json={
            "token": "token-123",
            "username": "alice",
            "password": "new_password_123",
        },
    )
    assert resp.status_code == 409


def test_activate_account_rejects_blank_username_after_trimming():
    """Activation must reject usernames that become blank after trimming."""
    session = AsyncMock()
    db_user = _mock_db_user("ou_temp", "placeholder", "pm")
    db_user.status = "pending_activation"
    db_user.activation_token = "token-123"
    db_user.activation_expires_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0) + timedelta(hours=1)
    db_user.id = 1

    token_result = MagicMock()
    token_result.scalar_one_or_none.return_value = db_user
    session.execute = AsyncMock(return_value=token_result)

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.post(
        "/api/auth/activate",
        json={
            "token": "token-123",
            "username": "   ",
            "password": "new_password_123",
        },
    )
    assert resp.status_code == 422


def test_bind_existing_account_success():
    """Pending admission can be attached to an existing active account."""
    session = AsyncMock()
    pending_user = _mock_db_user("ou_temp", "placeholder", "pm")
    pending_user.status = "pending_activation"
    pending_user.activation_token = "token-123"
    pending_user.activation_expires_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0) + timedelta(hours=1)
    pending_user.feishu_user_id = "ou_real_user"
    active_user = _mock_db_user("alice", "existing_password_123", "pm")
    active_user.status = "active"
    active_user.feishu_user_id = None

    pending_result = MagicMock()
    pending_result.scalar_one_or_none.return_value = pending_user
    active_result = MagicMock()
    active_result.scalar_one_or_none.return_value = active_user
    duplicate_result = MagicMock()
    duplicate_result.scalars.return_value.first.return_value = None
    session.execute = AsyncMock(side_effect=[pending_result, active_result, duplicate_result])
    session.delete = AsyncMock()
    session.commit = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.post(
        "/api/auth/activate/bind-existing",
        json={
            "token": "token-123",
            "username": "alice",
            "password": "existing_password_123",
        },
    )

    assert resp.status_code == 200
    assert resp.json()["username"] == "alice"
    assert active_user.feishu_user_id == "ou_real_user"
    assert active_user.external_identity_provider == "feishu"
    assert active_user.external_user_id == "ou_real_user"
    assert active_user.activation_token == "token-123"
    session.delete.assert_awaited_once_with(pending_user)


def test_bind_existing_account_rejects_invalid_credentials():
    """Binding must fail if the existing account credentials are wrong."""
    session = AsyncMock()
    pending_user = _mock_db_user("ou_temp", "placeholder", "pm")
    pending_user.status = "pending_activation"
    pending_user.activation_token = "token-123"
    pending_user.activation_expires_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0) + timedelta(hours=1)

    active_user = _mock_db_user("alice", "correct_password_123", "pm")
    pending_result = MagicMock()
    pending_result.scalar_one_or_none.return_value = pending_user
    active_result = MagicMock()
    active_result.scalar_one_or_none.return_value = active_user
    session.execute = AsyncMock(side_effect=[pending_result, active_result])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.post(
        "/api/auth/activate/bind-existing",
        json={
            "token": "token-123",
            "username": "alice",
            "password": "wrong_password_123",
        },
    )

    assert resp.status_code == 401


def test_bind_existing_account_rejects_feishu_conflict():
    """Binding must fail when the target account already owns a different Feishu ID."""
    session = AsyncMock()
    pending_user = _mock_db_user("ou_temp", "placeholder", "pm")
    pending_user.status = "pending_activation"
    pending_user.activation_token = "token-123"
    pending_user.activation_expires_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0) + timedelta(hours=1)
    pending_user.feishu_user_id = "ou_pending"

    active_user = _mock_db_user("alice", "existing_password_123", "pm")
    active_user.feishu_user_id = "ou_other"
    active_user.external_identity_provider = "feishu"
    active_user.external_user_id = "ou_other"
    pending_result = MagicMock()
    pending_result.scalar_one_or_none.return_value = pending_user
    active_result = MagicMock()
    active_result.scalar_one_or_none.return_value = active_user
    duplicate_result = MagicMock()
    duplicate_result.scalars.return_value.first.return_value = MagicMock()
    session.execute = AsyncMock(side_effect=[pending_result, active_result, duplicate_result])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.post(
        "/api/auth/activate/bind-existing",
        json={
            "token": "token-123",
            "username": "alice",
            "password": "existing_password_123",
        },
    )

    assert resp.status_code == 409


# ---------------------------------------------------------------------------
# /api/auth/logout
# ---------------------------------------------------------------------------


def test_logout_clears_session_cookie():
    """POST /api/auth/logout clears session and returns JSON."""
    app = FastAPI()
    app.include_router(router)

    client = TestClient(app)
    resp = client.post("/api/auth/logout")
    assert resp.status_code == 200
    assert "Logged out" in resp.json()["message"]
    cookie_header = resp.headers.get("set-cookie", "")
    assert "session_token=" in cookie_header
    assert "max-age=0" in cookie_header.lower()
    assert "secure" not in cookie_header.lower()


# ---------------------------------------------------------------------------
# make_get_current_user dependency
# ---------------------------------------------------------------------------


def _make_protected_app(secret: str, session_factory=None) -> FastAPI:
    """Build a minimal app that uses make_get_current_user as a dependency."""
    from fastapi import Depends

    dep = make_get_current_user(secret, session_factory)

    app = FastAPI()

    @app.get("/protected")
    async def protected(user: dict = Depends(dep)):
        return user

    return app


def test_make_get_current_user_no_cookie_returns_401():
    """Request without session_token cookie gets 401."""
    app = _make_protected_app("test-secret")
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/protected")
    assert resp.status_code == 401


def test_make_get_current_user_invalid_token_returns_401():
    """Request with tampered/invalid token gets 401."""
    app = _make_protected_app("test-secret")
    client = TestClient(app, raise_server_exceptions=False)
    client.cookies.set("session_token", "invalid.token.value")
    resp = client.get("/protected")
    assert resp.status_code == 401


def test_make_get_current_user_valid_token_returns_user():
    """Valid signed token grants access and returns user dict."""
    secret = "test-secret"
    token = encode_session_token("alice", "pm", secret)

    app = _make_protected_app(secret)
    client = TestClient(app, raise_server_exceptions=False)
    client.cookies.set("session_token", token)
    resp = client.get("/protected")
    assert resp.status_code == 200
    data = resp.json()
    assert data["user_id"] == "alice"
    assert data["role"] == "pm"


def test_make_get_current_user_wrong_secret_returns_401():
    """Token signed with a different secret is rejected."""
    token = encode_session_token("alice", "pm", "original-secret")

    app = _make_protected_app("different-secret")
    client = TestClient(app, raise_server_exceptions=False)
    client.cookies.set("session_token", token)
    resp = client.get("/protected")
    assert resp.status_code == 401


def test_make_get_current_user_disabled_user_returns_401():
    """Valid cookie is rejected when the backing user row is disabled."""
    from contextlib import asynccontextmanager

    secret = "test-secret"
    token = encode_session_token("alice", "pm", secret)
    session = AsyncMock()
    db_user = _mock_db_user("alice", "secret123", "pm")
    db_user.status = "disabled"
    result = MagicMock()
    result.scalar_one_or_none.return_value = db_user
    session.execute.return_value = result

    @asynccontextmanager
    async def _session_factory():
        yield session

    app = _make_protected_app(secret, _session_factory)
    client = TestClient(app, raise_server_exceptions=False)
    client.cookies.set("session_token", token)
    resp = client.get("/protected")
    assert resp.status_code == 401
