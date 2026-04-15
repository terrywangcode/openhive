"""L2 — Kustomize build validation.

Runs `kubectl kustomize` or `kustomize build` on the base and overlay
directories and validates that the output is valid multi-doc YAML.

Skipped when kustomize/kubectl is not on PATH.
"""

from __future__ import annotations

import subprocess

import pytest
import yaml

from .conftest import (
    K8S_BASE_DIR,
    K8S_JOB_EXTERNAL_POSTGRES_MIGRATION_DIR,
    K8S_OVERLAY_FULL_GATEWAY_RUNTIME_DIR,
    K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR,
    K8S_OVERLAY_WHITELIST_DIR,
    skip_if_no_kustomize,
)


def _kustomize_build(path: str) -> str:
    """Run kustomize build and return rendered YAML string."""
    try:
        result = subprocess.run(
            ["kubectl", "kustomize", str(path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except FileNotFoundError:
        result = subprocess.run(
            ["kustomize", "build", str(path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
    if result.returncode != 0:
        pytest.fail(f"kustomize build failed:\n{result.stderr}")
    return result.stdout


@skip_if_no_kustomize
class TestKustomizeBuild:
    """Kustomize build produces valid output."""

    def test_base_builds_without_errors(self):
        output = _kustomize_build(K8S_BASE_DIR)
        docs = list(yaml.safe_load_all(output))
        # Should produce at least 13 resources (3 NS + 3 deploy + 3 svc + 1 PVC + 3 NP)
        non_null = [d for d in docs if d is not None]
        assert len(non_null) >= 13, f"Expected >= 13 resources, got {len(non_null)}"

    def test_base_contains_expected_kinds(self):
        output = _kustomize_build(K8S_BASE_DIR)
        docs = [d for d in yaml.safe_load_all(output) if d is not None]
        kinds = {d["kind"] for d in docs}
        assert "Namespace" in kinds
        assert "Deployment" in kinds
        assert "Service" in kinds
        assert "NetworkPolicy" in kinds
        assert "PersistentVolumeClaim" in kinds

    def test_overlay_whitelist_builds(self):
        """Sandbox whitelist overlay builds on top of base."""
        if not K8S_OVERLAY_WHITELIST_DIR.exists():
            pytest.skip("Sandbox whitelist overlay not found")
        output = _kustomize_build(K8S_OVERLAY_WHITELIST_DIR)
        docs = list(yaml.safe_load_all(output))
        non_null = [d for d in docs if d is not None]
        assert len(non_null) >= 1

    def test_external_postgres_migration_job_builds(self):
        """External PostgreSQL migration job manifests build cleanly."""
        if not K8S_JOB_EXTERNAL_POSTGRES_MIGRATION_DIR.exists():
            pytest.skip("External PostgreSQL migration job not found")
        output = _kustomize_build(K8S_JOB_EXTERNAL_POSTGRES_MIGRATION_DIR)
        docs = [d for d in yaml.safe_load_all(output) if d is not None]
        job = next(doc for doc in docs if doc.get("kind") == "Job")
        command = job["spec"]["template"]["spec"]["containers"][0]["command"]
        assert command == ["alembic", "upgrade", "head"]

    def test_overlay_full_gateway_runtime_builds(self):
        """Full gateway runtime overlay builds on top of base."""
        if not K8S_OVERLAY_FULL_GATEWAY_RUNTIME_DIR.exists():
            pytest.skip("Full gateway runtime overlay not found")
        output = _kustomize_build(K8S_OVERLAY_FULL_GATEWAY_RUNTIME_DIR)
        docs = [d for d in yaml.safe_load_all(output) if d is not None]
        gateway = next(
            doc
            for doc in docs
            if doc.get("kind") == "Deployment" and doc["metadata"]["name"] == "hive-gateway"
        )
        command = gateway["spec"]["template"]["spec"]["containers"][0]["command"]
        assert "hive.main:app" in command

    def test_overlay_full_platform_runtime_builds(self):
        """Full platform runtime overlay builds with dashboard, gateway, and ingress."""
        if not K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR.exists():
            pytest.skip("Full platform runtime overlay not found")
        output = _kustomize_build(K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR)
        docs = [d for d in yaml.safe_load_all(output) if d is not None]
        dashboard = next(
            doc
            for doc in docs
            if doc.get("kind") == "Deployment" and doc["metadata"]["name"] == "hive-dashboard"
        )
        assert dashboard["spec"]["template"]["spec"]["containers"][0]["ports"][0]["containerPort"] == 3000

        ingress = next(doc for doc in docs if doc.get("kind") == "Ingress")
        assert ingress["metadata"]["name"] == "openhive-platform"
