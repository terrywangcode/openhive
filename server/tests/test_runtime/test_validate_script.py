"""Tests for the repo-root validation entrypoint."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = REPO_ROOT / "scripts" / "validate.py"

_SPEC = importlib.util.spec_from_file_location("openhive_validate_script", SCRIPT_PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
validate = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = validate
_SPEC.loader.exec_module(validate)


def _step_names(steps: list[object]) -> list[str]:
    return [step.name for step in steps]


def test_local_quick_profile_matches_repo_baseline() -> None:
    steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="local",
        scope="all",
        include_e2e=False,
        trust_boundary_scan_paths=[],
    )

    assert _step_names(steps) == [
        "Architecture lint",
        "Shared API contract sync",
        "Backend Ruff",
        "Backend tests",
        "Frontend lint",
        "Frontend tests",
    ]


def test_ci_profile_adds_typechecks_on_top_of_quick() -> None:
    steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="ci",
        scope="all",
        include_e2e=False,
        trust_boundary_scan_paths=[],
    )

    assert _step_names(steps) == [
        "Architecture lint",
        "Shared API contract sync",
        "Backend Ruff",
        "Backend tests",
        "Backend typecheck",
        "Credential boundary acceptance",
        "Frontend lint",
        "Frontend tests",
        "Frontend typecheck",
    ]


def test_release_profile_adds_release_oriented_checks() -> None:
    steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="release",
        scope="all",
        include_e2e=False,
        trust_boundary_scan_paths=[],
    )

    assert _step_names(steps) == [
        "Architecture lint",
        "Shared API contract sync",
        "Backend Ruff",
        "Backend tests",
        "Backend typecheck",
        "Credential boundary acceptance",
        "Frontend lint",
        "Frontend tests",
        "Frontend typecheck",
        "Frontend build",
        "Frontend E2E",
        "Trust-boundary verification",
        "K8s manifests",
    ]


def test_release_profile_respects_scope() -> None:
    backend_steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="release",
        scope="backend",
        include_e2e=False,
        trust_boundary_scan_paths=[],
    )
    frontend_steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="release",
        scope="frontend",
        include_e2e=False,
        trust_boundary_scan_paths=[],
    )

    assert _step_names(backend_steps) == [
        "Architecture lint",
        "Shared API contract sync",
        "Backend Ruff",
        "Backend tests",
        "Backend typecheck",
        "Credential boundary acceptance",
    ]
    assert _step_names(frontend_steps) == [
        "Frontend lint",
        "Frontend tests",
        "Frontend typecheck",
        "Frontend build",
        "Frontend E2E",
    ]


def test_include_e2e_appends_live_api_checks() -> None:
    steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="ci",
        scope="backend",
        include_e2e=True,
        trust_boundary_scan_paths=[],
    )

    assert _step_names(steps)[-2:] == ["Verify API smoke", "Backend E2E smoke"]


def test_release_profile_passes_scan_paths_to_trust_boundary_helper() -> None:
    steps = validate._build_steps(
        REPO_ROOT,
        mode="full",
        profile="release",
        scope="all",
        include_e2e=False,
        trust_boundary_scan_paths=["/tmp/logs", "/tmp/artifacts"],
    )

    trust_step = next(step for step in steps if step.name == "Trust-boundary verification")
    assert trust_step.command == [
        validate._backend_python(REPO_ROOT),
        "scripts/verify/trust_boundary.py",
        "--scan-path",
        "/tmp/logs",
        "--scan-path",
        "/tmp/artifacts",
    ]
