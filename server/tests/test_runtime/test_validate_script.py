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
        include_live_user_flow=False,
        include_business_ops_readiness=False,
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
        include_live_user_flow=False,
        include_business_ops_readiness=False,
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
        include_live_user_flow=False,
        include_business_ops_readiness=False,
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
        include_live_user_flow=False,
        include_business_ops_readiness=False,
        trust_boundary_scan_paths=[],
    )
    frontend_steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="release",
        scope="frontend",
        include_live_backend=False,
        include_live_user_flow=False,
        include_business_ops_readiness=False,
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
        include_live_user_flow=False,
        include_business_ops_readiness=False,
        trust_boundary_scan_paths=[],
    )

    assert _step_names(steps)[-2:] == ["Live API smoke", "Live backend integration smoke"]
    assert all(step.load_repo_env for step in steps[-2:])


def test_include_business_ops_readiness_appends_redacted_blocker_report() -> None:
    steps = validate._build_steps(
        REPO_ROOT,
        mode="quick",
        profile="local",
        scope="backend",
        include_live_backend=False,
        include_live_user_flow=False,
        include_business_ops_readiness=True,
        trust_boundary_scan_paths=[],
    )

    readiness_step = steps[-1]
    assert readiness_step.name == "Business Operations live-proof readiness"
    assert readiness_step.command == [
        validate._backend_python(REPO_ROOT),
        "scripts/verify/business_ops_readiness.py",
        "--env-file",
        ".artifacts/business-operations-platform-live-proof/business-ops-proof.env",
    ]
    assert readiness_step.cwd == REPO_ROOT
    assert readiness_step.load_repo_env is True


def test_include_live_user_flow_appends_full_stack_acceptance_lane() -> None:
    steps = validate._build_steps(
        REPO_ROOT,
        mode="full",
        profile="release",
        scope="all",
        include_live_backend=True,
        include_live_user_flow=True,
        include_business_ops_readiness=False,
        trust_boundary_scan_paths=[],
    )

    assert _step_names(steps)[-3:] == [
        "Live API smoke",
        "Live backend integration smoke",
        "Live dashboard user-flow acceptance",
    ]
    e2e_step = next(step for step in steps if step.name == "Frontend fixture-backed E2E regression")
    assert e2e_step.env == {"PLAYWRIGHT_REUSE_EXISTING_SERVER": "1"}
    assert e2e_step.load_repo_env is True
    assert steps[-1].load_repo_env is True


def test_parse_env_line_supports_common_dotenv_forms() -> None:
    assert validate._parse_env_line("DATABASE_URL=postgres://example") == (
        "DATABASE_URL",
        "postgres://example",
    )
    assert validate._parse_env_line("export TEST_ADMIN_TOKEN='token-value'") == (
        "TEST_ADMIN_TOKEN",
        "token-value",
    )
    assert validate._parse_env_line('HIVE_SANDBOX_URL="http://127.0.0.1:8091"') == (
        "HIVE_SANDBOX_URL",
        "http://127.0.0.1:8091",
    )
    assert validate._parse_env_line("# comment") is None
    assert validate._parse_env_line("not valid") is None


def test_run_step_loads_repo_env_without_overriding_process_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    (repo_root / ".env").write_text(
        "TEST_ADMIN_TOKEN=from-env-file\n"
        "EXISTING_VALUE=from-env-file\n",
        encoding="utf-8",
    )
    workdir = tmp_path / "work"
    workdir.mkdir()
    observed: dict[str, str | None] = {}

    def _fake_repo_root() -> Path:
        return repo_root

    def _fake_run(
        command: list[str],
        *,
        cwd: Path,
        check: bool,
        env: dict[str, str] | None,
    ) -> object:
        observed["token"] = None if env is None else env.get("TEST_ADMIN_TOKEN")
        observed["existing"] = None if env is None else env.get("EXISTING_VALUE")
        observed["explicit"] = None if env is None else env.get("STEP_ONLY")

        class _Completed:
            returncode = 0

        return _Completed()

    monkeypatch.setattr(validate, "_repo_root", _fake_repo_root)
    monkeypatch.setattr(validate.subprocess, "run", _fake_run)
    monkeypatch.setenv("EXISTING_VALUE", "from-process")

    step = validate.ValidationStep(
        name="Live API smoke",
        command=["python", "script.py"],
        cwd=workdir,
        env={"STEP_ONLY": "from-step"},
        load_repo_env=True,
    )

    assert validate._run_step(step) == 0
    assert observed == {
        "token": "from-env-file",
        "existing": "from-process",
        "explicit": "from-step",
    }


def test_release_profile_passes_scan_paths_to_trust_boundary_helper() -> None:
    steps = validate._build_steps(
        REPO_ROOT,
        mode="full",
        profile="release",
        scope="all",
        include_live_backend=False,
        include_live_user_flow=False,
        include_business_ops_readiness=False,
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


def test_live_user_flow_requires_all_scope(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = validate.main(["full", "--scope", "backend", "--include-live-user-flow"])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert "--scope all" in captured.out


def test_live_user_flow_implies_live_backend_for_release_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    observed: dict[str, bool] = {}

    def _fake_build_steps(
        repo_root: Path,
        *,
        mode: str,
        profile: str,
        scope: str,
        include_live_backend: bool,
        include_live_user_flow: bool,
        include_business_ops_readiness: bool,
        trust_boundary_scan_paths: list[str],
    ) -> list[validate.ValidationStep]:
        observed["include_live_backend"] = include_live_backend
        observed["include_live_user_flow"] = include_live_user_flow
        observed["include_business_ops_readiness"] = include_business_ops_readiness
        return []

    monkeypatch.setattr(validate, "_build_steps", _fake_build_steps)

    exit_code = validate.main(["full", "--profile", "release", "--scope", "all", "--include-live-user-flow"])

    assert exit_code == 0
    assert observed == {
        "include_live_backend": True,
        "include_live_user_flow": True,
        "include_business_ops_readiness": False,
    }
