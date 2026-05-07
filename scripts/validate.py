#!/usr/bin/env python3
"""Unified validation entrypoint for OpenHive."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ValidationStep:
    name: str
    command: list[str]
    cwd: Path
    env: dict[str, str] | None = None
    load_repo_env: bool = False


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _backend_python(repo_root: Path) -> str:
    candidate = repo_root / "server/.venv/bin/python"
    if candidate.exists():
        return str(candidate)
    return shutil.which("python3") or sys.executable


def _parse_env_line(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    if stripped.startswith("export "):
        stripped = stripped.removeprefix("export ").strip()
    if "=" not in stripped:
        return None
    key, raw_value = stripped.split("=", 1)
    key = key.strip()
    if not key or not (key[0].isalpha() or key[0] == "_"):
        return None
    if not all(char.isalnum() or char == "_" for char in key):
        return None
    value = raw_value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        value = value[1:-1]
    return key, value


def _load_repo_env_file(repo_root: Path) -> dict[str, str]:
    env_path = repo_root / ".env"
    if not env_path.exists():
        return {}
    values: dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        parsed = _parse_env_line(line)
        if parsed is not None:
            key, value = parsed
            values[key] = value
    return values


def _base_steps(repo_root: Path) -> tuple[list[ValidationStep], list[ValidationStep]]:
    backend_root = repo_root / "server"
    web_root = repo_root / "web"
    backend_python = _backend_python(repo_root)

    backend_steps = [
        ValidationStep(
            name="Architecture lint",
            command=[backend_python, "scripts/lint_architecture.py"],
            cwd=backend_root,
        ),
        ValidationStep(
            name="Shared API contract sync",
            command=[backend_python, "scripts/check_api_contracts.py"],
            cwd=backend_root,
        ),
        ValidationStep(
            name="Backend Ruff",
            command=["uv", "run", "ruff", "check", "hive/", "tests/"],
            cwd=backend_root,
        ),
        ValidationStep(
            name="Backend tests",
            command=[backend_python, "-m", "pytest", "tests/", "-v", "--tb=short", "-m", "not integration"],
            cwd=backend_root,
        ),
    ]
    frontend_steps = [
        ValidationStep(
            name="Frontend lint",
            command=["npm", "run", "lint"],
            cwd=web_root,
        ),
        ValidationStep(
            name="Frontend tests",
            command=["npm", "run", "test"],
            cwd=web_root,
        ),
    ]
    return backend_steps, frontend_steps


def _ci_additive_steps(repo_root: Path) -> tuple[list[ValidationStep], list[ValidationStep]]:
    backend_root = repo_root / "server"
    web_root = repo_root / "web"
    backend_python = _backend_python(repo_root)

    backend_steps = [
        ValidationStep(
            name="Credential boundary acceptance",
            command=[backend_python, "-m", "pytest", "tests/test_acceptance/test_relay_secret_boundary.py", "-q"],
            cwd=backend_root,
        ),
    ]
    frontend_steps = [
        ValidationStep(
            name="Frontend typecheck",
            command=["npx", "tsc", "--noEmit"],
            cwd=web_root,
        )
    ]
    return backend_steps, frontend_steps


def _release_additive_steps(
    repo_root: Path,
    *,
    trust_boundary_scan_paths: Sequence[str],
) -> list[ValidationStep]:
    command = [_backend_python(repo_root), "scripts/verify/trust_boundary.py"]
    for path in trust_boundary_scan_paths:
        command.extend(["--scan-path", path])
    return [
        ValidationStep(
            name="Trust-boundary verification",
            command=command,
            cwd=repo_root,
        )
    ]


def _build_steps(
    repo_root: Path,
    *,
    mode: str,
    profile: str,
    scope: str,
    include_live_backend: bool,
    include_live_user_flow: bool,
    include_business_ops_readiness: bool,
    trust_boundary_scan_paths: Sequence[str],
) -> list[ValidationStep]:
    backend_steps, frontend_steps = _base_steps(repo_root)
    ci_backend_steps, ci_frontend_steps = _ci_additive_steps(repo_root)
    release_steps = _release_additive_steps(
        repo_root,
        trust_boundary_scan_paths=trust_boundary_scan_paths,
    )
    steps: list[ValidationStep] = []
    if scope in {"all", "backend"}:
        steps.extend(backend_steps)
        if profile in {"ci", "release"}:
            steps.extend(ci_backend_steps)
    if scope in {"all", "frontend"}:
        steps.extend(frontend_steps)
        if profile in {"ci", "release"}:
            steps.extend(ci_frontend_steps)
    if (mode == "full" or profile == "release") and scope in {"all", "frontend"}:
        steps.append(
            ValidationStep(
                name="Frontend build",
                command=["npm", "run", "build"],
                cwd=repo_root / "web",
            )
        )
    if profile == "release" and scope in {"all", "frontend"}:
        steps.append(
            ValidationStep(
                name="Frontend fixture-backed E2E regression",
                command=["npm", "run", "test:e2e"],
                cwd=repo_root / "web",
                env={"PLAYWRIGHT_REUSE_EXISTING_SERVER": "1"} if include_live_user_flow else None,
                load_repo_env=include_live_user_flow,
            )
        )
    if profile == "release" and scope == "all":
        steps.extend(release_steps)
        steps.append(
            ValidationStep(
                name="K8s manifests",
                command=["make", "k8s-validate"],
                cwd=repo_root,
            )
        )
    if include_live_backend and scope in {"all", "backend"}:
        steps.append(
            ValidationStep(
                name="Live API smoke",
                command=[_backend_python(repo_root), "scripts/verify/api_smoke.py"],
                cwd=repo_root,
                load_repo_env=True,
            )
        )
        backend_python = _backend_python(repo_root)
        steps.append(
            ValidationStep(
                name="Live backend integration smoke",
                command=[backend_python, "-m", "pytest", "tests/test_e2e/", "-v", "--tb=short", "-m", "integration"],
                cwd=repo_root / "server",
                load_repo_env=True,
            )
        )
    if include_live_user_flow and scope == "all":
        steps.append(
            ValidationStep(
                name="Live dashboard user-flow acceptance",
                command=["node", "scripts/verify/live_user_flow_acceptance.mjs"],
                cwd=repo_root,
                load_repo_env=True,
            )
        )
    if include_business_ops_readiness and scope in {"all", "backend"}:
        steps.append(
            ValidationStep(
                name="Business Operations live-proof readiness",
                command=[
                    _backend_python(repo_root),
                    "scripts/verify/business_ops_readiness.py",
                    "--env-file",
                    ".artifacts/business-operations-platform-live-proof/business-ops-proof.env",
                ],
                cwd=repo_root,
                load_repo_env=True,
            )
        )
    return steps


def _release_scope_requires_live_backend(*, profile: str, scope: str) -> bool:
    return profile == "release" and scope in {"all", "backend"}


def _run_step(step: ValidationStep) -> int:
    display_cwd = os.path.relpath(step.cwd, _repo_root())
    command_display = " ".join(step.command)
    print(f"\n==> {step.name}", flush=True)
    print(f"cwd: {display_cwd}", flush=True)
    print(f"cmd: {command_display}", flush=True)
    env = None
    if step.load_repo_env or step.env is not None:
        env = dict(os.environ)
        if step.load_repo_env:
            for key, value in _load_repo_env_file(_repo_root()).items():
                env.setdefault(key, value)
        if step.env is not None:
            env.update(step.env)
    completed = subprocess.run(step.command, cwd=step.cwd, check=False, env=env)
    return completed.returncode


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("quick", "full"), nargs="?", default="quick")
    parser.add_argument(
        "--profile",
        choices=("local", "ci", "release"),
        default="local",
        help="Choose the validation profile: local baseline, CI-ready, or release-oriented.",
    )
    parser.add_argument(
        "--scope",
        choices=("all", "backend", "frontend"),
        default="all",
        help="Limit validation to one repo area.",
    )
    parser.add_argument(
        "--include-live-backend",
        dest="include_live_backend",
        action="store_true",
        help=(
            "Run the live backend smoke lane (API smoke plus backend integration tests) "
            "that requires a running server and release-test credentials."
        ),
    )
    parser.add_argument(
        "--include-e2e",
        dest="include_live_backend",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--include-live-user-flow",
        action="store_true",
        help=(
            "Run the real browser-based dashboard acceptance flow against a live backend, "
            "dashboard, and sandbox. This implies `--include-live-backend` and requires "
            "full-scope validation."
        ),
    )
    parser.add_argument(
        "--include-business-ops-readiness",
        action="store_true",
        help=(
            "Report Business Operations live-proof readiness and exact environment blockers "
            "without printing credential values."
        ),
    )
    parser.add_argument(
        "--trust-boundary-scan-path",
        action="append",
        default=[],
        help=(
            "Optional file or directory to pass through to "
            "`scripts/verify/trust_boundary.py --scan-path` during release-profile runs. "
            "May be passed multiple times."
        ),
    )
    args = parser.parse_args(argv)
    include_live_backend = args.include_live_backend or args.include_live_user_flow

    if args.include_live_user_flow and args.scope != "all":
        print(
            "The live user-flow acceptance lane spans backend, frontend, and sandbox behavior. "
            "Re-run with `--scope all` or omit `--include-live-user-flow`.",
            flush=True,
        )
        return 2

    repo_root = _repo_root()
    steps = _build_steps(
        repo_root,
        mode=args.mode,
        profile=args.profile,
        scope=args.scope,
        include_live_backend=include_live_backend,
        include_live_user_flow=args.include_live_user_flow,
        include_business_ops_readiness=args.include_business_ops_readiness,
        trust_boundary_scan_paths=args.trust_boundary_scan_path,
    )

    if _release_scope_requires_live_backend(profile=args.profile, scope=args.scope) and not include_live_backend:
        print(
            "Release validation for backend or full scope requires the live backend smoke lane. "
            "Re-run with `--include-live-backend` after starting the backend server and setting the "
            "required release smoke credentials such as `TEST_ADMIN_TOKEN`.",
            flush=True,
        )
        return 2

    if not steps:
        print("No validation steps selected.", flush=True)
        return 0

    print(
        f"Running OpenHive validation: mode={args.mode}, profile={args.profile}, scope={args.scope}, "
        f"include_live_backend={include_live_backend}, include_live_user_flow={args.include_live_user_flow}, "
        f"include_business_ops_readiness={args.include_business_ops_readiness}",
        flush=True,
    )
    started_at = time.monotonic()
    for step in steps:
        exit_code = _run_step(step)
        if exit_code != 0:
            elapsed = time.monotonic() - started_at
            print(f"\nValidation failed at '{step.name}' after {elapsed:.1f}s.", flush=True)
            return exit_code

    elapsed = time.monotonic() - started_at
    print(f"\nValidation passed in {elapsed:.1f}s.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
