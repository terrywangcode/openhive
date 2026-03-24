"""Hive platform entry point.

Exposes ``app`` at module level so uvicorn can import it directly:
    uvicorn hive.main:app --reload

All runtime dependencies are wired up in the FastAPI lifespan context manager,
which runs once at startup and tears down gracefully on shutdown.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Add repo root to sys.path so packages.shared is importable.
# main.py lives at server/hive/main.py → repo root is three levels up.
_REPO_ROOT = str(Path(__file__).resolve().parent.parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from hive.config import get_settings
from hive.db.models import Base, PlatformAuthorizedUser
from hive.forager.manager import ForagerManager
from hive.gateway.auth import AuthChecker
from hive.gateway.bot import GatewayBot
from hive.gateway.credential_proxy import CredentialProxy
from hive.gateway.feishu import FeishuClient, FeishuWebhook
from hive.gateway.scheduler import HiveScheduler
from hive.pool.local import LocalAgentPool

logger = structlog.get_logger("hive.main")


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


async def _bootstrap_admin(session_factory, admin_feishu_id: str) -> None:
    """Create the initial admin user on first boot if configured."""
    if not admin_feishu_id:
        return
    async with session_factory() as session:
        from sqlalchemy import select
        result = await session.execute(
            select(PlatformAuthorizedUser).where(
                PlatformAuthorizedUser.feishu_user_id == admin_feishu_id
            )
        )
        if result.scalars().first():
            return
        session.add(PlatformAuthorizedUser(feishu_user_id=admin_feishu_id, role="admin"))
        await session.commit()
        logger.info("main.admin_bootstrapped", user_id=admin_feishu_id)


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """FastAPI lifespan: runs startup logic, yields, then runs shutdown logic."""
    _configure_logging()
    settings = get_settings()

    # Database — create tables if missing (migrations handle schema changes)
    engine = create_async_engine(settings.database_url, echo=False)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        session_factory = async_sessionmaker(
            engine, class_=AsyncSession, expire_on_commit=False
        )
        await _bootstrap_admin(session_factory, settings.hive_admin_feishu_user_id)
        logger.info("main.db_ready")
    except Exception as exc:
        logger.warning("main.db_unavailable", error=str(exc))
        # Provide a stub factory that raises clearly on use
        from contextlib import asynccontextmanager as _acm

        @_acm
        async def session_factory():
            raise RuntimeError(
                "Database is unavailable. Start PostgreSQL and restart the server."
            )
            yield  # unreachable, satisfies async generator protocol

    # Resolve workspace path
    ws = settings.hive_workspace
    workspace = ws / "projects" if ws != Path("projects") else Path("projects")

    # Wire dependencies
    credential_proxy = CredentialProxy()
    pool = LocalAgentPool(credential_proxy=credential_proxy)
    feishu_webhook = FeishuWebhook(
        verification_token=settings.feishu_verification_token,
        app_id=settings.feishu_app_id,
        app_secret=settings.feishu_app_secret,
    )
    feishu_client = FeishuClient(
        app_id=settings.feishu_app_id,
        app_secret=settings.feishu_app_secret,
    )
    auth = AuthChecker(session_factory)
    gateway_bot = GatewayBot(
        pool=pool,
        auth=auth,
        feishu=feishu_client,
        session_factory=session_factory,
        workspace=workspace,
    )

    # Attach routes to the already-created app instance
    _mount_routes(
        app,
        pool=pool,
        gateway_bot=gateway_bot,
        auth=auth,
        feishu_webhook=feishu_webhook,
        feishu_client=feishu_client,
        session_factory=session_factory,
        workspace=workspace,
    )

    forager_manager = ForagerManager(workspace=workspace)
    scheduler = HiveScheduler(
        pool=pool,
        session_factory=session_factory,
        workspace=workspace,
        forager_manager=forager_manager,
    )

    await pool.start_idle_cleanup()
    try:
        await scheduler.start()
    except Exception as exc:
        logger.warning("main.scheduler_start_failed", error=str(exc))

    logger.info("main.started", port=8080)

    yield  # --- application is running ---

    await scheduler.stop()
    await pool.stop()
    await engine.dispose()
    logger.info("main.shutdown")


def _mount_routes(app: FastAPI, **deps) -> None:
    """Register all route handlers on the existing FastAPI instance."""
    import json

    from hive.errors import AuthorizationError

    pool = deps["pool"]
    gateway_bot = deps["gateway_bot"]
    auth = deps["auth"]
    feishu_webhook = deps["feishu_webhook"]
    feishu_client = deps["feishu_client"]
    session_factory = deps["session_factory"]
    workspace = deps["workspace"]

    from fastapi import Header, HTTPException, Request, Response

    from hive.config import get_settings
    from hive.gateway.api import admin, projects
    from hive.gateway.api import auth as auth_api
    from hive.gateway.middleware import make_get_current_user, make_get_db_session
    from hive.gateway.router import route_message

    settings = get_settings()
    get_current_user_dep = make_get_current_user(settings.dashboard_session_secret)
    get_db_session_dep = make_get_db_session(session_factory)

    # Wire dependencies via FastAPI's dependency_overrides (correct approach)
    app.dependency_overrides[projects.get_current_user] = get_current_user_dep
    app.dependency_overrides[projects.get_db_session] = get_db_session_dep
    app.dependency_overrides[admin.get_current_user] = get_current_user_dep
    app.dependency_overrides[admin.get_db_session] = get_db_session_dep
    app.dependency_overrides[auth_api.get_current_user] = get_current_user_dep
    app.dependency_overrides[auth_api.get_db_session] = get_db_session_dep

    # Include API routers
    app.include_router(projects.router)
    app.include_router(admin.router)
    app.include_router(auth_api.router)

    @app.get("/healthz")
    async def health() -> dict:
        return {"status": "ok"}

    @app.post("/webhook/feishu")
    async def feishu_webhook_handler(
        request: Request,
        x_lark_signature: str = Header(default=""),
        x_lark_request_timestamp: str = Header(default=""),
        x_lark_request_nonce: str = Header(default=""),
    ) -> Response:
        body = await request.body()

        try:
            feishu_webhook.verify_signature(
                timestamp=x_lark_request_timestamp,
                nonce=x_lark_request_nonce,
                body=body,
                signature=x_lark_signature,
            )
        except AuthorizationError as exc:
            logger.warning("webhook.signature_failed", error=str(exc))
            raise HTTPException(status_code=401, detail="Invalid signature")

        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON") from exc

        challenge_resp = feishu_webhook.handle_challenge(payload)
        if challenge_resp is not None:
            return Response(
                content=json.dumps(challenge_resp),
                media_type="application/json",
            )

        msg = feishu_webhook.parse_message(payload)
        if msg is not None:
            asyncio.create_task(
                route_message(
                    msg=msg,
                    pool=pool,
                    gateway_bot=gateway_bot,
                    auth=auth,
                    feishu=feishu_client,
                    session_factory=session_factory,
                    workspace=workspace,
                )
            )

        return Response(content=json.dumps({"ok": True}), media_type="application/json")

    @app.post("/webhook/feishu/card")
    async def feishu_card_callback(request: Request) -> Response:
        """Handle Feishu interactive card button callbacks.

        Feishu POSTs here when a user clicks an action button on a card.
        Payload contains ``action.value`` (set in feishu_cards.py) and
        ``open_id`` of the user who clicked.
        """
        try:
            payload = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON") from exc

        action_value: dict = (
            payload.get("action", {}).get("value", {})
        )
        action = action_value.get("action", "")
        operator_id: str = payload.get("open_id", "")

        logger.info(
            "card.callback",
            action=action,
            operator_id=operator_id,
            project_id=action_value.get("project_id"),
        )

        # Dispatch card actions
        if action == "mark_feedback_handled":
            from hive.gateway.card_handlers import handle_mark_feedback
            asyncio.create_task(
                handle_mark_feedback(
                    project_id=action_value.get("project_id", ""),
                    feedback_ids=action_value.get("feedback_ids", []),
                    session_factory=session_factory,
                )
            )
        elif action in ("approve_change", "reject_change"):
            from hive.gateway.card_handlers import handle_change_approval
            asyncio.create_task(
                handle_change_approval(
                    project_id=action_value.get("project_id", ""),
                    change_id=action_value.get("change_id", ""),
                    approved=(action == "approve_change"),
                    operator_id=operator_id,
                    pool=pool,
                    session_factory=session_factory,
                    workspace=workspace,
                )
            )

        return Response(content=json.dumps({"challenge": payload.get("challenge", "")}), media_type="application/json")


# Module-level app — uvicorn imports this directly
app = FastAPI(title="Hive Gateway", version="0.1.0", lifespan=_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("hive.main:app", host="0.0.0.0", port=8080, reload=True)
