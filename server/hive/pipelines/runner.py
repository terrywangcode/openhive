"""PipelineRunner — executes a configured pipeline of pipeline-skills in series.

The runner is the engine that powers the Pipeline service.  It reads pipeline.yaml,
executes each step via SkillPipeline, and records the run result to agent_changes
for auditing.

Design constraints:
- Stateless between runs (no checkpointing in MVP).
- Uses Drain mode on restart: waits for the current run to finish before stopping.
- All pipeline-skill scripts are stateless subprocesses (stdin/stdout JSON).

Shadow prompt testing (v1.2)
----------------------------
If a step config contains a ``shadow_prompt`` key, the runner executes the
pipeline a second time with the shadow prompt substituted in.  Shadow results
are stored in ``prompt_test_results`` for PM review and are **never** forwarded
to any notification plugin.  The production result is always returned.

``AsyncSessionFactory`` is a module-level callable, set at server startup by
``main.py``, used to write ``PromptTestResult`` rows.  Tests can patch it.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog
import yaml

from hive.errors import ConfigError, NotFoundError
from hive.runtime_workspace import default_projects_root
from hive.skills.pipeline import SkillPipeline
from hive.skills.registry import SkillRegistry

logger = structlog.get_logger("hive.pipelines.runner")

# Set at server startup (main.py) to enable PromptTestResult DB writes.
# None = shadow results are computed but not persisted (safe default).
AsyncSessionFactory: Any = None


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


@dataclass
class PipelineDrainResult:
    """Observed drain outcome for one project pipeline."""

    project_id: str
    status: str
    had_inflight_work: bool
    updated_at: str
    detail: str


class PipelineRunner:
    """Execute a pipeline end-to-end.

    Each pipeline is defined in ``projects/{project_id}/pipeline/pipeline.yaml``.
    Skills are executed serially via ``SkillPipeline``; stage_results accumulate
    across steps so later skills (alert, report) can read earlier results (classify).
    """

    def __init__(
        self,
        workspace: Path | None = None,
        skills_root: Path | None = None,
    ):
        self._workspace = workspace or default_projects_root()
        self._builtin_skills_root = skills_root or SkillRegistry._default_builtin_root()
        self._registry = SkillRegistry(skills_root=self._builtin_skills_root)
        self._pipeline = SkillPipeline(registry=self._registry)
        self._running: dict[str, asyncio.Task] = {}  # pipeline_name → active task
        self._draining: set[str] = set()
        self._drain_results: dict[str, PipelineDrainResult] = {}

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

    async def run(
        self,
        project_id: str,
        notification_plugin: Any = None,
    ) -> PipelineRunResult:
        """Execute the pipeline for *project_id*.

        Loads the pipeline config, runs all steps, and returns a result summary.
        Concurrent runs of the same pipeline are blocked (idempotency guard).

        Args:
            project_id: Target project.
            notification_plugin: Optional notification plugin to call after a
                successful production run.  Shadow results are **never** passed here.
        """
        pipeline_key = f"{project_id}:pipeline"

        if pipeline_key in self._draining:
            detail = "Pipeline is draining and is not accepting new work."
            logger.info("pipeline.run_rejected_during_drain", project_id=project_id)
            self._drain_results[project_id] = PipelineDrainResult(
                project_id=project_id,
                status="draining",
                had_inflight_work=pipeline_key in self._running,
                updated_at=_now_iso(),
                detail=detail,
            )
            return PipelineRunResult(
                pipeline_name="unknown",
                project_id=project_id,
                started_at=_now_iso(),
                completed_at=_now_iso(),
                success=False,
                stage_results={},
                error=detail,
            )

        if pipeline_key in self._running and not self._running[pipeline_key].done():
            logger.warning("pipeline.already_running", project_id=project_id)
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
            "pipeline.run_start",
            project_id=project_id,
            pipeline=config.pipeline_name,
            steps=config.steps,
        )

        pipeline = self._pipeline_for_project(config.project_id)
        task = asyncio.create_task(
            self._execute(config, started_at, pipeline, notification_plugin=notification_plugin)
        )
        self._running[pipeline_key] = task

        try:
            result = await task
        finally:
            self._running.pop(pipeline_key, None)

        return result

    async def drain_and_stop(
        self,
        project_id: str,
        *,
        timeout_seconds: float | None = None,
    ) -> PipelineDrainResult:
        """Stop accepting new work and wait for any active pipeline to finish."""
        pipeline_key = f"{project_id}:pipeline"
        self._draining.add(pipeline_key)
        task = self._running.get(pipeline_key)
        had_inflight_work = task is not None and not task.done()
        if task is None or task.done():
            result = PipelineDrainResult(
                project_id=project_id,
                status="drained",
                had_inflight_work=False,
                updated_at=_now_iso(),
                detail="No in-flight pipeline work remained to drain.",
            )
            self._drain_results[project_id] = result
            logger.info("pipeline.drained_idle", project_id=project_id)
            return result

        logger.info(
            "pipeline.draining",
            project_id=project_id,
            timeout_seconds=timeout_seconds,
        )
        try:
            if timeout_seconds is None:
                await task
            else:
                await asyncio.wait_for(asyncio.shield(task), timeout=timeout_seconds)
        except TimeoutError:
            result = PipelineDrainResult(
                project_id=project_id,
                status="timed_out",
                had_inflight_work=had_inflight_work,
                updated_at=_now_iso(),
                detail=f"Drain timed out after {timeout_seconds} seconds.",
            )
            self._drain_results[project_id] = result
            logger.warning(
                "pipeline.drain_timed_out",
                project_id=project_id,
                timeout_seconds=timeout_seconds,
            )
            return result

        result = PipelineDrainResult(
            project_id=project_id,
            status="drained",
            had_inflight_work=had_inflight_work,
            updated_at=_now_iso(),
            detail="In-flight pipeline work completed before shutdown.",
        )
        self._drain_results[project_id] = result
        logger.info("pipeline.drain_complete", project_id=project_id)
        return result

    def finish_drain(self, project_id: str) -> None:
        """Allow a drained project to accept new work again."""
        pipeline_key = f"{project_id}:pipeline"
        self._draining.discard(pipeline_key)
        self._drain_results[project_id] = PipelineDrainResult(
            project_id=project_id,
            status="accepting_work",
            had_inflight_work=False,
            updated_at=_now_iso(),
            detail="Drain mode cleared and new work may be accepted.",
        )
        logger.info("pipeline.drain_cleared", project_id=project_id)

    def get_drain_result(self, project_id: str) -> PipelineDrainResult | None:
        """Return the latest drain observation for one project, if any."""
        return self._drain_results.get(project_id)

    def _pipeline_for_project(self, project_id: str):
        """Build a project-scoped pipeline while preserving test-injected pipeline doubles."""
        if not isinstance(self._pipeline, SkillPipeline):
            return self._pipeline
        project_root = self._workspace / project_id
        return SkillPipeline(
            registry=SkillRegistry.for_project(
                project_root,
                builtin_root=self._builtin_skills_root,
            )
        )

    async def _execute(
        self,
        config: PipelineConfig,
        started_at: str,
        pipeline,
        notification_plugin: Any = None,
    ) -> PipelineRunResult:
        """Internal: run all steps in serial, accumulating stage_results."""
        context = {**config.context, "project_id": config.project_id}

        try:
            result = await pipeline.run(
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
                "pipeline.run_complete",
                project_id=config.project_id,
                pipeline=config.pipeline_name,
                success=success,
            )

            # Shadow prompt testing: run again with shadow configs, compare, persist
            await self._maybe_run_shadow(config, result, pipeline)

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
                "pipeline.run_failed",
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

    async def _maybe_run_shadow(
        self,
        config: PipelineConfig,
        production_result: dict[str, Any],
        pipeline,
    ) -> None:
        """If any step config has a ``shadow_prompt``, run the shadow pipeline
        and persist the diff as a ``PromptTestResult``.

        Shadow results are never forwarded to any plugin.
        This method is best-effort: any exception is logged and suppressed.
        """
        # Collect steps that have a shadow_prompt
        shadow_configs: dict[str, dict] = {}
        production_prompts: dict[str, str] = {}
        shadow_prompts: dict[str, str] = {}

        for step, cfg in config.step_configs.items():
            if "shadow_prompt" in cfg:
                # Build shadow config: same as production but with shadow_prompt as the active prompt
                shadow_step_cfg = {k: v for k, v in cfg.items() if k != "shadow_prompt"}
                shadow_step_cfg["production_prompt"] = cfg.get("production_prompt", "")
                shadow_step_cfg["prompt"] = cfg["shadow_prompt"]  # active prompt for the shadow run
                shadow_configs[step] = shadow_step_cfg
                production_prompts[step] = cfg.get("production_prompt", "")
                shadow_prompts[step] = cfg["shadow_prompt"]

        if not shadow_configs:
            return  # nothing to shadow-test

        # Merge with non-shadow steps
        merged_shadow_configs = {**config.step_configs, **shadow_configs}

        try:
            shadow_result = await pipeline.run(
                skill_names=config.steps,
                message="",
                context={**config.context, "project_id": config.project_id},
                skill_configs=merged_shadow_configs,
            )
        except Exception as exc:
            logger.warning("pipeline.shadow_run_failed", error=str(exc))
            return

        # Compute diff_count: steps where shadow output differs from production
        prod_stages = production_result.get("stage_results", {})
        shad_stages = shadow_result.get("stage_results", {})

        diff_count = 0
        for step in shadow_configs:
            prod_out = prod_stages.get(step, {})
            shad_out = shad_stages.get(step, {})
            if _serialize(prod_out) != _serialize(shad_out):
                diff_count += 1

        total_count = len(shadow_configs)

        # Persist via AsyncSessionFactory if configured
        if AsyncSessionFactory is None:
            logger.debug("pipeline.shadow_no_session_factory", project_id=config.project_id)
            return

        try:
            from hive.db.models import PromptTestResult
            row = PromptTestResult(
                id=str(uuid.uuid4()),
                project_id=config.project_id,
                pipeline_id=f"pipeline:{config.project_id}",
                run_at=datetime.now(UTC).replace(tzinfo=None),
                production_prompt=(
                    json.dumps(production_prompts) if len(production_prompts) > 1
                    else next(iter(production_prompts.values()), "")
                ),
                shadow_prompt=(
                    json.dumps(shadow_prompts) if len(shadow_prompts) > 1
                    else next(iter(shadow_prompts.values()), "")
                ),
                input_sample=[],
                production_output=[_serialize(prod_stages.get(s, {})) for s in shadow_configs],
                shadow_output=[_serialize(shad_stages.get(s, {})) for s in shadow_configs],
                diff_count=diff_count,
                total_count=total_count,
                status="pending",
            )
            async with AsyncSessionFactory() as session:
                session.add(row)
                await session.commit()
                await session.refresh(row)
            logger.info(
                "pipeline.shadow_test_saved",
                project_id=config.project_id,
                diff_count=diff_count,
                total_count=total_count,
            )
        except Exception as exc:
            logger.warning("pipeline.shadow_persist_failed", error=str(exc))


def _serialize(obj: Any) -> str:
    """JSON-serialize for comparison, sorting keys for stability."""
    return json.dumps(obj, sort_keys=True, default=str)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()
