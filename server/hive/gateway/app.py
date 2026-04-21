"""FastAPI application factory — Dashboard API + health check.

Feishu events arrive via WebSocket long connection (see feishu_ws.py).
Dashboard API endpoints are mounted under /api/.
Card button callbacks arrive at POST /webhook/feishu/card.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

logger = structlog.get_logger("hive.gateway.app")


def create_app(
    pool,
    gateway_bot,
    auth,
    feishu_client,
    session_factory,
    workspace: Path | None = None,
) -> FastAPI:
    """Factory that wires together all Gateway dependencies into a FastAPI app.

    Args:
        pool: AgentPool instance (LocalAgentPool in MVP).
        gateway_bot: GatewayBot instance.
        auth: AuthChecker instance.
        feishu_client: IMAdapter-compatible sender implementation.
        session_factory: Async SQLAlchemy session factory.
        workspace: Path to the ``projects/`` directory.

    Returns:
        A configured FastAPI application ready for uvicorn.
    """
    from hive.config import get_settings
    from hive.gateway.api import admin as admin_api
    from hive.gateway.api import auth as auth_api
    from hive.gateway.api import internal as internal_api
    from hive.gateway.api import projects as projects_api
    from hive.gateway.dev_task_relay import DevTaskRelayService, DevTaskTokenService
    from hive.gateway.middleware import make_get_current_user, make_get_db_session

    settings = get_settings()
    app = FastAPI(title="Hive Gateway", version="0.1.0", redirect_slashes=False)
    credential_proxy = getattr(pool, "_credential_proxy", None) or getattr(pool, "credential_proxy", None)
    token_service = DevTaskTokenService(settings.gateway_internal_secret)
    relay_service = DevTaskRelayService(
        token_service=token_service,
        credential_proxy=credential_proxy,
        session_factory=session_factory,
        encryption_key=settings.dashboard_session_secret,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # --- Dashboard API dependency implementations ---
    get_current_user = make_get_current_user(settings.dashboard_session_secret)
    get_db_session = make_get_db_session(session_factory)

    # Override the placeholder dependencies in each API router module
    app.dependency_overrides[projects_api.get_current_user] = get_current_user
    app.dependency_overrides[projects_api.get_db_session] = get_db_session
    app.dependency_overrides[projects_api.get_encryption_key] = lambda: settings.dashboard_session_secret
    app.dependency_overrides[admin_api.get_current_user] = get_current_user
    app.dependency_overrides[admin_api.get_db_session] = get_db_session
    app.dependency_overrides[admin_api.get_encryption_key] = lambda: settings.dashboard_session_secret
    app.dependency_overrides[admin_api.get_credential_proxy] = lambda: credential_proxy
    app.dependency_overrides[auth_api.get_current_user] = get_current_user
    app.dependency_overrides[auth_api.get_db_session] = get_db_session
    app.dependency_overrides[internal_api.get_internal_secret] = lambda: settings.gateway_internal_secret
    app.dependency_overrides[internal_api.get_token_service] = lambda: token_service
    app.dependency_overrides[internal_api.get_relay_service] = lambda: relay_service

    # Register Dashboard API routers
    app.include_router(projects_api.router)
    app.include_router(admin_api.router)
    app.include_router(auth_api.router)
    app.include_router(internal_api.router)

    # --- Core endpoints ---

    @app.get("/healthz")
    async def health() -> dict:
        """Return platform health status.

        Fields:
          status: 'ok' always (service is responding)
          db:     'ok' | 'error' — result of a lightweight DB probe
          agents_active: number of agents currently in the pool
          version: app version string
        """
        # DB probe
        db_status = "ok"
        try:
            from sqlalchemy import text
            async with session_factory() as _session:
                await _session.execute(text("SELECT 1"))
        except Exception:
            db_status = "error"

        # Agent count
        try:
            agents_active = len(pool.active) if hasattr(pool, "active") else 0
        except Exception:
            agents_active = -1

        return {
            "status": "ok",
            "db": db_status,
            "agents_active": agents_active,
            "version": getattr(settings, "app_version", "0.1.0"),
        }

    # --- Feishu card callback ---

    from hive.gateway.card_handlers import handle_change_approval
    from hive.plugins.notification.sentiment_card_actions import dispatch_sentiment_card_action

    @app.post("/webhook/feishu/card")
    async def feishu_card_callback(request: Request) -> Response:
        """Dispatch interactive card button clicks to the appropriate handler.

        Feishu sends a POST with JSON payload containing action.value.action.
        We respond immediately with 200 and process the action asynchronously.
        """
        try:
            payload = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON") from exc

        action_value: dict = payload.get("action", {}).get("value", {})
        action: str = action_value.get("action", "")
        operator_id: str = payload.get("open_id", "")

        if action in ("approve_change", "reject_change"):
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
        elif action:
            async def _dispatch_plugin_action() -> None:
                handled = await dispatch_sentiment_card_action(
                    action_value=action_value,
                    session_factory=session_factory,
                )
                if not handled:
                    logger.debug("app.card_callback.unknown_action", action=action)

            asyncio.create_task(_dispatch_plugin_action())
        else:
            logger.debug("app.card_callback.unknown_action", action=action)

        # Respond with challenge echo (Feishu webhook verification) or empty JSON
        return Response(
            content=json.dumps({"challenge": payload.get("challenge", "")}),
            media_type="application/json",
        )

    return app
