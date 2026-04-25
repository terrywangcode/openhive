"""Tests for hive.main lifespan startup behavior."""

from __future__ import annotations

import warnings
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.exc import ProgrammingError

from hive.errors import StartupError

warnings.filterwarnings(
    "ignore",
    message=r".*websockets\.InvalidStatusCode is deprecated.*",
    category=DeprecationWarning,
)

try:
    from hive.main import _lifespan, _read_current_migration_heads

    _HAS_LARK = True
except ImportError:
    _HAS_LARK = False
    _lifespan = None  # type: ignore[assignment]
    _read_current_migration_heads = None  # type: ignore[assignment]

_requires_lark = pytest.mark.skipif(not _HAS_LARK, reason="lark_oapi not installed")


class _DummyBeginContext:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def run_sync(self, fn):
        return fn(MagicMock())


class _DummyConnectContext:
    def __init__(self, connection):
        self._connection = connection

    async def __aenter__(self):
        return self._connection

    async def __aexit__(self, exc_type, exc, tb):
        return None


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
    settings.dingtalk_client_id = ""
    settings.dingtalk_client_secret = ""
    settings.dingtalk_webhook_cache_ttl_seconds = 900
    settings.dingtalk_require_mention = False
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
    pipeline_manager = MagicMock()
    app = MagicMock()
    app.state = MagicMock()

    with ExitStack() as stack:
        stack.enter_context(patch("hive.main.get_settings", return_value=settings))
        mock_to_thread = stack.enter_context(patch("hive.main.asyncio.to_thread", new=AsyncMock()))
        stack.enter_context(patch("hive.main.create_async_engine", return_value=engine))
        stack.enter_context(patch("hive.main.async_sessionmaker", return_value=session_factory))
        stack.enter_context(patch("hive.main._bootstrap_admin", new=AsyncMock()))
        stack.enter_context(patch("hive.main.CredentialProxy", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.LocalAgentPool", return_value=pool))
        stack.enter_context(patch("hive.main.FeishuIMAdapter.from_credentials", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.DingTalkIMAdapter.from_credentials", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.AuthChecker", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.GatewayBot", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._mount_routes"))
        stack.enter_context(patch("hive.main.GatewayRateLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.SlidingWindowLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.ProjectWSManager", return_value=project_ws_manager))
        stack.enter_context(patch("hive.main.HiveScheduler", return_value=scheduler))
        stack.enter_context(patch("hive.main.PipelineManager", return_value=pipeline_manager))
        stack.enter_context(patch("hive.main._recover_pending_messages", new=AsyncMock()))
        stack.enter_context(patch("hive.main.queries.list_active_projects", new=AsyncMock(return_value=[])))
        stack.enter_context(patch("hive.main.build_queen_config", return_value=MagicMock()))
        async with _lifespan(app):
            pass

    mock_to_thread.assert_awaited_once()
    fn_arg, db_url_arg = mock_to_thread.await_args.args
    assert fn_arg.__name__ == "run_pending_migrations"
    assert db_url_arg == settings.database_url
    assert app.state.pool_backend == "local"
    assert app.state.container_runtime_backend is None


@_requires_lark
@pytest.mark.asyncio
async def test_lifespan_does_not_double_register_keeper_heartbeats(tmp_path: Path) -> None:
    settings = MagicMock()
    settings.database_url = "postgresql+asyncpg://hive:hive@localhost:5432/hive"
    settings.hive_admin_username = "admin"
    settings.hive_admin_password = "admin"
    settings.hive_admin_feishu_user_id = ""
    settings.hive_workspace = tmp_path
    settings.feishu_app_id = "cli_xxx"
    settings.feishu_app_secret = "secret"
    settings.dingtalk_client_id = ""
    settings.dingtalk_client_secret = ""
    settings.dingtalk_webhook_cache_ttl_seconds = 900
    settings.dingtalk_require_mention = False
    settings.rate_limit_bot_per_user = 5
    settings.rate_limit_bot_per_group = 20
    settings.rate_limit_api_per_user = 60
    settings.dashboard_session_secret = "secret"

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
    scheduler.register_keeper_heartbeat = MagicMock()
    app = MagicMock()
    app.state = MagicMock()

    project_row = MagicMock()
    project_row.id = "proj_1"

    with ExitStack() as stack:
        stack.enter_context(patch("hive.main.get_settings", return_value=settings))
        stack.enter_context(patch("hive.main.asyncio.to_thread", new=AsyncMock()))
        stack.enter_context(patch("hive.main.create_async_engine", return_value=engine))
        stack.enter_context(patch("hive.main.async_sessionmaker", return_value=session_factory))
        stack.enter_context(patch("hive.main._bootstrap_admin", new=AsyncMock()))
        stack.enter_context(patch("hive.main.CredentialProxy", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.LocalAgentPool", return_value=pool))
        stack.enter_context(patch("hive.main.FeishuIMAdapter.from_credentials", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.DingTalkIMAdapter.from_credentials", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.AuthChecker", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.GatewayBot", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._mount_routes"))
        stack.enter_context(patch("hive.main.GatewayRateLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.SlidingWindowLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.ProjectWSManager", return_value=project_ws_manager))
        stack.enter_context(patch("hive.main.HiveScheduler", return_value=scheduler))
        stack.enter_context(patch("hive.main.PipelineManager", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._recover_pending_messages", new=AsyncMock()))
        stack.enter_context(
            patch(
                "hive.main.queries.list_active_projects",
                new=AsyncMock(return_value=[project_row]),
            )
        )
        stack.enter_context(patch("hive.main.build_queen_config", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.build_keeper_config", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.load_project_config", return_value={}))
        async with _lifespan(app):
            pass

    scheduler.start.assert_awaited_once()
    scheduler.register_queen_heartbeat.assert_called_once()
    scheduler.register_keeper_heartbeat.assert_not_called()


@_requires_lark
@pytest.mark.asyncio
async def test_lifespan_stops_global_feishu_ws_client_on_shutdown(tmp_path: Path) -> None:
    settings = MagicMock()
    settings.database_url = "postgresql+asyncpg://hive:hive@localhost:5432/hive"
    settings.hive_admin_username = "admin"
    settings.hive_admin_password = "admin"
    settings.hive_admin_feishu_user_id = ""
    settings.hive_workspace = tmp_path
    settings.feishu_app_id = "cli_xxx"
    settings.feishu_app_secret = "secret"
    settings.dingtalk_client_id = ""
    settings.dingtalk_client_secret = ""
    settings.dingtalk_webhook_cache_ttl_seconds = 900
    settings.dingtalk_require_mention = False
    settings.rate_limit_bot_per_user = 5
    settings.rate_limit_bot_per_group = 20
    settings.rate_limit_api_per_user = 60
    settings.dashboard_session_secret = "secret"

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
    app = MagicMock()
    app.state = MagicMock()
    ws_client = MagicMock()

    with ExitStack() as stack:
        stack.enter_context(patch("hive.main.get_settings", return_value=settings))
        stack.enter_context(patch("hive.main.asyncio.to_thread", new=AsyncMock()))
        stack.enter_context(patch("hive.main.create_async_engine", return_value=engine))
        stack.enter_context(patch("hive.main.async_sessionmaker", return_value=session_factory))
        stack.enter_context(patch("hive.main._bootstrap_admin", new=AsyncMock()))
        stack.enter_context(patch("hive.main.CredentialProxy", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.LocalAgentPool", return_value=pool))
        stack.enter_context(patch("hive.main.FeishuIMAdapter.from_credentials", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.DingTalkIMAdapter.from_credentials", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.AuthChecker", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.GatewayBot", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._mount_routes"))
        stack.enter_context(patch("hive.main.GatewayRateLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.SlidingWindowLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.ProjectWSManager", return_value=project_ws_manager))
        stack.enter_context(patch("hive.main.HiveScheduler", return_value=scheduler))
        stack.enter_context(patch("hive.main.PipelineManager", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._recover_pending_messages", new=AsyncMock()))
        stack.enter_context(patch("hive.main.queries.list_active_projects", new=AsyncMock(return_value=[])))
        stack.enter_context(patch("hive.main.build_queen_config", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._start_feishu_ws", return_value=ws_client))
        mock_stop_ws_client = stack.enter_context(patch("hive.main.stop_ws_client"))
        mock_stop_dingtalk_ws_client = stack.enter_context(patch("hive.main.stop_dingtalk_ws_client"))
        async with _lifespan(app):
            pass

    mock_stop_ws_client.assert_called_once_with(ws_client)
    mock_stop_dingtalk_ws_client.assert_called_once_with(None)


@_requires_lark
@pytest.mark.asyncio
async def test_lifespan_starts_and_stops_dingtalk_stream_when_configured(tmp_path: Path) -> None:
    settings = MagicMock()
    settings.database_url = "postgresql+asyncpg://hive:hive@localhost:5432/hive"
    settings.hive_admin_username = "admin"
    settings.hive_admin_password = "admin"
    settings.hive_admin_feishu_user_id = ""
    settings.hive_workspace = tmp_path
    settings.feishu_app_id = "cli_xxx"
    settings.feishu_app_secret = "secret"
    settings.dingtalk_client_id = "ding_app_123"
    settings.dingtalk_client_secret = "ding_secret"
    settings.dingtalk_webhook_cache_ttl_seconds = 900
    settings.dingtalk_require_mention = True
    settings.rate_limit_bot_per_user = 5
    settings.rate_limit_bot_per_group = 20
    settings.rate_limit_api_per_user = 60
    settings.dashboard_session_secret = "secret"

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
    app = MagicMock()
    app.state = MagicMock()
    dingtalk_ws_client = MagicMock()
    dingtalk_adapter = MagicMock()

    with ExitStack() as stack:
        stack.enter_context(patch("hive.main.get_settings", return_value=settings))
        stack.enter_context(patch("hive.main.asyncio.to_thread", new=AsyncMock()))
        stack.enter_context(patch("hive.main.create_async_engine", return_value=engine))
        stack.enter_context(patch("hive.main.async_sessionmaker", return_value=session_factory))
        stack.enter_context(patch("hive.main._bootstrap_admin", new=AsyncMock()))
        stack.enter_context(patch("hive.main.CredentialProxy", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.LocalAgentPool", return_value=pool))
        stack.enter_context(patch("hive.main.FeishuIMAdapter.from_credentials", return_value=MagicMock()))
        mock_dingtalk_from_credentials = stack.enter_context(
            patch("hive.main.DingTalkIMAdapter.from_credentials", return_value=dingtalk_adapter)
        )
        stack.enter_context(patch("hive.main.AuthChecker", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.GatewayBot", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._mount_routes"))
        stack.enter_context(patch("hive.main.GatewayRateLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.SlidingWindowLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.ProjectWSManager", return_value=project_ws_manager))
        stack.enter_context(patch("hive.main.HiveScheduler", return_value=scheduler))
        stack.enter_context(patch("hive.main.PipelineManager", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._recover_pending_messages", new=AsyncMock()))
        stack.enter_context(patch("hive.main.queries.list_active_projects", new=AsyncMock(return_value=[])))
        stack.enter_context(patch("hive.main.build_queen_config", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._start_feishu_ws", return_value=None))
        mock_start_dingtalk_ws = stack.enter_context(
            patch("hive.main._start_dingtalk_ws", return_value=dingtalk_ws_client)
        )
        mock_stop_dingtalk_ws_client = stack.enter_context(patch("hive.main.stop_dingtalk_ws_client"))
        async with _lifespan(app):
            pass

    mock_dingtalk_from_credentials.assert_called_once()
    mock_start_dingtalk_ws.assert_called_once()
    mock_stop_dingtalk_ws_client.assert_called_once_with(dingtalk_ws_client)


@_requires_lark
@pytest.mark.asyncio
async def test_lifespan_skips_channel_ws_startup_when_disabled(tmp_path: Path) -> None:
    settings = MagicMock()
    settings.database_url = "postgresql+asyncpg://hive:hive@localhost:5432/hive"
    settings.hive_admin_username = "admin"
    settings.hive_admin_password = "admin"
    settings.hive_admin_feishu_user_id = ""
    settings.hive_workspace = tmp_path
    settings.feishu_app_id = "cli_xxx"
    settings.feishu_app_secret = "secret"
    settings.dingtalk_client_id = "ding_app_123"
    settings.dingtalk_client_secret = "ding_secret"
    settings.dingtalk_webhook_cache_ttl_seconds = 900
    settings.dingtalk_require_mention = True
    settings.rate_limit_bot_per_user = 5
    settings.rate_limit_bot_per_group = 20
    settings.rate_limit_api_per_user = 60
    settings.dashboard_session_secret = "secret"
    settings.hive_enable_channel_ws_startup = False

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
    app = MagicMock()
    app.state = MagicMock()

    with ExitStack() as stack:
        stack.enter_context(patch("hive.main.get_settings", return_value=settings))
        stack.enter_context(patch("hive.main.asyncio.to_thread", new=AsyncMock()))
        stack.enter_context(patch("hive.main.create_async_engine", return_value=engine))
        stack.enter_context(patch("hive.main.async_sessionmaker", return_value=session_factory))
        stack.enter_context(patch("hive.main._bootstrap_admin", new=AsyncMock()))
        stack.enter_context(patch("hive.main.CredentialProxy", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.LocalAgentPool", return_value=pool))
        stack.enter_context(patch("hive.main.FeishuIMAdapter.from_credentials", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.DingTalkIMAdapter.from_credentials", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.AuthChecker", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.GatewayBot", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._mount_routes"))
        stack.enter_context(patch("hive.main.GatewayRateLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.SlidingWindowLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.ProjectWSManager", return_value=project_ws_manager))
        stack.enter_context(patch("hive.main.HiveScheduler", return_value=scheduler))
        stack.enter_context(patch("hive.main.PipelineManager", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._recover_pending_messages", new=AsyncMock()))
        stack.enter_context(patch("hive.main.queries.list_active_projects", new=AsyncMock(return_value=[])))
        stack.enter_context(patch("hive.main.build_queen_config", return_value=MagicMock()))
        mock_start_feishu_ws = stack.enter_context(patch("hive.main._start_feishu_ws"))
        mock_start_dingtalk_ws = stack.enter_context(patch("hive.main._start_dingtalk_ws"))
        mock_stop_ws_client = stack.enter_context(patch("hive.main.stop_ws_client"))
        mock_stop_dingtalk_ws_client = stack.enter_context(patch("hive.main.stop_dingtalk_ws_client"))
        async with _lifespan(app):
            pass

    mock_start_feishu_ws.assert_not_called()
    mock_start_dingtalk_ws.assert_not_called()
    project_ws_manager.start_all_configured.assert_not_called()
    mock_stop_ws_client.assert_called_once_with(None)
    mock_stop_dingtalk_ws_client.assert_called_once_with(None)


@_requires_lark
@pytest.mark.asyncio
async def test_lifespan_strict_startup_rejects_default_runtime_secrets(tmp_path: Path) -> None:
    settings = MagicMock()
    settings.database_url = "postgresql+asyncpg://hive:hive@localhost:5432/hive"
    settings.dashboard_session_secret = "change-me-in-production"
    settings.gateway_internal_secret = "dev-task-internal-secret"
    settings.hive_strict_startup = True
    settings.hive_workspace = tmp_path

    app = MagicMock()
    app.state = MagicMock()

    with patch("hive.main.get_settings", return_value=settings):
        with pytest.raises(StartupError, match="DASHBOARD_SESSION_SECRET, HIVE_INTERNAL_SECRET"):
            async with _lifespan(app):
                pass


@_requires_lark
@pytest.mark.asyncio
async def test_lifespan_strict_startup_fails_fast_when_db_init_fails(tmp_path: Path) -> None:
    settings = MagicMock()
    settings.database_url = "postgresql+asyncpg://hive:hive@localhost:5432/hive"
    settings.hive_admin_username = "admin"
    settings.hive_admin_password = "admin"
    settings.hive_admin_feishu_user_id = ""
    settings.hive_workspace = tmp_path
    settings.feishu_app_id = "cli_xxx"
    settings.feishu_app_secret = "secret"
    settings.dingtalk_client_id = ""
    settings.dingtalk_client_secret = ""
    settings.dingtalk_webhook_cache_ttl_seconds = 900
    settings.dingtalk_require_mention = False
    settings.rate_limit_bot_per_user = 5
    settings.rate_limit_bot_per_group = 20
    settings.rate_limit_api_per_user = 60
    settings.dashboard_session_secret = "runtime-secret"
    settings.gateway_internal_secret = "internal-secret"
    settings.hive_strict_startup = True

    engine = MagicMock()
    engine.dispose = AsyncMock()
    app = MagicMock()
    app.state = MagicMock()

    with ExitStack() as stack:
        stack.enter_context(patch("hive.main.get_settings", return_value=settings))
        stack.enter_context(patch("hive.main.asyncio.to_thread", new=AsyncMock(side_effect=Exception("db down"))))
        stack.enter_context(patch("hive.main.create_async_engine", return_value=engine))
        with pytest.raises(StartupError, match="database initialization"):
            async with _lifespan(app):
                pass

    engine.dispose.assert_awaited_once()


@_requires_lark
@pytest.mark.asyncio
async def test_lifespan_check_mode_skips_mutating_migrations_when_db_is_current(tmp_path: Path) -> None:
    settings = MagicMock()
    settings.database_url = "postgresql+asyncpg://hive:hive@localhost:5432/hive"
    settings.hive_admin_username = "admin"
    settings.hive_admin_password = "admin"
    settings.hive_admin_feishu_user_id = ""
    settings.hive_workspace = tmp_path
    settings.feishu_app_id = "cli_xxx"
    settings.feishu_app_secret = "secret"
    settings.dingtalk_client_id = ""
    settings.dingtalk_client_secret = ""
    settings.dingtalk_webhook_cache_ttl_seconds = 900
    settings.dingtalk_require_mention = False
    settings.rate_limit_bot_per_user = 5
    settings.rate_limit_bot_per_group = 20
    settings.rate_limit_api_per_user = 60
    settings.dashboard_session_secret = "runtime-secret"
    settings.gateway_internal_secret = "internal-secret"
    settings.hive_strict_startup = True
    settings.hive_startup_migration_mode = "check"
    settings.hive_metadata_create_on_startup = False

    engine = MagicMock()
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
    app = MagicMock()
    app.state = MagicMock()

    with ExitStack() as stack:
        stack.enter_context(patch("hive.main.get_settings", return_value=settings))
        mock_to_thread = stack.enter_context(patch("hive.main.asyncio.to_thread", new=AsyncMock()))
        stack.enter_context(patch("hive.main.create_async_engine", return_value=engine))
        stack.enter_context(patch("hive.main.async_sessionmaker", return_value=session_factory))
        stack.enter_context(patch("hive.main.get_repo_migration_heads", return_value={"rev-head"}))
        stack.enter_context(patch("hive.main._read_current_migration_heads", new=AsyncMock(return_value={"rev-head"})))
        stack.enter_context(patch("hive.main._bootstrap_admin", new=AsyncMock()))
        stack.enter_context(patch("hive.main.CredentialProxy", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.LocalAgentPool", return_value=pool))
        stack.enter_context(patch("hive.main.FeishuIMAdapter.from_credentials", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.DingTalkIMAdapter.from_credentials", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.AuthChecker", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.GatewayBot", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._mount_routes"))
        stack.enter_context(patch("hive.main.GatewayRateLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.SlidingWindowLimiter", return_value=MagicMock()))
        stack.enter_context(patch("hive.main.ProjectWSManager", return_value=project_ws_manager))
        stack.enter_context(patch("hive.main.HiveScheduler", return_value=scheduler))
        stack.enter_context(patch("hive.main.PipelineManager", return_value=MagicMock()))
        stack.enter_context(patch("hive.main._recover_pending_messages", new=AsyncMock()))
        stack.enter_context(patch("hive.main.queries.list_active_projects", new=AsyncMock(return_value=[])))
        stack.enter_context(patch("hive.main.build_queen_config", return_value=MagicMock()))
        async with _lifespan(app):
            pass

    mock_to_thread.assert_not_awaited()
    assert not engine.begin.called


@_requires_lark
@pytest.mark.asyncio
async def test_lifespan_check_mode_fails_when_migration_job_has_not_run(tmp_path: Path) -> None:
    settings = MagicMock()
    settings.database_url = "postgresql+asyncpg://hive:hive@localhost:5432/hive"
    settings.dashboard_session_secret = "runtime-secret"
    settings.gateway_internal_secret = "internal-secret"
    settings.hive_strict_startup = True
    settings.hive_startup_migration_mode = "check"
    settings.hive_metadata_create_on_startup = False
    settings.hive_workspace = tmp_path

    engine = MagicMock()
    engine.dispose = AsyncMock()
    app = MagicMock()
    app.state = MagicMock()

    with ExitStack() as stack:
        stack.enter_context(patch("hive.main.get_settings", return_value=settings))
        stack.enter_context(patch("hive.main.create_async_engine", return_value=engine))
        stack.enter_context(patch("hive.main.get_repo_migration_heads", return_value={"rev-head"}))
        stack.enter_context(patch("hive.main._read_current_migration_heads", new=AsyncMock(return_value=set())))
        with pytest.raises(StartupError, match="Run the Kubernetes migration job"):
            async with _lifespan(app):
                pass

    engine.dispose.assert_awaited_once()


@_requires_lark
@pytest.mark.asyncio
async def test_read_current_migration_heads_returns_empty_set_when_alembic_table_is_missing() -> None:
    connection = MagicMock()
    connection.execute = AsyncMock(
        side_effect=ProgrammingError(
            "SELECT version_num FROM alembic_version",
            {},
            Exception('relation "alembic_version" does not exist'),
        )
    )
    engine = MagicMock()
    engine.connect.return_value = _DummyConnectContext(connection)

    heads = await _read_current_migration_heads(engine)

    assert heads == set()


@_requires_lark
@pytest.mark.asyncio
async def test_read_current_migration_heads_surfaces_connectivity_failures() -> None:
    connection = MagicMock()
    connection.execute = AsyncMock(side_effect=OSError("connect refused"))
    engine = MagicMock()
    engine.connect.return_value = _DummyConnectContext(connection)

    with pytest.raises(OSError, match="connect refused"):
        await _read_current_migration_heads(engine)
