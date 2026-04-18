"""Validate the GHCR image publishing workflow configuration."""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "ci-images.yml"
TRIVY_IGNORE_PATH = REPO_ROOT / ".trivyignore"


def _load_workflow() -> dict[str, object]:
    return yaml.load(WORKFLOW_PATH.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_ci_images_workflow_triggers_on_main_and_release_tags() -> None:
    workflow = _load_workflow()

    assert workflow["name"] == "CI Images"
    push = workflow["on"]["push"]
    assert push["branches"] == ["main"]
    assert push["tags"] == ["v*"]


def test_ci_images_workflow_builds_all_expected_images() -> None:
    workflow = _load_workflow()

    job = workflow["jobs"]["build-and-publish"]
    matrix = job["strategy"]["matrix"]["include"]
    assert matrix == [
        {
            "name": "gateway",
            "image_name": "openhive-gateway",
            "dockerfile": "Dockerfile.gateway",
        },
        {
            "name": "agent",
            "image_name": "openhive-agent",
            "dockerfile": "Dockerfile.agent",
        },
        {
            "name": "sandbox",
            "image_name": "openhive-sandbox",
            "dockerfile": "Dockerfile.sandbox",
        },
        {
            "name": "dashboard",
            "image_name": "openhive-dashboard",
            "dockerfile": "Dockerfile.web",
        },
    ]


def test_ci_images_workflow_scans_before_push_and_supports_allowlist() -> None:
    workflow = _load_workflow()

    steps = workflow["jobs"]["build-and-publish"]["steps"]
    build_step = next(step for step in steps if step.get("name") == "Build image")
    setup_trivy_step = next(step for step in steps if step.get("name") == "Install Trivy CLI")
    scan_step = next(step for step in steps if step.get("name") == "Scan image with Trivy")
    push_step = next(step for step in steps if step.get("name") == "Push image tags")

    assert "--platform linux/amd64" in build_step["run"]
    assert "docker push" in push_step["run"]
    assert steps[1]["uses"] == "docker/setup-buildx-action@v4"
    assert any(step.get("uses") == "docker/login-action@v4" for step in steps)
    assert setup_trivy_step["uses"] == "aquasecurity/setup-trivy@v0.2.6"
    assert setup_trivy_step["with"]["version"] == "v0.65.0"
    assert setup_trivy_step["with"]["cache"] == "true"
    assert scan_step["uses"] == "aquasecurity/trivy-action@v0.33.1"
    assert scan_step["with"]["severity"] == "HIGH,CRITICAL"
    assert scan_step["with"]["exit-code"] == "1"
    assert scan_step["with"]["trivyignores"] == ".trivyignore"
    assert scan_step["with"]["skip-setup-trivy"] == "true"
    assert TRIVY_IGNORE_PATH.exists()
