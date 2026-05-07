"""Tests for HiveScheduler — prompt_file resolution and schedule loading."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.gateway.scheduler import HiveScheduler
from hive.tracing import get_trace_id


def _session_factory(projects=None):
    @asynccontextmanager
    async def factory():
        yield MagicMock()
    return factory


@pytest.mark.asyncio
async def test_resolve_prompt_from_inline_string(tmp_path):
    scheduler = HiveScheduler(
        pool=MagicMock(), session_factory=_session_factory(), workspace=tmp_path
    )
    config = {"prompt": "Check signal queue now."}
    result = scheduler._resolve_prompt("proj_a", config)
    assert result == "Check signal queue now."


@pytest.mark.asyncio
async def test_resolve_prompt_from_file(tmp_path):
    proj_dir = tmp_path / "proj_a"
    proj_dir.mkdir(parents=True)
    heartbeat = proj_dir / "HEARTBEAT.md"
    heartbeat.write_text("# Checklist\n- Check Pipeline status", encoding="utf-8")

    scheduler = HiveScheduler(
        pool=MagicMock(), session_factory=_session_factory(), workspace=tmp_path
    )
    config = {"prompt_file": "HEARTBEAT.md"}
    result = scheduler._resolve_prompt("proj_a", config)
    assert "Check Pipeline status" in result


@pytest.mark.asyncio
async def test_resolve_prompt_file_missing_falls_back_to_inline(tmp_path):
    scheduler = HiveScheduler(
        pool=MagicMock(), session_factory=_session_factory(), workspace=tmp_path
    )
    config = {"prompt_file": "MISSING.md", "prompt": "fallback prompt"}
    result = scheduler._resolve_prompt("proj_a", config)
    assert result == "fallback prompt"


@pytest.mark.asyncio
async def test_resolve_prompt_file_takes_priority_over_inline(tmp_path):
    proj_dir = tmp_path / "proj_a"
    proj_dir.mkdir()
    (proj_dir / "HEARTBEAT.md").write_text("file content", encoding="utf-8")

    scheduler = HiveScheduler(
        pool=MagicMock(), session_factory=_session_factory(), workspace=tmp_path
    )
    config = {"prompt_file": "HEARTBEAT.md", "prompt": "inline prompt (should be ignored)"}
    result = scheduler._resolve_prompt("proj_a", config)
    assert result == "file content"


@pytest.mark.asyncio
async def test_load_schedules_registers_jobs(tmp_path):
    # Write a project config with one schedule
    proj_dir = tmp_path / "test_proj"
    proj_dir.mkdir()
    import yaml
    config = {
        "project": {"id": "test_proj", "name": "Test", "status": "active"},
        "schedules": {
            "heartbeat": {"cron": "0 * * * *", "prompt_file": "HEARTBEAT.md"},
        },
    }
    (proj_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")
    (proj_dir / "HEARTBEAT.md").write_text("checklist", encoding="utf-8")

    project_mock = MagicMock()
    project_mock.id = "test_proj"

    @asynccontextmanager
    async def sf():
        yield MagicMock()

    scheduler = HiveScheduler(pool=MagicMock(), session_factory=sf, workspace=tmp_path)

    with patch("hive.gateway.scheduler.queries.list_active_projects", AsyncMock(return_value=[project_mock])):
        with patch.object(scheduler._scheduler, "add_job") as mock_add:
            await scheduler._load_schedules()

    mock_add.assert_called_once()
    call_kwargs = mock_add.call_args[1]
    assert call_kwargs["id"] == "test_proj:heartbeat"


@pytest.mark.asyncio
async def test_execute_task_runs_keeper(tmp_path):
    proj_dir = tmp_path / "proj_x"
    proj_dir.mkdir()
    import yaml
    config = {
        "project": {"id": "proj_x", "name": "X", "status": "active"},
        "keeper_identity": {"name": "K"},
        "schedules": {},
    }
    (proj_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")
    (proj_dir / "MEMORY.md").write_text("", encoding="utf-8")

    keeper_mock = MagicMock()
    keeper_mock.run = AsyncMock(return_value="ok")

    pool_mock = MagicMock()
    pool_mock.get_or_create = AsyncMock(return_value=keeper_mock)

    @asynccontextmanager
    async def sf():
        yield MagicMock()

    scheduler = HiveScheduler(pool=pool_mock, session_factory=sf, workspace=tmp_path)

    await scheduler._execute_task(
        "proj_x", "heartbeat", {"prompt": "run checks"}
    )

    keeper_mock.run.assert_called_once_with("run checks", sender="Scheduler")


@pytest.mark.asyncio
async def test_emit_operational_source_signal_uses_schedule_source_binding(tmp_path):
    scheduler = HiveScheduler(pool=MagicMock(), session_factory=_session_factory(), workspace=tmp_path)
    fake_store = MagicMock()
    fake_store.get_binding = AsyncMock(return_value=None)
    fake_store.find_enabled_binding_for_external_ref = AsyncMock(
        return_value={
            "id": "schedule-binding",
            "connector_id": "openhive.schedule.trigger",
        }
    )
    signal = MagicMock()
    fake_connector = MagicMock()
    fake_connector.normalize.return_value = [signal]
    fake_registry = MagicMock()
    fake_registry.create_source_connector.return_value = fake_connector
    fake_ingestion = MagicMock()
    fake_ingestion.ingest = AsyncMock()

    with (
        patch("hive.gateway.scheduler.SourceBindingStore", return_value=fake_store),
        patch("hive.gateway.scheduler.build_default_connector_registry", return_value=fake_registry),
        patch("hive.gateway.scheduler.NormalizedSignalIngestionService", return_value=fake_ingestion),
    ):
        await scheduler._emit_operational_source_signal(
            "proj_x",
            "daily_briefing",
            {
                "operational_source_signal": {
                    "raw_text": "Briefing window ready.",
                    "source_type": "schedule_trigger",
                    "metadata": {"signal_label": "briefing_window_ready"},
                }
            },
        )

    fake_store.find_enabled_binding_for_external_ref.assert_awaited_once_with(
        connector_id="openhive.schedule.trigger",
        external_ref={"schedule_id": "daily_briefing"},
    )
    fake_connector.normalize.assert_called_once()
    payload = fake_connector.normalize.call_args.args[0]
    assert payload["project_id"] == "proj_x"
    assert payload["schedule_id"] == "daily_briefing"
    assert payload["source_binding_id"] == "schedule-binding"
    assert payload["metadata"]["signal_label"] == "briefing_window_ready"
    fake_ingestion.ingest.assert_awaited_once_with(signal)


@pytest.mark.asyncio
async def test_execute_task_sets_trace_id(tmp_path):
    proj_dir = tmp_path / "proj_trace"
    proj_dir.mkdir()
    import yaml
    config = {
        "project": {"id": "proj_trace", "name": "Trace", "status": "active"},
        "keeper_identity": {"name": "K"},
        "schedules": {},
    }
    (proj_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")
    (proj_dir / "MEMORY.md").write_text("", encoding="utf-8")

    captured_trace_ids: list[str] = []

    async def _run(prompt: str, sender: str | None = None) -> str:
        captured_trace_ids.append(get_trace_id())
        return "ok"

    keeper_mock = MagicMock()
    keeper_mock.run = AsyncMock(side_effect=_run)

    pool_mock = MagicMock()
    pool_mock.get_or_create = AsyncMock(return_value=keeper_mock)

    @asynccontextmanager
    async def sf():
        yield MagicMock()

    scheduler = HiveScheduler(pool=pool_mock, session_factory=sf, workspace=tmp_path)

    await scheduler._execute_task(
        "proj_trace", "heartbeat", {"prompt": "run checks"}
    )

    assert captured_trace_ids
    assert captured_trace_ids[0] != ""
    assert get_trace_id() == ""
