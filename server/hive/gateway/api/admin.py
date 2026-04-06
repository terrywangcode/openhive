"""Admin API endpoints for Dashboard.

Platform management endpoints - only accessible to admin users.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import structlog
from fastapi import APIRouter, Depends, HTTPException
from packages.shared.api_types import (
    AddUserRequest,
    AuthorizedUser,
    CreateInviteCodeRequest,
    InviteCodeInfo,
    ResetPasswordRequest,
    UpdateUserFeishuBindingRequest,
)
from sqlalchemy import select

from hive.db.models import InviteCode, PlatformAuthorizedUser
from hive.gateway.password import hash_password

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("hive.gateway.api.admin")

router = APIRouter(prefix="/api/admin", tags=["admin"], redirect_slashes=False)


# Dependency injection placeholders (will be set by app.py)
async def get_current_user():
    """Get current authenticated user from session."""
    raise NotImplementedError("Must be overridden by app.py")


async def get_db_session() -> AsyncSession:
    """Get database session."""
    raise NotImplementedError("Must be overridden by app.py")


def require_admin(current_user: dict = Depends(get_current_user)):
    """Require admin role."""
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


@router.get("/users", response_model=list[AuthorizedUser])
async def list_users(
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Get list of all authorized users."""
    stmt = select(PlatformAuthorizedUser).order_by(PlatformAuthorizedUser.created_at.desc())
    result = await session.execute(stmt)
    users = result.scalars().all()

    return [
        AuthorizedUser(
            username=user.username,
            name=user.name,
            role=user.role,
            status=user.status,
            feishu_user_id=user.feishu_user_id,
            invited_by=user.invited_by,
            created_at=user.created_at,
        )
        for user in users
    ]


@router.post("/users", response_model=AuthorizedUser)
async def add_user(
    request: AddUserRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Add a new authorized user with username and password."""
    if request.role == "admin":
        raise HTTPException(status_code=400, detail="Cannot create additional admin users")

    # Check if user already exists
    stmt = select(PlatformAuthorizedUser).where(
        PlatformAuthorizedUser.username == request.username
    )
    result = await session.execute(stmt)
    existing = result.scalars().first()

    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")

    # Create new user
    user = PlatformAuthorizedUser(
        username=request.username,
        password_hash=hash_password(request.password),
        role=request.role,
        status="active",
        invited_by=admin["user_id"],
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)

    logger.info("admin.user_added", username=request.username, role=request.role)

    return AuthorizedUser(
        username=user.username,
        name=user.name,
        role=user.role,
        status=user.status,
        feishu_user_id=user.feishu_user_id,
        invited_by=user.invited_by,
        created_at=user.created_at,
    )


@router.patch("/users/{username}/feishu-binding", response_model=AuthorizedUser)
async def update_user_feishu_binding(
    username: str,
    request: UpdateUserFeishuBindingRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Set or clear the Feishu user binding for a platform user."""
    result = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.username == username
        )
    )
    db_user = result.scalars().first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")

    normalized_feishu_user_id = request.feishu_user_id.strip() if request.feishu_user_id else None
    if normalized_feishu_user_id:
        duplicate = await session.execute(
            select(PlatformAuthorizedUser).where(
                PlatformAuthorizedUser.feishu_user_id == normalized_feishu_user_id,
                PlatformAuthorizedUser.username != username,
            )
        )
        existing = duplicate.scalars().first()
        if existing is not None:
            raise HTTPException(status_code=409, detail="Feishu user ID is already bound to another account")

    db_user.feishu_user_id = normalized_feishu_user_id
    await session.commit()
    await session.refresh(db_user)

    logger.info(
        "admin.user_feishu_binding_updated",
        username=username,
        feishu_user_id=normalized_feishu_user_id,
        by=admin["user_id"],
    )

    return AuthorizedUser(
        username=db_user.username,
        name=db_user.name,
        role=db_user.role,
        status=db_user.status,
        feishu_user_id=db_user.feishu_user_id,
        invited_by=db_user.invited_by,
        created_at=db_user.created_at,
    )


@router.post("/users/{username}/reset-password")
async def reset_user_password(
    username: str,
    request: ResetPasswordRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Reset another user's password (admin only, no current password required)."""
    result = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.username == username
        )
    )
    db_user = result.scalars().first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")

    db_user.password_hash = hash_password(request.new_password)
    await session.commit()

    logger.info(
        "admin.password_reset",
        target=username,
        by=admin["user_id"],
    )
    return {"message": f"Password reset for {username}"}


@router.get("/invite-codes", response_model=list[InviteCodeInfo])
async def list_invite_codes(
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Get list of all invite codes."""
    stmt = select(InviteCode).order_by(InviteCode.created_at.desc())
    result = await session.execute(stmt)
    codes = result.scalars().all()

    now = datetime.now(UTC).replace(tzinfo=None)

    return [
        InviteCodeInfo(
            code=code.code,
            created_by=code.created_by,
            used_by=code.used_by,
            used_at=code.used_at,
            expires_at=code.expires_at,
            status="used" if code.used_by else ("expired" if code.expires_at < now else "active"),
        )
        for code in codes
    ]


@router.post("/invite-codes", response_model=InviteCodeInfo)
async def create_invite_code(
    request: CreateInviteCodeRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Generate a new invite code."""
    import secrets

    code = secrets.token_urlsafe(16)[:12].upper()
    expires_at = datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=request.expires_in_hours)

    invite = InviteCode(
        code=code,
        created_by=admin["user_id"],
        expires_at=expires_at,
    )
    session.add(invite)
    await session.commit()
    await session.refresh(invite)

    logger.info("admin.invite_code_created", code=code, expires_at=expires_at)

    return InviteCodeInfo(
        code=invite.code,
        created_by=invite.created_by,
        used_by=None,
        used_at=None,
        expires_at=invite.expires_at,
        status="active",
    )
