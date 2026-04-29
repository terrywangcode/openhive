"""HTTP entrypoint for agent-runtime containers.

The baseline image still exposes a simple `/healthz`, but the app factory now
also supports a minimal remote-run surface so `ContainerAgentPool` has a real
runtime contract to target.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from hive.agent.run_state import RunResumeRequest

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


class AgentResumeRunRequest(BaseModel):
    """One remote approval-resume request."""

    request: RunResumeRequest
    session_id: str | None = None
    delegation: AgentDelegationPayload | None = None


class AgentHealthResponse(BaseModel):
    """Health payload exposed by the agent container."""

    status: str
    role: str
    workspace: str
    runtime_ready: bool
    agent_id: str | None = None
    project_id: str | None = None
    controller_id: str | None = None
    deployment_backend: str | None = None
    readiness_reason: str | None = None


class AgentFlushMemoryResponse(BaseModel):
    """Acknowledgement for a remote release-time memory flush."""

    status: str


def create_app(*, agent_runtime: ManagedAgent | None = None) -> FastAPI:
    """Create the agent-runtime API with an optional injected managed agent."""
    runtime = agent_runtime
    runtime_engine: AsyncEngine | None = None
    bootstrap_error: str | None = None
    bootstrap_agent_id: str | None = None
    bootstrap_project_id: str | None = None
    raw_payload = os.getenv("HIVE_AGENT_CONFIG_JSON", "").strip()
    has_runtime_config = bool(raw_payload)
    if runtime is None:
        from hive.container.agent_runtime_bootstrap import build_agent_runtime_from_env, decode_agent_config

        try:
            runtime, runtime_engine = build_agent_runtime_from_env()
        except Exception as exc:
            bootstrap_error = f"{type(exc).__name__}: {exc}"
            if raw_payload:
                try:
                    workspace_value = os.getenv("HIVE_WORKSPACE", "").strip()
                    workspace_root = Path(workspace_value) if workspace_value else None
                    config = decode_agent_config(raw_payload, workspace_root=workspace_root)
                    bootstrap_agent_id = config.agent_id
                    bootstrap_project_id = config.scope.project_id
                except Exception:
                    pass

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.agent_runtime = runtime
        app.state.bootstrap_error = bootstrap_error
        try:
            yield
        finally:
            if runtime_engine is not None:
                await runtime_engine.dispose()

    app = FastAPI(title="OpenHive Agent Runtime", redirect_slashes=False, lifespan=lifespan)

    def get_agent_runtime() -> ManagedAgent | None:
        return runtime

    @app.get("/healthz", response_model=AgentHealthResponse)
    async def healthz(runtime: ManagedAgent | None = Depends(get_agent_runtime)) -> JSONResponse:
        agent_id = getattr(getattr(runtime, "config", None), "agent_id", None) or bootstrap_agent_id
        project_id = getattr(getattr(getattr(runtime, "config", None), "scope", None), "project_id", None)
        if project_id is None:
            project_id = bootstrap_project_id

        readiness_reason: str | None = None
        health_status = "ready"
        status_code = status.HTTP_200_OK
        if runtime is None:
            if bootstrap_error is not None:
                health_status = "error"
                readiness_reason = bootstrap_error
                status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            elif has_runtime_config:
                health_status = "starting"
                readiness_reason = "agent_runtime_not_initialized"
                status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            else:
                # The base K8s Deployment is a health-only baseline, not a bootstrapped agent.
                readiness_reason = "health_only_baseline"

        payload = AgentHealthResponse(
            status=health_status,
            role="agent",
            workspace=os.getenv("HIVE_WORKSPACE", ""),
            runtime_ready=runtime is not None,
            agent_id=agent_id,
            project_id=project_id,
            controller_id=os.getenv("HIVE_POOL_CONTROLLER_ID", "").strip() or None,
            deployment_backend=os.getenv("HIVE_DEPLOYMENT_BACKEND", "").strip() or None,
            readiness_reason=readiness_reason,
        )
        return JSONResponse(status_code=status_code, content=payload.model_dump())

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

    @app.post("/resume-run", response_model=AgentRunResponse)
    async def resume_agent_run(
        request: AgentResumeRunRequest,
        runtime: ManagedAgent | None = Depends(get_agent_runtime),
    ) -> AgentRunResponse:
        if runtime is None:
            raise HTTPException(status_code=503, detail="Agent runtime is not configured.")
        delegation = None
        if request.delegation is not None:
            from hive.pool.base import DelegationContext

            delegation = DelegationContext(**request.delegation.model_dump())
        reply = await runtime.resume_from_run_state(
            request.request,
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
