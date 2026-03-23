"""Authentication API endpoints for Dashboard.

Handles Feishu OAuth 2.0 login flow and session management.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select

from hive.db.models import PlatformAuthorizedUser, Project

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from packages.shared.api_types import CurrentUser

logger = structlog.get_logger("hive.gateway.api.auth")

router = APIRouter(prefix="/api/auth", tags=["auth"])


# Dependency injection placeholders (will be set by app.py)
async def get_current_user():
    """Get current authenticated user from session."""
    raise NotImplementedError("Must be overridden by app.py")


async def get_db_session() -> AsyncSession:
    """Get database session."""
    raise NotImplementedError("Must be overridden by app.py")


@router.get("/me", response_model=CurrentUser)
async def get_current_user_info(
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get current authenticated user information."""
    from packages.shared.api_types import CurrentUser

    user_id = current_user["feishu_user_id"]
    role = current_user["role"]

    # Get projects accessible to this user
    if role == "admin":
        stmt = select(Project.id).where(Project.status == "active")
    else:
        stmt = select(Project.id).where(
            Project.pm_feishu_user_id == user_id,
            Project.status == "active",
        )

    result = await session.execute(stmt)
    project_ids = [row[0] for row in result.all()]

    return CurrentUser(
        feishu_user_id=user_id,
        role=role,
        projects=project_ids,
    )


@router.get("/feishu/callback")
async def feishu_oauth_callback(
    code: str,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
):
    """Handle Feishu OAuth 2.0 callback.

    Exchange authorization code for access token, verify user is authorized,
    and create session cookie.
    """
    # TODO: Implement Feishu OAuth flow
    # 1. Exchange code for access token
    # 2. Get user info from Feishu API
    # 3. Verify user is in platform_authorized_users
    # 4. Create session token and set HttpOnly cookie
    # 5. Redirect to dashboard

    raise HTTPException(status_code=501, detail="OAuth flow not yet implemented")


@router.post("/logout")
async def logout(response: Response):
    """Log out current user by clearing session cookie."""
    response.delete_cookie("session_token", httponly=True, secure=True, samesite="lax")
    return {"message": "Logged out successfully"}
