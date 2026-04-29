"""Container-backed AgentPool implementation path for v2.0.

This pool does not own a concrete Docker or Kubernetes client directly.
Instead it depends on a small runtime backend contract that can be mapped to
Docker, K3s, or test doubles while keeping upper-layer gateway code on the
existing AgentPool abstraction.
"""

from __future__ import annotations

import asyncio
import os
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx
import structlog

from hive.agent.config import AgentConfig
from hive.agent.run_state import RunResumeRequest, RunResumeStatus
from hive.errors import NotFoundError, PoolError
from hive.pool import runtime_contracts as _runtime_contracts
from hive.pool.base import AgentPool, AgentResumeRunResult, ChildAgentTaskStatus, DelegationContext, ManagedAgent

logger = structlog.get_logger("hive.pool.container")


def _runtime_status_requires_opt_in_cleanup(status: str) -> bool:
    """Return whether a runtime may still be actively serving work."""
    return status.lower() in {"running", "pending", "unknown", "terminating"}


AgentContainerRecord = _runtime_contracts.AgentContainerRecord
AgentContainerRuntime = _runtime_contracts.AgentContainerRuntime
ContainerReconcileResult = _runtime_contracts.ContainerReconcileResult

__all__ = [
    "AgentContainerRecord",
    "AgentContainerRuntime",
    "AgentRuntimeClient",
    "ContainerAgentPool",
    "ContainerReconcileResult",
    "RemoteAgentHandle",
    "RemoteMemoryHandle",
]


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


class AgentRuntimeClient:
    """HTTP client for a single agent-runtime container."""

    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
        internal_secret: str | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._transport = transport
        self._internal_secret = (
            internal_secret if internal_secret is not None else os.getenv("HIVE_INTERNAL_SECRET", "")
        )

    def _auth_headers(self) -> dict[str, str]:
        secret = self._internal_secret.strip()
        return {"X-Internal-Secret": secret} if secret else {}

    async def healthz(self) -> dict[str, object]:
        status_code, body = await self._fetch_healthz()
        if status_code >= 400:
            raise RuntimeError(_readiness_error_message(base_url=self._base_url, body=body, status_code=status_code))
        return body

    async def wait_until_ready(
        self,
        *,
        timeout_seconds: float = 20.0,
        interval_seconds: float = 0.5,
    ) -> dict[str, object]:
        deadline = asyncio.get_running_loop().time() + timeout_seconds
        last_error: Exception | None = None
        last_message = "runtime_not_ready"
        while asyncio.get_running_loop().time() < deadline:
            try:
                status_code, body = await self._fetch_healthz()
                if status_code < 400 and body.get("runtime_ready") is True:
                    return body
                last_message = _readiness_error_message(
                    base_url=self._base_url,
                    body=body,
                    status_code=status_code,
                )
            except Exception as exc:  # pragma: no cover - exercised via retry loop
                last_error = exc
                last_message = str(exc)
            await asyncio.sleep(interval_seconds)
        if last_error is not None:
            raise RuntimeError(f"Timed out waiting for agent runtime readiness: {last_message}") from last_error
        raise RuntimeError(f"Timed out waiting for agent runtime readiness: {last_message}")

    async def _fetch_healthz(self) -> tuple[int, dict[str, object]]:
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            response = await client.get(f"{self._base_url}/healthz")
            return response.status_code, response.json()

    async def run(
        self,
        *,
        input_msg: str,
        sender: str | None = None,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> str:
        payload = {
            "input_msg": input_msg,
            "sender": sender,
            "session_id": session_id,
        }
        if delegation is not None:
            payload["delegation"] = delegation.to_payload()
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            response = await client.post(f"{self._base_url}/run", json=payload, headers=self._auth_headers())
            response.raise_for_status()
            body = response.json()
        text = body.get("reply")
        if not isinstance(text, str):
            raise RuntimeError("Agent runtime returned a non-string reply payload.")
        return text

    async def resume_run(
        self,
        *,
        request: RunResumeRequest,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> AgentResumeRunResult:
        payload = {
            "resume_request": request.model_dump(mode="json"),
            "session_id": session_id,
        }
        if delegation is not None:
            payload["delegation"] = delegation.to_payload()
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            response = await client.post(f"{self._base_url}/run", json=payload, headers=self._auth_headers())
            response.raise_for_status()
            body = response.json()
        text = body.get("reply")
        if not isinstance(text, str):
            raise RuntimeError("Agent runtime returned a non-string resume payload.")
        raw_status = body.get("resume_status")
        status = RunResumeStatus(str(raw_status or RunResumeStatus.RESUMED.value))
        return AgentResumeRunResult(status=status, reply=text)

    async def flush_memory(self) -> None:
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            response = await client.post(f"{self._base_url}/flush-memory", headers=self._auth_headers())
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


def _readiness_error_message(*, base_url: str, body: dict[str, object], status_code: int) -> str:
    reason = body.get("readiness_reason")
    if isinstance(reason, str) and reason.strip():
        return f"{base_url} returned {status_code}: {reason}"
    status = body.get("status")
    if isinstance(status, str) and status.strip():
        return f"{base_url} returned {status_code}: {status}"
    return f"{base_url} returned {status_code} during readiness checks."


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
        delegation: DelegationContext | None = None,
    ) -> str:
        self.touch()
        return await self._client.run(
            input_msg=input_msg,
            sender=sender,
            session_id=session_id,
            delegation=delegation,
        )

    async def resume_from_run_state(
        self,
        request: RunResumeRequest,
        *,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> AgentResumeRunResult:
        self.touch()
        return await self._client.resume_run(
            request=request,
            session_id=session_id,
            delegation=delegation,
        )


class ContainerAgentPool(AgentPool):
    """AgentPool backed by one container per agent runtime."""

    def __init__(
        self,
        *,
        runtime: AgentContainerRuntime,
        client_factory: Callable[[str], AgentRuntimeClient] | None = None,
        controller_id: str = "gateway",
    ) -> None:
        self._runtime = runtime
        self._client_factory = client_factory or (lambda base_url: AgentRuntimeClient(base_url=base_url))
        self._controller_id = controller_id
        self._lock = asyncio.Lock()
        self.active: dict[str, RemoteAgentHandle] = {}
        self._child_tasks: dict[str, _ChildTaskRecord] = {}

    async def get_or_create(self, config: AgentConfig) -> ManagedAgent:
        async with self._lock:
            if config.agent_id in self.active:
                handle = self.active[config.agent_id]
                handle.touch()
                return handle

            record = await self._runtime.ensure_agent(config)
            client = self._client_factory(record.base_url)
            await client.wait_until_ready()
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

    async def start_idle_cleanup(self) -> None:
        """Match the LocalAgentPool lifecycle hook without background eviction."""
        return None

    async def stop(self) -> None:
        """Release active child tasks and agent runtimes during application shutdown."""
        child_ids = list(self._child_tasks)
        for child_id in child_ids:
            await self.close_child(child_id)

        agent_ids = list(self.active)
        for agent_id in agent_ids:
            await self.release(agent_id)

        runtime_close = getattr(self._runtime, "close", None)
        if callable(runtime_close):
            close_result = runtime_close()
            if isinstance(close_result, Awaitable):
                await close_result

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

    async def resume_run(
        self,
        *,
        config: AgentConfig,
        request: RunResumeRequest,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> AgentResumeRunResult:
        handle = await self.get_or_create(config)
        return await handle.resume_from_run_state(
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
            await record.queue.put(_ChildInput(input_msg=initial_input, sender=sender, session_id=session_id))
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

            if _runtime_status_requires_opt_in_cleanup(row.status) and not clean_running:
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

    async def _child_task_loop(self, task_id: str, agent: ManagedAgent) -> None:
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

    async def _require_parent_agent(self, parent_agent_id: str) -> ManagedAgent:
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
