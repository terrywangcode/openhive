"""Dashboard authentication utilities.

Provides session token encode/decode and FastAPI dependency for
extracting the current authenticated user from an HttpOnly cookie.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

import structlog
from fastapi import HTTPException, Request
from sqlalchemy import select

from hive.db.models import PlatformAuthorizedUser

logger = structlog.get_logger("hive.gateway.middleware")

# Session lifetime: 7 days
_SESSION_TTL_SECONDS = 7 * 24 * 3600


# ---------------------------------------------------------------------------
# Token utilities
# ---------------------------------------------------------------------------


def encode_session_token(user_id: str, role: str, secret: str) -> str:
    """Encode user data into a signed session token.

    Format: ``<base64url(payload>).<hex_hmac_signature>``
    """
    payload_data = {
        "uid": user_id,
        "role": role,
        "exp": time.time() + _SESSION_TTL_SECONDS,
    }
    payload = base64.urlsafe_b64encode(json.dumps(payload_data).encode()).decode().rstrip("=")
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def decode_session_token(token: str, secret: str) -> dict | None:
    """Decode and verify a session token.

    Returns the payload dict on success, or None if invalid/expired.
    """
    parts = token.rsplit(".", 1)
    if len(parts) != 2:
        return None

    payload, sig = parts
    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None

    # Restore base64 padding
    padding = 4 - len(payload) % 4
    try:
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * padding).decode())
    except (ValueError, UnicodeDecodeError):
        return None

    if data.get("exp", 0) < time.time():
        return None

    return data


# ---------------------------------------------------------------------------
# FastAPI dependency factory
# ---------------------------------------------------------------------------


def make_get_current_user(secret: str, session_factory=None):
    """Return a FastAPI dependency that validates the session cookie.

    Args:
        secret: The HMAC signing secret from HiveSettings.

    Returns:
        An async callable that raises HTTPException(401) on failure,
        or returns ``{"user_id": str, "role": str}`` on success.
    """

    async def get_current_user(request: Request) -> dict:
        token = request.cookies.get("session_token")
        if not token:
            raise HTTPException(status_code=401, detail="Not authenticated")

        data = decode_session_token(token, secret)
        if data is None:
            logger.warning("middleware.invalid_session_token")
            raise HTTPException(status_code=401, detail="Invalid or expired session")

        if session_factory is not None:
            async with session_factory() as session:
                result = await session.execute(
                    select(PlatformAuthorizedUser).where(PlatformAuthorizedUser.username == data["uid"])
                )
                db_user = result.scalar_one_or_none()

            if db_user is None or db_user.status != "active" or db_user.role != data["role"]:
                logger.warning("middleware.stale_or_disabled_session", user_id=data["uid"])
                raise HTTPException(status_code=401, detail="Invalid or expired session")

        return {"user_id": data["uid"], "role": data["role"]}

    return get_current_user


def make_get_db_session(session_factory):
    """Return a FastAPI dependency that yields a database session.

    Args:
        session_factory: Async context-manager factory (returns AsyncSession).
    """

    async def get_db_session():
        async with session_factory() as session:
            yield session

    return get_db_session
