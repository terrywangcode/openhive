"""HiveScheduler — configuration-driven scheduled task runner.

Reads cron schedules from each project's config.yaml and wakes up the Keeper
at the configured times. Supports two prompt sources:
- ``prompt``: inline string in config.yaml
- ``prompt_file``: path to a Markdown file (e.g. HEARTBEAT.md) the PM can edit

The scheduler does NOT hardcode any business logic — it only executes registered
tasks by waking Keeper with the resolved prompt.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, cast

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from hive.agent.ai_settings import llm_config_from_effective_settings, resolve_keeper_ai_settings
from hive.agent.config import AgentConfig, build_keeper_config
from hive.agent.scope import AgentScope
from hive.config import load_project_config
from hive.connectors.composition import build_default_connector_registry
from hive.connectors.source import NormalizedSignalIngestionService, SourceBindingStore
from hive.db import queries
from hive.db.scoped import ScopedDB
from hive.errors import NotFoundError
from hive.runtime_workspace import default_projects_root
from hive.tracing import clear_trace_id, generate_trace_id, get_trace_id, set_trace_id

logger = structlog.get_logger("hive.gateway.scheduler")


@asynccontextmanager
async def _session_context(session):
    yield session


class _ProjectRow(Protocol):
    id: str


class HiveScheduler:
    """Config-driven scheduler that wakes Keeper agents at project-defined cron times.

    Usage::

        scheduler = HiveScheduler(pool=pool, session_factory=sf, workspace=Path("projects"))
        await scheduler.start()   # loads schedules and starts the APScheduler
        # ... server running ...
        await scheduler.stop()
    """

    def __init__(
        self,
        pool,
        session_factory,
        workspace: Path | None = None,
        pipeline_manager=None,
    ):
        self._pool = pool
        self._session_factory = session_factory
        self._workspace = workspace or default_projects_root()
        self._scheduler = AsyncIOScheduler()
        self._pipeline_manager = pipeline_manager  # PipelineManager | None

    async def start(self) -> None:
        """Load all project schedules and start the background scheduler."""
        await self._load_schedules()
        self._scheduler.start()
        logger.info("scheduler.started")

    async def stop(self) -> None:
        """Gracefully shut down the scheduler."""
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)
        logger.info("scheduler.stopped")

    async def reload(self) -> None:
        """Reload schedules from all active projects (call after a project is created)."""
        self._scheduler.remove_all_jobs()
        await self._load_schedules()
        logger.info("scheduler.reloaded")

    def register_keeper_heartbeat(self, project_id: str, keeper_config: AgentConfig) -> None:
        """Register a 30-minute proactive health-check job for a Keeper agent.

        The job wakes Keeper with HEARTBEAT.md as its prompt, letting the PM
        customise inspection tasks by editing the file without code changes.
        """
        task_config = {
            "prompt_file": "HEARTBEAT.md",
            "cron": "*/30 * * * *",
        }
        job_id = f"{project_id}:keeper:heartbeat"
        self._scheduler.add_job(
            self._execute_task,
            trigger=CronTrigger.from_crontab("*/30 * * * *"),
            args=[project_id, "heartbeat", task_config],
            id=job_id,
            replace_existing=True,
        )
        logger.info(
            "scheduler.keeper_heartbeat_registered",
            project_id=project_id,
            job_id=job_id,
        )

    def register_queen_heartbeat(self, queen_config: AgentConfig) -> None:
        """Register an hourly heartbeat job for the Queen platform-monitoring agent.

        The job wakes Queen once per hour to check all Keeper/Scout health,
        aggregate metrics, and auto-restart any stuck Keepers.
        """
        self._scheduler.add_job(
            self._execute_queen_heartbeat,
            trigger=CronTrigger.from_crontab("7 * * * *"),  # :07 past each hour
            args=[queen_config],
            id="queen:heartbeat",
            replace_existing=True,
        )
        logger.info("scheduler.queen_heartbeat_registered")

    async def _record_queen_failure(self, error: str) -> None:
        """Persist a platform-level audit row when Queen's heartbeat fails."""
        from hive.db.models import AgentChange

        async with self._session_factory() as session:
            session.add(
                AgentChange(
                    project_id=None,
                    agent_id="queen:__platform__",
                    change_type="manual",
                    description="Queen heartbeat failed before completing the scheduled check.",
                    diff_content=(
                        f"event=heartbeat_failed\n"
                        f"trace_id={get_trace_id() or ''}\n"
                        f"error={error}"
                    ),
                    triggered_by="system",
                    status="failed",
                    created_at=datetime.now(UTC).replace(tzinfo=None),
                )
            )
            await session.commit()
            await session.commit()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _load_schedules(self) -> None:
        """Read config.yaml for every active project and register cron jobs."""
        async with self._session_factory() as session:
            projects = await queries.list_active_projects(session)

        missing_project_ids: list[str] = []
        for project in projects:
            project_row = cast(_ProjectRow, project)
            try:
                config = load_project_config(project_row.id, workspace=self._workspace)
            except NotFoundError:
                missing_project_ids.append(project_row.id)
                continue
            except Exception as exc:
                logger.warning(
                    "scheduler.config_load_failed",
                    project_id=project_row.id,
                    error=str(exc),
                )
                continue

            for task_name, task_config in config.get("schedules", {}).items():
                cron_expr = task_config.get("cron")
                if not cron_expr:
                    continue
                job_id = f"{project_row.id}:{task_name}"
                self._scheduler.add_job(
                    self._execute_task,
                    trigger=CronTrigger.from_crontab(cron_expr),
                    args=[project_row.id, task_name, task_config],
                    id=job_id,
                    replace_existing=True,
                )
                logger.info(
                    "scheduler.job_registered",
                    job_id=job_id,
                    cron=cron_expr,
                )

        if missing_project_ids:
            logger.warning(
                "scheduler.orphaned_projects_skipped",
                count=len(missing_project_ids),
                project_ids=missing_project_ids,
            )

    async def _execute_task(
        self, project_id: str, task_name: str, task_config: dict
    ) -> None:
        """Wake Keeper and run it with the resolved prompt.

        If the task config contains ``run_pipeline: true``, also triggers
        the pipeline before waking Keeper.
        """
        set_trace_id(generate_trace_id())
        logger.info(
            "scheduler.task_triggered",
            project_id=project_id,
            task=task_name,
        )
        try:
            # Optionally trigger pipeline first
            if task_config.get("run_pipeline") and self._pipeline_manager:
                logger.info("scheduler.pipeline_triggered", project_id=project_id)
                await self._pipeline_manager.trigger(project_id)
            await self._emit_operational_source_signal(project_id, task_name, task_config)

            config = load_project_config(project_id, workspace=self._workspace)
            async with self._session_factory() as session:
                keeper_ai = await resolve_keeper_ai_settings(
                    session,
                    project_id=project_id,
                    project_config=config,
                )
            keeper_config = build_keeper_config(
                project_id,
                config,
                llm=llm_config_from_effective_settings(keeper_ai),
                profile_name=keeper_ai.effective_profile,
                llm_source=keeper_ai.effective_source,
            )
            keeper = await self._pool.get_or_create(keeper_config)
            prompt = self._resolve_prompt(project_id, task_config)
            await keeper.run(prompt, sender="Scheduler")
        except Exception as exc:
            logger.error(
                "scheduler.task_failed",
                project_id=project_id,
                task=task_name,
                error=str(exc),
            )
        finally:
            clear_trace_id()

    async def _emit_operational_source_signal(
        self,
        project_id: str,
        task_name: str,
        task_config: dict,
    ) -> None:
        source_config = task_config.get("operational_source_signal")
        if not isinstance(source_config, dict):
            return
        async with self._session_factory() as session:
            db = ScopedDB(
                AgentScope(project_id=project_id, agent_id=f"scheduler:{project_id}"),
                lambda: _session_context(session),
            )
            source_store = SourceBindingStore(db)
            source_binding_id = source_config.get("source_binding_id")
            binding = None
            if isinstance(source_binding_id, str) and source_binding_id.strip():
                binding = await source_store.get_binding(source_binding_id.strip())
            if binding is None:
                binding = await source_store.find_enabled_binding_for_external_ref(
                    connector_id=str(source_config.get("connector_id") or "openhive.schedule.trigger"),
                    external_ref={"schedule_id": task_name},
                )
            if binding is None:
                logger.warning(
                    "scheduler.operational_source_binding_missing",
                    project_id=project_id,
                    task=task_name,
                )
                return
            connector_id = str(binding.get("connector_id") or "openhive.schedule.trigger")
            connector = build_default_connector_registry().create_source_connector(connector_id)
            normalize = getattr(connector, "normalize", None)
            if not callable(normalize):
                logger.warning(
                    "scheduler.operational_source_connector_not_capable",
                    project_id=project_id,
                    task=task_name,
                    connector_id=connector_id,
                )
                return
            event_id = f"{task_name}:{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}"
            normalized_signals = normalize(
                {
                    **source_config,
                    "project_id": project_id,
                    "schedule_id": task_name,
                    "source_binding_id": str(binding.get("id") or source_binding_id or ""),
                    "source_event_id": str(source_config.get("source_event_id") or event_id),
                    "metadata": {
                        **(source_config.get("metadata") if isinstance(source_config.get("metadata"), dict) else {}),
                        "schedule_task": task_name,
                    },
                }
            )
            ingestion = NormalizedSignalIngestionService(db)
            for signal in normalized_signals:
                await ingestion.ingest(signal)

    async def _execute_queen_heartbeat(self, queen_config: AgentConfig) -> None:
        """Wake the Queen agent for hourly platform health check."""
        set_trace_id(generate_trace_id())
        logger.info("scheduler.queen_heartbeat_triggered")
        try:
            queen = await self._pool.get_or_create(queen_config)
            await queen.run(
                "Hourly platform heartbeat. Check all agent health. "
                "If any Keeper is silent >30 minutes, restart it. "
                "Aggregate and log token usage metrics. "
                "Report only anomalies — skip normal state.",
                sender="Scheduler",
            )
        except Exception as exc:
            logger.error("scheduler.queen_heartbeat_failed", error=str(exc))
            await self._record_queen_failure(str(exc))
        finally:
            clear_trace_id()

    def _resolve_prompt(self, project_id: str, task_config: dict) -> str:
        """Return the prompt string for a scheduled task.

        ``prompt_file`` takes priority over inline ``prompt``.
        """
        prompt_file = task_config.get("prompt_file")
        if prompt_file:
            file_path = self._workspace / project_id / prompt_file
            if file_path.exists():
                return file_path.read_text(encoding="utf-8")
            logger.warning(
                "scheduler.prompt_file_missing",
                project_id=project_id,
                file=prompt_file,
            )

        return task_config.get(
            "prompt",
            f"Scheduled task '{task_config.get('name', 'unknown')}' triggered. Please execute it.",
        )
