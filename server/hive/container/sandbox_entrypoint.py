"""HTTP entrypoint for sandbox containers."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from hive.config import get_settings
from hive.container.sandbox_api import create_app

settings = get_settings()
engine = create_async_engine(settings.database_url, echo=False)
session_factory = async_sessionmaker(engine, expire_on_commit=False)

app = create_app(
    session_factory=session_factory,
    sandbox_coding_backend=settings.hive_sandbox_coding_backend,
)
