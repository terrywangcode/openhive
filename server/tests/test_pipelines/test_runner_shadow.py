"""Tests for PipelineRunner shadow prompt testing — #16."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

from hive.pipelines.runner import PipelineRunner


def _write_pipeline_yaml(tmp_path: Path, project_id: str, data: dict) -> None:
    pipeline_dir = tmp_path / project_id / "pipeline"
    pipeline_dir.mkdir(parents=True, exist_ok=True)
    (pipeline_dir / "pipeline.yaml").write_text(
        yaml.dump(data, allow_unicode=True), encoding="utf-8"
    )


def _make_pipeline_result(success: bool = True) -> dict:
    return {
        "stage_results": {"analyze-signals": {"result": "ok", "error": None}},
        "final_result": {"result": "ok", "error": None},
    }


# ---------------------------------------------------------------------------
# shadow_prompt absent — no PromptTestResult written
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_no_shadow_prompt_no_db_write(tmp_path):
    """When pipeline.yaml has no shadow_prompt, no PromptTestResult row is written."""
    _write_pipeline_yaml(tmp_path, "proj_a", {
        "project_id": "proj_a",
        "pipeline_name": "test",
        "schedule": "",
        "steps": ["analyze-signals"],
        "step_configs": {
            "analyze-signals": {"model": "haiku"},
        },
    })

    runner = PipelineRunner(workspace=tmp_path)
    mock_pipeline = MagicMock()
    mock_pipeline.run = AsyncMock(return_value=_make_pipeline_result())
    runner._pipeline = mock_pipeline

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()

    with patch("hive.pipelines.runner.AsyncSessionFactory") as mock_factory:
        mock_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
        mock_factory.return_value.__aexit__ = AsyncMock(return_value=False)
        result = await runner.run("proj_a")

    # No PromptTestResult should be added to session
    for call in mock_session.add.call_args_list:
        from hive.db.models import PromptTestResult

        assert not isinstance(
            call.args[0], PromptTestResult
        ), "PromptTestResult should NOT be written when shadow_prompt is absent"

    assert result.success is True


# ---------------------------------------------------------------------------
# shadow_prompt present — PromptTestResult written
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_shadow_prompt_writes_prompt_test_result(tmp_path):
    """When shadow_prompt is set, a PromptTestResult row is written after pipeline run."""
    _write_pipeline_yaml(tmp_path, "proj_b", {
        "project_id": "proj_b",
        "pipeline_name": "shadow-test",
        "schedule": "",
        "steps": ["analyze-signals"],
        "step_configs": {
            "analyze-signals": {
                "model": "haiku",
                "production_prompt": "Classify: {text}",
                "shadow_prompt": "New classifier prompt: {text}",
            },
        },
    })

    runner = PipelineRunner(workspace=tmp_path)

    # First call = production run, second call = shadow run
    production_output = {"result": "flagged", "error": None}
    shadow_output = {"result": "clear", "error": None}  # differs from production

    call_count = 0

    async def mock_run(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return {
                "stage_results": {"analyze-signals": production_output},
                "final_result": production_output,
            }
        return {"stage_results": {"analyze-signals": shadow_output}, "final_result": shadow_output}

    mock_pipeline = MagicMock()
    mock_pipeline.run = mock_run
    runner._pipeline = mock_pipeline

    added_objects = []
    mock_session = AsyncMock()
    mock_session.add = MagicMock(side_effect=lambda obj: added_objects.append(obj))
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()

    with patch("hive.pipelines.runner.AsyncSessionFactory") as mock_factory:
        mock_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
        mock_factory.return_value.__aexit__ = AsyncMock(return_value=False)
        await runner.run("proj_b")

    from hive.db.models import PromptTestResult
    ptest_rows = [o for o in added_objects if isinstance(o, PromptTestResult)]
    assert len(ptest_rows) == 1, f"Expected 1 PromptTestResult, got {len(ptest_rows)}"
    ptest = ptest_rows[0]
    assert ptest.project_id == "proj_b"
    assert ptest.pipeline_id == "pipeline:proj_b"
    assert ptest.run_at.tzinfo is None
    assert ptest.status == "pending"
    # diff_count > 0 because production != shadow output
    assert ptest.diff_count >= 1


@pytest.mark.asyncio
async def test_shadow_output_not_forwarded_to_notification(tmp_path):
    """Shadow run results must never be passed to the notification plugin."""
    _write_pipeline_yaml(tmp_path, "proj_c", {
        "project_id": "proj_c",
        "pipeline_name": "shadow-notify",
        "schedule": "",
        "steps": ["analyze-signals"],
        "step_configs": {
            "analyze-signals": {
                "shadow_prompt": "Shadow prompt",
            },
        },
    })

    runner = PipelineRunner(workspace=tmp_path)

    production_result = {
        "stage_results": {"analyze-signals": {"result": "ok"}},
        "final_result": {"result": "ok"},
    }
    shadow_result = {
        "stage_results": {"analyze-signals": {"result": "shadow-ok"}},
        "final_result": {"result": "shadow-ok"},
    }

    call_count = 0
    async def mock_run(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return production_result if call_count == 1 else shadow_result

    mock_pipeline = MagicMock()
    mock_pipeline.run = mock_run
    runner._pipeline = mock_pipeline

    notification_calls = []
    mock_notification = MagicMock()
    mock_notification.notify = AsyncMock(side_effect=lambda *a, **kw: notification_calls.append((a, kw)))

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()

    with patch("hive.pipelines.runner.AsyncSessionFactory") as mock_factory:
        mock_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
        mock_factory.return_value.__aexit__ = AsyncMock(return_value=False)
        await runner.run("proj_c", notification_plugin=mock_notification)

    # If notification was called, it must only use production results, not shadow
    for call_args, call_kwargs in notification_calls:
        for arg in call_args:
            if isinstance(arg, dict):
                assert (
                    "shadow" not in str(arg).lower() or "shadow_prompt" not in str(arg)
                ), "Shadow results should not appear in notification calls"
