"""Docker-based DeploymentPlugin — runs Forager pipelines as Docker containers."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Protocol, cast

import structlog
import yaml

from hive.plugins.base import DeploymentPlugin
from hive.runtime_workspace import default_projects_root

logger = structlog.get_logger("hive.plugins.deployment.docker")

_FORAGER_IMAGE = "openhive-sandbox:latest"


class _DockerContainer(Protocol):
    name: str
    status: str
    short_id: str

    def stop(self, timeout: int = 10) -> None:
        ...

    def remove(self) -> None:
        ...


class _DockerContainersApi(Protocol):
    def get(self, name: str) -> _DockerContainer:
        ...

    def run(
        self,
        image: str,
        *,
        name: str,
        detach: bool,
        restart_policy: dict[str, str],
        volumes: dict[str, dict[str, str]],
        environment: dict[str, str],
    ) -> _DockerContainer:
        ...

    def list(self, *, all: bool, filters: dict[str, str]) -> list[_DockerContainer]:
        ...


class _DockerClient(Protocol):
    containers: _DockerContainersApi


class DockerDeploymentPlugin(DeploymentPlugin):
    """Deploy Forager pipelines as Docker containers (MVP: single-host Docker).

    Each pipeline runs as a named container. Restart policy is ``unless-stopped``
    so pipelines survive host reboots.
    """

    def __init__(self, workspace: Path | None = None):
        self._workspace = workspace or default_projects_root()
        self._client = None  # lazily imported to avoid hard dep at import time

    def _docker(self):
        if self._client is None:
            docker_module = importlib.import_module("docker")
            self._client = docker_module.from_env()
        return cast(_DockerClient, self._client)

    async def deploy_forager(self, project_id: str, config: dict) -> str:
        """Write pipeline.yaml and start/restart the Docker container.

        Args:
            project_id: Project scope identifier.
            config: Dict with keys ``pipeline_name``, ``schedule``, ``steps``.

        Returns:
            Human-readable status string.
        """
        pipeline_name: str = config["pipeline_name"]
        container_name = f"forager-{project_id}-{pipeline_name}"
        pipeline_dir = self._workspace / project_id / "pipeline"
        pipeline_dir.mkdir(parents=True, exist_ok=True)

        # Write pipeline.yaml
        pipeline_config = {
            "project_id": project_id,
            "pipeline_name": pipeline_name,
            "schedule": config.get("schedule", "0 * * * *"),
            "steps": config.get("steps", []),
        }
        pipeline_yaml = pipeline_dir / "pipeline.yaml"
        pipeline_yaml.write_text(
            yaml.dump(pipeline_config, allow_unicode=True), encoding="utf-8"
        )

        try:
            client = self._docker()

            # Stop existing container if running
            try:
                existing = client.containers.get(container_name)
                existing.stop(timeout=10)
                existing.remove()
                logger.info("deployment.container_removed", container=container_name)
            except Exception:
                pass  # container didn't exist — that's fine

            container = client.containers.run(
                _FORAGER_IMAGE,
                name=container_name,
                detach=True,
                restart_policy={"Name": "unless-stopped"},
                volumes={
                    str(pipeline_dir.resolve()): {
                        "bind": "/data/pipeline",
                        "mode": "ro",
                    }
                },
                environment={"PROJECT_ID": project_id},
            )

            logger.info(
                "deployment.forager_started",
                project_id=project_id,
                pipeline=pipeline_name,
                container_id=container.short_id,
            )
            return (
                f"Pipeline '{pipeline_name}' deployed as container {container_name} "
                f"(id: {container.short_id}). Schedule: {config.get('schedule')}."
            )

        except Exception as exc:
            logger.error(
                "deployment.deploy_failed",
                project_id=project_id,
                pipeline=pipeline_name,
                error=str(exc),
            )
            # Write the config regardless — operator can start manually
            return (
                f"Pipeline config written to {pipeline_yaml}. "
                f"Docker start failed: {exc}. "
                "Run `docker compose up forager` manually to start."
            )

    async def get_forager_status(self, project_id: str) -> dict:
        """Return runtime status for all containers belonging to *project_id*."""
        try:
            client = self._docker()
            prefix = f"forager-{project_id}-"
            containers = client.containers.list(
                all=True, filters={"name": prefix}
            )
            return {
                "containers": [
                    {
                        "name": c.name,
                        "status": c.status,
                        "id": c.short_id,
                    }
                    for c in containers
                ]
            }
        except Exception as exc:
            logger.warning(
                "deployment.status_failed",
                project_id=project_id,
                error=str(exc),
            )
            return {"containers": [], "error": str(exc)}
