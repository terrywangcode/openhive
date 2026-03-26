"""CredentialProxy — Gateway-centralised secret access with per-agent permission control.

Inspired by HiClaw's Higress Consumer model:
  - Each agent has a set of allowed credential keys.
  - Agents obtain credentials via a one-time token issued by the proxy.
  - Tokens are single-use and expire immediately after the first ``get_credential`` call.
  - Keeper can access all project credentials; Scout is limited to Skill-declared ones.
"""

import secrets
import time

import structlog

from hive.errors import AuthorizationError
from hive.security import credential_resolver

logger = structlog.get_logger("hive.gateway.credential_proxy")

# Tokens not consumed within this window are automatically evicted.
TOKEN_TTL_SECONDS: int = 60


class CredentialProxy:
    """Gateway-managed credential store with per-agent access control."""

    def __init__(self) -> None:
        # token → (agent_id, issued_at_monotonic)
        self._tokens: dict[str, tuple[str, float]] = {}
        self._permissions: dict[str, set[str]] = {}  # agent_id → allowed credential keys

    def _evict_expired(self) -> None:
        """Remove tokens that have exceeded TOKEN_TTL_SECONDS without being consumed."""
        now = time.monotonic()
        expired = [t for t, (_, issued_at) in self._tokens.items()
                   if now - issued_at > TOKEN_TTL_SECONDS]
        for t in expired:
            del self._tokens[t]
        if expired:
            logger.info("credential_proxy.tokens_evicted", count=len(expired))

    # ------------------------------------------------------------------
    # Lifecycle (called by LocalAgentPool)
    # ------------------------------------------------------------------

    def register_agent(self, agent_id: str, allowed_keys: set[str]) -> None:
        """Register an agent's credential access permissions (called at agent creation)."""
        self._permissions[agent_id] = allowed_keys
        logger.info(
            "credential_proxy.agent_registered",
            agent_id=agent_id,
            key_count=len(allowed_keys),
        )

    def unregister_agent(self, agent_id: str) -> None:
        """Revoke all permissions for an agent (called at agent release)."""
        self._permissions.pop(agent_id, None)
        logger.info("credential_proxy.agent_unregistered", agent_id=agent_id)

    # ------------------------------------------------------------------
    # Token flow
    # ------------------------------------------------------------------

    async def issue_token(self, agent_id: str) -> str:
        """Issue a single-use token for one credential fetch.

        Returns a 32-char hex token that can be passed to ``get_credential``.
        Evicts any already-expired tokens as a side-effect (lazy eviction).
        """
        if agent_id not in self._permissions:
            raise AuthorizationError(
                f"Agent {agent_id!r} is not registered with CredentialProxy"
            )
        self._evict_expired()
        token = secrets.token_hex(16)
        self._tokens[token] = (agent_id, time.monotonic())
        return token

    async def get_credential(self, token: str, key_name: str) -> str:
        """Consume a one-time token and return the resolved credential value.

        Args:
            token: Single-use token previously issued by ``issue_token``.
            key_name: Environment variable name (e.g. ``"ANTHROPIC_API_KEY"``).

        Returns:
            The resolved credential string.

        Raises:
            AuthorizationError: if the token is invalid/expired, or the agent
                does not have permission to access ``key_name``.
        """
        self._evict_expired()
        entry = self._tokens.pop(token, None)
        if not entry:
            raise AuthorizationError("Invalid or expired credential token")
        agent_id, issued_at = entry
        if time.monotonic() - issued_at > TOKEN_TTL_SECONDS:
            raise AuthorizationError("Invalid or expired credential token")

        allowed = self._permissions.get(agent_id, set())
        if key_name not in allowed and "*" not in allowed:
            logger.warning(
                "credential_proxy.access_denied",
                agent_id=agent_id,
                key=key_name,
            )
            raise AuthorizationError(
                f"Agent {agent_id!r} is not authorised for credential {key_name!r}"
            )

        return credential_resolver.resolve(f"${{{key_name}}}")

    def resolve_sync(self, key_name: str) -> str:
        """Directly resolve a credential by env-var name (no token required).

        Used internally by the Provider factory when creating LLM clients.
        The caller is the Gateway (trusted context), not an agent.
        """
        return credential_resolver.resolve(f"${{{key_name}}}")
