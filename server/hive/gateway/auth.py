"""AuthChecker — provider-aware admission control for direct messaging.

Layer 1: provider-side application visibility (configured outside OpenHive).
Layer 2: Gateway whitelist (``platform_authorized_users`` + ``invite_codes`` tables).

Three ways a user may be authorised (any one is sufficient):
1. They are in ``platform_authorized_users`` with a matching external identity.
2. They are bound as PM of an active project (via their platform username).
3. They hold a valid, unexpired, unused invite code (redeemable via ``redeem_invite_code``).
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol, cast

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


class _InviteCodeRow(Protocol):
    created_by: str
    used_by: str | None
    used_at: datetime | None
    expires_at: datetime


class _AuthorizedUserRow(Protocol):
    username: str
    status: str
    activation_token: str | None
    activation_expires_at: datetime | None


def _as_invite_code_row(row: object) -> _InviteCodeRow:
    return cast(_InviteCodeRow, row)


def _as_authorized_user_row(row: PlatformAuthorizedUser) -> _AuthorizedUserRow:
    return cast(_AuthorizedUserRow, row)


class AuthChecker:
    """Stateless authorisation checker backed by the database."""

    def __init__(self, session_factory, *, dashboard_base_url: str = "http://localhost:3000"):
        """Args:
        session_factory: Callable that returns a new ``AsyncSession`` context manager.
        """
        self._session_factory = session_factory
        self._dashboard_base_url = dashboard_base_url.rstrip("/")

    @staticmethod
    def _normalize_identity(
        identity: ProviderIdentity | str,
        *,
        provider: str = "feishu",
    ) -> ProviderIdentity:
        if isinstance(identity, ProviderIdentity):
            return identity
        return ProviderIdentity(provider=provider, actor_id=identity)

    async def is_authorized(self, identity: ProviderIdentity | str, *, provider: str = "feishu") -> bool:
        """Return True if the external identity is allowed to interact with the platform.

        Checks:
        1. Listed in platform_authorized_users (by external identity binding).
        2. Bound as PM of any active project (by username from the user record).
        """
        provider_identity = self._normalize_identity(identity, provider=provider)
        async with self._session_factory() as session:
            user = await queries.get_authorized_user_by_external_identity(
                session,
                provider=provider_identity.provider,
                external_user_id=provider_identity.actor_id,
            )
            if user:
                return True

            # Also allow users who are bound to at least one project-scoped Keeper.
            return await queries.has_project_pm_binding_for_external_identity(
                session,
                provider=provider_identity.provider,
                external_user_id=provider_identity.actor_id,
            )

    async def redeem_invite_code(
        self,
        identity: ProviderIdentity | str,
        code: str,
        *,
        provider: str = "feishu",
    ) -> InviteRedemptionResult | None:
        """Validate and consume an invite code, binding the external identity.

        Invite redemption grants admission, but the user may still need to
        activate their dashboard account before normal login.
        """
        from hive.gateway.password import hash_password

        provider_identity = self._normalize_identity(identity, provider=provider)
        display_user_id = provider_identity.actor_id

        async with self._session_factory() as session:
            invite = await queries.get_invite_code(session, code)

            if invite is None:
                logger.info("auth.invite_code_not_found", code=code)
                return None
            invite_row = _as_invite_code_row(invite)

            if invite_row.used_by:
                logger.info("auth.invite_code_already_used", code=code)
                return None

            now = datetime.now(UTC).replace(tzinfo=None)
            if invite_row.expires_at < now:
                logger.info("auth.invite_code_expired", code=code)
                return None

            user = await queries.get_authorized_user_by_external_identity(
                session,
                provider=provider_identity.provider,
                external_user_id=provider_identity.actor_id,
            )
            if user:
                user_row = _as_authorized_user_row(user)
                logger.info(
                    "auth.invite_user_already_exists",
                    provider=provider_identity.provider,
                    external_user_id=display_user_id,
                    status=user_row.status,
                )
                invite_row.used_by = display_user_id
                invite_row.used_at = now
                if user_row.status == "pending_activation":
                    activation_missing = (
                        not user_row.activation_token
                        or user_row.activation_expires_at is None
                        or user_row.activation_expires_at < now
                    )
                    if activation_missing:
                        user_row.activation_token = secrets.token_urlsafe(24)
                        user_row.activation_expires_at = now.replace(microsecond=0) + timedelta(hours=24)
                await session.commit()
                activation_url = (
                    f"{self._dashboard_base_url}/activate?token={user_row.activation_token}"
                    if user_row.status == "pending_activation" and user_row.activation_token
                    else None
                )
                return InviteRedemptionResult(
                    status=user_row.status,
                    dashboard_url=f"{self._dashboard_base_url}/login",
                    activation_url=activation_url,
                    username=user_row.username,
                )

            # Mark the invite as used
            invite_row.used_by = display_user_id
            invite_row.used_at = now
            activation_token = secrets.token_urlsafe(24)
            activation_expires_at = now.replace(microsecond=0) + timedelta(hours=24)

            # Create a pending user that must finish activation in the dashboard.
            user = PlatformAuthorizedUser(
                username=display_user_id,
                password_hash=hash_password(display_user_id),  # placeholder, admin should reset
                feishu_user_id=display_user_id if provider_identity.provider == "feishu" else None,
                external_identity_provider=provider_identity.provider,
                external_user_id=provider_identity.actor_id,
                role="pm",
                status="pending_activation",
                activation_token=activation_token,
                activation_expires_at=activation_expires_at,
                invited_by=invite_row.created_by,
            )
            session.add(user)
            await session.commit()
            user_row = _as_authorized_user_row(user)

        logger.info(
            "auth.invite_code_redeemed",
            provider=provider_identity.provider,
            external_user_id=display_user_id,
            code=code,
        )
        return InviteRedemptionResult(
            status="pending_activation",
            dashboard_url=f"{self._dashboard_base_url}/login",
            activation_url=f"{self._dashboard_base_url}/activate?token={activation_token}",
            username=user_row.username,
        )
