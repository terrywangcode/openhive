"""Additional SkillPipeline coverage — error propagation, fatal steps, edge cases."""

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.errors import SkillError
from hive.skills.pipeline import SkillPipeline
from hive.skills.registry import SkillMeta, SkillRegistry


def _meta(name: str, script_path: Path) -> SkillMeta:
    return SkillMeta(
        name=name,
        version="1.0.0",
        description="test",
        skill_type="handler",
        script_path=script_path,
    )


def _write(path: Path, code: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code, encoding="utf-8")


# ---------------------------------------------------------------------------
# _run_step edge cases
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_run_step_empty_stdout_returns_error(tmp_path):
    """Script that prints nothing → error dict, not exception."""
    script = tmp_path / "run.py"
    _write(script, "import sys\n# produces no output\n")

    meta = _meta("empty-skill", script)
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    pipeline = SkillPipeline(registry=registry)
    result = await pipeline.run_skill("empty-skill", {})
    assert "error" in result
    assert "no output" in result["error"]


@pytest.mark.asyncio
async def test_run_step_general_exception_returns_error(tmp_path):
    """If asyncio.create_subprocess_exec raises (e.g. PermissionError), return an error dict."""
    meta = _meta("broken-skill", Path("/nonexistent/run.py"))
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    pipeline = SkillPipeline(registry=registry)

    # Patch create_subprocess_exec to raise directly — exercises except Exception branch
    with patch(
        "asyncio.create_subprocess_exec",
        side_effect=PermissionError("Permission denied"),
    ):
        result = await pipeline.run_skill("broken-skill", {})

    assert "error" in result
    assert "exception" in result["error"].lower() or "Permission" in result["error"]


# ---------------------------------------------------------------------------
# run() — error propagation and fatal steps
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_run_continues_after_non_fatal_step_error(tmp_path):
    """A non-fatal step error is logged but the pipeline continues to the next step."""
    s1 = tmp_path / "s1" / "run.py"
    output_str = json.dumps({"error": "something went wrong"})
    _write(s1, f"print({output_str!r})\n")

    s2 = tmp_path / "s2" / "run.py"
    output_str2 = json.dumps({"reply": "step2 ok", "error": None})
    _write(s2, f"print({output_str2!r})\n")

    m1 = _meta("step1", s1)
    m2 = _meta("step2", s2)
    registry = MagicMock(spec=SkillRegistry)
    registry.get.side_effect = lambda n: {"step1": m1, "step2": m2}[n]

    pipeline = SkillPipeline(registry=registry)
    result = await pipeline.run(["step1", "step2"], message="hi")

    # Both steps ran
    assert "step1" in result["stage_results"]
    assert "step2" in result["stage_results"]
    assert result["stage_results"]["step2"]["reply"] == "step2 ok"


@pytest.mark.asyncio
async def test_run_stops_at_fatal_step_error(tmp_path):
    """A step returning fatal=True must stop the pipeline immediately."""
    s1 = tmp_path / "s1" / "run.py"
    output_str = json.dumps({"error": "fatal error", "fatal": True})
    _write(s1, f"print({output_str!r})\n")

    s2 = tmp_path / "s2" / "run.py"
    output_str2 = json.dumps({"reply": "should not run", "error": None})
    _write(s2, f"print({output_str2!r})\n")

    m1 = _meta("step1", s1)
    m2 = _meta("step2", s2)
    registry = MagicMock(spec=SkillRegistry)
    registry.get.side_effect = lambda n: {"step1": m1, "step2": m2}[n]

    pipeline = SkillPipeline(registry=registry)
    result = await pipeline.run(["step1", "step2"], message="hi")

    assert "step1" in result["stage_results"]
    # step2 must NOT have run
    assert "step2" not in result["stage_results"]


@pytest.mark.asyncio
async def test_run_skill_configs_passed_to_step(tmp_path):
    """skill_configs dict is passed as 'config' in the step input."""
    script = tmp_path / "run.py"
    _write(
        script,
        "import json, sys\n"
        "d = json.loads(sys.stdin.read())\n"
        "print(json.dumps({'config_received': d.get('config', {}), 'error': None}))\n",
    )

    meta = _meta("config-skill", script)
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    pipeline = SkillPipeline(registry=registry)
    result = await pipeline.run(
        ["config-skill"],
        message="test",
        skill_configs={"config-skill": {"model": "haiku", "threshold": 0.8}},
    )

    stage = result["stage_results"]["config-skill"]
    assert stage["config_received"]["model"] == "haiku"
    assert stage["config_received"]["threshold"] == 0.8
