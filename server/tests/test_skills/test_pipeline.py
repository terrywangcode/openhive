"""Tests for SkillPipeline — subprocess execution and serial chaining."""

import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.errors import SkillError
from hive.skills.pipeline import SkillPipeline
from hive.skills.registry import SkillMeta, SkillRegistry


def _make_meta(name: str, script_path: Path) -> SkillMeta:
    return SkillMeta(
        name=name,
        version="1.0.0",
        description="test",
        skill_type="handler",
        script_path=script_path,
    )


def _write_script(path: Path, output: dict) -> None:
    """Write a script that prints a fixed JSON output."""
    # Embed the JSON as a pre-encoded Python string literal so null/true/false
    # do not become invalid Python identifiers.
    output_str = json.dumps(output, ensure_ascii=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"print({output_str!r})\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# run_skill
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_run_skill_returns_parsed_json(tmp_path):
    script = tmp_path / "scripts" / "run.py"
    _write_script(script, {"result": "42", "error": None})

    meta = _make_meta("test-skill", script)
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    pipeline = SkillPipeline(registry=registry)
    result = await pipeline.run_skill("test-skill", {"message": "hello"})

    assert result["result"] == "42"
    assert result["error"] is None


@pytest.mark.asyncio
async def test_run_skill_returns_error_on_nonzero_exit(tmp_path):
    script = tmp_path / "scripts" / "run.py"
    script.parent.mkdir(parents=True)
    script.write_text("import sys; sys.exit(1)\n", encoding="utf-8")

    meta = _make_meta("fail-skill", script)
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    pipeline = SkillPipeline(registry=registry)
    result = await pipeline.run_skill("fail-skill", {})
    assert "error" in result
    assert result["error"]


@pytest.mark.asyncio
async def test_run_skill_returns_error_on_invalid_json(tmp_path):
    script = tmp_path / "scripts" / "run.py"
    script.parent.mkdir(parents=True)
    script.write_text("print('not json')\n", encoding="utf-8")

    meta = _make_meta("bad-output", script)
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    pipeline = SkillPipeline(registry=registry)
    result = await pipeline.run_skill("bad-output", {})
    assert "error" in result


@pytest.mark.asyncio
async def test_run_skill_timeout_raises_skill_error(tmp_path):
    script = tmp_path / "scripts" / "run.py"
    script.parent.mkdir(parents=True)
    script.write_text("import time; time.sleep(100)\n", encoding="utf-8")

    meta = _make_meta("slow-skill", script)
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    pipeline = SkillPipeline(registry=registry, timeout=1)
    with pytest.raises(SkillError, match="timed out"):
        await pipeline.run_skill("slow-skill", {})


# ---------------------------------------------------------------------------
# run (full pipeline)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_run_passes_stage_results_between_steps(tmp_path):
    # Step 1: outputs {"step1": "done"}
    s1 = tmp_path / "s1" / "run.py"
    _write_script(s1, {"step1": "done", "error": None})

    # Step 2: reads stage_results and echoes step1's output
    s2 = tmp_path / "s2" / "run.py"
    s2.parent.mkdir(parents=True)
    s2.write_text(
        "import json, sys\n"
        "d = json.loads(sys.stdin.read())\n"
        "prev = d.get('stage_results', {}).get('skill-1', {})\n"
        "print(json.dumps({'received': prev.get('step1'), 'error': None}))\n",
        encoding="utf-8",
    )

    m1 = _make_meta("skill-1", s1)
    m2 = _make_meta("skill-2", s2)

    registry = MagicMock(spec=SkillRegistry)
    registry.get.side_effect = lambda name: {"skill-1": m1, "skill-2": m2}[name]

    pipeline = SkillPipeline(registry=registry)
    result = await pipeline.run(["skill-1", "skill-2"], message="test")

    assert result["stage_results"]["skill-1"]["step1"] == "done"
    assert result["stage_results"]["skill-2"]["received"] == "done"


@pytest.mark.asyncio
async def test_run_final_result_is_last_step_output(tmp_path):
    script = tmp_path / "scripts" / "run.py"
    _write_script(script, {"reply": "hello", "error": None})

    meta = _make_meta("only-skill", script)
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    pipeline = SkillPipeline(registry=registry)
    result = await pipeline.run(["only-skill"], message="hi")

    assert result["final_result"]["reply"] == "hello"


@pytest.mark.asyncio
async def test_run_empty_skill_list_returns_empty(tmp_path):
    pipeline = SkillPipeline(registry=MagicMock(spec=SkillRegistry))
    result = await pipeline.run([], message="hi")
    assert result["stage_results"] == {}
    assert result["final_result"] == {}
