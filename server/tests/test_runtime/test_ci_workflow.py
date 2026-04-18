"""Validate the main CI workflow configuration."""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"


def _load_workflow() -> dict[str, object]:
    return yaml.load(WORKFLOW_PATH.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_ci_workflow_triggers_on_main_for_push_and_pr() -> None:
    workflow = _load_workflow()

    assert workflow["name"] == "CI"
    assert workflow["on"]["pull_request"]["branches"] == ["main"]
    assert workflow["on"]["push"]["branches"] == ["main"]


def test_ci_workflow_reuses_repo_validation_as_shared_baseline() -> None:
    workflow = _load_workflow()

    baseline_job = workflow["jobs"]["baseline"]
    steps = baseline_job["steps"]
    install_step = next(step for step in steps if step.get("name") == "Install dependencies")
    run_step = next(step for step in steps if step.get("name") == "Run repo validation baseline")

    assert baseline_job["env"]["DATABASE_URL"] == "postgresql+asyncpg://openhive:openhive@localhost:5432/openhive_test"
    assert baseline_job["env"]["LLM_API_KEY"] == "test-key"
    assert any(step.get("uses") == "actions/setup-python@v6" for step in steps)
    assert any(step.get("uses") == "actions/setup-node@v6" for step in steps)
    assert any(step.get("uses") == "astral-sh/setup-uv@v8.1.0" for step in steps)
    assert install_step["env"]["UV_DEFAULT_INDEX"] == "https://pypi.org/simple"
    assert run_step["run"] == "python3 scripts/validate.py quick"


def test_ci_workflow_keeps_additive_checks_separate_from_baseline() -> None:
    workflow = _load_workflow()

    backend_typecheck = workflow["jobs"]["backend-typecheck"]
    credential_boundary = workflow["jobs"]["credential-boundary"]
    frontend_typecheck = workflow["jobs"]["frontend-typecheck"]
    e2e = workflow["jobs"]["e2e"]
    k8s = workflow["jobs"]["k8s"]

    backend_steps = backend_typecheck["steps"]
    credential_steps = credential_boundary["steps"]
    frontend_steps = frontend_typecheck["steps"]
    e2e_steps = e2e["steps"]

    pyright_step = next(step for step in backend_steps if step.get("name") == "Type check (pyright)")
    backend_install_step = next(step for step in backend_steps if step.get("name") == "Install dependencies")
    credential_install_step = next(step for step in credential_steps if step.get("name") == "Install dependencies")
    credential_step = next(
        step for step in credential_steps if step.get("name") == "Run credential boundary acceptance"
    )
    kubectl_step = next(step for step in k8s["steps"] if step.get("name") == "Install kubectl")
    tsc_step = next(step for step in frontend_steps if step.get("name") == "Type check (tsc)")
    playwright_step = next(step for step in e2e_steps if step.get("name") == "Run E2E tests")

    assert pyright_step["run"] == "uv run pyright hive/"
    assert pyright_step["continue-on-error"] == "true"
    assert backend_install_step["env"]["UV_DEFAULT_INDEX"] == "https://pypi.org/simple"
    assert credential_install_step["env"]["UV_DEFAULT_INDEX"] == "https://pypi.org/simple"
    assert credential_step["run"] == "uv run pytest tests/test_acceptance/test_relay_secret_boundary.py -q"
    assert "https://dl.k8s.io/release/${version}/bin/linux/amd64/kubectl" in kubectl_step["run"]
    assert tsc_step["run"] == "npx tsc --noEmit"
    assert playwright_step["run"] == "npx playwright test"
    assert e2e["needs"] == ["baseline", "frontend-typecheck"]
    assert k8s["steps"][-1]["run"] == "make k8s-validate"
