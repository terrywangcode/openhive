"""FastAPI application factory — Dashboard API + health check.

Feishu events arrive via WebSocket long connection (see feishu_ws.py).
Dashboard API endpoints are mounted under /api/.
"""

from __future__ import annotations

from pathlib import Path

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
        feishu_client: FeishuClient instance (sender).
        session_factory: Async SQLAlchemy session factory.
        workspace: Path to the ``projects/`` directory.

    Returns:
        A configured FastAPI application ready for uvicorn.
    """
    from hive.config import get_settings
    from hive.gateway.api import admin as admin_api
    from hive.gateway.api import auth as auth_api
    from hive.gateway.api import projects as projects_api
    from hive.gateway.middleware import make_get_current_user, make_get_db_session

    settings = get_settings()
    app = FastAPI(title="Hive Gateway", version="0.1.0")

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
    app.dependency_overrides[admin_api.get_current_user] = get_current_user
    app.dependency_overrides[admin_api.get_db_session] = get_db_session
    app.dependency_overrides[auth_api.get_current_user] = get_current_user
    app.dependency_overrides[auth_api.get_db_session] = get_db_session

    # Register Dashboard API routers
    app.include_router(projects_api.router)
    app.include_router(admin_api.router)
    app.include_router(auth_api.router)

    # --- Core endpoints ---

    @app.get("/healthz")
    async def health() -> dict:
        return {"status": "ok"}

    return app
