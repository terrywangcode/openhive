"""LocalAgentPool — in-process agent lifecycle management for the MVP.

All agents run in the same Python process.  Upper-layer code must program against
the ``AgentPool`` abstract interface, never against ``LocalAgentPool`` directly.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import structlog

from hive.agent.config import AgentConfig
from hive.agent.run_state import RunResumeRequest
from hive.agent.runtime import HiveAgent
from hive.errors import NotFoundError, PoolError
from hive.plugins.evolution.factory import resolve_project_evolution_plugin
from hive.pool.base import AgentPool, AgentResumeRunResult, ChildAgentTaskStatus, DelegationContext
from hive.runtime_workspace import default_projects_root

if TYPE_CHECKING:
    from hive.gateway.credential_proxy import CredentialProxy

logger = structlog.get_logger("hive.pool")


@dataclass(slots=True)
class _ChildInput:
    input_msg: str
    sender: str | None = None
    session_id: str | None = None


@dataclass(slots=True)
class _ChildTaskRecord:
    task_id: str
    parent_agent_id: str
    child_agent_id: str
    profile_name: str | None
    created_at: float
    updated_at: float
    queue: asyncio.Queue[_ChildInput | None]
    idle_event: asyncio.Event
    delegation: DelegationContext | None = None
    worker_task: asyncio.Task | None = None
    pending_messages: int = 0
    status: str = "idle"
    last_input: str | None = None
    last_output: str | None = None
    last_error: str | None = None
    closed: bool = False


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
        workspace: Path | None = None,
        deployment_plugin=None,
        encryption_key: str | None = None,
        *,
        max_active: int | None = None,
        idle_timeout: int | None = None,
    ):
        self.active: dict[str, HiveAgent] = {}
        self._lock = asyncio.Lock()
        self._credential_proxy = credential_proxy
        self._session_factory = session_factory
        self._rate_limit_backend = rate_limit_backend
        self._workspace = workspace or default_projects_root()
        self._deployment_plugin = deployment_plugin
        self._encryption_key = encryption_key
        self.MAX_ACTIVE = max_active if max_active is not None else type(self).MAX_ACTIVE
        self.IDLE_TIMEOUT = idle_timeout if idle_timeout is not None else type(self).IDLE_TIMEOUT
        self._llm_relay_service = None
        if credential_proxy is not None:
            from hive.gateway.dev_task_relay import GatewayAgentRelayService

            self._llm_relay_service = GatewayAgentRelayService(
                credential_proxy,
                session_factory=session_factory,
                encryption_key=encryption_key,
            )
        self._cleanup_task: asyncio.Task | None = None
        self._child_tasks: dict[str, _ChildTaskRecord] = {}

    # ------------------------------------------------------------------
    # AgentPool interface
    # ------------------------------------------------------------------

    async def get_or_create(self, config: AgentConfig) -> HiveAgent:
        """Return an existing agent instance or create a new one.

        Raises:
            PoolError: if the active-agent limit is reached and no slot opens.
        """
        while True:
            async with self._lock:
                if config.agent_id in self.active:
                    self.active[config.agent_id].touch()
                    return self.active[config.agent_id]

                if len(self.active) < self.MAX_ACTIVE:
                    break

            await self._wait_for_slot()

        llm_relay = None
        if self._llm_relay_service is not None:
            from hive.gateway.dev_task_relay import AgentRelayClient

            llm_relay = AgentRelayClient(
                service=self._llm_relay_service,
                agent_id=config.agent_id,
                project_id=config.scope.project_id,
            )
            await llm_relay.ensure_model_available(config.llm.model)
            if config.llm.fallback_model:
                await llm_relay.ensure_model_available(config.llm.fallback_model)

        agent = HiveAgent(
            config,
            api_key=None,
            llm_relay=llm_relay,
            evolution_plugin=resolve_project_evolution_plugin(
                project_id=config.scope.project_id,
                workspace=self._workspace,
            ),
            session_factory=self._session_factory,
            pool=self,
            rate_limit_backend=self._rate_limit_backend,
            deployment_plugin=self._deployment_plugin,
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

        while True:
            async with self._lock:
                existing = self.active.get(config.agent_id)
                if existing is not None:
                    existing.touch()
                    return existing

                if len(self.active) < self.MAX_ACTIVE:
                    self.active[config.agent_id] = agent

                    # Register credential permissions
                    if self._credential_proxy:
                        allowed = self._get_allowed_credentials(config)
                        self._credential_proxy.register_agent(config.agent_id, allowed)

                    logger.info("pool.create", agent_id=config.agent_id, role=config.role)
                    return agent

            await self._wait_for_slot()

    async def release(self, agent_id: str) -> None:
        """Persist agent memory, then remove it from the active pool."""
        async with self._lock:
            agent = self.active.pop(agent_id, None)
            if agent is None:
                return

            try:
                await agent.memory.save_on_release(recent_messages=getattr(agent, "_session_messages", None))
            except Exception as exc:
                logger.error("pool.release_memory_error", agent_id=agent_id, error=str(exc))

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

    async def resume_run(
        self,
        *,
        config: AgentConfig,
        request: RunResumeRequest,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> AgentResumeRunResult:
        """Resume an approval-interrupted run through the managed local agent."""
        agent = await self.get_or_create(config)
        return await agent.resume_from_run_state(
            request,
            session_id=session_id,
            delegation=delegation,
        )

    async def spawn_child(
        self,
        *,
        parent_agent_id: str,
        config: AgentConfig,
        initial_input: str | None = None,
        sender: str | None = None,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> ChildAgentTaskStatus:
        parent = await self._require_parent_agent(parent_agent_id)
        self._ensure_child_scope(parent.config, config)
        child = await self.get_or_create(config)
        task_id = uuid.uuid4().hex
        now = time.time()
        idle_event = asyncio.Event()
        if initial_input is None:
            idle_event.set()
        record_delegation = delegation
        if delegation is not None and delegation.child_task_id != task_id:
            record_delegation = DelegationContext(
                parent_agent_id=delegation.parent_agent_id,
                parent_run_id=delegation.parent_run_id,
                child_task_id=task_id,
                target_kind=delegation.target_kind,
                target_ref=delegation.target_ref,
                parent_tool_use_id=delegation.parent_tool_use_id,
                profile_name=delegation.profile_name,
            )
        record = _ChildTaskRecord(
            task_id=task_id,
            parent_agent_id=parent_agent_id,
            child_agent_id=config.agent_id,
            profile_name=config.profile_name,
            created_at=now,
            updated_at=now,
            queue=asyncio.Queue(),
            idle_event=idle_event,
            delegation=record_delegation,
        )
        if initial_input is not None:
            record.pending_messages = 1
            record.status = "queued"
            record.last_input = initial_input
            await record.queue.put(
                _ChildInput(
                    input_msg=initial_input,
                    sender=sender,
                    session_id=session_id,
                )
            )
        async with self._lock:
            self._child_tasks[task_id] = record
        record.worker_task = asyncio.create_task(self._child_task_loop(task_id, child))
        return self._snapshot_child_task(record)

    async def send_input(
        self,
        child_task_id: str,
        input_msg: str,
        *,
        sender: str | None = None,
        session_id: str | None = None,
    ) -> ChildAgentTaskStatus:
        async with self._lock:
            record = self._child_tasks.get(child_task_id)
            if record is None or record.closed:
                raise NotFoundError(f"Child task not found: {child_task_id!r}")
            record.pending_messages += 1
            record.status = "queued"
            record.updated_at = time.time()
            record.last_input = input_msg
            record.idle_event.clear()
        await record.queue.put(_ChildInput(input_msg=input_msg, sender=sender, session_id=session_id))
        return self._snapshot_child_task(record)

    async def wait_for_result(
        self,
        child_task_id: str,
        *,
        timeout_seconds: float | None = None,
    ) -> ChildAgentTaskStatus:
        record = await self._require_child_task(child_task_id)
        try:
            if timeout_seconds is None:
                await record.idle_event.wait()
            else:
                await asyncio.wait_for(record.idle_event.wait(), timeout=timeout_seconds)
        except TimeoutError as exc:
            raise PoolError(f"Timed out waiting for child task {child_task_id!r}.") from exc
        return self._snapshot_child_task(record)

    async def list_child_tasks(
        self,
        *,
        parent_agent_id: str | None = None,
    ) -> list[ChildAgentTaskStatus]:
        async with self._lock:
            records = list(self._child_tasks.values())
        rows = [
            self._snapshot_child_task(record)
            for record in records
            if parent_agent_id is None or record.parent_agent_id == parent_agent_id
        ]
        return sorted(rows, key=lambda item: item.created_at)

    async def close_child(self, child_task_id: str) -> None:
        async with self._lock:
            record = self._child_tasks.pop(child_task_id, None)
            if record is None:
                return
            record.closed = True
            record.status = "closed"
            record.updated_at = time.time()
            record.idle_event.set()
        await record.queue.put(None)
        if record.worker_task is not None:
            record.worker_task.cancel()
            await asyncio.gather(record.worker_task, return_exceptions=True)
        await self.release(record.child_agent_id)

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
        child_task_ids = list(self._child_tasks.keys())
        for child_task_id in child_task_ids:
            await self.close_child(child_task_id)
        agent_ids = list(self.active.keys())
        for agent_id in agent_ids:
            await self.release(agent_id)

    async def _idle_cleanup_loop(self) -> None:
        """Scan every 60 s and release agents that have been idle beyond the timeout."""
        while True:
            await asyncio.sleep(60)
            now = time.time()
            to_release = [aid for aid, agent in self.active.items() if now - agent._last_active > self.IDLE_TIMEOUT]
            for aid in to_release:
                logger.info("pool.idle_release", agent_id=aid)
                await self.release(aid)

    async def _wait_for_slot(self) -> None:
        """Block until an active-agent slot becomes available (max 30 s)."""
        deadline = time.time() + 30
        while len(self.active) >= self.MAX_ACTIVE:
            if time.time() > deadline:
                raise PoolError(f"Agent pool at capacity ({self.MAX_ACTIVE} active agents). Try again later.")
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
                result = await session.execute(select(AgentCheckpoint).where(AgentCheckpoint.agent_id == agent_id))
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
        if config.role in {"keeper", "scout"}:
            # Keeper and Scout skill execution use only credentials declared by
            # the installed skill assignment set.
            return self._get_skill_credentials(config)
        # Default: empty (no credential access)
        return set()

    def _get_skill_credentials(self, config: AgentConfig) -> set[str]:
        """Collect the union of skill-declared credentials for one agent."""
        from hive.skills.registry import SkillRegistry

        project_root = self._workspace / config.scope.project_id
        registry = SkillRegistry.for_project(project_root)
        allowed: set[str] = set()
        for assignment in config.skills:
            try:
                meta = registry.get(
                    assignment.name,
                    version=assignment.version,
                    provenance=assignment.source,
                )
            except NotFoundError:
                logger.warning(
                    "pool.skill_credential_metadata_missing",
                    agent_id=config.agent_id,
                    project_id=config.scope.project_id,
                    skill_name=assignment.name,
                    version=assignment.version,
                    provenance=assignment.source,
                )
                continue
            allowed.update(meta.required_credentials)
        return allowed

    async def _child_task_loop(self, task_id: str, agent: HiveAgent) -> None:
        while True:
            record = await self._require_child_task(task_id)
            item = await record.queue.get()
            if item is None:
                return

            async with self._lock:
                if record.closed:
                    return
                record.pending_messages = max(record.pending_messages - 1, 0)
                record.status = "running"
                record.updated_at = time.time()
                record.last_input = item.input_msg

            try:
                result = await agent.run(
                    item.input_msg,
                    sender=item.sender,
                    session_id=item.session_id,
                    delegation=record.delegation,
                )
            except Exception as exc:
                async with self._lock:
                    record.last_error = str(exc)
                    record.last_output = None
                    record.updated_at = time.time()
                    record.status = "failed" if record.pending_messages == 0 else "queued"
                    if record.pending_messages == 0:
                        record.idle_event.set()
                continue

            async with self._lock:
                record.last_output = result
                record.last_error = None
                record.updated_at = time.time()
                record.status = "completed" if record.pending_messages == 0 else "queued"
                if record.pending_messages == 0:
                    record.idle_event.set()

    async def _require_parent_agent(self, parent_agent_id: str) -> HiveAgent:
        async with self._lock:
            agent = self.active.get(parent_agent_id)
        if agent is None:
            raise NotFoundError(f"Parent agent not found: {parent_agent_id!r}")
        return agent

    async def _require_child_task(self, child_task_id: str) -> _ChildTaskRecord:
        async with self._lock:
            record = self._child_tasks.get(child_task_id)
        if record is None:
            raise NotFoundError(f"Child task not found: {child_task_id!r}")
        return record

    @staticmethod
    def _ensure_child_scope(parent_config: AgentConfig, child_config: AgentConfig) -> None:
        if child_config.scope.project_id != parent_config.scope.project_id:
            raise PoolError("Child agents must stay within the parent's project scope.")
        parent_group_id = parent_config.scope.group_id
        if parent_group_id is not None and child_config.scope.group_id != parent_group_id:
            raise PoolError("Child agents spawned from Scouts must stay within the parent's group scope.")

    @staticmethod
    def _snapshot_child_task(record: _ChildTaskRecord) -> ChildAgentTaskStatus:
        return ChildAgentTaskStatus(
            task_id=record.task_id,
            parent_agent_id=record.parent_agent_id,
            child_agent_id=record.child_agent_id,
            profile_name=record.profile_name,
            status=record.status,
            created_at=record.created_at,
            updated_at=record.updated_at,
            pending_messages=record.pending_messages,
            last_input=record.last_input,
            last_output=record.last_output,
            last_error=record.last_error,
        )
