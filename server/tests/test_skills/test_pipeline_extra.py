"""Additional SkillPipeline coverage — error propagation, fatal steps, edge cases."""

import json
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.errors import SkillError
from hive.runtime.command_runner import CommandRunHandle, CommandRunSnapshot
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


def _render(value: object) -> str:
    return json.dumps(value, sort_keys=True, default=str)


def _handle(run_id: str = "cmd_1", pid: int = 321) -> CommandRunHandle:
    return CommandRunHandle(
        run_id=run_id,
        pid=pid,
        command=["python3", "/tmp/skill.py"],
        cwd="/tmp",
        stdout_path="/tmp/stdout.log",
        stderr_path="/tmp/stderr.log",
        result_path="/tmp/result.json",
        pid_path="/tmp/pid",
        cancel_path="/tmp/cancel",
        timeout_path="/tmp/timeout",
        started_at=datetime(2026, 4, 4, 12, 0, 0),
    )


def _snapshot(
    *,
    run_id: str = "cmd_1",
    pid: int = 321,
    exit_code: int | None = 0,
    state: str = "completed",
    stdout: str = '{"result": "ok", "error": null}',
    stderr: str = "",
    duration_ms: int = 42,
    timed_out: bool = False,
    interrupted: bool = False,
) -> CommandRunSnapshot:
    now = datetime(2026, 4, 4, 12, 0, 1)
    return CommandRunSnapshot(
        run_id=run_id,
        pid=pid,
        exit_code=exit_code,
        state=state,
        stdout=stdout,
        stderr=stderr,
        duration_ms=duration_ms,
        timed_out=timed_out,
        interrupted=interrupted,
        started_at=datetime(2026, 4, 4, 12, 0, 0),
        updated_at=now,
    )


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
    """If CommandRunner.start raises (e.g. PermissionError), return an error dict."""
    meta = _meta("broken-skill", Path("/nonexistent/run.py"))
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    command_runner = MagicMock()
    command_runner.start = AsyncMock(side_effect=PermissionError("Permission denied"))
    command_runner.snapshot = AsyncMock()
    pipeline = SkillPipeline(registry=registry, command_runner=command_runner)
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
    registry.get.side_effect = lambda n, **kw: {"step1": m1, "step2": m2}[n]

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
    registry.get.side_effect = lambda n, **kw: {"step1": m1, "step2": m2}[n]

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


@pytest.mark.asyncio
async def test_run_skill_emits_structured_lifecycle_events():
    meta = SkillMeta(
        name="eventful-skill",
        metadata_version=2,
        version="1.0.0",
        description="test",
        skill_type="handler",
        script_path=Path("/tmp/skill.py"),
        required_credentials=["FEISHU_APP_ID"],
        required_tools=["keeper_proxy"],
        safe_for_parallel=True,
        estimated_cost="medium",
        preferred_model="claude-haiku-4-5-20251001",
        produces_artifacts=True,
        artifact_types=["report_markdown"],
        capabilities=["delivery"],
        provenance="builtin",
    )
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    command_runner = MagicMock()
    command_runner.start = AsyncMock(return_value=_handle())
    command_runner.snapshot = AsyncMock(return_value=_snapshot())

    events: list[tuple[str, dict[str, object]]] = []

    async def sink(event_type: str, payload: dict[str, object]) -> None:
        events.append((event_type, payload))

    pipeline = SkillPipeline(registry=registry, command_runner=command_runner, event_sink=sink)
    result = await pipeline.run_skill("eventful-skill", {"message": "hello"}, tool_use_id="tool_1")

    assert result["result"] == "ok"
    assert [event_type for event_type, _ in events] == [
        "skill_scheduled",
        "skill_subprocess_started",
        "skill_subprocess_completed",
    ]
    assert events[0][1]["skill_name"] == "eventful-skill"
    assert events[0][1]["skill_metadata_version"] == 2
    assert events[0][1]["required_credentials"] == ["FEISHU_APP_ID"]
    assert events[0][1]["required_tools"] == ["keeper_proxy"]
    assert events[0][1]["safe_for_parallel"] is True
    assert events[0][1]["produces_artifacts"] is True
    assert events[0][1]["artifact_types"] == ["report_markdown"]
    assert events[1][1]["subprocess_run_id"] == "cmd_1"
    assert "command" not in events[1][1]
    subprocess_metadata = events[1][1]["subprocess"]
    assert isinstance(subprocess_metadata, dict)
    assert subprocess_metadata["tool_use_id"] == "tool_1"
    assert subprocess_metadata["subprocess_run_id"] == "cmd_1"
    assert subprocess_metadata["env_policy_mode"] == "skill_subprocess_minimal"
    assert events[2][1]["subprocess"]["env_policy_mode"] == "skill_subprocess_minimal"
    assert events[2][1]["tool_use_id"] == "tool_1"
    spec = command_runner.start.await_args.args[0]
    assert spec.inherit_parent_env is False


@pytest.mark.asyncio
async def test_run_skill_emits_timeout_event_before_raising():
    meta = _meta("slow-skill", Path("/tmp/slow.py"))
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    command_runner = MagicMock()
    command_runner.start = AsyncMock(return_value=_handle(run_id="cmd_timeout"))
    command_runner.snapshot = AsyncMock(
        return_value=_snapshot(
            run_id="cmd_timeout",
            exit_code=None,
            state="failed",
            stdout="",
            stderr="",
            duration_ms=1_000,
            timed_out=True,
        )
    )

    events: list[tuple[str, dict[str, object]]] = []

    async def sink(event_type: str, payload: dict[str, object]) -> None:
        events.append((event_type, payload))

    pipeline = SkillPipeline(registry=registry, command_runner=command_runner, event_sink=sink, timeout=1)

    with pytest.raises(SkillError, match="timed out"):
        await pipeline.run_skill("slow-skill", {"message": "hello"}, tool_use_id="tool_2")

    assert [event_type for event_type, _ in events] == [
        "skill_scheduled",
        "skill_subprocess_started",
        "skill_subprocess_timed_out",
    ]
    assert events[-1][1]["subprocess_run_id"] == "cmd_timeout"


@pytest.mark.asyncio
async def test_run_skill_failure_event_summarizes_large_output_without_secret_values():
    sentinel = "sk-openhive-sentinel-secret-1234567890"
    meta = _meta("noisy-skill", Path("/tmp/noisy.py"))
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    command_runner = MagicMock()
    command_runner.start = AsyncMock(return_value=_handle(run_id="cmd_noisy"))
    command_runner.snapshot = AsyncMock(
        return_value=_snapshot(
            run_id="cmd_noisy",
            exit_code=1,
            state="failed",
            stdout="stdout-head\n" + ("x" * 2_000) + f"\ntoken={sentinel}",
            stderr=f"secret={sentinel}\n" + ("y" * 2_000) + "\nstderr-tail",
            duration_ms=123,
        )
    )
    events: list[tuple[str, dict[str, object]]] = []

    async def sink(event_type: str, payload: dict[str, object]) -> None:
        events.append((event_type, payload))

    pipeline = SkillPipeline(registry=registry, command_runner=command_runner, event_sink=sink)
    result = await pipeline.run_skill("noisy-skill", {"message": "hello"})

    assert result["error"].startswith("Skill 'noisy-skill' exited with code 1")
    rendered_result = _render(result)
    rendered_events = _render(events)
    assert sentinel not in rendered_result
    assert sentinel not in rendered_events
    failure_event = events[-1][1]
    output_summary = failure_event["output_summary"]
    assert isinstance(output_summary, dict)
    stdout_summary = output_summary["stdout"]
    stderr_summary = output_summary["stderr"]
    assert isinstance(stdout_summary, dict)
    assert isinstance(stderr_summary, dict)
    assert stdout_summary["truncated"] is True
    assert stderr_summary["truncated"] is True
    assert stdout_summary["size_chars"] > len(str(stdout_summary["preview"]))
    assert stderr_summary["size_chars"] > len(str(stderr_summary["preview"]))


@pytest.mark.asyncio
async def test_run_skill_invalid_json_event_includes_bounded_output_summary():
    meta = _meta("invalid-json-skill", Path("/tmp/invalid.py"))
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    command_runner = MagicMock()
    command_runner.start = AsyncMock(return_value=_handle(run_id="cmd_invalid"))
    command_runner.snapshot = AsyncMock(
        return_value=_snapshot(
            run_id="cmd_invalid",
            stdout="not-json\n" + ("z" * 2_000),
            stderr="parser warning\n" + ("w" * 2_000),
        )
    )
    events: list[tuple[str, dict[str, object]]] = []

    async def sink(event_type: str, payload: dict[str, object]) -> None:
        events.append((event_type, payload))

    pipeline = SkillPipeline(registry=registry, command_runner=command_runner, event_sink=sink)
    result = await pipeline.run_skill("invalid-json-skill", {"message": "hello"})

    assert "invalid JSON" in result["error"]
    failure_event = events[-1][1]
    assert failure_event["reason"] == "invalid_json"
    output_summary = failure_event["output_summary"]
    assert isinstance(output_summary, dict)
    stdout_summary = output_summary["stdout"]
    assert isinstance(stdout_summary, dict)
    assert stdout_summary["truncated"] is True
    assert "not-json" in str(stdout_summary["preview"])


@pytest.mark.asyncio
async def test_run_skill_uses_timeout_hint_from_metadata():
    meta = SkillMeta(
        name="timed-skill",
        metadata_version=1,
        version="1.0.0",
        description="test",
        skill_type="handler",
        script_path=Path("/tmp/timed.py"),
        timeout_seconds=75,
    )
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = meta

    command_runner = MagicMock()
    command_runner.start = AsyncMock(return_value=_handle(run_id="cmd_timed"))
    command_runner.snapshot = AsyncMock(return_value=_snapshot(run_id="cmd_timed"))

    pipeline = SkillPipeline(registry=registry, command_runner=command_runner, timeout=10)
    result = await pipeline.run_skill("timed-skill", {"message": "hello"})

    assert result["result"] == "ok"
    spec = command_runner.start.await_args.args[0]
    assert spec.timeout_seconds == 75
