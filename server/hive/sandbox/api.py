"""FastAPI surface for reusable sandbox-local commands."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field

from hive.sandbox.local_command_service import (
    SandboxCommandLogs,
    SandboxCommandStatus,
    SandboxLocalCommandService,
)
from hive.security.command_executor import CommandExecutionError


class SandboxCommandCreateRequest(BaseModel):
    """Request payload for creating one sandbox-local command."""

    project_id: str = Field(min_length=1, max_length=64)
    command: list[str] = Field(min_length=1)
    cwd: str = Field(min_length=1)
    env: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: int | None = Field(default=None, ge=1)
    network_mode: Literal["disabled", "allowlisted"] = "disabled"


class CommandOutputStreamPreviewInfo(BaseModel):
    """Bounded preview metadata for one command output stream."""

    stream: Literal["stdout", "stderr"]
    size_chars: int
    size_bytes: int
    preview: str = ""
    omitted_chars: int = 0
    truncated: bool = False
    redacted: bool = False


class CommandOutputSummaryInfo(BaseModel):
    """Bounded, prompt-safe stdout/stderr preview companion."""

    run_id: str
    state: str
    exit_code: int | None = None
    stdout: CommandOutputStreamPreviewInfo
    stderr: CommandOutputStreamPreviewInfo
    retrieval_hint: str


class SandboxCommandInfo(BaseModel):
    """Current command status returned by the sandbox-local API."""

    command_id: str
    project_id: str
    backend: str
    network_mode: str
    command: list[str]
    cwd: str
    pid: int | None = None
    state: str
    exit_code: int | None = None
    duration_ms: int
    timed_out: bool = False
    interrupted: bool = False
    started_at: str
    updated_at: str
    output_summary: CommandOutputSummaryInfo


class SandboxCommandLogsResponse(BaseModel):
    """Captured stdout/stderr for one sandbox-local command."""

    command_id: str
    stdout: str = ""
    stderr: str = ""
    updated_at: str


router = APIRouter(tags=["sandbox-commands"], redirect_slashes=False)


def get_command_service() -> SandboxLocalCommandService:
    """Get the reusable sandbox-local command runtime."""
    raise NotImplementedError("Must be overridden by sandbox app wiring")


def _require_project_scope(x_project_id: str | None = Header(default=None)) -> str:
    if not x_project_id:
        raise HTTPException(status_code=400, detail="Missing X-Project-Id header")
    return x_project_id


def _serialize_status(status_row: SandboxCommandStatus) -> SandboxCommandInfo:
    output_summary = CommandOutputSummaryInfo.model_validate(status_row.output_summary.as_metadata())
    return SandboxCommandInfo(
        command_id=status_row.command_id,
        project_id=status_row.project_id,
        backend=status_row.backend,
        network_mode=status_row.network_mode,
        command=list(status_row.command),
        cwd=status_row.cwd,
        pid=status_row.pid,
        state=status_row.state,
        exit_code=status_row.exit_code,
        duration_ms=status_row.duration_ms,
        timed_out=status_row.timed_out,
        interrupted=status_row.interrupted,
        started_at=status_row.started_at.isoformat(),
        updated_at=status_row.updated_at.isoformat(),
        output_summary=output_summary,
    )


def _serialize_logs(log_row: SandboxCommandLogs) -> SandboxCommandLogsResponse:
    return SandboxCommandLogsResponse(
        command_id=log_row.command_id,
        stdout=log_row.stdout,
        stderr=log_row.stderr,
        updated_at=log_row.updated_at.isoformat(),
    )


@router.post("/commands", response_model=SandboxCommandInfo, status_code=status.HTTP_201_CREATED)
async def create_command(
    request: SandboxCommandCreateRequest,
    project_scope: str = Depends(_require_project_scope),
    command_service: SandboxLocalCommandService = Depends(get_command_service),
) -> SandboxCommandInfo:
    if request.project_id != project_scope:
        raise HTTPException(status_code=403, detail="Project scope mismatch")
    try:
        command = await command_service.create_command(
            project_id=request.project_id,
            command=request.command,
            cwd=request.cwd,
            env=request.env,
            timeout_seconds=request.timeout_seconds,
            network_mode=request.network_mode,
            validate_governed_surface=True,
        )
    except CommandExecutionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _serialize_status(command)


@router.get("/commands", response_model=list[SandboxCommandInfo])
async def list_commands(
    project_scope: str = Depends(_require_project_scope),
    command_service: SandboxLocalCommandService = Depends(get_command_service),
) -> list[SandboxCommandInfo]:
    commands = await command_service.list_commands(project_id=project_scope)
    return [_serialize_status(command) for command in commands]


@router.get("/commands/{command_id}", response_model=SandboxCommandInfo)
async def get_command(
    command_id: str,
    project_scope: str = Depends(_require_project_scope),
    command_service: SandboxLocalCommandService = Depends(get_command_service),
) -> SandboxCommandInfo:
    command = await command_service.get_command(command_id)
    if command is None:
        raise HTTPException(status_code=404, detail="Sandbox command not found")
    if command.project_id != project_scope:
        raise HTTPException(status_code=404, detail="Sandbox command not found")
    return _serialize_status(command)


@router.post("/commands/{command_id}/cancel", response_model=SandboxCommandInfo)
async def cancel_command(
    command_id: str,
    project_scope: str = Depends(_require_project_scope),
    command_service: SandboxLocalCommandService = Depends(get_command_service),
) -> SandboxCommandInfo:
    command = await command_service.get_command(command_id)
    if command is None:
        raise HTTPException(status_code=404, detail="Sandbox command not found")
    if command.project_id != project_scope:
        raise HTTPException(status_code=404, detail="Sandbox command not found")
    cancelled = await command_service.cancel_command(command_id)
    if cancelled is None:
        raise HTTPException(status_code=404, detail="Sandbox command not found")
    return _serialize_status(cancelled)


@router.get("/commands/{command_id}/logs", response_model=SandboxCommandLogsResponse)
async def get_command_logs(
    command_id: str,
    project_scope: str = Depends(_require_project_scope),
    command_service: SandboxLocalCommandService = Depends(get_command_service),
) -> SandboxCommandLogsResponse:
    command = await command_service.get_command(command_id)
    if command is None:
        raise HTTPException(status_code=404, detail="Sandbox command not found")
    if command.project_id != project_scope:
        raise HTTPException(status_code=404, detail="Sandbox command not found")
    logs = await command_service.get_logs(command_id)
    if logs is None:
        raise HTTPException(status_code=404, detail="Sandbox command not found")
    return _serialize_logs(logs)
