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
import inspect
import json
import os
import tempfile
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog

from hive.errors import SkillError
from hive.runtime.command_output import summarize_command_output
from hive.runtime.command_runner import CommandRunner, CommandRunSnapshot, CommandRunSpec
from hive.skills.registry import SkillMeta, SkillRegistry
from hive.tracing import span

logger = structlog.get_logger("hive.skills.pipeline")

_DEFAULT_TIMEOUT = 30  # seconds per skill step

type SkillRuntimeEventSink = Callable[[str, dict[str, object]], Awaitable[None] | None]


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _skill_timeout(meta: SkillMeta, default_timeout: int) -> int:
    timeout_resolver = getattr(meta, "effective_timeout_seconds", None)
    if callable(timeout_resolver):
        resolved_timeout = timeout_resolver(default_timeout)
        if isinstance(resolved_timeout, int):
            return resolved_timeout
    raw_timeout = getattr(meta, "timeout_seconds", None)
    return raw_timeout if isinstance(raw_timeout, int) else default_timeout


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
        event_sink: SkillRuntimeEventSink | None = None,
    ):
        self.registry = registry or SkillRegistry()
        self.timeout = timeout
        self._command_runner = command_runner or CommandRunner()
        self._event_sink = event_sink

    def bind_event_sink(self, event_sink: SkillRuntimeEventSink | None) -> None:
        """Attach or replace the structured runtime event sink."""
        self._event_sink = event_sink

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
            await self._emit_event("skill_scheduled", self._base_event_payload(meta=meta, tool_use_id=None))
            input_data = {
                "message": message,
                "context": ctx,
                "config": configs.get(skill_name, {}),
                "stage_results": stage_results,
            }

            step_result = await self._run_step(meta, input_data, tool_use_id=None)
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
        provenance: str | None = None,
        skill_path: str | None = None,
        tool_use_id: str | None = None,
    ) -> dict[str, Any]:
        """Run a single skill directly (used by RunSkillTool).

        Args:
            skill_name: Name of the skill to run.
            input_data: Raw input dict (passed directly to the script).
            scope: AgentScope (unused in MVP, reserved for sandbox checks).
            version: Pinned version to run, defaults to ``"latest"``.
            provenance: Optional source filter such as ``"builtin"`` or
                ``"project-local"``.

        Returns:
            The parsed JSON output from the skill script.
        """
        if skill_path:
            skill_md_path = Path(skill_path) / "SKILL.md"
            meta = SkillRegistry.parse_skill_file(
                skill_md_path,
                provenance=provenance or "builtin",
            )
        else:
            meta = self.registry.get(skill_name, version=version, provenance=provenance)
        await self._emit_event("skill_scheduled", self._base_event_payload(meta=meta, tool_use_id=tool_use_id))
        return await self._run_step(meta, input_data, tool_use_id=tool_use_id)

    async def _run_step(
        self,
        meta: SkillMeta,
        input_data: dict,
        *,
        tool_use_id: str | None = None,
    ) -> dict[str, Any]:
        """Execute one skill script as a subprocess.

        Returns the parsed JSON result, or an error dict on failure.
        """
        input_json = json.dumps(input_data, ensure_ascii=False)
        command = self._build_command(meta)
        timeout_seconds = _skill_timeout(meta, self.timeout)
        base_payload = self._base_event_payload(meta=meta, tool_use_id=tool_use_id)

        # Network isolation: wrap with unshare --net on Linux for skills that
        # declare network_access=False (the safe default).  No-op on macOS/CI
        # because unshare is Linux-only.
        async with span(
            "skill.execute",
            skill_name=meta.name,
            skill_version=getattr(meta, "version", "1.0.0"),
            tool_use_id=tool_use_id or "",
            network_access=meta.network_access,
        ):
            try:
                snapshot = await self._run_command(
                    meta=meta,
                    command=command,
                    input_json=input_json,
                    cwd=Path.cwd(),
                    tool_use_id=tool_use_id,
                    timeout_seconds=timeout_seconds,
                )
                snapshot_payload = self._snapshot_payload(snapshot)
                if snapshot.timed_out:
                    logger.error("pipeline.step_timeout", skill=meta.name, timeout=timeout_seconds)
                    await self._emit_event(
                        "skill_subprocess_timed_out",
                        {
                            **base_payload,
                            **snapshot_payload,
                            "output_summary": self._snapshot_output_summary(snapshot),
                            "error": f"Skill '{meta.name}' timed out after {timeout_seconds}s",
                        },
                    )
                    raise SkillError(f"Skill '{meta.name}' timed out after {timeout_seconds}s")
                if snapshot.exit_code != 0:
                    err_msg = self._safe_error_preview(snapshot.stderr.strip())
                    logger.error(
                        "pipeline.subprocess_failed",
                        skill=meta.name,
                        returncode=snapshot.exit_code,
                        stderr=err_msg[:200],
                    )
                    await self._emit_event(
                        "skill_subprocess_failed",
                        {
                            **base_payload,
                            **snapshot_payload,
                            "output_summary": self._snapshot_output_summary(snapshot),
                            "reason": "nonzero_exit",
                            "error": err_msg[:200],
                        },
                    )
                    return {"error": f"Skill '{meta.name}' exited with code {snapshot.exit_code}: {err_msg[:100]}"}

                raw = snapshot.stdout.strip()
                if not raw:
                    await self._emit_event(
                        "skill_subprocess_failed",
                        {
                            **base_payload,
                            **snapshot_payload,
                            "output_summary": self._snapshot_output_summary(snapshot),
                            "reason": "empty_output",
                            "error": f"Skill '{meta.name}' produced no output",
                        },
                    )
                    return {"error": f"Skill '{meta.name}' produced no output"}

                try:
                    result = json.loads(raw)
                except json.JSONDecodeError as exc:
                    await self._emit_event(
                        "skill_subprocess_failed",
                        {
                            **base_payload,
                            **snapshot_payload,
                            "output_summary": self._snapshot_output_summary(snapshot),
                            "reason": "invalid_json",
                            "error": str(exc),
                        },
                    )
                    return {"error": f"Skill '{meta.name}' returned invalid JSON: {exc}"}

                logger.info("pipeline.step_ok", skill=meta.name)
                await self._emit_event(
                    "skill_subprocess_completed",
                    {
                        **base_payload,
                        **snapshot_payload,
                        "result_keys": sorted(result.keys()),
                    },
                )
                return result

            except SkillError:
                raise
            except Exception as exc:
                logger.error("pipeline.step_exception", skill=meta.name, error=str(exc))
                await self._emit_event(
                    "skill_subprocess_failed",
                    {
                        **base_payload,
                        "reason": "exception",
                        "error": str(exc),
                    },
                )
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
        meta: SkillMeta,
        command: list[str],
        input_json: str,
        cwd: Path,
        tool_use_id: str | None,
        timeout_seconds: int,
    ) -> CommandRunSnapshot:
        with tempfile.TemporaryDirectory(prefix="openhive-skill-run-") as tmpdir:
            runtime_dir = Path(tmpdir)
            stdin_path = runtime_dir / "input.json"
            stdin_path.write_text(input_json, encoding="utf-8")
            async with span(
                "skill.subprocess",
                skill_name=meta.name,
                skill_version=getattr(meta, "version", "1.0.0"),
                tool_use_id=tool_use_id or "",
                argv=command,
                timeout_seconds=timeout_seconds,
                network_access=meta.network_access,
            ):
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
                        timeout_seconds=timeout_seconds,
                        inherit_parent_env=False,
                    )
                )
                await self._emit_event(
                    "skill_subprocess_started",
                    {
                        **self._base_event_payload(meta=meta, tool_use_id=tool_use_id),
                        "subprocess_run_id": handle.run_id,
                        "pid": handle.pid,
                        "cwd": str(cwd),
                        "timeout_seconds": timeout_seconds,
                        "env_policy": handle.env_policy.to_event_payload(),
                        "subprocess": {
                            "tool_use_id": tool_use_id,
                            "subprocess_run_id": handle.run_id,
                            "state": "running",
                            "pid": handle.pid,
                            "timeout_seconds": timeout_seconds,
                            "env_policy_mode": "skill_subprocess_minimal",
                            "command_name": Path(command[0]).name if command else "",
                        },
                    },
                )

                deadline = asyncio.get_running_loop().time() + timeout_seconds + 5
                snapshot = await self._command_runner.snapshot(handle)
                while snapshot.state == "running" and asyncio.get_running_loop().time() < deadline:
                    await asyncio.sleep(0.05)
                    snapshot = await self._command_runner.snapshot(handle)
                return snapshot

    @staticmethod
    def _base_event_payload(*, meta: SkillMeta, tool_use_id: str | None) -> dict[str, object]:
        return {
            "skill_name": getattr(meta, "name", ""),
            "skill_metadata_version": getattr(meta, "metadata_version", 1),
            "skill_version": getattr(meta, "version", "1.0.0"),
            "tool_use_id": tool_use_id,
            "pipeline_stage": getattr(meta, "pipeline_stage", None),
            "network_access": getattr(meta, "network_access", False),
            "required_credentials": list(getattr(meta, "required_credentials", [])),
            "required_tools": list(getattr(meta, "required_tools", [])),
            "timeout_seconds": getattr(meta, "timeout_seconds", None),
            "safe_for_parallel": getattr(meta, "safe_for_parallel", False),
            "estimated_cost": getattr(meta, "estimated_cost", "unknown"),
            "preferred_model": getattr(meta, "preferred_model", None),
            "produces_artifacts": getattr(meta, "produces_artifacts", False),
            "artifact_types": list(getattr(meta, "artifact_types", [])),
            "capabilities": list(getattr(meta, "capabilities", [])),
            "provenance": getattr(meta, "provenance", "local"),
            "emitted_at": _utc_now().isoformat(),
        }

    @staticmethod
    def _snapshot_payload(snapshot: CommandRunSnapshot) -> dict[str, object]:
        return {
            "subprocess_run_id": snapshot.run_id,
            "pid": snapshot.pid,
            "state": snapshot.state,
            "exit_code": snapshot.exit_code,
            "duration_ms": snapshot.duration_ms,
            "timed_out": snapshot.timed_out,
            "interrupted": snapshot.interrupted,
            "stdout_chars": len(snapshot.stdout),
            "stderr_chars": len(snapshot.stderr),
            "subprocess": {
                "subprocess_run_id": snapshot.run_id,
                "state": snapshot.state,
                "pid": snapshot.pid,
                "exit_code": snapshot.exit_code,
                "duration_ms": snapshot.duration_ms,
                "timed_out": snapshot.timed_out,
                "interrupted": snapshot.interrupted,
                "stdout_chars": len(snapshot.stdout),
                "stderr_chars": len(snapshot.stderr),
                "env_policy_mode": "skill_subprocess_minimal",
            },
        }

    @staticmethod
    def _snapshot_output_summary(snapshot: CommandRunSnapshot) -> dict[str, object]:
        return summarize_command_output(
            run_id=snapshot.run_id,
            state=snapshot.state,
            exit_code=snapshot.exit_code,
            stdout=snapshot.stdout,
            stderr=snapshot.stderr,
        ).as_metadata()

    @staticmethod
    def _safe_error_preview(text: str) -> str:
        summary = summarize_command_output(
            run_id="skill_error",
            state="failed",
            exit_code=None,
            stdout="",
            stderr=text,
            max_preview_chars=200,
            edge_chars=100,
        )
        return str(summary.stderr.preview)

    async def _emit_event(self, event_type: str, payload: dict[str, object]) -> None:
        if self._event_sink is None:
            return
        try:
            maybe_awaitable = self._event_sink(event_type, payload)
            if inspect.isawaitable(maybe_awaitable):
                await maybe_awaitable
        except Exception as exc:
            logger.warning("pipeline.event_sink_failed", event_type=event_type, error=str(exc))
