"""Internal gateway endpoints for sandbox dev-task token issuance and LLM relay."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from hive.errors import AuthorizationError, ProviderError
from hive.gateway.dev_task_relay import serialize_relay_response

router = APIRouter(prefix="/api/internal", tags=["internal"], redirect_slashes=False)


class DevTaskTokenIssueRequest(BaseModel):
    task_id: str = Field(min_length=1, max_length=64)
    project_id: str = Field(min_length=1, max_length=64)
    backend: str = Field(min_length=1, max_length=32)
    allowed_models: list[str] = Field(min_length=1)
    max_requests: int = Field(default=20, ge=1, le=1000)
    max_input_tokens: int = Field(default=200_000, ge=1)
    max_output_tokens: int = Field(default=50_000, ge=1)
    expires_in_seconds: int = Field(default=900, ge=1, le=86_400)


class DevTaskTokenInfo(BaseModel):
    token: str
    task_id: str
    project_id: str
    backend: str
    allowed_models: list[str]
    max_requests: int
    max_input_tokens: int
    max_output_tokens: int
    expires_at: datetime


class RelayChatRequest(BaseModel):
    model: str
    messages: list[dict[str, Any]]
    max_tokens: int = Field(default=4096, ge=1, le=32768)
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    tools: list[dict[str, Any]] | None = None


class RelayChatResponse(BaseModel):
    text: str
    tool_calls: list[dict[str, Any]]
    usage: dict[str, int]
    stop_reason: str
    raw: dict[str, Any] = Field(default_factory=dict)


def get_internal_secret() -> str:
    raise NotImplementedError("Must be overridden by gateway app wiring")


def get_token_service():
    raise NotImplementedError("Must be overridden by gateway app wiring")


def get_relay_service():
    raise NotImplementedError("Must be overridden by gateway app wiring")


def _require_internal_secret(
    x_internal_secret: str | None = Header(default=None),
    expected_secret: str = Depends(get_internal_secret),
) -> None:
    if x_internal_secret != expected_secret:
        raise HTTPException(status_code=401, detail="Invalid internal secret")


def _require_bearer_token(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing dev task bearer token")
    return authorization[len("Bearer "):].strip()


@router.post("/dev-task-tokens", response_model=DevTaskTokenInfo)
async def issue_dev_task_token(
    request: DevTaskTokenIssueRequest,
    _: None = Depends(_require_internal_secret),
    token_service=Depends(get_token_service),
) -> DevTaskTokenInfo:
    token, claims = token_service.issue_token(
        task_id=request.task_id,
        project_id=request.project_id,
        backend=request.backend,
        allowed_models=request.allowed_models,
        max_requests=request.max_requests,
        max_input_tokens=request.max_input_tokens,
        max_output_tokens=request.max_output_tokens,
        expires_in_seconds=request.expires_in_seconds,
    )
    return DevTaskTokenInfo(
        token=token,
        task_id=claims.task_id,
        project_id=claims.project_id,
        backend=claims.backend,
        allowed_models=list(claims.allowed_models),
        max_requests=claims.max_requests,
        max_input_tokens=claims.max_input_tokens,
        max_output_tokens=claims.max_output_tokens,
        expires_at=datetime.fromtimestamp(claims.expires_at),
    )


@router.post("/llm-relay/chat", response_model=RelayChatResponse)
async def relay_chat(
    request: RelayChatRequest,
    token: str = Depends(_require_bearer_token),
    relay_service=Depends(get_relay_service),
) -> RelayChatResponse:
    try:
        _, response = await relay_service.relay_chat(
            token=token,
            model=request.model,
            messages=request.messages,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            tools=request.tools,
        )
    except AuthorizationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    payload = serialize_relay_response(response)
    return RelayChatResponse(**payload)
