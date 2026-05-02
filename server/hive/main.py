"""Hive platform entry point.

Exposes ``app`` at module level so uvicorn can import it directly:
    uvicorn hive.main:app --reload

All runtime dependencies are wired up in the FastAPI lifespan context manager,
which runs once at startup and tears down gracefully on shutdown.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, cast

# Add repo root to sys.path so packages.shared is importable.
# main.py lives at server/hive/main.py → repo root is three levels up.
_REPO_ROOT = str(Path(__file__).resolve().parent.parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# Load repo env into os.environ so credential_resolver can access all keys.
# Fresh git worktrees often do not carry the untracked `.env`, so fall back to
# a sibling worktree from the same git checkout when possible.
from hive.runtime_workspace import load_repo_env

load_repo_env(Path(_REPO_ROOT))

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from packages.shared.api_types import AgentPoolHealth, PlatformHealth
from sqlalchemy import func, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from hive.agent.ai_settings import (
    llm_config_from_effective_settings,
    resolve_keeper_ai_settings,
    resolve_queen_ai_settings,
    resolve_scout_ai_settings,
)
from hive.agent.config import build_keeper_config, build_queen_config, build_scout_config
from hive.config import HiveSettings, get_settings, load_group_config, load_project_config
from hive.container.kubernetes_agent_runtime import KubernetesAgentRuntime
from hive.container.local_agent_runtime import LocalSubprocessAgentRuntime
from hive.db import queries
from hive.db.migration_runner import get_repo_migration_heads, run_pending_migrations
from hive.db.models import AgentRun, AgentRunEvent, Base, PlatformAuthorizedUser
from hive.errors import NotFoundError, StartupError
from hive.extensions.hub import build_local_extension_marketplace_service
from hive.gateway.auth import AuthChecker
from hive.gateway.bot import GatewayBot
from hive.gateway.credential_proxy import CredentialProxy
from hive.gateway.dingtalk import DingTalkIMAdapter
from hive.gateway.dingtalk_ws import stop_ws_client as stop_dingtalk_ws_client
from hive.gateway.feishu import FeishuIMAdapter
from hive.gateway.feishu_ws import stop_ws_client
from hive.gateway.im_adapter import IMAdapter
from hive.gateway.project_ws import ProjectWSManager
from hive.gateway.rate_limiter import (
    ApiRateLimitMiddleware,
    GatewayRateLimiter,
    InMemoryRateLimitBackend,
    SlidingWindowLimiter,
)
from hive.gateway.scheduler import HiveScheduler
from hive.gateway.telegram import TelegramIMAdapter
from hive.pipelines.manager import PipelineManager
from hive.plugins.deployment.factory import build_deployment_plugin, deployment_backend_env
from hive.pool.container import ContainerAgentPool
from hive.pool.local import LocalAgentPool
from hive.runtime_workspace import bootstrap_runtime_workspace, projects_root_from_workspace_root

logger = structlog.get_logger("hive.main")

# Strong references to recovery tasks so they're not GC'd before completion.
_BACKGROUND_TASKS: set[asyncio.Task] = set()
_FULL_RUNTIME_DEFAULT_SECRETS = {
    "DASHBOARD_SESSION_SECRET": "change-me-in-production",
    "HIVE_INTERNAL_SECRET": "dev-task-internal-secret",
}


class _SessionFactory(Protocol):
    def __call__(self) -> AbstractAsyncContextManager[AsyncSession]: ...


class _PendingInboxRow(Protocol):
    id: int
    provider: str | None
    source: str | None
    role: str
    project_id: str
    chat_id: str
    text: str
    sender_name: str | None
    group_id: str | None


class _MutableAgentRunRow(Protocol):
    id: str
    trace_id: str
    project_id: str
    agent_id: str
    status: str
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None


def _as_pending_inbox_row(row: object) -> _PendingInboxRow:
    return cast(_PendingInboxRow, row)


def _as_mutable_agent_run_row(row: object) -> _MutableAgentRunRow:
    return cast(_MutableAgentRunRow, row)


def _wrap_sessionmaker(maker: async_sessionmaker[AsyncSession]) -> _SessionFactory:
    @asynccontextmanager
    async def _session_factory() -> AsyncIterator[AsyncSession]:
        async with maker() as session:
            yield session

    return _session_factory


def _make_unavailable_session_factory(message: str) -> _SessionFactory:
    @asynccontextmanager
    async def _session_factory() -> AsyncIterator[AsyncSession]:
        raise RuntimeError(message)
        yield

    return _session_factory


class TraceMiddleware:
    """ASGI middleware that generates a trace_id for every HTTP request.

    The trace_id is:
    - Stored in structlog contextvars so all downstream log lines carry it.
    - Returned to the caller via the ``X-Trace-Id`` response header.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        from hive.tracing import generate_trace_id, set_trace_id

        structlog.contextvars.clear_contextvars()
        trace_id = generate_trace_id()
        set_trace_id(trace_id)

        trace_header = trace_id.encode()

        async def _send_with_trace(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-trace-id", trace_header))
                message = {**message, "headers": headers}
            await send(message)

        await self._app(scope, receive, _send_with_trace)


def _configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
    )


def _settings_value(settings: HiveSettings | object, name: str, default):
    data = getattr(settings, "__dict__", None)
    if isinstance(data, dict) and name in data:
        return data[name]
    return default


def _normalized_mode(raw_value: object, *, label: str, allowed: set[str], default: str) -> str:
    value = str(raw_value or default).strip().lower() or default
    if value not in allowed:
        choices = ", ".join(sorted(allowed))
        raise StartupError(f"Invalid {label}: {value!r}. Expected one of: {choices}.")
    return value


def _resolve_pool_controller_id(settings: HiveSettings | object) -> str:
    configured = str(_settings_value(settings, "hive_pool_controller_id", "") or "").strip()
    if configured:
        return configured
    return os.getenv("HOSTNAME", "gateway").strip() or "gateway"


def _resolve_agent_runtime_gateway_url(
    settings: HiveSettings | object,
    *,
    runtime_backend: str,
) -> str:
    configured = str(_settings_value(settings, "hive_agent_runtime_gateway_url", "") or "").strip()
    if configured:
        return configured.rstrip("/")
    if runtime_backend == "kubernetes":
        return "http://hive-gateway.openhive.svc.cluster.local:8080"
    return "http://127.0.0.1:8080"


def _build_container_pool(
    *,
    settings: HiveSettings | object,
    session_factory,
    workspace: Path,
    controller_id: str,
    deployment_env: dict[str, str] | None = None,
):
    runtime_backend = _normalized_mode(
        _settings_value(settings, "hive_container_runtime_backend", "local_subprocess"),
        label="HIVE_CONTAINER_RUNTIME_BACKEND",
        allowed={"local_subprocess", "kubernetes"},
        default="local_subprocess",
    )
    gateway_url = _resolve_agent_runtime_gateway_url(settings, runtime_backend=runtime_backend)
    internal_secret = str(getattr(settings, "gateway_internal_secret", "") or "").strip()
    if not gateway_url:
        raise StartupError("Container pool mode requires HIVE_AGENT_RUNTIME_GATEWAY_URL or a supported default.")
    if not internal_secret:
        raise StartupError("Container pool mode requires HIVE_INTERNAL_SECRET to be configured.")

    runtime_workspace_root = workspace.parent if workspace.name == "projects" else workspace

    if runtime_backend == "local_subprocess":
        runtime = LocalSubprocessAgentRuntime(
            gateway_url=gateway_url,
            internal_secret=internal_secret,
            workspace_root=runtime_workspace_root,
            base_env=deployment_env or None,
            controller_id=controller_id,
        )
    else:
        image = str(_settings_value(settings, "hive_agent_runtime_image", "") or "").strip()
        if not image:
            raise StartupError("Kubernetes container runtime mode requires HIVE_AGENT_RUNTIME_IMAGE.")
        namespace = str(_settings_value(settings, "hive_k8s_agent_namespace", "hive-agents") or "").strip()
        try:
            runtime = KubernetesAgentRuntime.from_cluster_env(
                gateway_url=gateway_url,
                internal_secret=internal_secret,
                image=image,
                namespace=namespace or "hive-agents",
                controller_id=controller_id,
                extra_env=deployment_env or None,
            )
        except Exception as exc:
            raise StartupError(
                "Kubernetes container runtime mode could not initialize. "
                "Set HIVE_K8S_API_URL or run the gateway in-cluster with a service account."
            ) from exc

    pool = ContainerAgentPool(runtime=runtime, controller_id=controller_id)
    return pool, runtime_backend


def _build_agent_pool(
    *,
    settings: HiveSettings | object,
    session_factory,
    workspace: Path,
    credential_proxy: CredentialProxy,
    rate_limit_backend: InMemoryRateLimitBackend,
    deployment_plugin=None,
    deployment_env: dict[str, str] | None = None,
):
    controller_id = _resolve_pool_controller_id(settings)
    pool_backend = _normalized_mode(
        _settings_value(settings, "hive_pool_backend", "local"),
        label="HIVE_POOL_BACKEND",
        allowed={"local", "container"},
        default="local",
    )

    if pool_backend == "local":
        pool = LocalAgentPool(
            credential_proxy=credential_proxy,
            session_factory=session_factory,
            rate_limit_backend=rate_limit_backend,
            workspace=workspace,
            deployment_plugin=deployment_plugin,
            encryption_key=str(getattr(settings, "dashboard_session_secret", "") or ""),
            max_active=int(_settings_value(settings, "hive_max_active_agents", 20) or 20),
            idle_timeout=int(_settings_value(settings, "hive_agent_idle_timeout", 900) or 900),
        )
        logger.info("main.pool_selected", backend=pool_backend, controller_id=controller_id)
        return pool, pool_backend, None, controller_id

    pool, runtime_backend = _build_container_pool(
        settings=settings,
        session_factory=session_factory,
        workspace=workspace,
        controller_id=controller_id,
        deployment_env=deployment_env,
    )
    logger.info(
        "main.pool_selected",
        backend=pool_backend,
        runtime_backend=runtime_backend,
        controller_id=controller_id,
    )
    return pool, pool_backend, runtime_backend, controller_id


def _validate_full_runtime_startup(settings) -> None:
    """Reject placeholder secrets when strict startup is enabled."""
    missing_or_default: list[str] = []
    if not settings.database_url.strip():
        missing_or_default.append("DATABASE_URL")

    for env_name, default_value in _FULL_RUNTIME_DEFAULT_SECRETS.items():
        value = getattr(
            settings,
            "dashboard_session_secret" if env_name == "DASHBOARD_SESSION_SECRET" else "gateway_internal_secret",
        )
        if not value.strip() or value == default_value:
            missing_or_default.append(env_name)

    if missing_or_default:
        joined = ", ".join(missing_or_default)
        raise StartupError(f"Full gateway runtime startup requires explicit non-default settings for {joined}.")


async def _read_current_migration_heads(engine) -> set[str]:
    """Read the current Alembic revision heads from the target database."""

    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT version_num FROM alembic_version"))
    except ProgrammingError as exc:
        if "alembic_version" not in str(exc).lower():
            raise
        return set()
    return {str(row[0]) for row in result}


async def _bootstrap_admin(
    session_factory,
    username: str,
    password: str,
    feishu_user_id: str = "",
) -> None:
    """Create the initial admin user on first boot if configured."""
    if not username or not password:
        return
    from sqlalchemy import select

    from hive.gateway.password import hash_password

    async with session_factory() as session:
        result = await session.execute(
            select(PlatformAuthorizedUser).where(PlatformAuthorizedUser.username == username)
        )
        if result.scalars().first():
            return
        session.add(
            PlatformAuthorizedUser(
                username=username,
                password_hash=hash_password(password),
                role="admin",
                status="active",
                feishu_user_id=feishu_user_id or None,
                external_identity_provider="feishu" if feishu_user_id else None,
                external_user_id=feishu_user_id or None,
            )
        )
        await session.commit()
        logger.info("main.admin_bootstrapped", username=username)


async def _recover_pending_messages(
    session_factory: _SessionFactory,
    pool,
    workspace,
    im_adapters: dict[str, IMAdapter],
) -> None:
    """Re-dispatch any inbox rows that were still pending at last shutdown.

    Called once at startup after all provider adapters are available. Each
    pending row is replayed as a background task so startup is not blocked.
    Errors are logged per-row and never crash the platform.
    """
    async with session_factory() as session:
        rows = await queries.get_pending_inbox_messages(session)

    if not rows:
        return

    logger.info("main.recovery_start", pending_count=len(rows))

    for row in rows:
        inbox_row = _as_pending_inbox_row(row)

        async def _replay(r: _PendingInboxRow = inbox_row) -> None:
            try:
                provider = r.provider or ""
                if not provider and r.source:
                    provider = str(r.source).split("_", 1)[0]
                normalized_provider = provider or "feishu"
                adapter = im_adapters.get(normalized_provider)
                if adapter is None:
                    raise RuntimeError(f"No IM adapter configured for provider {normalized_provider!r}.")

                if r.role == "keeper":
                    project_config = load_project_config(r.project_id, workspace=workspace)
                    async with session_factory() as _s:
                        resolved_ai = await resolve_keeper_ai_settings(
                            _s,
                            project_id=r.project_id,
                            project_config=project_config,
                        )
                    config = build_keeper_config(
                        r.project_id,
                        project_config,
                        project_root=(workspace / r.project_id) if workspace is not None else None,
                        llm=llm_config_from_effective_settings(resolved_ai),
                        profile_name=resolved_ai.effective_profile,
                        llm_source=resolved_ai.effective_source,
                    )
                    agent = await pool.get_or_create(config)
                    reply = await agent.run(r.text, sender=r.sender_name or "")
                    if reply:
                        await adapter.send_text(r.chat_id, reply)
                elif r.role == "scout":
                    group_config = load_group_config(r.project_id, r.chat_id, workspace=workspace)
                    try:
                        project_config = load_project_config(r.project_id, workspace=workspace)
                    except NotFoundError:
                        project_config = {}
                    async with session_factory() as _s:
                        resolved_ai = await resolve_scout_ai_settings(
                            _s,
                            project_id=r.project_id,
                            group_id=r.chat_id,
                            group_config=group_config,
                            group_uuid=r.group_id,
                            project_config=project_config,
                        )
                    config = build_scout_config(
                        r.project_id,
                        r.chat_id,
                        group_config,
                        group_uuid=r.group_id,
                        project_config=project_config,
                        project_root=(workspace / r.project_id) if workspace is not None else None,
                        llm=llm_config_from_effective_settings(resolved_ai),
                        profile_name=resolved_ai.effective_profile,
                        llm_source=resolved_ai.effective_source,
                    )
                    agent = await pool.get_or_create(config)
                    reply = await agent.run(r.text, sender=r.sender_name or "")
                    if reply:
                        await adapter.send_text(r.chat_id, reply)
                else:
                    logger.warning("main.recovery_unknown_role", inbox_id=r.id, role=r.role)
                    return

                async with session_factory() as _s:
                    await queries.mark_inbox_done(_s, r.id)
                logger.info("main.recovery_replayed", inbox_id=r.id, role=r.role)

            except Exception as exc:
                logger.error(
                    "main.recovery_failed_row",
                    inbox_id=r.id,
                    role=r.role,
                    error=str(exc),
                )
                try:
                    async with session_factory() as _s:
                        await queries.mark_inbox_failed(_s, r.id, f"{type(exc).__name__}: {exc}")
                except Exception:
                    pass

        task = asyncio.create_task(_replay())
        _BACKGROUND_TASKS.add(task)
        task.add_done_callback(_BACKGROUND_TASKS.discard)


async def _recover_interrupted_agent_runs(
    *,
    session_factory: _SessionFactory,
) -> None:
    """Fail any persisted `running` agent runs left behind by a gateway restart."""
    async with session_factory() as session:
        result = await session.execute(select(AgentRun).where(AgentRun.status == "running"))
        rows = list(result.scalars().all())
        if not rows:
            return

        now = datetime.now(UTC).replace(tzinfo=None)
        logger.warning("main.recovery_incomplete_runs", pending_count=len(rows))
        for row in rows:
            run = _as_mutable_agent_run_row(row)
            started_at = run.started_at
            duration_ms = max(int((now - started_at).total_seconds() * 1000), 0) if started_at is not None else None
            error_message = "Gateway restarted before the run completed. Please retry the request."
            sequence_result = await session.execute(
                select(func.max(AgentRunEvent.sequence_no)).where(AgentRunEvent.run_id == run.id)
            )
            max_sequence = cast(int | None, sequence_result.scalar_one_or_none()) or 0
            session.add(
                AgentRunEvent(
                    run_id=run.id,
                    trace_id=run.trace_id,
                    project_id=run.project_id,
                    agent_id=run.agent_id,
                    sequence_no=max_sequence + 1,
                    category="run",
                    event_type="run_recovered_as_failed",
                    payload={
                        "status": "failed",
                        "error_message": error_message,
                        "reason": "gateway_restart_recovery",
                    },
                    created_at=now,
                )
            )
            run.status = "failed"
            run.error_message = error_message
            run.finished_at = now
            run.duration_ms = duration_ms
        await session.commit()


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """FastAPI lifespan: runs startup logic, yields, then runs shutdown logic."""
    _configure_logging()
    settings = get_settings()
    strict_startup = settings.hive_strict_startup if isinstance(settings.hive_strict_startup, bool) else False
    migration_mode = (
        settings.hive_startup_migration_mode if settings.hive_startup_migration_mode in {"apply", "check"} else "apply"
    )
    metadata_create_on_startup = (
        settings.hive_metadata_create_on_startup if isinstance(settings.hive_metadata_create_on_startup, bool) else True
    )
    if strict_startup:
        _validate_full_runtime_startup(settings)

    # Database — apply pending Alembic migrations, then create any missing tables.
    engine = create_async_engine(settings.database_url, echo=False)
    try:
        if migration_mode == "apply":
            await asyncio.to_thread(run_pending_migrations, settings.database_url)
        else:
            repo_heads = get_repo_migration_heads()
            current_heads = await _read_current_migration_heads(engine)
            if current_heads != repo_heads:
                raise StartupError(
                    "Database schema is not at the expected Alembic head. "
                    "Run the Kubernetes migration job before starting the full gateway runtime."
                )
        if metadata_create_on_startup:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        session_factory = _wrap_sessionmaker(session_maker)
        from hive.pipelines import runner as pipeline_runner_module

        pipeline_runner_module.AsyncSessionFactory = session_factory
        await _bootstrap_admin(
            session_factory,
            username=settings.hive_admin_username,
            password=settings.hive_admin_password,
            feishu_user_id=settings.hive_admin_feishu_user_id,
        )
        logger.info("main.db_ready")
    except Exception as exc:
        if strict_startup:
            await engine.dispose()
            if isinstance(exc, StartupError):
                raise
            raise StartupError(
                "Full gateway runtime startup failed during database initialization. "
                "Check DATABASE_URL connectivity and ensure migrations can run before the pod is marked ready."
            ) from exc
        logger.warning("main.db_unavailable", error=str(exc))
        startup_error_message = (
            "Database startup failed. Check PostgreSQL availability and migration logs, then restart the server."
        )
        session_factory = _make_unavailable_session_factory(startup_error_message)

    # Resolve workspace path
    workspace = projects_root_from_workspace_root(settings.hive_workspace)
    bootstrap_runtime_workspace(workspace)
    deployment_plugin, deployment_backend = build_deployment_plugin(settings=settings, workspace=workspace)
    deployment_env = deployment_backend_env(settings)
    logger.info("main.deployment_backend_selected", backend=deployment_backend)

    # Wire dependencies
    credential_proxy = CredentialProxy()
    rate_limit_backend = InMemoryRateLimitBackend()
    pool, pool_backend, container_runtime_backend, pool_controller_id = _build_agent_pool(
        settings=settings,
        session_factory=session_factory,
        workspace=workspace,
        credential_proxy=credential_proxy,
        rate_limit_backend=rate_limit_backend,
        deployment_plugin=deployment_plugin,
        deployment_env=deployment_env,
    )
    feishu_client = FeishuIMAdapter.from_credentials(
        app_id=settings.feishu_app_id,
        app_secret=settings.feishu_app_secret,
    )
    telegram_client = None
    if settings.telegram_bot_token:
        telegram_client = TelegramIMAdapter.from_credentials(
            bot_token=settings.telegram_bot_token,
            api_base_url=settings.telegram_api_base_url,
        )
    dingtalk_client = None
    if settings.dingtalk_client_id and settings.dingtalk_client_secret:
        dingtalk_client = DingTalkIMAdapter.from_credentials(
            client_id=settings.dingtalk_client_id,
            client_secret=settings.dingtalk_client_secret,
            webhook_cache_ttl_seconds=settings.dingtalk_webhook_cache_ttl_seconds,
            webhook_cache_path=workspace / "__platform__" / "dingtalk_session_webhooks.json",
        )
    im_adapters: dict[str, IMAdapter] = {"feishu": feishu_client}
    if telegram_client is not None:
        im_adapters["telegram"] = telegram_client
    if dingtalk_client is not None:
        im_adapters["dingtalk"] = dingtalk_client
    auth = AuthChecker(session_factory, dashboard_base_url=settings.dashboard_base_url)
    gateway_bot = GatewayBot(
        pool=pool,
        auth=auth,
        feishu=feishu_client,
        im_adapters=im_adapters,
        session_factory=session_factory,
    )

    # Rate limiters
    bot_limiter = GatewayRateLimiter(
        user_limit=settings.rate_limit_bot_per_user,
        group_limit=settings.rate_limit_bot_per_group,
    )
    api_limiter = SlidingWindowLimiter(
        limit=settings.rate_limit_api_per_user,
        window_seconds=60,
    )
    app.state.api_limiter = api_limiter
    app.state.bot_limiter = bot_limiter

    # Pluggable rate-limit backend for per-project/per-model token budgets
    app.state.rate_limit_backend = rate_limit_backend

    # Expose pool, engine, and session_secret on app.state
    app.state.pool = pool
    app.state.pool_backend = pool_backend
    app.state.container_runtime_backend = container_runtime_backend
    app.state.deployment_backend = deployment_backend
    app.state.pool_controller_id = pool_controller_id
    app.state.engine = engine
    app.state.credential_proxy = credential_proxy
    app.state.session_secret = settings.dashboard_session_secret
    app.state.extension_marketplace_service = build_local_extension_marketplace_service(
        workspace,
        community_registry_base_url=settings.hive_community_marketplace_url,
        private_registry_base_url=settings.hive_private_marketplace_url,
    )
    pipeline_manager = PipelineManager(workspace=workspace)
    app.state.pipeline_manager = pipeline_manager

    # Attach routes to the already-created app instance
    _mount_routes(
        app,
        pool=pool,
        gateway_bot=gateway_bot,
        auth=auth,
        feishu_client=feishu_client,
        telegram_client=telegram_client,
        dingtalk_client=dingtalk_client,
        session_factory=session_factory,
        workspace=workspace,
        pipeline_manager=pipeline_manager,
        extension_marketplace_service=app.state.extension_marketplace_service,
    )

    # Start Feishu WebSocket long connection for event receiving
    # (skip if app_id is a placeholder — avoids noisy ExpiringCache GC errors)
    global_ws_client = None
    if not settings.hive_enable_channel_ws_startup:
        logger.info("main.global_feishu_ws_skipped", reason="channel_ws_startup_disabled")
    elif settings.feishu_app_id and "placeholder" not in settings.feishu_app_id:
        global_ws_client = _start_feishu_ws(
            settings=settings,
            pool=pool,
            gateway_bot=gateway_bot,
            auth=auth,
            feishu_client=feishu_client,
            session_factory=session_factory,
            workspace=workspace,
            bot_limiter=bot_limiter,
        )
    else:
        logger.info("main.global_feishu_ws_skipped", reason="placeholder credentials")
    app.state.global_feishu_ws_client = global_ws_client

    dingtalk_ws_client = None
    if not settings.hive_enable_channel_ws_startup:
        logger.info("main.global_dingtalk_ws_skipped", reason="channel_ws_startup_disabled")
    elif dingtalk_client is not None:
        dingtalk_ws_client = _start_dingtalk_ws(
            settings=settings,
            pool=pool,
            gateway_bot=gateway_bot,
            auth=auth,
            dingtalk_client=dingtalk_client,
            session_factory=session_factory,
            workspace=workspace,
            bot_limiter=bot_limiter,
        )
    else:
        logger.info("main.global_dingtalk_ws_skipped", reason="credentials_not_configured")
    app.state.global_dingtalk_ws_client = dingtalk_ws_client

    # Start per-project Feishu WebSocket connections
    project_ws_manager = ProjectWSManager(
        pool=pool,
        session_factory=session_factory,
        workspace=workspace,
        loop=asyncio.get_running_loop(),
    )
    if settings.hive_enable_channel_ws_startup:
        try:
            await project_ws_manager.start_all_configured(
                encryption_key=settings.dashboard_session_secret,
                global_app_id=settings.feishu_app_id,
            )
        except Exception as exc:
            logger.warning("main.project_ws_start_failed", error=str(exc))
    else:
        logger.info("main.project_ws_skipped", reason="channel_ws_startup_disabled")

    # Make manager available to the projects API for dynamic WS management
    app.state.project_ws_manager = project_ws_manager

    # Startup recovery: re-dispatch messages that were pending at last crash
    try:
        await _recover_interrupted_agent_runs(session_factory=session_factory)
    except Exception as exc:
        logger.warning("main.run_recovery_failed", error=str(exc))

    try:
        await _recover_pending_messages(
            session_factory=session_factory,
            pool=pool,
            workspace=workspace,
            im_adapters=im_adapters,
        )
    except Exception as exc:
        logger.warning("main.recovery_failed", error=str(exc))

    scheduler = HiveScheduler(
        pool=pool,
        session_factory=session_factory,
        workspace=workspace,
        pipeline_manager=pipeline_manager,
    )

    await pool.start_idle_cleanup()
    try:
        await scheduler.start()
        async with session_factory() as session:
            queen_ai = await resolve_queen_ai_settings(session)
        scheduler.register_queen_heartbeat(
            build_queen_config(
                llm=llm_config_from_effective_settings(queen_ai),
                profile_name=queen_ai.effective_profile,
                llm_source=queen_ai.effective_source,
            )
        )
    except Exception as exc:
        logger.warning("main.scheduler_start_failed", error=str(exc))

    logger.info("main.started", port=8080)

    yield  # --- application is running ---

    project_ws_manager.stop_all()
    stop_ws_client(getattr(app.state, "global_feishu_ws_client", None))
    stop_dingtalk_ws_client(getattr(app.state, "global_dingtalk_ws_client", None))
    await scheduler.stop()
    await pool.stop()
    await engine.dispose()
    logger.info("main.shutdown")


def _start_feishu_ws(
    *, settings, pool, gateway_bot, auth, feishu_client, session_factory, workspace, bot_limiter=None
) -> object | None:
    """Build event handlers and start the Feishu WebSocket client."""
    from hive.gateway.card_handlers import handle_change_approval
    from hive.gateway.feishu_ws import build_event_handler, start_ws_client
    from hive.gateway.router import route_message
    from hive.plugins.notification.card_actions import dispatch_plugin_card_action

    loop = asyncio.get_running_loop()

    async def on_message(msg) -> None:
        from hive.tracing import generate_trace_id, set_trace_id

        structlog.contextvars.clear_contextvars()
        set_trace_id(generate_trace_id())
        await route_message(
            msg=msg,
            pool=pool,
            gateway_bot=gateway_bot,
            auth=auth,
            feishu=feishu_client,
            session_factory=session_factory,
            workspace=workspace,
            rate_limiter=bot_limiter,
            app_id=settings.feishu_app_id,
        )

    async def on_card_action(action_value: dict, operator_id: str):
        action = action_value.get("action", "")
        logger.info(
            "card.callback",
            action=action,
            operator_id=operator_id,
            project_id=action_value.get("project_id"),
        )
        if action in ("approve_change", "reject_change"):
            await handle_change_approval(
                project_id=action_value.get("project_id", ""),
                change_id=action_value.get("change_id", ""),
                approved=(action == "approve_change"),
                operator_id=operator_id,
                pool=pool,
                session_factory=session_factory,
                workspace=workspace,
            )
        elif action:
            handled = await dispatch_plugin_card_action(
                action_value=action_value,
                session_factory=session_factory,
            )
            if not handled:
                logger.debug("card.callback.unknown_action", action=action)

    event_handler = build_event_handler(
        encrypt_key=settings.feishu_encrypt_key,
        verification_token=settings.feishu_verification_token,
        on_message=on_message,
        on_card_action=on_card_action,
        loop=loop,
    )

    return start_ws_client(
        app_id=settings.feishu_app_id,
        app_secret=settings.feishu_app_secret,
        handler=event_handler,
    )


def _start_dingtalk_ws(
    *, settings, pool, gateway_bot, auth, dingtalk_client, session_factory, workspace, bot_limiter=None
) -> object | None:
    """Build event handlers and start the DingTalk Stream client."""
    from hive.gateway.dingtalk_ws import build_event_handler, start_ws_client
    from hive.gateway.router import route_message

    loop = asyncio.get_running_loop()

    async def on_message(msg) -> None:
        from hive.tracing import generate_trace_id, set_trace_id

        structlog.contextvars.clear_contextvars()
        set_trace_id(generate_trace_id())
        await route_message(
            msg=msg,
            pool=pool,
            gateway_bot=gateway_bot,
            auth=auth,
            feishu=dingtalk_client,
            session_factory=session_factory,
            workspace=workspace,
            rate_limiter=bot_limiter,
        )

    event_handler = build_event_handler(
        adapter=dingtalk_client,
        on_message=on_message,
        loop=loop,
        require_mention=settings.dingtalk_require_mention,
    )

    return start_ws_client(
        client_id=settings.dingtalk_client_id,
        client_secret=settings.dingtalk_client_secret,
        handler=event_handler,
    )


def _mount_routes(app: FastAPI, **deps) -> None:
    """Register all route handlers on the existing FastAPI instance."""
    from hive.config import get_settings
    from hive.gateway.api import admin, capabilities, extensions, internal, projects
    from hive.gateway.api import auth as auth_api
    from hive.gateway.dev_task_relay import DevTaskRelayService, DevTaskTokenService
    from hive.gateway.middleware import make_get_current_user, make_get_db_session
    from hive.gateway.telegram import mount_telegram_webhook

    settings = get_settings()
    get_current_user_dep = make_get_current_user(
        settings.dashboard_session_secret,
        deps["session_factory"],
    )
    get_db_session_dep = make_get_db_session(deps["session_factory"])
    token_service = DevTaskTokenService(settings.gateway_internal_secret)
    relay_service = DevTaskRelayService(
        token_service=token_service,
        credential_proxy=app.state.credential_proxy,
        session_factory=deps["session_factory"],
        encryption_key=settings.dashboard_session_secret,
    )

    # Wire dependencies via FastAPI's dependency_overrides (correct approach)
    app.dependency_overrides[projects.get_current_user] = get_current_user_dep
    app.dependency_overrides[projects.get_db_session] = get_db_session_dep
    app.dependency_overrides[projects.get_pool] = lambda: deps["pool"]
    app.dependency_overrides[projects.get_workspace] = lambda: deps["workspace"]
    app.dependency_overrides[projects.get_encryption_key] = lambda: settings.dashboard_session_secret
    app.dependency_overrides[projects.get_project_ws_manager] = lambda: app.state.project_ws_manager
    app.dependency_overrides[projects.get_pipeline_manager] = lambda: deps.get("pipeline_manager")
    app.dependency_overrides[admin.get_current_user] = get_current_user_dep
    app.dependency_overrides[admin.get_db_session] = get_db_session_dep
    app.dependency_overrides[admin.get_pool] = lambda: deps["pool"]
    app.dependency_overrides[admin.get_dashboard_base_url] = lambda: settings.dashboard_base_url
    app.dependency_overrides[admin.get_encryption_key] = lambda: settings.dashboard_session_secret
    app.dependency_overrides[admin.get_credential_proxy] = lambda: app.state.credential_proxy
    app.dependency_overrides[capabilities.get_current_user] = get_current_user_dep
    app.dependency_overrides[capabilities.get_db_session] = get_db_session_dep
    app.dependency_overrides[capabilities.get_extension_marketplace_service] = lambda: deps[
        "extension_marketplace_service"
    ]
    app.dependency_overrides[extensions.get_current_user] = get_current_user_dep
    app.dependency_overrides[extensions.get_db_session] = get_db_session_dep
    app.dependency_overrides[extensions.get_workspace] = lambda: deps["workspace"]
    app.dependency_overrides[extensions.get_extension_marketplace_service] = lambda: deps[
        "extension_marketplace_service"
    ]
    app.dependency_overrides[auth_api.get_current_user] = get_current_user_dep
    app.dependency_overrides[auth_api.get_db_session] = get_db_session_dep
    app.dependency_overrides[auth_api.get_dashboard_secret] = lambda: settings.dashboard_session_secret
    app.dependency_overrides[internal.get_internal_secret] = lambda: settings.gateway_internal_secret
    app.dependency_overrides[internal.get_token_service] = lambda: token_service
    app.dependency_overrides[internal.get_relay_service] = lambda: relay_service

    # Include API routers
    app.include_router(projects.templates_router)
    app.include_router(projects.router)
    app.include_router(admin.router)
    app.include_router(capabilities.router)
    app.include_router(extensions.router)
    app.include_router(auth_api.router)
    app.include_router(internal.router)

    mount_telegram_webhook(
        app,
        pool=deps["pool"],
        gateway_bot=deps["gateway_bot"],
        auth=deps["auth"],
        telegram=deps.get("telegram_client"),
        session_factory=deps["session_factory"],
        workspace=deps["workspace"],
        rate_limiter=app.state.bot_limiter,
        secret_token=settings.telegram_webhook_secret,
    )

    @app.get("/healthz", response_model=PlatformHealth)
    async def health(request: Request) -> PlatformHealth:
        pool = request.app.state.pool
        engine = request.app.state.engine

        db_ok = True
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception:
            db_ok = False

        active_agents = await pool.list_agents()

        return PlatformHealth(
            status="ok" if db_ok else "degraded",
            db="healthy" if db_ok else "unreachable",
            agents=AgentPoolHealth(active=len(active_agents)),
        )


# Module-level app — uvicorn imports this directly
app = FastAPI(title="Hive Gateway", version="0.1.0", lifespan=_lifespan, redirect_slashes=False)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Middleware stack (innermost added first, outermost added last).
# ApiRateLimitMiddleware reads limiter + secret from app.state (set in lifespan).
app.add_middleware(ApiRateLimitMiddleware)
# TraceMiddleware must be outermost so trace_id is set before everything else.
app.add_middleware(TraceMiddleware)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("hive.main:app", host="0.0.0.0", port=8080, reload=True)
