"""AuthChecker — two-layer Feishu user admission control.

Layer 1: Feishu application visibility (configured in Feishu Open Platform — not in code).
Layer 2: Gateway whitelist (``platform_authorized_users`` + ``invite_codes`` tables).

Three ways a user may be authorised (any one is sufficient):
1. They are in ``platform_authorized_users`` with a matching ``feishu_user_id``.
2. They are bound as PM of an active project (via their platform username).
3. They hold a valid, unexpired, unused invite code (redeemable via ``redeem_invite_code``).
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog

from hive.channels import ProviderIdentity
from hive.db import queries
from hive.db.models import PlatformAuthorizedUser

logger = structlog.get_logger("hive.gateway.auth")


@dataclass(frozen=True)
class InviteRedemptionResult:
    """Outcome of redeeming one invite code."""

    status: str
    dashboard_url: str
    activation_url: str | None = None
    username: str | None = None


class AuthChecker:
    """Stateless authorisation checker backed by the database."""

    def __init__(self, session_factory, *, dashboard_base_url: str = "http://localhost:3000"):
        """Args:
        session_factory: Callable that returns a new ``AsyncSession`` context manager.
        """
        self._session_factory = session_factory
        self._dashboard_base_url = dashboard_base_url.rstrip("/")

    async def is_authorized(self, feishu_user_id: str) -> bool:
        """Return True if the Feishu user is allowed to interact with the platform.

        Checks:
        1. Listed in platform_authorized_users (by feishu_user_id binding).
        2. Bound as PM of any active project (by username from the user record).
        """
        provider_identity = ProviderIdentity(provider="feishu", actor_id=feishu_user_id)
        async with self._session_factory() as session:
            # Look up user by Feishu ID binding
            user = await queries.get_authorized_user(session, provider_identity.actor_id)
            if user:
                return True

            # Also allow users who are bound to at least one project-scoped Keeper.
            return await queries.has_project_pm_binding(session, provider_identity.actor_id)

    async def redeem_invite_code(self, feishu_user_id: str, code: str) -> InviteRedemptionResult | None:
        """Validate and consume an invite code, binding the Feishu user.

        Invite redemption grants admission, but the user may still need to
        activate their dashboard account before normal login.
        """
        from hive.gateway.password import hash_password

        provider_identity = ProviderIdentity(provider="feishu", actor_id=feishu_user_id)

        async with self._session_factory() as session:
            invite = await queries.get_invite_code(session, code)

            if invite is None:
                logger.info("auth.invite_code_not_found", code=code)
                return None

            if invite.used_by:
                logger.info("auth.invite_code_already_used", code=code)
                return None

            now = datetime.now(UTC).replace(tzinfo=None)
            if invite.expires_at < now:
                logger.info("auth.invite_code_expired", code=code)
                return None

            user = await queries.get_authorized_user_by_external_identity(
                session,
                provider=provider_identity.provider,
                external_user_id=provider_identity.actor_id,
            )
            if user:
                logger.info(
                    "auth.invite_user_already_exists",
                    feishu_user_id=feishu_user_id,
                    status=user.status,
                )
                invite.used_by = feishu_user_id
                invite.used_at = now
                if user.status == "pending_activation":
                    activation_missing = (
                        not user.activation_token
                        or user.activation_expires_at is None
                        or user.activation_expires_at < now
                    )
                    if activation_missing:
                        user.activation_token = secrets.token_urlsafe(24)
                        user.activation_expires_at = now.replace(microsecond=0) + timedelta(hours=24)
                await session.commit()
                activation_url = (
                    f"{self._dashboard_base_url}/activate?token={user.activation_token}"
                    if user.status == "pending_activation" and user.activation_token
                    else None
                )
                return InviteRedemptionResult(
                    status=user.status,
                    dashboard_url=f"{self._dashboard_base_url}/login",
                    activation_url=activation_url,
                    username=user.username,
                )

            # Mark the invite as used
            invite.used_by = feishu_user_id
            invite.used_at = now
            activation_token = secrets.token_urlsafe(24)
            activation_expires_at = now.replace(microsecond=0) + timedelta(hours=24)

            # Create a pending user that must finish activation in the dashboard.
            user = PlatformAuthorizedUser(
                username=feishu_user_id,
                password_hash=hash_password(feishu_user_id),  # placeholder, admin should reset
                feishu_user_id=feishu_user_id,
                external_identity_provider=provider_identity.provider,
                external_user_id=provider_identity.actor_id,
                role="pm",
                status="pending_activation",
                activation_token=activation_token,
                activation_expires_at=activation_expires_at,
                invited_by=invite.created_by,
            )
            session.add(user)
            await session.commit()

        logger.info("auth.invite_code_redeemed", user=feishu_user_id, code=code)
        return InviteRedemptionResult(
            status="pending_activation",
            dashboard_url=f"{self._dashboard_base_url}/login",
            activation_url=f"{self._dashboard_base_url}/activate?token={activation_token}",
            username=user.username,
        )
