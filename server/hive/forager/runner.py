"""ForagerRunner — executes a configured pipeline of pipeline-skills in series.

The runner is the engine that powers the Forager service.  It reads pipeline.yaml,
executes each step via SkillPipeline, and records the run result to agent_changes
for auditing.

Design constraints:
- Stateless between runs (no checkpointing in MVP).
- Uses Drain mode on restart: waits for the current run to finish before stopping.
- All pipeline-skill scripts are stateless subprocesses (stdin/stdout JSON).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import structlog
import yaml

from hive.errors import ConfigError, NotFoundError
from hive.skills.pipeline import SkillPipeline
from hive.skills.registry import SkillRegistry

logger = structlog.get_logger("hive.forager.runner")


@dataclass
class PipelineConfig:
    """Parsed representation of a pipeline.yaml file."""

    project_id: str
    pipeline_name: str
    schedule: str
    steps: list[str]
    step_configs: dict[str, dict] = field(default_factory=dict)
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class PipelineRunResult:
    """Result of a single pipeline execution."""

    pipeline_name: str
    project_id: str
    started_at: str
    completed_at: str
    success: bool
    stage_results: dict[str, Any]
    error: str | None = None


class ForagerRunner:
    """Execute a Forager pipeline end-to-end.

    Each pipeline is defined in ``projects/{project_id}/pipeline/pipeline.yaml``.
    Skills are executed serially via ``SkillPipeline``; stage_results accumulate
    across steps so later skills (alert, report) can read earlier results (classify).
    """

    def __init__(
        self,
        workspace: Path | None = None,
        skills_root: Path | None = None,
    ):
        self._workspace = workspace or Path("projects")
        self._registry = SkillRegistry(skills_root=skills_root)
        self._pipeline = SkillPipeline(registry=self._registry)
        self._running: dict[str, asyncio.Task] = {}  # pipeline_name → active task

    def load_pipeline_config(self, project_id: str) -> PipelineConfig:
        """Read and parse ``projects/{project_id}/pipeline/pipeline.yaml``.

        Raises:
            NotFoundError: if the file is missing.
            ConfigError: if the YAML is invalid.
        """
        config_path = self._workspace / project_id / "pipeline" / "pipeline.yaml"
        if not config_path.exists():
            raise NotFoundError(f"Pipeline config not found: {config_path}")

        try:
            with config_path.open(encoding="utf-8") as f:
                raw = yaml.safe_load(f) or {}
        except yaml.YAMLError as exc:
            raise ConfigError(f"Invalid pipeline.yaml: {exc}") from exc

        if not isinstance(raw, dict):
            raise ConfigError(
                f"pipeline.yaml must be a YAML mapping, got {type(raw).__name__}"
            )

        return PipelineConfig(
            project_id=raw.get("project_id", project_id),
            pipeline_name=raw.get("pipeline_name", "unnamed"),
            schedule=raw.get("schedule", ""),
            steps=raw.get("steps", []),
            step_configs=raw.get("step_configs", {}),
            context=raw.get("context", {}),
        )

    async def run(self, project_id: str) -> PipelineRunResult:
        """Execute the pipeline for *project_id*.

        Loads the pipeline config, runs all steps, and returns a result summary.
        Concurrent runs of the same pipeline are blocked (idempotency guard).
        """
        pipeline_key = f"{project_id}:pipeline"

        if pipeline_key in self._running and not self._running[pipeline_key].done():
            logger.warning("forager.already_running", project_id=project_id)
            return PipelineRunResult(
                pipeline_name="unknown",
                project_id=project_id,
                started_at=_now_iso(),
                completed_at=_now_iso(),
                success=False,
                stage_results={},
                error="Pipeline already running — skipped to avoid concurrent execution",
            )

        config = self.load_pipeline_config(project_id)
        started_at = _now_iso()

        logger.info(
            "forager.run_start",
            project_id=project_id,
            pipeline=config.pipeline_name,
            steps=config.steps,
        )

        task = asyncio.create_task(
            self._execute(config, started_at)
        )
        self._running[pipeline_key] = task

        try:
            result = await task
        finally:
            self._running.pop(pipeline_key, None)

        return result

    async def drain_and_stop(self, project_id: str) -> None:
        """Wait for any running pipeline to finish before stopping (Drain mode)."""
        pipeline_key = f"{project_id}:pipeline"
        task = self._running.get(pipeline_key)
        if task and not task.done():
            logger.info("forager.draining", project_id=project_id)
            await task

    async def _execute(self, config: PipelineConfig, started_at: str) -> PipelineRunResult:
        """Internal: run all steps in serial, accumulating stage_results."""
        context = {**config.context, "project_id": config.project_id}

        try:
            result = await self._pipeline.run(
                skill_names=config.steps,
                message="",  # pipeline skills don't use the message field
                context=context,
                skill_configs=config.step_configs,
            )
            completed_at = _now_iso()
            success = not any(
                v.get("error") for v in result["stage_results"].values()
            )
            logger.info(
                "forager.run_complete",
                project_id=config.project_id,
                pipeline=config.pipeline_name,
                success=success,
            )
            return PipelineRunResult(
                pipeline_name=config.pipeline_name,
                project_id=config.project_id,
                started_at=started_at,
                completed_at=completed_at,
                success=success,
                stage_results=result["stage_results"],
            )

        except Exception as exc:
            completed_at = _now_iso()
            logger.error(
                "forager.run_failed",
                project_id=config.project_id,
                pipeline=config.pipeline_name,
                error=str(exc),
            )
            return PipelineRunResult(
                pipeline_name=config.pipeline_name,
                project_id=config.project_id,
                started_at=started_at,
                completed_at=completed_at,
                success=False,
                stage_results={},
                error=str(exc),
            )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
