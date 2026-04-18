"""Tests for the repo-root validation entrypoint."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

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
        include_live_backend=False,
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


def test_ci_profile_adds_ci_only_checks_on_top_of_quick() -> None:
    steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="ci",
        scope="all",
        include_live_backend=False,
        trust_boundary_scan_paths=[],
    )

    assert _step_names(steps) == [
        "Architecture lint",
        "Shared API contract sync",
        "Backend Ruff",
        "Backend tests",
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
        include_live_backend=False,
        trust_boundary_scan_paths=[],
    )

    assert _step_names(steps) == [
        "Architecture lint",
        "Shared API contract sync",
        "Backend Ruff",
        "Backend tests",
        "Credential boundary acceptance",
        "Frontend lint",
        "Frontend tests",
        "Frontend typecheck",
        "Frontend build",
        "Frontend fixture-backed E2E regression",
        "Trust-boundary verification",
        "K8s manifests",
    ]


def test_release_profile_respects_scope() -> None:
    backend_steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="release",
        scope="backend",
        include_live_backend=False,
        trust_boundary_scan_paths=[],
    )
    frontend_steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="release",
        scope="frontend",
        include_live_backend=False,
        trust_boundary_scan_paths=[],
    )

    assert _step_names(backend_steps) == [
        "Architecture lint",
        "Shared API contract sync",
        "Backend Ruff",
        "Backend tests",
        "Credential boundary acceptance",
    ]
    assert _step_names(frontend_steps) == [
        "Frontend lint",
        "Frontend tests",
        "Frontend typecheck",
        "Frontend build",
        "Frontend fixture-backed E2E regression",
    ]


def test_include_live_backend_appends_live_api_checks() -> None:
    steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="ci",
        scope="backend",
        include_live_backend=True,
        trust_boundary_scan_paths=[],
    )

    assert _step_names(steps)[-2:] == ["Live API smoke", "Live backend integration smoke"]


def test_release_profile_passes_scan_paths_to_trust_boundary_helper() -> None:
    steps = validate._build_steps(
        REPO_ROOT,
        mode="full",
        profile="release",
        scope="all",
        include_live_backend=False,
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


def test_release_profile_requires_live_backend_for_backend_scopes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = validate.main(["full", "--profile", "release", "--scope", "backend"])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert "--include-live-backend" in captured.out
    assert "requires the live backend smoke lane" in captured.out
