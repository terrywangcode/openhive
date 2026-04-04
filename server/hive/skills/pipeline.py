"""SkillPipeline — serial skill execution engine (stdin/stdout subprocess protocol).

Skills are stateless Python scripts. Input and output are JSON over stdin/stdout.
No checkpointing — if a step fails, the pipeline stops and returns an error.

Input envelope per step:
    {"message": str, "context": dict, "config": dict, "stage_results": dict}

Output expected from each step:
    {"result": any, "error": str|null, ...}  (extra keys allowed and forwarded)
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path
from typing import Any

import structlog

from hive.errors import SkillError
from hive.runtime.command_runner import CommandRunner, CommandRunSnapshot, CommandRunSpec
from hive.skills.registry import SkillMeta, SkillRegistry

logger = structlog.get_logger("hive.skills.pipeline")

_DEFAULT_TIMEOUT = 30  # seconds per skill step


class SkillPipeline:
    """Executes skills as subprocesses in serial order.

    Each skill receives the accumulated ``stage_results`` from previous steps,
    enabling classifiers to pass intent to routers, routers to select handlers, etc.
    """

    def __init__(
        self,
        registry: SkillRegistry | None = None,
        timeout: int = _DEFAULT_TIMEOUT,
        command_runner: CommandRunner | None = None,
    ):
        self.registry = registry or SkillRegistry()
        self.timeout = timeout
        self._command_runner = command_runner or CommandRunner()

    async def run(
        self,
        skill_names: list[str],
        message: str,
        context: dict | None = None,
        skill_configs: dict[str, dict] | None = None,
        skill_versions: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Run a list of skills in order.

        Args:
            skill_names: Ordered skill names to execute.
            message: The original user message text.
            context: Ambient context dict (group_id, sender, etc.).
            skill_configs: Per-skill config overrides keyed by skill name.
            skill_versions: Per-skill pinned version keyed by skill name.
                            Defaults to ``"latest"`` for any skill not listed.

        Returns:
            Dict with ``stage_results`` (per-step output) and ``final_result``
            (last non-error step's result).

        Raises:
            SkillError: if a required skill is not found or a step times out.
        """
        ctx = context or {}
        configs = skill_configs or {}
        versions = skill_versions or {}
        stage_results: dict[str, Any] = {}

        for skill_name in skill_names:
            meta = self.registry.get(skill_name, version=versions.get(skill_name, "latest"))
            input_data = {
                "message": message,
                "context": ctx,
                "config": configs.get(skill_name, {}),
                "stage_results": stage_results,
            }

            step_result = await self._run_step(meta, input_data)
            stage_results[skill_name] = step_result

            if step_result.get("error"):
                logger.warning(
                    "pipeline.step_error",
                    skill=skill_name,
                    error=step_result["error"],
                )
                # Non-fatal: continue pipeline unless it's a hard failure
                if step_result.get("fatal", False):
                    break

        # final_result = last step's result
        final = stage_results.get(skill_names[-1], {}) if skill_names else {}
        return {"stage_results": stage_results, "final_result": final}

    async def run_skill(
        self,
        skill_name: str,
        input_data: dict,
        scope=None,
        version: str = "latest",
    ) -> dict[str, Any]:
        """Run a single skill directly (used by RunSkillTool).

        Args:
            skill_name: Name of the skill to run.
            input_data: Raw input dict (passed directly to the script).
            scope: AgentScope (unused in MVP, reserved for sandbox checks).
            version: Pinned version to run, defaults to ``"latest"``.

        Returns:
            The parsed JSON output from the skill script.
        """
        meta = self.registry.get(skill_name, version=version)
        return await self._run_step(meta, input_data)

    async def _run_step(self, meta: SkillMeta, input_data: dict) -> dict[str, Any]:
        """Execute one skill script as a subprocess.

        Returns the parsed JSON result, or an error dict on failure.
        """
        input_json = json.dumps(input_data, ensure_ascii=False)
        command = self._build_command(meta)

        # Network isolation: wrap with unshare --net on Linux for skills that
        # declare network_access=False (the safe default).  No-op on macOS/CI
        # because unshare is Linux-only.
        try:
            snapshot = await self._run_command(
                command=command,
                input_json=input_json,
                cwd=Path.cwd(),
            )
            if snapshot.timed_out:
                logger.error("pipeline.step_timeout", skill=meta.name, timeout=self.timeout)
                raise SkillError(f"Skill '{meta.name}' timed out after {self.timeout}s")
            if snapshot.exit_code != 0:
                err_msg = snapshot.stderr.strip()
                logger.error(
                    "pipeline.subprocess_failed",
                    skill=meta.name,
                    returncode=snapshot.exit_code,
                    stderr=err_msg[:200],
                )
                return {
                    "error": f"Skill '{meta.name}' exited with code {snapshot.exit_code}: {err_msg[:100]}"
                }

            raw = snapshot.stdout.strip()
            if not raw:
                return {"error": f"Skill '{meta.name}' produced no output"}

            try:
                result = json.loads(raw)
            except json.JSONDecodeError as exc:
                return {"error": f"Skill '{meta.name}' returned invalid JSON: {exc}"}

            logger.info("pipeline.step_ok", skill=meta.name)
            return result

        except SkillError:
            raise
        except Exception as exc:
            logger.error("pipeline.step_exception", skill=meta.name, error=str(exc))
            return {"error": f"Skill '{meta.name}' raised an exception: {exc}"}

    @staticmethod
    def _build_command(meta: SkillMeta) -> list[str]:
        import sys as _sys

        base_cmd = ["python3", str(meta.script_path)]
        if _sys.platform == "linux" and not meta.network_access and not os.getenv("CI"):
            return ["unshare", "--net", "--", *base_cmd]
        return base_cmd

    async def _run_command(
        self,
        *,
        command: list[str],
        input_json: str,
        cwd: Path,
    ) -> CommandRunSnapshot:
        with tempfile.TemporaryDirectory(prefix="openhive-skill-run-") as tmpdir:
            runtime_dir = Path(tmpdir)
            stdin_path = runtime_dir / "input.json"
            stdin_path.write_text(input_json, encoding="utf-8")
            handle = await self._command_runner.start(
                CommandRunSpec(
                    command=command,
                    cwd=str(cwd),
                    stdin_path=str(stdin_path),
                    stdout_path=str(runtime_dir / "stdout.log"),
                    stderr_path=str(runtime_dir / "stderr.log"),
                    result_path=str(runtime_dir / "result.json"),
                    pid_path=str(runtime_dir / "pid"),
                    cancel_path=str(runtime_dir / "cancel"),
                    timeout_path=str(runtime_dir / "timeout"),
                    timeout_seconds=self.timeout,
                )
            )

            deadline = asyncio.get_running_loop().time() + self.timeout + 5
            snapshot = await self._command_runner.snapshot(handle)
            while snapshot.state == "running" and asyncio.get_running_loop().time() < deadline:
                await asyncio.sleep(0.05)
                snapshot = await self._command_runner.snapshot(handle)
            return snapshot
