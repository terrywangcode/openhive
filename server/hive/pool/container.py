"""Container-backed AgentPool implementation path for v2.0.

This pool does not own a concrete Docker or Kubernetes client directly.
Instead it depends on a small runtime backend contract that can be mapped to
Docker, K3s, or test doubles while keeping upper-layer gateway code on the
existing AgentPool abstraction.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Protocol

import httpx
import structlog

from hive.agent.config import AgentConfig
from hive.pool.base import AgentPool, ManagedAgent

logger = structlog.get_logger("hive.pool.container")


@dataclass(frozen=True)
class AgentContainerRecord:
    """Runtime metadata for one containerized agent instance."""

    agent_id: str
    container_id: str
    base_url: str
    status: str
    owner_id: str | None = None


@dataclass(frozen=True)
class ContainerReconcileResult:
    """One reconciliation decision for a container-backed agent runtime."""

    agent_id: str
    container_id: str
    status: str
    owner_id: str | None
    action: str
    reason: str


class AgentContainerRuntime(Protocol):
    """Lifecycle backend for containerized agents."""

    async def ensure_agent(self, config: AgentConfig) -> AgentContainerRecord:
        """Create or reuse the container that should host one agent."""

    async def stop_agent(self, *, agent_id: str, container_id: str) -> None:
        """Stop and clean up one agent container."""

    async def list_agents(self) -> list[AgentContainerRecord]:
        """Return the backend's current view of managed agent containers."""


class AgentRuntimeClient:
    """HTTP client for a single agent-runtime container."""

    def __init__(self, *, base_url: str, timeout_seconds: float = 30.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds

    async def healthz(self) -> dict[str, object]:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(f"{self._base_url}/healthz")
            response.raise_for_status()
            return response.json()

    async def run(
        self,
        *,
        input_msg: str,
        sender: str | None = None,
        session_id: str | None = None,
    ) -> str:
        payload = {
            "input_msg": input_msg,
            "sender": sender,
            "session_id": session_id,
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(f"{self._base_url}/run", json=payload)
            response.raise_for_status()
            body = response.json()
        text = body.get("reply")
        if not isinstance(text, str):
            raise RuntimeError("Agent runtime returned a non-string reply payload.")
        return text

    async def flush_memory(self) -> None:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(f"{self._base_url}/flush-memory")
            response.raise_for_status()


class RemoteMemoryHandle:
    """Release-time memory hook for a remote agent container."""

    def __init__(self, client: AgentRuntimeClient) -> None:
        self._client = client

    async def save_on_release(self, recent_messages: list[dict] | None = None) -> None:
        """Flush remote memory state before container teardown.

        The remote runtime owns its session buffer, so `recent_messages` is ignored here.
        """
        del recent_messages
        await self._client.flush_memory()


class RemoteAgentHandle:
    """Managed-agent proxy backed by one remote agent-runtime container."""

    def __init__(
        self,
        *,
        config: AgentConfig,
        container_id: str,
        client: AgentRuntimeClient,
    ) -> None:
        self.config = config
        self.tools = None
        self.container_id = container_id
        self._client = client
        self._last_active = time.time()
        self.memory = RemoteMemoryHandle(client)

    def touch(self) -> None:
        self._last_active = time.time()

    @property
    def is_idle(self) -> bool:
        return False

    async def run(
        self,
        input_msg: str,
        *,
        sender: str | None = None,
        session_id: str | None = None,
    ) -> str:
        self.touch()
        return await self._client.run(
            input_msg=input_msg,
            sender=sender,
            session_id=session_id,
        )


class ContainerAgentPool(AgentPool):
    """AgentPool backed by one container per agent runtime."""

    def __init__(
        self,
        *,
        runtime: AgentContainerRuntime,
        client_factory: callable | None = None,
        controller_id: str = "gateway",
    ) -> None:
        self._runtime = runtime
        self._client_factory = client_factory or (
            lambda base_url: AgentRuntimeClient(base_url=base_url)
        )
        self._controller_id = controller_id
        self._lock = asyncio.Lock()
        self.active: dict[str, RemoteAgentHandle] = {}

    async def get_or_create(self, config: AgentConfig) -> ManagedAgent:
        async with self._lock:
            if config.agent_id in self.active:
                handle = self.active[config.agent_id]
                handle.touch()
                return handle

            record = await self._runtime.ensure_agent(config)
            client = self._client_factory(record.base_url)
            await client.healthz()
            handle = RemoteAgentHandle(
                config=config,
                container_id=record.container_id,
                client=client,
            )
            self.active[config.agent_id] = handle
            logger.info(
                "pool.container_agent_ready",
                agent_id=config.agent_id,
                container_id=record.container_id,
                base_url=record.base_url,
            )
            return handle

    async def release(self, agent_id: str) -> None:
        async with self._lock:
            handle = self.active.pop(agent_id, None)
            if handle is None:
                return

            try:
                await handle.memory.save_on_release()
            except Exception as exc:
                logger.warning(
                    "pool.container_memory_flush_failed",
                    agent_id=agent_id,
                    container_id=handle.container_id,
                    error=str(exc),
                )

            await self._runtime.stop_agent(
                agent_id=agent_id,
                container_id=handle.container_id,
            )
            logger.info(
                "pool.container_agent_released",
                agent_id=agent_id,
                container_id=handle.container_id,
            )

    async def list_agents(self) -> list[dict]:
        runtime_rows = await self._runtime.list_agents()
        now = time.time()
        active_ids = set(self.active)
        rows: list[dict] = []
        for row in runtime_rows:
            handle = self.active.get(row.agent_id)
            role = handle.config.role if handle is not None else "unknown"
            idle_seconds = int(now - handle._last_active) if handle is not None else None
            rows.append(
                {
                    "agent_id": row.agent_id,
                    "role": role,
                    "container_id": row.container_id,
                    "status": row.status,
                    "owner_id": row.owner_id,
                    "idle_seconds": idle_seconds,
                    "managed_by_pool": row.agent_id in active_ids,
                }
            )
        return rows

    async def reconcile_orphaned_agents(
        self,
        *,
        clean_running: bool = False,
    ) -> list[ContainerReconcileResult]:
        """Reconcile backend containers that are no longer owned by this controller.

        Running orphan cleanup is opt-in because blindly deleting a running
        container can interrupt valid work when external coordination is incomplete.
        """
        runtime_rows = await self._runtime.list_agents()
        active_ids = set(self.active)
        results: list[ContainerReconcileResult] = []

        for row in runtime_rows:
            if row.agent_id in active_ids:
                result = ContainerReconcileResult(
                    agent_id=row.agent_id,
                    container_id=row.container_id,
                    status=row.status,
                    owner_id=row.owner_id,
                    action="skip",
                    reason="managed_by_current_pool",
                )
                results.append(result)
                continue

            if row.owner_id == self._controller_id:
                result = ContainerReconcileResult(
                    agent_id=row.agent_id,
                    container_id=row.container_id,
                    status=row.status,
                    owner_id=row.owner_id,
                    action="skip",
                    reason="owned_by_current_controller",
                )
                results.append(result)
                continue

            if row.status == "running" and not clean_running:
                result = ContainerReconcileResult(
                    agent_id=row.agent_id,
                    container_id=row.container_id,
                    status=row.status,
                    owner_id=row.owner_id,
                    action="skip",
                    reason="running_cleanup_requires_opt_in",
                )
                logger.info(
                    "pool.container_reconcile_skipped",
                    agent_id=row.agent_id,
                    container_id=row.container_id,
                    owner_id=row.owner_id,
                    status=row.status,
                    reason=result.reason,
                )
                results.append(result)
                continue

            await self._runtime.stop_agent(
                agent_id=row.agent_id,
                container_id=row.container_id,
            )
            result = ContainerReconcileResult(
                agent_id=row.agent_id,
                container_id=row.container_id,
                status=row.status,
                owner_id=row.owner_id,
                action="cleanup",
                reason="orphaned_container",
            )
            logger.info(
                "pool.container_reconciled",
                agent_id=row.agent_id,
                container_id=row.container_id,
                owner_id=row.owner_id,
                status=row.status,
                action=result.action,
            )
            results.append(result)

        logger.info(
            "pool.container_reconcile_summary",
            controller_id=self._controller_id,
            total=len(results),
            cleaned=sum(1 for item in results if item.action == "cleanup"),
            skipped=sum(1 for item in results if item.action == "skip"),
        )
        return results
