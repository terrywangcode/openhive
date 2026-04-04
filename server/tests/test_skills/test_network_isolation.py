"""Tests for Skill network isolation — issue #26.

Verifies:
  #26-a  SkillMeta has network_access field (default False), parsed from SKILL.md
  #26-b  SkillPipeline._run_step prepends unshare --net on Linux for non-network skills
  #26-c  Skills with network_access: true in SKILL.md do NOT get unshare prepended
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime
from textwrap import dedent
from unittest.mock import MagicMock, patch

import pytest

from hive.runtime.command_runner import CommandRunHandle, CommandRunSnapshot


@dataclass
class _FakeCommandRunner:
    captured: list[list[str]]

    async def start(self, spec):
        self.captured.append(list(spec.command))
        return CommandRunHandle(
            run_id="run_1",
            pid=123,
            command=list(spec.command),
            cwd=spec.cwd,
            stdout_path=spec.stdout_path,
            stderr_path=spec.stderr_path,
            result_path=spec.result_path,
            pid_path=spec.pid_path,
            cancel_path=spec.cancel_path,
            timeout_path=spec.timeout_path,
            started_at=datetime(2026, 4, 3, 12, 0, 0),
        )

    async def snapshot(self, handle):
        return CommandRunSnapshot(
            run_id=handle.run_id,
            pid=handle.pid,
            exit_code=0,
            state="completed",
            stdout='{"result": "ok"}',
            stderr="",
            duration_ms=1,
            timed_out=False,
            interrupted=False,
            started_at=handle.started_at,
            updated_at=handle.started_at,
        )


def test_skill_meta_has_network_access_field():
    """SkillMeta dataclass must have a network_access field defaulting to False."""
    from hive.skills.registry import SkillMeta

    assert hasattr(SkillMeta, "__dataclass_fields__"), "SkillMeta must be a dataclass"
    assert "network_access" in SkillMeta.__dataclass_fields__, (
        "SkillMeta is missing 'network_access' field (issue #26-a)"
    )
    default = SkillMeta.__dataclass_fields__["network_access"].default
    assert default is False, f"network_access default must be False, got {default!r}"


def test_skill_registry_parses_network_access_false(tmp_path):
    """SKILL.md without network_access → SkillMeta.network_access == False."""
    from hive.skills.registry import SkillRegistry

    skill_dir = tmp_path / "my-skill"
    skill_dir.mkdir()
    (skill_dir / "scripts").mkdir()
    (skill_dir / "scripts" / "run.py").write_text("print('ok')")
    (skill_dir / "SKILL.md").write_text(dedent("""\
        ---
        name: my-skill
        version: 1.0.0
        description: Test skill
        skill_type: handler
        ---
        # my-skill
    """))

    registry = SkillRegistry(skills_root=tmp_path)
    meta = registry.get("my-skill")
    assert meta.network_access is False


def test_skill_registry_parses_network_access_true(tmp_path):
    """SKILL.md with network_access: true → SkillMeta.network_access == True."""
    from hive.skills.registry import SkillRegistry

    skill_dir = tmp_path / "net-skill"
    skill_dir.mkdir()
    (skill_dir / "scripts").mkdir()
    (skill_dir / "scripts" / "run.py").write_text("print('ok')")
    (skill_dir / "SKILL.md").write_text(dedent("""\
        ---
        name: net-skill
        version: 1.0.0
        description: Network skill
        skill_type: handler
        network_access: true
        ---
        # net-skill
    """))

    registry = SkillRegistry(skills_root=tmp_path)
    meta = registry.get("net-skill")
    assert meta.network_access is True


@pytest.mark.asyncio
@pytest.mark.skipif(sys.platform != "linux", reason="unshare only on Linux")
async def test_pipeline_prepends_unshare_for_non_network_skill(tmp_path):
    """On Linux local dev, _run_step prepends unshare --net -- for isolated skills."""
    from hive.skills.pipeline import SkillPipeline
    from hive.skills.registry import SkillMeta

    mock_meta = MagicMock(spec=SkillMeta)
    mock_meta.name = "isolated-skill"
    mock_meta.script_path = tmp_path / "run.py"
    mock_meta.network_access = False

    captured_cmd: list[list[str]] = []

    pipeline = SkillPipeline(command_runner=_FakeCommandRunner(captured_cmd))
    with patch.dict("os.environ", {}, clear=True):
        await pipeline._run_step(mock_meta, {"message": "test"})

    assert captured_cmd, "subprocess was not called"
    cmd = captured_cmd[0]
    assert cmd[:3] == ["unshare", "--net", "--"], (
        f"Expected unshare --net -- prefix, got: {cmd[:3]}"
    )


@pytest.mark.asyncio
@pytest.mark.skipif(sys.platform != "linux", reason="CI branch only matters on Linux")
async def test_pipeline_skips_unshare_for_non_network_skill_in_ci(tmp_path):
    """On Linux CI, _run_step skips unshare so hosted runners stay compatible."""
    from hive.skills.pipeline import SkillPipeline
    from hive.skills.registry import SkillMeta

    mock_meta = MagicMock(spec=SkillMeta)
    mock_meta.name = "isolated-skill-ci"
    mock_meta.script_path = tmp_path / "run.py"
    mock_meta.network_access = False

    captured_cmd: list[list[str]] = []

    pipeline = SkillPipeline(command_runner=_FakeCommandRunner(captured_cmd))
    with patch.dict("os.environ", {"CI": "true"}, clear=False):
        await pipeline._run_step(mock_meta, {"message": "test"})

    assert captured_cmd
    assert captured_cmd[0][:2] == ["python3", str(mock_meta.script_path)]


@pytest.mark.asyncio
async def test_pipeline_no_unshare_for_network_skill(tmp_path):
    """Skills with network_access=True never get unshare prefix (on any platform)."""
    from hive.skills.pipeline import SkillPipeline
    from hive.skills.registry import SkillMeta

    mock_meta = MagicMock(spec=SkillMeta)
    mock_meta.name = "network-skill"
    mock_meta.script_path = tmp_path / "run.py"
    mock_meta.network_access = True

    captured_cmd: list[list[str]] = []

    pipeline = SkillPipeline(command_runner=_FakeCommandRunner(captured_cmd))
    await pipeline._run_step(mock_meta, {"message": "test"})

    assert captured_cmd
    cmd = captured_cmd[0]
    assert "unshare" not in cmd, f"Expected no unshare for network skill, got: {cmd}"


@pytest.mark.asyncio
@pytest.mark.skipif(sys.platform == "linux", reason="tests non-Linux no-op")
async def test_pipeline_no_unshare_on_non_linux(tmp_path):
    """On non-Linux platforms, unshare is never prepended."""
    from hive.skills.pipeline import SkillPipeline
    from hive.skills.registry import SkillMeta

    mock_meta = MagicMock(spec=SkillMeta)
    mock_meta.name = "isolated-skill-mac"
    mock_meta.script_path = tmp_path / "run.py"
    mock_meta.network_access = False

    captured_cmd: list[list[str]] = []

    pipeline = SkillPipeline(command_runner=_FakeCommandRunner(captured_cmd))
    await pipeline._run_step(mock_meta, {"message": "test"})

    assert captured_cmd
    assert "unshare" not in captured_cmd[0], "unshare must not appear on non-Linux"
