"""Tests for PipelineRunner — pipeline loading, execution, and concurrency guard."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml

from hive.errors import ConfigError, NotFoundError
from hive.pipelines.runner import PipelineRunner


def _write_pipeline_yaml(tmp_path: Path, project_id: str, data: dict) -> None:
    pipeline_dir = tmp_path / project_id / "pipeline"
    pipeline_dir.mkdir(parents=True)
    (pipeline_dir / "pipeline.yaml").write_text(
        yaml.dump(data, allow_unicode=True), encoding="utf-8"
    )


def _write_project_skill(tmp_path: Path, project_id: str, skill_name: str) -> None:
    skill_dir = tmp_path / project_id / "skills" / "promoted" / "handlers" / skill_name
    script_dir = skill_dir / "scripts"
    script_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        f"""---
name: {skill_name}
version: 1.0.0
description: Project-local pipeline test skill.
skill_type: handler
compatible_agent_roles:
  - scout
---

# {skill_name}
""",
        encoding="utf-8",
    )
    (script_dir / "run.py").write_text(
        """#!/usr/bin/env python3
import json
import sys

payload = json.load(sys.stdin)
result = {
    "result": {
        "project_id": payload["context"]["project_id"],
        "source": "project-local",
    },
    "error": None,
}
json.dump(result, sys.stdout)
""",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# load_pipeline_config
# ---------------------------------------------------------------------------

def test_load_pipeline_config_parses_yaml(tmp_path):
    _write_pipeline_yaml(tmp_path, "proj_a", {
        "project_id": "proj_a",
        "pipeline_name": "hourly-classify",
        "schedule": "0 * * * *",
        "steps": ["fetch", "analyze-signals", "publish-summary"],
        "step_configs": {
            "analyze-signals": {"model": "claude-haiku-4-5-20251001"},
        },
    })
    runner = PipelineRunner(workspace=tmp_path)
    config = runner.load_pipeline_config("proj_a")

    assert config.pipeline_name == "hourly-classify"
    assert config.steps == ["fetch", "analyze-signals", "publish-summary"]
    assert config.step_configs["analyze-signals"]["model"] == "claude-haiku-4-5-20251001"


def test_load_pipeline_config_raises_not_found(tmp_path):
    runner = PipelineRunner(workspace=tmp_path)
    with pytest.raises(NotFoundError):
        runner.load_pipeline_config("nonexistent_proj")


def test_load_pipeline_config_raises_config_error_on_bad_yaml(tmp_path):
    pipeline_dir = tmp_path / "bad_proj" / "pipeline"
    pipeline_dir.mkdir(parents=True)
    (pipeline_dir / "pipeline.yaml").write_text(":{bad yaml", encoding="utf-8")

    runner = PipelineRunner(workspace=tmp_path)
    with pytest.raises(ConfigError):
        runner.load_pipeline_config("bad_proj")


def test_load_pipeline_config_empty_yaml_returns_defaults(tmp_path):
    pipeline_dir = tmp_path / "empty_proj" / "pipeline"
    pipeline_dir.mkdir(parents=True)
    (pipeline_dir / "pipeline.yaml").write_text("{}", encoding="utf-8")

    runner = PipelineRunner(workspace=tmp_path)
    config = runner.load_pipeline_config("empty_proj")
    assert config.steps == []
    assert config.pipeline_name == "unnamed"


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_run_executes_pipeline_steps(tmp_path):
    _write_pipeline_yaml(tmp_path, "proj_b", {
        "project_id": "proj_b",
        "pipeline_name": "test-pipeline",
        "schedule": "0 * * * *",
        "steps": ["step1", "step2"],
    })

    runner = PipelineRunner(workspace=tmp_path)
    mock_pipeline = MagicMock()
    mock_pipeline.run = AsyncMock(return_value={
        "stage_results": {"step1": {"error": None}, "step2": {"error": None}},
        "final_result": {"error": None},
    })
    runner._pipeline = mock_pipeline

    result = await runner.run("proj_b")

    mock_pipeline.run.assert_called_once()
    assert result.success is True
    assert result.pipeline_name == "test-pipeline"
    assert result.project_id == "proj_b"
    assert result.started_at
    assert result.completed_at


@pytest.mark.asyncio
async def test_run_resolves_project_local_pipeline_skills(tmp_path):
    """Pipeline runs should use project-local promoted skills before builtin skills."""
    _write_pipeline_yaml(tmp_path, "proj_local", {
        "project_id": "proj_local",
        "pipeline_name": "project-local-pipeline",
        "schedule": "",
        "steps": ["local-stage"],
    })
    _write_project_skill(tmp_path, "proj_local", "local-stage")
    builtin_root = tmp_path / "builtin-skills"
    builtin_root.mkdir()

    runner = PipelineRunner(workspace=tmp_path, skills_root=builtin_root)
    result = await runner.run("proj_local")

    assert result.success is True
    assert result.stage_results["local-stage"]["result"] == {
        "project_id": "proj_local",
        "source": "project-local",
    }


@pytest.mark.asyncio
async def test_run_reports_failure_when_step_has_error(tmp_path):
    _write_pipeline_yaml(tmp_path, "proj_c", {
        "project_id": "proj_c",
        "pipeline_name": "failing-pipeline",
        "schedule": "0 * * * *",
        "steps": ["step1"],
    })

    runner = PipelineRunner(workspace=tmp_path)
    mock_pipeline = MagicMock()
    mock_pipeline.run = AsyncMock(return_value={
        "stage_results": {"step1": {"error": "classification failed"}},
        "final_result": {"error": "classification failed"},
    })
    runner._pipeline = mock_pipeline

    result = await runner.run("proj_c")
    assert result.success is False


@pytest.mark.asyncio
async def test_run_handles_pipeline_exception(tmp_path):
    _write_pipeline_yaml(tmp_path, "proj_d", {
        "project_id": "proj_d",
        "pipeline_name": "error-pipeline",
        "schedule": "0 * * * *",
        "steps": ["step1"],
    })

    runner = PipelineRunner(workspace=tmp_path)
    mock_pipeline = MagicMock()
    mock_pipeline.run = AsyncMock(side_effect=RuntimeError("unexpected failure"))
    runner._pipeline = mock_pipeline

    result = await runner.run("proj_d")
    assert result.success is False
    assert "unexpected failure" in (result.error or "")


@pytest.mark.asyncio
async def test_run_blocks_concurrent_execution(tmp_path):
    """Second run while first is active returns a 'already running' result."""
    import asyncio

    _write_pipeline_yaml(tmp_path, "proj_e", {
        "project_id": "proj_e",
        "pipeline_name": "concurrent-pipeline",
        "schedule": "0 * * * *",
        "steps": ["step1"],
    })

    runner = PipelineRunner(workspace=tmp_path)

    # Simulate an in-flight task
    async def _never_finish():
        await asyncio.sleep(100)

    fake_task = asyncio.create_task(_never_finish())
    runner._running["proj_e:pipeline"] = fake_task

    try:
        result = await runner.run("proj_e")
        assert result.success is False
        assert "already running" in (result.error or "").lower()
    finally:
        fake_task.cancel()
        try:
            await fake_task
        except asyncio.CancelledError:
            pass
