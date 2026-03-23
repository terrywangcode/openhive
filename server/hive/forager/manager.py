"""ForagerManager — orchestrates scheduled pipeline execution across all active projects.

Sits between the HiveScheduler (cron trigger) and ForagerRunner (single execution).
Responsible for:
- Triggering pipelines on schedule.
- Tracking recent run history per project.
- Surfacing status to the GetForagerStatusTool.
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any

import structlog

from hive.forager.runner import ForagerRunner, PipelineRunResult

logger = structlog.get_logger("hive.forager.manager")

_MAX_HISTORY = 10  # keep last N run results per project


class ForagerManager:
    """Manages ForagerRunner lifecycle and run history across projects."""

    def __init__(
        self,
        workspace: Path | None = None,
        skills_root: Path | None = None,
    ):
        self._runner = ForagerRunner(workspace=workspace, skills_root=skills_root)
        # project_id → deque of PipelineRunResult (most recent last)
        self._history: dict[str, deque[PipelineRunResult]] = {}

    async def trigger(self, project_id: str) -> PipelineRunResult:
        """Trigger the pipeline for *project_id* and record the result."""
        result = await self._runner.run(project_id)
        self._record(project_id, result)
        return result

    def get_status(self, project_id: str) -> dict[str, Any]:
        """Return status summary for a project's pipeline."""
        history = list(self._history.get(project_id, []))
        if not history:
            return {
                "project_id": project_id,
                "pipeline_name": None,
                "last_run": None,
                "last_success": None,
                "consecutive_failures": 0,
                "history": [],
            }

        last = history[-1]
        consecutive_failures = 0
        for run in reversed(history):
            if not run.success:
                consecutive_failures += 1
            else:
                break

        return {
            "project_id": project_id,
            "pipeline_name": last.pipeline_name,
            "last_run": last.completed_at,
            "last_success": last.success,
            "consecutive_failures": consecutive_failures,
            "history": [
                {
                    "started_at": r.started_at,
                    "completed_at": r.completed_at,
                    "success": r.success,
                    "error": r.error,
                }
                for r in history[-5:]  # last 5 runs in summary
            ],
        }

    async def drain_all(self) -> None:
        """Wait for all in-flight pipelines to finish (called on shutdown)."""
        # ForagerRunner._running tracks active tasks; drain each project
        for key in list(self._runner._running.keys()):
            project_id = key.split(":")[0]
            await self._runner.drain_and_stop(project_id)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _record(self, project_id: str, result: PipelineRunResult) -> None:
        if project_id not in self._history:
            self._history[project_id] = deque(maxlen=_MAX_HISTORY)
        self._history[project_id].append(result)

        level = "info" if result.success else "warning"
        getattr(logger, level)(
            "forager.run_recorded",
            project_id=project_id,
            pipeline=result.pipeline_name,
            success=result.success,
            error=result.error,
        )
