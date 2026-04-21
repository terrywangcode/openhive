"""Tests for the preview Kubernetes installer surface."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .conftest import REPO_ROOT, skip_if_no_kustomize
from .test_kustomize_build import _kustomize_build

PREVIEW_INSTALLER_SCRIPT = REPO_ROOT / "scripts" / "k8s" / "preview_installer.py"


def _write_env_file(path: Path, *, include_gateway_image: bool = True) -> None:
    lines = [
        "DATABASE_URL=postgresql+asyncpg://hive:password@postgres.example:5432/hive",
        "DASHBOARD_SESSION_SECRET=session-secret",
        "HIVE_INTERNAL_SECRET=internal-secret",
        "HIVE_ADMIN_USERNAME=admin",
        "HIVE_ADMIN_PASSWORD=adminpass",
        "OPENHIVE_DASHBOARD_IMAGE=ghcr.io/example/openhive-dashboard:preview",
        "OPENHIVE_AGENT_IMAGE=ghcr.io/example/openhive-agent:preview",
        "OPENHIVE_SANDBOX_IMAGE=ghcr.io/example/openhive-sandbox:preview",
        "OPENHIVE_PIPELINE_IMAGE=ghcr.io/example/openhive-pipeline:preview",
        "OPENHIVE_INGRESS_HOST=openhive.example.com",
        "OPENHIVE_INGRESS_TLS_SECRET=openhive-example-tls",
        "OPENHIVE_INGRESS_CLASS=nginx",
        "OPENHIVE_CERT_MANAGER_CLUSTER_ISSUER=letsencrypt-preview",
    ]
    if include_gateway_image:
        lines.insert(5, "OPENHIVE_GATEWAY_IMAGE=ghcr.io/example/openhive-gateway:preview")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _run_installer(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(PREVIEW_INSTALLER_SCRIPT), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def test_preview_installer_render_writes_expected_values(tmp_path: Path) -> None:
    env_file = tmp_path / "preview.env"
    output_dir = tmp_path / "rendered"
    _write_env_file(env_file)

    result = _run_installer("render", "--env-file", str(env_file), "--output-dir", str(output_dir))

    assert result.returncode == 0, result.stderr
    secret_manifest = output_dir / "deploy" / "k8s" / "preview-installer" / "runtime" / "platform-secret.yaml"
    gateway_patch = output_dir / "deploy" / "k8s" / "preview-installer" / "runtime" / "gateway-values-patch.yaml"
    ingress_patch = output_dir / "deploy" / "k8s" / "preview-installer" / "runtime" / "ingress-values-patch.yaml"
    migration_patch = output_dir / "deploy" / "k8s" / "preview-installer" / "migration" / "job-patch.yaml"

    assert "admin-username: admin" in secret_manifest.read_text(encoding="utf-8")
    assert "admin-password: adminpass" in secret_manifest.read_text(encoding="utf-8")
    gateway_text = gateway_patch.read_text(encoding="utf-8")
    assert "ghcr.io/example/openhive-gateway:preview" in gateway_text
    assert "ghcr.io/example/openhive-agent:preview" in gateway_text
    assert "ghcr.io/example/openhive-pipeline:preview" in gateway_text
    assert "name: HIVE_SANDBOX_URL" in gateway_text
    assert "http://hive-sandbox.hive-sandbox.svc.cluster.local:8091" in gateway_text
    assert "key: admin-password" in gateway_text
    ingress_text = ingress_patch.read_text(encoding="utf-8")
    assert "openhive.example.com" in ingress_text
    assert "letsencrypt-preview" in ingress_text
    assert "ghcr.io/example/openhive-gateway:preview" in migration_patch.read_text(encoding="utf-8")


def test_preview_installer_prefers_env_file_values_over_process_env(tmp_path: Path) -> None:
    env_file = tmp_path / "preview.env"
    output_dir = tmp_path / "rendered"
    _write_env_file(env_file)
    installer_env = os.environ.copy()
    installer_env.update(
        {
            "DATABASE_URL": "postgresql+asyncpg://hive:hive@localhost:5432/hive",
            "HIVE_ADMIN_PASSWORD": "admin123",
        }
    )

    result = _run_installer("render", "--env-file", str(env_file), "--output-dir", str(output_dir), env=installer_env)

    assert result.returncode == 0, result.stderr
    secret_manifest = output_dir / "deploy" / "k8s" / "preview-installer" / "runtime" / "platform-secret.yaml"
    secret_text = secret_manifest.read_text(encoding="utf-8")
    assert "database-url: postgresql+asyncpg://hive:password@postgres.example:5432/hive" in secret_text
    assert "admin-password: adminpass" in secret_text


def test_preview_installer_plan_prints_repeatable_command_sequence(tmp_path: Path) -> None:
    env_file = tmp_path / "preview.env"
    output_dir = tmp_path / "planned"
    _write_env_file(env_file)

    result = _run_installer("plan", "--env-file", str(env_file), "--output-dir", str(output_dir))

    assert result.returncode == 0, result.stderr
    assert "kubectl apply -f" in result.stdout
    assert "namespace-openhive.yaml" in result.stdout
    assert "kubectl apply -k" in result.stdout
    assert "preview-installer/migration" in result.stdout
    assert "preview-installer/runtime" in result.stdout
    assert "kubectl rollout status deployment/hive-dashboard -n openhive --timeout=180s" in result.stdout
    assert "Dry run only" in result.stdout


def test_preview_installer_fails_when_required_values_are_missing(tmp_path: Path) -> None:
    env_file = tmp_path / "preview.env"
    output_dir = tmp_path / "rendered"
    _write_env_file(env_file, include_gateway_image=False)

    result = _run_installer("render", "--env-file", str(env_file), "--output-dir", str(output_dir))

    assert result.returncode == 1
    assert "OPENHIVE_GATEWAY_IMAGE" in result.stderr


@skip_if_no_kustomize
def test_rendered_preview_installer_builds_with_kustomize(tmp_path: Path) -> None:
    env_file = tmp_path / "preview.env"
    output_dir = tmp_path / "rendered"
    _write_env_file(env_file)

    result = _run_installer("render", "--env-file", str(env_file), "--output-dir", str(output_dir))

    assert result.returncode == 0, result.stderr
    migration_dir = output_dir / "deploy" / "k8s" / "preview-installer" / "migration"
    runtime_dir = output_dir / "deploy" / "k8s" / "preview-installer" / "runtime"

    migration_output = _kustomize_build(migration_dir)
    runtime_output = _kustomize_build(runtime_dir)

    assert "openhive-db-migrate" in migration_output
    assert "openhive-platform-secrets" in runtime_output
