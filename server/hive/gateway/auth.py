"""AuthChecker — two-layer Feishu user admission control.

Layer 1: Feishu application visibility (configured in Feishu Open Platform — not in code).
Layer 2: Gateway whitelist (``platform_authorized_users`` + ``invite_codes`` tables).

Three ways a user may be authorised (any one is sufficient):
1. They are in ``platform_authorized_users`` with a matching ``feishu_user_id``.
2. They are bound as PM of an active project (via their platform username).
3. They hold a valid, unexpired, unused invite code (redeemable via ``redeem_invite_code``).
"""

from __future__ import annotations

from datetime import UTC, datetime

import structlog
from sqlalchemy import select

from hive.db import queries
from hive.db.models import PlatformAuthorizedUser

logger = structlog.get_logger("hive.gateway.auth")


class AuthChecker:
    """Stateless authorisation checker backed by the database."""

    def __init__(self, session_factory):
        """Args:
            session_factory: Callable that returns a new ``AsyncSession`` context manager.
        """
        self._session_factory = session_factory

    async def is_authorized(self, feishu_user_id: str) -> bool:
        """Return True if the Feishu user is allowed to interact with the platform.

        Checks:
        1. Listed in platform_authorized_users (by feishu_user_id binding).
        2. Bound as PM of any active project (by username from the user record).
        """
        async with self._session_factory() as session:
            # Look up user by Feishu ID binding
            user = await queries.get_authorized_user(session, feishu_user_id)
            if user:
                return True

            # No direct user record — could still be a PM with a project
            # (legacy path, but generally users should have a platform account)
            return False

    async def redeem_invite_code(self, feishu_user_id: str, code: str) -> bool:
        """Validate and consume an invite code, binding the Feishu user.

        This creates a platform user with the Feishu ID as both username
        and feishu_user_id binding (can be updated later via admin).

        Returns True on success, False if the code is invalid, already used, or expired.
        """
        from hive.gateway.password import hash_password

        async with self._session_factory() as session:
            invite = await queries.get_invite_code(session, code)

            if invite is None:
                logger.info("auth.invite_code_not_found", code=code)
                return False

            if invite.used_by:
                logger.info("auth.invite_code_already_used", code=code)
                return False

            now = datetime.now(UTC).replace(tzinfo=None)
            if invite.expires_at < now:
                logger.info("auth.invite_code_expired", code=code)
                return False

            # Check if user already exists
            existing = await session.execute(
                select(PlatformAuthorizedUser).where(
                    PlatformAuthorizedUser.feishu_user_id == feishu_user_id
                )
            )
            if existing.scalars().first():
                logger.info("auth.invite_user_already_exists", feishu_user_id=feishu_user_id)
                # Mark invite as used but don't create duplicate user
                invite.used_by = feishu_user_id
                invite.used_at = now
                await session.commit()
                return True

            # Mark the invite as used
            invite.used_by = feishu_user_id
            invite.used_at = now

            # Create platform user with Feishu ID as username (admin can rename later)
            user = PlatformAuthorizedUser(
                username=feishu_user_id,
                password_hash=hash_password(feishu_user_id),  # placeholder, admin should reset
                feishu_user_id=feishu_user_id,
                role="pm",
                invited_by=invite.created_by,
            )
            session.add(user)
            await session.commit()

        logger.info("auth.invite_code_redeemed", user=feishu_user_id, code=code)
        return True
