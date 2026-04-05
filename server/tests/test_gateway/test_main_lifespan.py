"""Tests for hive.main lifespan startup behavior."""

from __future__ import annotations

import warnings
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

warnings.filterwarnings(
    "ignore",
    message=r".*websockets\.InvalidStatusCode is deprecated.*",
    category=DeprecationWarning,
)

try:
    from hive.main import _lifespan

    _HAS_LARK = True
except ImportError:
    _HAS_LARK = False
    _lifespan = None  # type: ignore[assignment]

_requires_lark = pytest.mark.skipif(not _HAS_LARK, reason="lark_oapi not installed")


class _DummyBeginContext:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def run_sync(self, fn):
        return fn(MagicMock())


@_requires_lark
@pytest.mark.asyncio
async def test_lifespan_runs_pending_migrations_via_to_thread(tmp_path: Path) -> None:
    settings = MagicMock()
    settings.database_url = "postgresql+asyncpg://hive:hive@localhost:5432/hive"
    settings.hive_admin_username = "admin"
    settings.hive_admin_password = "admin"
    settings.hive_admin_feishu_user_id = ""
    settings.hive_workspace = tmp_path
    settings.feishu_app_id = "cli_xxx"
    settings.feishu_app_secret = "secret"
    settings.rate_limit_bot_per_user = 5
    settings.rate_limit_bot_per_group = 20
    settings.rate_limit_api_per_user = 60
    settings.dashboard_session_secret = "secret"
    settings.hive_workspace = tmp_path

    engine = MagicMock()
    engine.begin.return_value = _DummyBeginContext()
    engine.dispose = AsyncMock()
    session_context = AsyncMock()
    session_context.__aenter__ = AsyncMock(return_value=session_context)
    session_context.__aexit__ = AsyncMock(return_value=None)
    session_factory = MagicMock(return_value=session_context)
    pool = MagicMock()
    pool.start_idle_cleanup = AsyncMock()
    pool.stop = AsyncMock()
    project_ws_manager = MagicMock()
    project_ws_manager.start_all_configured = AsyncMock()
    project_ws_manager.stop_all = MagicMock()
    scheduler = MagicMock()
    scheduler.start = AsyncMock()
    scheduler.stop = AsyncMock()
    scheduler.register_queen_heartbeat = MagicMock()
    forager_manager = MagicMock()
    app = MagicMock()
    app.state = MagicMock()

    with ExitStack() as stack:
        stack.enter_context(patch("hive.main.get_settings", return_value=settings))
        mock_to_thread = stack.enter_context(
            patch("hive.main.asyncio.to_thread", new=AsyncMock())
        )
        stack.enter_context(patch("hive.main.create_async_engine", return_value=engine))
        stack.enter_context(patch("hive.main.async_sessionmaker", return_value=session_factory))
        stack.enter_context(patch("hive.main._bootstrap_admin", new=AsyncMock()))
        stack.enter_context(patch("hive.main.CredentialProxy", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.LocalAgentPool", return_value=pool))
        stack.enter_context(
            patch("hive.main.FeishuIMAdapter.from_credentials", return_value=MagicMock())
        )
        stack.enter_context(patch("hive.main.AuthChecker", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.GatewayBot", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._mount_routes"))
        stack.enter_context(patch("hive.main.GatewayRateLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.SlidingWindowLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.ProjectWSManager", return_value=project_ws_manager))
        stack.enter_context(patch("hive.main.HiveScheduler", return_value=scheduler))
        stack.enter_context(patch("hive.main.ForagerManager", return_value=forager_manager))
        stack.enter_context(patch("hive.main._recover_pending_messages", new=AsyncMock()))
        stack.enter_context(
            patch("hive.main.queries.list_active_projects", new=AsyncMock(return_value=[]))
        )
        stack.enter_context(patch("hive.main.build_queen_config", return_value=MagicMock()))
        async with _lifespan(app):
            pass

    mock_to_thread.assert_awaited_once()
    fn_arg, db_url_arg = mock_to_thread.await_args.args
    assert fn_arg.__name__ == "run_pending_migrations"
    assert db_url_arg == settings.database_url
