"""Deployment plugin selection helpers for composition-root runtime wiring."""

from __future__ import annotations

from pathlib import Path

from hive.config import HiveSettings, get_settings
from hive.errors import ConfigError
from hive.plugins.base import DeploymentPlugin
from hive.plugins.deployment.docker import DockerDeploymentPlugin
from hive.plugins.deployment.kubernetes import KubernetesDeploymentPlugin
from hive.runtime_workspace import default_projects_root

_ALLOWED_DEPLOYMENT_BACKENDS = {"none", "docker", "kubernetes"}


def _settings_value(settings: HiveSettings | object, name: str, default: object) -> object:
    data = getattr(settings, "__dict__", None)
    if isinstance(data, dict) and name in data:
        return data[name]
    return default


def _normalized_backend(raw_value: object) -> str:
    value = str(raw_value or "none").strip().lower() or "none"
    if value not in _ALLOWED_DEPLOYMENT_BACKENDS:
        choices = ", ".join(sorted(_ALLOWED_DEPLOYMENT_BACKENDS))
        raise ConfigError(f"Invalid HIVE_DEPLOYMENT_BACKEND: {value!r}. Expected one of: {choices}.")
    return value


def _normalized_workspace(workspace: Path | None) -> Path:
    if workspace is None:
        return default_projects_root()
    return workspace


def build_deployment_plugin(
    *,
    settings: HiveSettings | object | None = None,
    workspace: Path | None = None,
) -> tuple[DeploymentPlugin | None, str]:
    """Build the configured deployment plugin, if any, plus its backend label."""
    resolved_settings = settings or get_settings()
    backend = _normalized_backend(_settings_value(resolved_settings, "hive_deployment_backend", "none"))
    resolved_workspace = _normalized_workspace(workspace)

    if backend == "none":
        return None, backend
    if backend == "docker":
        return DockerDeploymentPlugin(workspace=resolved_workspace), backend

    image = str(_settings_value(resolved_settings, "hive_pipeline_image", "openhive-sandbox:dev") or "").strip()
    if not image:
        raise ConfigError("Kubernetes deployment backend requires HIVE_PIPELINE_IMAGE.")
    namespace = str(_settings_value(resolved_settings, "hive_k8s_pipeline_namespace", "hive-sandbox") or "").strip()
    if not namespace:
        raise ConfigError("Kubernetes deployment backend requires HIVE_K8S_PIPELINE_NAMESPACE.")
    return (
        KubernetesDeploymentPlugin.from_cluster_env(
            workspace=resolved_workspace,
            image=image,
            namespace=namespace,
        ),
        backend,
    )


def deployment_backend_env(settings: HiveSettings | object | None = None) -> dict[str, str]:
    """Return the environment variables that isolated agent runtimes need."""
    resolved_settings = settings or get_settings()
    backend = _normalized_backend(_settings_value(resolved_settings, "hive_deployment_backend", "none"))
    env = {"HIVE_DEPLOYMENT_BACKEND": backend}
    if backend == "kubernetes":
        env["HIVE_PIPELINE_IMAGE"] = str(
            _settings_value(resolved_settings, "hive_pipeline_image", "openhive-sandbox:dev") or ""
        ).strip()
        env["HIVE_K8S_PIPELINE_NAMESPACE"] = str(
            _settings_value(resolved_settings, "hive_k8s_pipeline_namespace", "hive-sandbox") or ""
        ).strip()
    return env
