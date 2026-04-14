"""HTTP entrypoint for agent-runtime containers.

The baseline image still exposes a simple `/healthz`, but the app factory now
also supports a minimal remote-run surface so `ContainerAgentPool` has a real
runtime contract to target.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

    from hive.pool.base import ManagedAgent


class AgentDelegationPayload(BaseModel):
    """One optional parent-child delegation payload."""

    parent_agent_id: str
    parent_run_id: str
    child_task_id: str
    target_kind: str
    target_ref: str
    parent_tool_use_id: str | None = None
    profile_name: str | None = None


class AgentRunRequest(BaseModel):
    """One remote agent-turn request."""

    input_msg: str
    sender: str | None = None
    session_id: str | None = None
    delegation: AgentDelegationPayload | None = None


class AgentRunResponse(BaseModel):
    """One remote agent-turn response."""

    reply: str


class AgentHealthResponse(BaseModel):
    """Health payload exposed by the agent container."""

    status: str
    role: str
    workspace: str
    runtime_ready: bool


class AgentFlushMemoryResponse(BaseModel):
    """Acknowledgement for a remote release-time memory flush."""

    status: str


def create_app(*, agent_runtime: ManagedAgent | None = None) -> FastAPI:
    """Create the agent-runtime API with an optional injected managed agent."""
    runtime = agent_runtime
    runtime_engine: AsyncEngine | None = None
    if runtime is None:
        from hive.container.agent_runtime_bootstrap import build_agent_runtime_from_env

        runtime, runtime_engine = build_agent_runtime_from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.agent_runtime = runtime
        try:
            yield
        finally:
            if runtime_engine is not None:
                await runtime_engine.dispose()

    app = FastAPI(title="OpenHive Agent Runtime", redirect_slashes=False, lifespan=lifespan)

    def get_agent_runtime() -> ManagedAgent | None:
        return runtime

    @app.get("/healthz", response_model=AgentHealthResponse)
    async def healthz(runtime: ManagedAgent | None = Depends(get_agent_runtime)) -> AgentHealthResponse:
        return AgentHealthResponse(
            status="ok",
            role="agent",
            workspace=os.getenv("HIVE_WORKSPACE", ""),
            runtime_ready=runtime is not None,
        )

    @app.post("/run", response_model=AgentRunResponse)
    async def run_agent_turn(
        request: AgentRunRequest,
        runtime: ManagedAgent | None = Depends(get_agent_runtime),
    ) -> AgentRunResponse:
        if runtime is None:
            raise HTTPException(status_code=503, detail="Agent runtime is not configured.")
        delegation = None
        if request.delegation is not None:
            from hive.pool.base import DelegationContext

            delegation = DelegationContext(**request.delegation.model_dump())
        reply = await runtime.run(
            request.input_msg,
            sender=request.sender,
            session_id=request.session_id,
            delegation=delegation,
        )
        return AgentRunResponse(reply=reply)

    @app.post("/flush-memory", response_model=AgentFlushMemoryResponse)
    async def flush_memory(runtime: ManagedAgent | None = Depends(get_agent_runtime)) -> AgentFlushMemoryResponse:
        if runtime is None:
            raise HTTPException(status_code=503, detail="Agent runtime is not configured.")
        memory = getattr(runtime, "memory", None)
        if memory is not None and hasattr(memory, "save_on_release"):
            await memory.save_on_release()
        return AgentFlushMemoryResponse(status="ok")

    return app


app = create_app()
