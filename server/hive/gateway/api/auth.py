"""Authentication API endpoints for Dashboard.

Handles username/password login and session management.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from packages.shared.api_types import ChangePasswordRequest, CurrentUser, LoginRequest
from sqlalchemy import select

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


@router.post("/login")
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


@router.patch("/password")
async def change_password(
    body: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Change the current user's password after verifying the existing one."""
    result = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.username == current_user["user_id"]
        )
    )
    db_user = result.scalar_one_or_none()

    if db_user is None or not verify_password(body.current_password, db_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    db_user.password_hash = hash_password(body.new_password)
    await session.commit()

    logger.info("auth.password_changed", username=db_user.username)
    return {"message": "Password changed successfully"}


@router.post("/logout")
async def logout():
    """Log out current user by clearing session cookie."""
    response = JSONResponse({"message": "Logged out successfully"})
    response.delete_cookie("session_token", httponly=True, secure=True, samesite="lax")
    return response
