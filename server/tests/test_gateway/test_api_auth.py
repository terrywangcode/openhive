"""Tests for Dashboard auth API endpoints and session token utilities."""

import time
from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.gateway.api.auth import get_current_user, get_db_session, router
from hive.gateway.middleware import (
    decode_session_token,
    encode_session_token,
    make_get_current_user,
)

# ---------------------------------------------------------------------------
# Session token utilities
# ---------------------------------------------------------------------------

def test_encode_decode_roundtrip():
    """Encoded token decodes back to original values."""
    secret = "test-secret"
    token = encode_session_token("ou_user1", "pm", secret)
    data = decode_session_token(token, secret)
    assert data is not None
    assert data["uid"] == "ou_user1"
    assert data["role"] == "pm"


def test_decode_rejects_wrong_secret():
    """Token signed with wrong secret is rejected."""
    token = encode_session_token("ou_user1", "pm", "correct-secret")
    assert decode_session_token(token, "wrong-secret") is None


def test_decode_rejects_tampered_payload():
    """Tampered payload (different user) is rejected."""
    import base64
    import json

    secret = "test-secret"
    token = encode_session_token("ou_user1", "pm", secret)

    # Tamper the payload part
    payload, sig = token.rsplit(".", 1)
    padding = 4 - len(payload) % 4
    data = json.loads(base64.urlsafe_b64decode(payload + "=" * padding).decode())
    data["uid"] = "ou_attacker"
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
    payload_data = {"uid": "ou_user1", "role": "pm", "exp": time.time() - 100}
    payload = base64.urlsafe_b64encode(json.dumps(payload_data).encode()).decode().rstrip("=")
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    token = f"{payload}.{sig}"

    assert decode_session_token(token, secret) is None


def test_decode_rejects_malformed_token():
    """Malformed token (no dot separator) is rejected."""
    assert decode_session_token("notavalidtoken", "secret") is None


# ---------------------------------------------------------------------------
# /api/auth/me
# ---------------------------------------------------------------------------

def _scalar_result(items: list):
    result = MagicMock()
    scalars = MagicMock()
    scalars.all.return_value = items
    result.scalars.return_value = scalars
    return result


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
    # Query for project IDs
    session.execute.return_value = _row_result([("proj1",), ("proj2",)])

    app = FastAPI()
    app.include_router(router)

    pm_user = {"feishu_user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_current_user] = lambda: pm_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/auth/me")
    assert resp.status_code == 200
    data = resp.json()
    assert data["feishu_user_id"] == "ou_pm1"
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


# ---------------------------------------------------------------------------
# /api/auth/logout
# ---------------------------------------------------------------------------

def test_logout_clears_session_cookie():
    """POST /api/auth/logout deletes the session_token cookie."""
    app = FastAPI()
    app.include_router(router)

    client = TestClient(app)
    resp = client.post("/api/auth/logout")
    assert resp.status_code == 200
    assert "Logged out" in resp.json()["message"]


# ---------------------------------------------------------------------------
# /api/auth/feishu/callback
# ---------------------------------------------------------------------------

def test_feishu_callback_not_implemented():
    """OAuth callback returns 501 until implemented."""
    session = AsyncMock()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/auth/feishu/callback?code=testcode")
    assert resp.status_code == 501


def test_get_me_admin_gets_all_projects():
    """Admin user's project list contains all active project IDs."""
    session = AsyncMock()
    session.execute.return_value = _row_result([("proj1",), ("proj2",), ("proj3",)])

    app = FastAPI()
    app.include_router(router)

    admin_user = {"feishu_user_id": "ou_admin", "role": "admin"}
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    resp = client.get("/api/auth/me")
    assert resp.status_code == 200
    data = resp.json()
    assert data["role"] == "admin"
    assert set(data["projects"]) == {"proj1", "proj2", "proj3"}


# ---------------------------------------------------------------------------
# make_get_current_user dependency
# ---------------------------------------------------------------------------

def _make_protected_app(secret: str) -> FastAPI:
    """Build a minimal app that uses make_get_current_user as a dependency."""
    from fastapi import Depends

    dep = make_get_current_user(secret)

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
    token = encode_session_token("ou_user1", "pm", secret)

    app = _make_protected_app(secret)
    client = TestClient(app, raise_server_exceptions=False)
    client.cookies.set("session_token", token)
    resp = client.get("/protected")
    assert resp.status_code == 200
    data = resp.json()
    assert data["feishu_user_id"] == "ou_user1"
    assert data["role"] == "pm"


def test_make_get_current_user_wrong_secret_returns_401():
    """Token signed with a different secret is rejected."""
    token = encode_session_token("ou_user1", "pm", "original-secret")

    app = _make_protected_app("different-secret")
    client = TestClient(app, raise_server_exceptions=False)
    client.cookies.set("session_token", token)
    resp = client.get("/protected")
    assert resp.status_code == 401
