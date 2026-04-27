"""Authentication API endpoints for Dashboard.

Handles username/password login and session management.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Protocol, cast

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from packages.shared.api_types import (
    ActivateAccountRequest,
    ActivateAccountResponse,
    ActivationStatusResponse,
    BindExistingAccountRequest,
    BindExistingAccountResponse,
    ChangePasswordRequest,
    CurrentUser,
    LoginRequest,
    MessageResponse,
)
from sqlalchemy import select

from hive.db import queries
from hive.db.models import PlatformAuthorizedUser, Project
from hive.gateway.middleware import encode_session_token
from hive.gateway.password import hash_password, verify_password

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("hive.gateway.api.auth")

router = APIRouter(prefix="/api/auth", tags=["auth"], redirect_slashes=False)

_SESSION_COOKIE_MAX_AGE = 7 * 24 * 3600  # 7 days


class _AuthorizedUserRow(Protocol):
    id: int
    username: str
    password_hash: str
    name: str | None
    role: str
    status: str
    feishu_user_id: str | None
    external_identity_provider: str | None
    external_user_id: str | None
    activation_token: str | None
    activation_expires_at: datetime | None
    status_changed_at: datetime | None
    status_changed_by: str | None


# Dependency injection placeholders (will be set by app.py / main.py)
async def get_current_user():
    """Get current authenticated user from session."""
    raise NotImplementedError("Must be overridden by app.py")


async def get_db_session():
    """Get database session."""
    raise NotImplementedError("Must be overridden by app.py")


def get_dashboard_secret() -> str:
    """Get the dashboard session secret."""
    raise NotImplementedError("Must be overridden by main.py")


def _utc_now_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _as_authorized_user_row(row: PlatformAuthorizedUser) -> _AuthorizedUserRow:
    return cast(_AuthorizedUserRow, row)


def _use_secure_session_cookie(request: Request) -> bool:
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    if forwarded_proto:
        return forwarded_proto.split(",", 1)[0].strip().lower() == "https"
    return request.url.scheme == "https"


@router.post("/login", response_model=MessageResponse)
async def login(
    body: LoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    secret: str = Depends(get_dashboard_secret),
):
    """Authenticate with username and password, set session cookie."""
    result = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.username == body.username,
        )
    )
    db_user = result.scalar_one_or_none()

    if db_user is None:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    user_row = _as_authorized_user_row(db_user)
    if not verify_password(body.password, user_row.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if user_row.status != "active":
        raise HTTPException(
            status_code=403,
            detail="Account activation required. Use the activation link sent after invite redemption.",
        )

    token = encode_session_token(user_row.username, user_row.role, secret)

    response = JSONResponse({"message": "Login successful"})
    response.set_cookie(
        "session_token",
        token,
        httponly=True,
        secure=_use_secure_session_cookie(request),
        samesite="lax",
        max_age=_SESSION_COOKIE_MAX_AGE,
    )

    logger.info("auth.login_success", username=user_row.username, role=user_row.role)
    return response


@router.get("/activate/status", response_model=ActivationStatusResponse)
async def get_activation_status(
    token: str = Query(min_length=1),
    session: AsyncSession = Depends(get_db_session),
):
    """Return the current status of an activation token before rendering the form."""
    result = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.activation_token == token,
        )
    )
    db_user = result.scalar_one_or_none()
    if db_user is None:
        return ActivationStatusResponse(
            status="invalid_or_expired",
            message="Activation link is invalid or has expired.",
        )
    user_row = _as_authorized_user_row(db_user)

    if user_row.status == "pending_activation":
        if user_row.activation_expires_at is None or user_row.activation_expires_at < _utc_now_naive():
            return ActivationStatusResponse(
                status="invalid_or_expired",
                message="Activation link is invalid or has expired.",
            )
        return ActivationStatusResponse(
            status="pending_activation",
            message="Activation link is valid.",
            username=user_row.username,
        )

    return ActivationStatusResponse(
        status="already_activated",
        message="This activation link has already been used.",
        username=user_row.username,
    )


@router.post("/activate", response_model=ActivateAccountResponse)
async def activate_account(
    body: ActivateAccountRequest,
    session: AsyncSession = Depends(get_db_session),
):
    """Activate a pending account after invite-code redemption."""
    result = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.activation_token == body.token,
        )
    )
    db_user = result.scalar_one_or_none()
    if db_user is None:
        raise HTTPException(status_code=404, detail="Activation link is invalid or has expired")
    user_row = _as_authorized_user_row(db_user)
    if user_row.status != "pending_activation":
        raise HTTPException(status_code=409, detail="This account has already been activated")
    if user_row.activation_expires_at is None or user_row.activation_expires_at < _utc_now_naive():
        raise HTTPException(status_code=410, detail="Activation link is invalid or has expired")

    normalized_username = body.username.strip()
    if len(normalized_username) < 3:
        raise HTTPException(status_code=422, detail="Username must be at least 3 characters")
    duplicate = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.username == normalized_username,
            PlatformAuthorizedUser.id != user_row.id,
        )
    )
    if duplicate.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="Username already exists")

    user_row.username = normalized_username
    user_row.password_hash = hash_password(body.password)
    user_row.name = body.name.strip() if body.name else None
    user_row.status = "active"
    user_row.activation_expires_at = None
    user_row.status_changed_at = _utc_now_naive()
    user_row.status_changed_by = normalized_username
    await session.commit()

    logger.info("auth.account_activated", username=user_row.username)
    return ActivateAccountResponse(
        message="Account activated successfully",
        username=user_row.username,
    )


@router.post("/activate/bind-existing", response_model=BindExistingAccountResponse)
async def bind_existing_account(
    body: BindExistingAccountRequest,
    session: AsyncSession = Depends(get_db_session),
):
    """Attach a pending admission to an existing active platform account."""
    pending_result = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.activation_token == body.token,
        )
    )
    pending_user = pending_result.scalar_one_or_none()
    if pending_user is None:
        raise HTTPException(status_code=404, detail="Activation link is invalid or has expired")
    pending_row = _as_authorized_user_row(pending_user)
    if pending_row.status != "pending_activation":
        raise HTTPException(status_code=409, detail="This account has already been activated")
    if pending_row.activation_expires_at is None or pending_row.activation_expires_at < _utc_now_naive():
        raise HTTPException(status_code=410, detail="Activation link is invalid or has expired")

    existing_result = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.username == body.username.strip(),
        )
    )
    existing_user = existing_result.scalar_one_or_none()
    if existing_user is None:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    existing_row = _as_authorized_user_row(existing_user)
    if not verify_password(body.password, existing_row.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if existing_row.status != "active":
        raise HTTPException(status_code=409, detail="Only active accounts can accept a new binding")

    pending_provider = pending_row.external_identity_provider or ("feishu" if pending_row.feishu_user_id else None)
    pending_external_user_id = pending_row.external_user_id or pending_row.feishu_user_id
    if pending_provider and pending_external_user_id:
        try:
            await queries.bind_authorized_user_external_identity(
                session,
                user=existing_user,
                provider=pending_provider,
                external_user_id=pending_external_user_id,
            )
        except queries.ExternalIdentityConflictError as exc:
            raise HTTPException(
                status_code=409,
                detail="This Feishu identity is already bound to another account",
            ) from exc
    if pending_row.activation_token:
        existing_row.activation_token = pending_row.activation_token
        existing_row.activation_expires_at = None

    await session.delete(pending_user)
    await session.commit()

    logger.info(
        "auth.existing_account_bound",
        username=existing_row.username,
        feishu_user_id=existing_row.feishu_user_id,
    )
    return BindExistingAccountResponse(
        message="Existing account bound successfully",
        username=existing_row.username,
    )


@router.get("/me", response_model=CurrentUser)
async def get_current_user_info(
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get current authenticated user information."""
    user_id = current_user["user_id"]
    role = current_user["role"]

    # Get projects accessible to this user
    if role == "admin":
        stmt = select(Project.id).where(Project.status == "active")
    else:
        stmt = select(Project.id).where(
            Project.pm_user_id == user_id,
            Project.status == "active",
        )

    result = await session.execute(stmt)
    project_ids = [row[0] for row in result.all()]

    return CurrentUser(
        username=user_id,
        role=role,
        projects=project_ids,
    )


@router.patch("/password", response_model=MessageResponse)
async def change_password(
    body: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Change the current user's password after verifying the existing one."""
    result = await session.execute(
        select(PlatformAuthorizedUser).where(PlatformAuthorizedUser.username == current_user["user_id"])
    )
    db_user = result.scalar_one_or_none()

    if db_user is None:
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user_row = _as_authorized_user_row(db_user)
    if not verify_password(body.current_password, user_row.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    user_row.password_hash = hash_password(body.new_password)
    await session.commit()

    logger.info("auth.password_changed", username=user_row.username)
    return {"message": "Password changed successfully"}


@router.post("/logout", response_model=MessageResponse)
async def logout(request: Request):
    """Log out current user by clearing session cookie."""
    response = JSONResponse({"message": "Logged out successfully"})
    response.delete_cookie(
        "session_token",
        httponly=True,
        secure=_use_secure_session_cookie(request),
        samesite="lax",
    )
    return response
