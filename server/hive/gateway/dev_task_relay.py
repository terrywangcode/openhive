"""Gateway-side task token issuance and LLM relay services for sandbox dev tasks."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

import structlog

from hive.agent.providers import MODEL_REGISTRY, create_provider
from hive.agent.providers.base import LLMResponse, TokenUsage
from hive.db.queries import record_llm_usage
from hive.errors import AuthorizationError
from hive.gateway.provider_secrets import resolve_provider_runtime_config
from hive.tracing import get_trace_id

logger = structlog.get_logger("hive.gateway.dev_task_relay")


def _naive_utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _llm_usage_trace_id_for_dev_task(task_id: str) -> str:
    """Return a DB-safe trace id for relay usage rows when no request trace exists."""
    normalized = task_id.strip()
    if 0 < len(normalized) <= 32:
        return normalized
    return hashlib.sha256(f"devtask:{normalized}".encode()).hexdigest()[:32]


@dataclass(frozen=True)
class DevTaskTokenClaims:
    task_id: str
    project_id: str
    backend: str
    allowed_models: list[str]
    max_requests: int
    max_input_tokens: int
    max_output_tokens: int
    expires_at: float
    token_id: str


@dataclass
class DevTaskTokenUsage:
    request_count: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class DevTaskTokenService:
    """Issue and validate short-lived sandbox relay tokens with in-memory budgets."""

    def __init__(self, secret: str) -> None:
        self._secret = secret
        self._usage: dict[str, DevTaskTokenUsage] = {}

    def issue_token(
        self,
        *,
        task_id: str,
        project_id: str,
        backend: str,
        allowed_models: list[str],
        max_requests: int,
        max_input_tokens: int,
        max_output_tokens: int,
        expires_in_seconds: int = 900,
    ) -> tuple[str, DevTaskTokenClaims]:
        claims = DevTaskTokenClaims(
            task_id=task_id,
            project_id=project_id,
            backend=backend,
            allowed_models=allowed_models,
            max_requests=max_requests,
            max_input_tokens=max_input_tokens,
            max_output_tokens=max_output_tokens,
            expires_at=time.time() + expires_in_seconds,
            token_id=uuid.uuid4().hex,
        )
        token = self._encode(claims)
        self._usage[claims.token_id] = DevTaskTokenUsage()
        return token, claims

    def decode_token(self, token: str) -> DevTaskTokenClaims:
        parts = token.rsplit(".", 1)
        if len(parts) != 2:
            raise AuthorizationError("Malformed dev task token")
        payload, sig = parts
        expected = hmac.new(self._secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise AuthorizationError("Invalid dev task token signature")
        padding = "=" * ((4 - len(payload) % 4) % 4)
        try:
            data = json.loads(base64.urlsafe_b64decode(payload + padding).decode())
        except (ValueError, UnicodeDecodeError) as exc:
            raise AuthorizationError("Malformed dev task token payload") from exc
        claims = DevTaskTokenClaims(
            task_id=str(data["task_id"]),
            project_id=str(data["project_id"]),
            backend=str(data["backend"]),
            allowed_models=[str(item) for item in data["allowed_models"]],
            max_requests=int(data["max_requests"]),
            max_input_tokens=int(data["max_input_tokens"]),
            max_output_tokens=int(data["max_output_tokens"]),
            expires_at=float(data["expires_at"]),
            token_id=str(data["token_id"]),
        )
        if claims.expires_at < time.time():
            raise AuthorizationError("Dev task token expired")
        if claims.token_id not in self._usage:
            raise AuthorizationError("Unknown dev task token")
        return claims

    def authorize_request(
        self,
        *,
        token: str,
        model: str,
        estimated_input_tokens: int,
        requested_output_tokens: int,
    ) -> DevTaskTokenClaims:
        claims = self.decode_token(token)
        usage = self._usage[claims.token_id]
        if model not in claims.allowed_models:
            raise AuthorizationError(f"Model {model!r} is not allowed for this dev task token")
        if usage.request_count >= claims.max_requests:
            raise AuthorizationError("Dev task token request budget exceeded")
        if usage.input_tokens + estimated_input_tokens > claims.max_input_tokens:
            raise AuthorizationError("Dev task token input-token budget exceeded")
        if usage.output_tokens + requested_output_tokens > claims.max_output_tokens:
            raise AuthorizationError("Dev task token output-token budget exceeded")
        return claims

    def record_usage(self, *, token: str, input_tokens: int, output_tokens: int) -> DevTaskTokenUsage:
        claims = self.decode_token(token)
        usage = self._usage[claims.token_id]
        usage.request_count += 1
        usage.input_tokens += input_tokens
        usage.output_tokens += output_tokens
        return usage

    def _encode(self, claims: DevTaskTokenClaims) -> str:
        payload = base64.urlsafe_b64encode(json.dumps(asdict(claims)).encode()).decode().rstrip("=")
        sig = hmac.new(self._secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
        return f"{payload}.{sig}"


class DevTaskRelayService:
    """Validate task tokens and forward allowed LLM calls using gateway-held secrets."""

    def __init__(
        self,
        token_service: DevTaskTokenService,
        credential_proxy,
        session_factory=None,
        encryption_key: str | None = None,
    ) -> None:
        self._token_service = token_service
        self._credential_proxy = credential_proxy
        self._session_factory = session_factory
        self._encryption_key = encryption_key

    async def relay_chat(
        self,
        *,
        token: str,
        model: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
        temperature: float = 0.3,
        tools: list[dict[str, Any]] | None = None,
    ) -> tuple[DevTaskTokenClaims, LLMResponse]:
        runtime_config = await self._resolve_runtime_config(model)
        provider = create_provider(
            model,
            api_key=runtime_config.api_key,
            base_url_override=runtime_config.base_url_override,
        )
        estimated_input_tokens = provider.count_tokens(messages)
        claims = self._token_service.authorize_request(
            token=token,
            model=model,
            estimated_input_tokens=estimated_input_tokens,
            requested_output_tokens=max_tokens,
        )
        response = await provider.chat(
            messages,
            tools=tools,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        self._token_service.record_usage(
            token=token,
            input_tokens=response.usage.input_tokens or estimated_input_tokens,
            output_tokens=response.usage.output_tokens,
        )
        await self._audit_usage(claims=claims, model=model, usage=response.usage)
        logger.info(
            "dev_task_relay.chat_ok",
            task_id=claims.task_id,
            project_id=claims.project_id,
            model=model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
        return claims, response

    async def _resolve_runtime_config(self, model: str):
        provider_name = str(MODEL_REGISTRY.get(model, {}).get("provider", model.split("/")[0]))
        return await resolve_provider_runtime_config(
            session_factory=self._session_factory,
            credential_proxy=self._credential_proxy,
            provider_id=provider_name,
            encryption_key=self._encryption_key,
        )

    async def _audit_usage(self, *, claims: DevTaskTokenClaims, model: str, usage: TokenUsage) -> None:
        if self._session_factory is None:
            return
        async with self._session_factory() as session:
            await record_llm_usage(
                session,
                id=uuid.uuid4().hex,
                trace_id=get_trace_id() or _llm_usage_trace_id_for_dev_task(claims.task_id),
                project_id=claims.project_id,
                agent_id=f"devtask:{claims.task_id}",
                model=model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_read_tokens=usage.cache_read_tokens,
                cache_write_tokens=usage.cache_write_tokens,
            )
            await session.commit()


class GatewayAgentRelayService:
    """Resolve provider credentials in the gateway and proxy one agent chat request."""

    def __init__(self, credential_proxy, *, session_factory=None, encryption_key: str | None = None) -> None:
        self._credential_proxy = credential_proxy
        self._session_factory = session_factory
        self._encryption_key = encryption_key

    async def ensure_model_available(self, model: str) -> None:
        await self._resolve_runtime_config(model)

    async def relay_chat(
        self,
        *,
        agent_id: str,
        project_id: str,
        model: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
        temperature: float = 0.3,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        runtime_config = await self._resolve_runtime_config(model)
        provider = create_provider(
            model,
            api_key=runtime_config.api_key,
            base_url_override=runtime_config.base_url_override,
        )
        return await provider.chat(
            messages,
            tools=tools,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    async def _resolve_runtime_config(self, model: str):
        provider_name = str(MODEL_REGISTRY.get(model, {}).get("provider", model.split("/")[0]))
        return await resolve_provider_runtime_config(
            session_factory=self._session_factory,
            credential_proxy=self._credential_proxy,
            provider_id=provider_name,
            encryption_key=self._encryption_key,
        )


@dataclass(frozen=True)
class AgentRelayClient:
    """Bound relay client carrying the stable agent/project identity."""

    service: GatewayAgentRelayService
    agent_id: str
    project_id: str

    async def ensure_model_available(self, model: str) -> None:
        await self.service.ensure_model_available(model)

    async def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
        temperature: float = 0.3,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        return await self.service.relay_chat(
            agent_id=self.agent_id,
            project_id=self.project_id,
            model=model,
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
            tools=tools,
        )


def serialize_relay_response(response: LLMResponse) -> dict[str, Any]:
    """Convert the unified LLMResponse into a JSON-safe relay payload."""
    return {
        "text": response.text,
        "tool_calls": [
            {"id": item.id, "name": item.name, "arguments": item.arguments}
            for item in (response.tool_calls or [])
        ],
        "usage": {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
            "cache_read_tokens": response.usage.cache_read_tokens,
            "cache_write_tokens": response.usage.cache_write_tokens,
        },
        "stop_reason": response.stop_reason,
        "raw": response.raw,
    }
