#!/usr/bin/env python3
"""Execute one external benchmark case through a configurable runner profile."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import ensure_directory, repo_root, resolve_repo_path, slugify  # noqa: E402


def run_external_case(
    *,
    case_file: Path,
    profile_path: Path,
    root: Path | None = None,
) -> dict[str, Any]:
    base = repo_root() if root is None else root
    case = json.loads(case_file.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    benchmark = _require_string(case.get("benchmark"), "benchmark")
    benchmark_case_id = _require_string(case.get("benchmark_case_id"), "benchmark_case_id")

    artifact_dir = ensure_directory(
        base / ".artifacts" / "evals" / "external_cases" / benchmark / slugify(benchmark_case_id)
    )
    output_file = artifact_dir / "output.json"
    result_file = artifact_dir / "result.json"
    context = _template_context(
        case=case,
        case_file=case_file,
        profile_path=profile_path,
        output_file=output_file,
        result_file=result_file,
        root=base,
    )

    mode = profile.get("mode", "subprocess")
    executor = _run_profile_step(
        step=profile,
        context=context,
        default_mode=mode,
        root=base,
    )
    payload: dict[str, Any] = {
        "benchmark": benchmark,
        "benchmark_case_id": benchmark_case_id,
        "executor": executor,
        "artifact_dir": str(artifact_dir),
        "output_file": str(output_file),
        "result_file": str(result_file),
    }
    if executor["returncode"] != 0:
        result_file.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
        return payload

    judge_profile = profile.get("judge")
    if isinstance(judge_profile, dict):
        payload["judge"] = _run_profile_step(
            step=judge_profile,
            context=context,
            default_mode=judge_profile.get("mode", "subprocess"),
            root=base,
        )
    result_file.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
    return payload


def _run_profile_step(
    *,
    step: dict[str, Any],
    context: dict[str, str],
    default_mode: str,
    root: Path,
) -> dict[str, Any]:
    mode = _require_string(step.get("mode", default_mode), "mode")
    if mode == "noop":
        output_path = Path(context["output_file"])
        ensure_directory(output_path.parent)
        output_path.write_text(json.dumps({"status": "noop", "case": context["case_file"]}, indent=2), encoding="utf-8")
        return {"mode": "noop", "returncode": 0}

    if mode != "subprocess":
        raise ValueError(f"Unsupported external-case profile mode: {mode}")

    command = step.get("command")
    if not isinstance(command, list) or not command:
        raise ValueError("External-case subprocess profile requires a non-empty command list.")
    rendered_command = [_render_template(_require_string(item, "command item"), context) for item in command]

    cwd_raw = _render_template(_require_string(step.get("cwd", "."), "cwd"), context)
    cwd = resolve_repo_path(cwd_raw, root=root)
    env = os.environ.copy()
    profile_env = step.get("env", {})
    if not isinstance(profile_env, dict):
        raise ValueError("External-case profile env must be an object.")
    for key, value in profile_env.items():
        env[_require_string(key, "env key")] = _render_template(_require_string(value, f"env[{key}]"), context)

    completed = subprocess.run(
        rendered_command,
        cwd=cwd,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    return {
        "mode": "subprocess",
        "cwd": str(cwd),
        "command": rendered_command,
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
    }


def _template_context(
    *,
    case: dict[str, Any],
    case_file: Path,
    profile_path: Path,
    output_file: Path,
    result_file: Path,
    root: Path,
) -> dict[str, str]:
    metadata = case.get("metadata", {})
    if not isinstance(metadata, dict):
        metadata = {}
    context = {
        "case_file": str(case_file),
        "profile_path": str(profile_path),
        "output_file": str(output_file),
        "result_file": str(result_file),
        "repo_root": str(root),
        "benchmark": _require_string(case.get("benchmark"), "benchmark"),
        "benchmark_case_id": _require_string(case.get("benchmark_case_id"), "benchmark_case_id"),
        "title": _require_string(case.get("title"), "title"),
        "prompt": _require_string(case.get("prompt"), "prompt"),
    }
    for key, value in metadata.items():
        if isinstance(key, str) and isinstance(value, (str, int, float, bool)):
            context[f"meta_{key}"] = str(value)
    return context


def _render_template(template: str, context: dict[str, str]) -> str:
    try:
        return template.format(**context)
    except KeyError as exc:
        missing = exc.args[0]
        raise ValueError(f"Template references unknown key '{missing}': {template}") from exc


def _require_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"Expected non-empty string for {field_name}")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-file", required=True, help="Path to the benchmark case artifact JSON.")
    parser.add_argument("--profile", required=True, help="Path to the execution profile JSON.")
    args = parser.parse_args(argv)

    payload = run_external_case(
        case_file=resolve_repo_path(args.case_file),
        profile_path=resolve_repo_path(args.profile),
    )
    print(json.dumps(payload, indent=2, ensure_ascii=True))
    judge = payload.get("judge")
    if isinstance(judge, dict) and judge.get("returncode", 0) != 0:
        return int(judge["returncode"])
    return int(payload["executor"]["returncode"])


if __name__ == "__main__":
    raise SystemExit(main())

