"""Authentication API endpoints for Dashboard.

Handles username/password login and session management.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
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


@router.post("/login", response_model=MessageResponse)
async def login(
    body: LoginRequest,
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

    if db_user is None or not verify_password(body.password, db_user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if db_user.status != "active":
        raise HTTPException(
            status_code=403,
            detail="Account activation required. Use the activation link sent after invite redemption.",
        )

    token = encode_session_token(db_user.username, db_user.role, secret)

    response = JSONResponse({"message": "Login successful"})
    response.set_cookie(
        "session_token",
        token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=_SESSION_COOKIE_MAX_AGE,
    )

    logger.info("auth.login_success", username=db_user.username, role=db_user.role)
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

    if db_user.status == "pending_activation":
        if db_user.activation_expires_at is None or db_user.activation_expires_at < _utc_now_naive():
            return ActivationStatusResponse(
                status="invalid_or_expired",
                message="Activation link is invalid or has expired.",
            )
        return ActivationStatusResponse(
            status="pending_activation",
            message="Activation link is valid.",
            username=db_user.username,
        )

    return ActivationStatusResponse(
        status="already_activated",
        message="This activation link has already been used.",
        username=db_user.username,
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
    if db_user.status != "pending_activation":
        raise HTTPException(status_code=409, detail="This account has already been activated")
    if db_user.activation_expires_at is None or db_user.activation_expires_at < _utc_now_naive():
        raise HTTPException(status_code=410, detail="Activation link is invalid or has expired")

    normalized_username = body.username.strip()
    if len(normalized_username) < 3:
        raise HTTPException(status_code=422, detail="Username must be at least 3 characters")
    duplicate = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.username == normalized_username,
            PlatformAuthorizedUser.id != db_user.id,
        )
    )
    if duplicate.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="Username already exists")

    db_user.username = normalized_username
    db_user.password_hash = hash_password(body.password)
    db_user.name = body.name.strip() if body.name else None
    db_user.status = "active"
    db_user.activation_expires_at = None
    await session.commit()

    logger.info("auth.account_activated", username=db_user.username)
    return ActivateAccountResponse(
        message="Account activated successfully",
        username=db_user.username,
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
    if pending_user.status != "pending_activation":
        raise HTTPException(status_code=409, detail="This account has already been activated")
    if pending_user.activation_expires_at is None or pending_user.activation_expires_at < _utc_now_naive():
        raise HTTPException(status_code=410, detail="Activation link is invalid or has expired")

    existing_result = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.username == body.username.strip(),
        )
    )
    existing_user = existing_result.scalar_one_or_none()
    if existing_user is None or not verify_password(body.password, existing_user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if existing_user.status != "active":
        raise HTTPException(status_code=409, detail="Only active accounts can accept a new binding")

    pending_provider = pending_user.external_identity_provider or ("feishu" if pending_user.feishu_user_id else None)
    pending_external_user_id = pending_user.external_user_id or pending_user.feishu_user_id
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
    if pending_user.activation_token:
        existing_user.activation_token = pending_user.activation_token
        existing_user.activation_expires_at = None

    await session.delete(pending_user)
    await session.commit()

    logger.info(
        "auth.existing_account_bound",
        username=existing_user.username,
        feishu_user_id=existing_user.feishu_user_id,
    )
    return BindExistingAccountResponse(
        message="Existing account bound successfully",
        username=existing_user.username,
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

    if db_user is None or not verify_password(body.current_password, db_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    db_user.password_hash = hash_password(body.new_password)
    await session.commit()

    logger.info("auth.password_changed", username=db_user.username)
    return {"message": "Password changed successfully"}


@router.post("/logout", response_model=MessageResponse)
async def logout():
    """Log out current user by clearing session cookie."""
    response = JSONResponse({"message": "Logged out successfully"})
    response.delete_cookie("session_token", httponly=True, secure=True, samesite="lax")
    return response
