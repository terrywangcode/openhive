"""Hive platform entry point.

Starts the FastAPI Gateway with uvicorn, wires together all runtime dependencies,
and bootstraps the initial admin user if configured.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
import uvicorn
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from hive.config import HiveSettings, get_settings
from hive.db.models import Base, PlatformAuthorizedUser
from hive.gateway.app import create_app
from hive.gateway.auth import AuthChecker
from hive.gateway.bot import GatewayBot
from hive.gateway.credential_proxy import CredentialProxy
from hive.gateway.feishu import FeishuClient, FeishuWebhook
from hive.pool.local import LocalAgentPool

logger = structlog.get_logger("hive.main")


def configure_logging() -> None:
    import logging

    import structlog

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


async def _bootstrap_admin(session_factory, settings: HiveSettings) -> None:
    """Create the initial admin user on first boot if HIVE_ADMIN_FEISHU_USER_ID is set."""
    admin_id = settings.hive_admin_feishu_user_id
    if not admin_id:
        return

    async with session_factory() as session:
        from sqlalchemy import select

        stmt = select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.feishu_user_id == admin_id
        )
        result = await session.execute(stmt)
        if result.scalars().first():
            return  # already exists

        admin = PlatformAuthorizedUser(
            feishu_user_id=admin_id,
            role="admin",
        )
        session.add(admin)
        await session.commit()
        logger.info("main.admin_bootstrapped", user_id=admin_id)


async def run() -> None:
    configure_logging()
    settings = get_settings()

    # Database
    engine = create_async_engine(settings.database_url, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    await _bootstrap_admin(session_factory, settings)

    workspace = settings.hive_workspace / "projects" if str(settings.hive_workspace) != "projects" else Path("projects")

    # Core dependencies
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

    app = create_app(
        pool=pool,
        gateway_bot=gateway_bot,
        auth=auth,
        feishu_webhook=feishu_webhook,
        feishu_client=feishu_client,
        session_factory=session_factory,
        workspace=workspace,
    )

    # Start idle cleanup background task
    await pool.start_idle_cleanup()

    config = uvicorn.Config(app, host="0.0.0.0", port=8080, log_level="info")
    server = uvicorn.Server(config)
    logger.info("main.starting", port=8080)

    try:
        await server.serve()
    finally:
        await pool.stop()
        await engine.dispose()
        logger.info("main.shutdown")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
