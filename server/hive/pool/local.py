"""LocalAgentPool — in-process agent lifecycle management for the MVP.

All agents run in the same Python process.  Upper-layer code must program against
the ``AgentPool`` abstract interface, never against ``LocalAgentPool`` directly.
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

import structlog

from hive.agent.config import AgentConfig
from hive.agent.runtime import HiveAgent
from hive.errors import CredentialUnavailableError, PoolError
from hive.pool.base import AgentPool

if TYPE_CHECKING:
    from hive.gateway.credential_proxy import CredentialProxy

logger = structlog.get_logger("hive.pool")


class LocalAgentPool(AgentPool):
    """All agents colocated in one process.

    Suitable for MVP (single machine, up to 20 concurrent agents).
    Phase 2: replace with ``ContainerAgentPool`` or ``K8sAgentPool`` transparently.
    """

    MAX_ACTIVE = 20
    IDLE_TIMEOUT = 900  # 15 minutes

    def __init__(
        self,
        credential_proxy: CredentialProxy | None = None,
        session_factory=None,
        rate_limit_backend=None,
    ):
        self.active: dict[str, HiveAgent] = {}
        self._lock = asyncio.Lock()
        self._credential_proxy = credential_proxy
        self._session_factory = session_factory
        self._rate_limit_backend = rate_limit_backend
        self._cleanup_task: asyncio.Task | None = None

    # ------------------------------------------------------------------
    # AgentPool interface
    # ------------------------------------------------------------------

    async def get_or_create(self, config: AgentConfig) -> HiveAgent:
        """Return an existing agent instance or create a new one.

        Raises:
            PoolError: if the active-agent limit is reached and no slot opens.
        """
        async with self._lock:
            if config.agent_id in self.active:
                self.active[config.agent_id].touch()
                return self.active[config.agent_id]

            if len(self.active) >= self.MAX_ACTIVE:
                await self._wait_for_slot()

            # Resolve API key via CredentialProxy (Gateway is the trusted context)
            api_key: str | None = None
            if self._credential_proxy:
                from hive.agent.providers import MODEL_REGISTRY

                model_info = MODEL_REGISTRY.get(config.llm.model, {})
                provider = model_info.get("provider", config.llm.model.split("/")[0])
                env_key = f"{_PROVIDER_ENV_MAP.get(provider, 'ANTHROPIC')}_API_KEY"
                try:
                    api_key = self._credential_proxy.resolve_sync(env_key)
                except Exception as exc:
                    raise CredentialUnavailableError(
                        f"Cannot resolve LLM API key {env_key!r} for agent "
                        f"{config.agent_id!r}: {exc}"
                    ) from exc

            agent = HiveAgent(
                config,
                api_key=api_key,
                session_factory=self._session_factory,
                pool=self,
                rate_limit_backend=self._rate_limit_backend,
            )
            # Restore checkpoint if one exists (best-effort; never raises)
            checkpoint = await self._load_checkpoint(config.agent_id)
            if checkpoint:
                agent._checkpoint_messages = checkpoint.get("conversation_jsonb", [])
                agent.memory.restore_session_scratch(checkpoint.get("session_scratch_summary"))
                memory_snapshot = checkpoint.get("memory_md_snapshot")
                if memory_snapshot:
                    agent.memory.path.write_text(memory_snapshot, encoding="utf-8")
                logger.info(
                    "pool.checkpoint_restored",
                    agent_id=config.agent_id,
                    turns=len(agent._checkpoint_messages),
                )
            self.active[config.agent_id] = agent

            # Register credential permissions
            if self._credential_proxy:
                allowed = self._get_allowed_credentials(config)
                self._credential_proxy.register_agent(config.agent_id, allowed)

            logger.info("pool.create", agent_id=config.agent_id, role=config.role)
            return agent

    async def release(self, agent_id: str) -> None:
        """Persist agent memory, then remove it from the active pool."""
        async with self._lock:
            agent = self.active.pop(agent_id, None)
            if agent is None:
                return

            try:
                await agent.memory.save_on_release(
                    recent_messages=getattr(agent, "_session_messages", None)
                )
            except Exception as exc:
                logger.error(
                    "pool.release_memory_error", agent_id=agent_id, error=str(exc)
                )

            if self._credential_proxy:
                self._credential_proxy.unregister_agent(agent_id)

            logger.info("pool.release", agent_id=agent_id)

    async def list_agents(self) -> list[dict]:
        """Return a status snapshot of all currently active agents."""
        now = time.time()
        return [
            {
                "agent_id": aid,
                "role": agent.config.role,
                "idle_seconds": int(now - agent._last_active),
                "is_idle": agent.is_idle,
            }
            for aid, agent in self.active.items()
        ]

    # ------------------------------------------------------------------
    # Background maintenance
    # ------------------------------------------------------------------

    async def start_idle_cleanup(self) -> None:
        """Start the background task that releases idle agents every 60 s."""
        self._cleanup_task = asyncio.create_task(self._idle_cleanup_loop())

    async def stop(self) -> None:
        """Graceful shutdown: release all agents and cancel the cleanup task."""
        if self._cleanup_task:
            self._cleanup_task.cancel()
        agent_ids = list(self.active.keys())
        for agent_id in agent_ids:
            await self.release(agent_id)

    async def _idle_cleanup_loop(self) -> None:
        """Scan every 60 s and release agents that have been idle beyond the timeout."""
        while True:
            await asyncio.sleep(60)
            now = time.time()
            to_release = [
                aid
                for aid, agent in self.active.items()
                if now - agent._last_active > self.IDLE_TIMEOUT
            ]
            for aid in to_release:
                logger.info("pool.idle_release", agent_id=aid)
                await self.release(aid)

    async def _wait_for_slot(self) -> None:
        """Block until an active-agent slot becomes available (max 30 s)."""
        deadline = time.time() + 30
        while len(self.active) >= self.MAX_ACTIVE:
            if time.time() > deadline:
                raise PoolError(
                    f"Agent pool at capacity ({self.MAX_ACTIVE} active agents). "
                    "Try again later."
                )
            await asyncio.sleep(0.5)

    # ------------------------------------------------------------------
    # Checkpoint helpers
    # ------------------------------------------------------------------

    async def _load_checkpoint(self, agent_id: str) -> dict | None:
        """Return the most recent checkpoint dict for *agent_id*, or None.

        Best-effort: returns None on any error so agent creation is never blocked.
        """
        if self._session_factory is None:
            return None
        try:
            from sqlalchemy import select

            from hive.db.models import AgentCheckpoint

            async with self._session_factory() as session:
                result = await session.execute(
                    select(AgentCheckpoint).where(AgentCheckpoint.agent_id == agent_id)
                )
                row = result.scalars().first()
                if row is None:
                    return None
                return {
                    "conversation_jsonb": row.conversation_jsonb or [],
                    "memory_md_snapshot": row.memory_md_snapshot,
                    "session_scratch_summary": getattr(row, "session_scratch_summary", None),
                }
        except Exception as exc:
            logger.warning("pool.checkpoint_load_failed", agent_id=agent_id, error=str(exc))
            return None

    # ------------------------------------------------------------------
    # Credential permission helpers
    # ------------------------------------------------------------------

    def _get_allowed_credentials(self, config: AgentConfig) -> set[str]:
        """Derive the credential access set for a given agent config."""
        if config.role == "keeper":
            # Keeper: access all project-level credentials
            return {"*"}
        if config.role == "scout":
            # Scout: only the credentials declared by installed skills
            return self._get_skill_credentials(config.skills)
        # Default: empty (no credential access)
        return set()

    def _get_skill_credentials(self, skills: list[str]) -> set[str]:
        """Collect credential keys required by the installed skills.

        In MVP we allow the common LLM key; Phase 2 reads SKILL.md's
        ``required_credentials`` field and restricts access more precisely.
        """
        # MVP: Scout tools need the LLM key (haiku) for intent classification
        return {"ANTHROPIC_API_KEY"}


# Provider name → env var prefix mapping
_PROVIDER_ENV_MAP: dict[str, str] = {
    "claude": "ANTHROPIC",
    "anthropic": "ANTHROPIC",
    "gpt": "OPENAI",
    "openai": "OPENAI",
    "deepseek": "DEEPSEEK",
    "qwen": "QWEN",
}
