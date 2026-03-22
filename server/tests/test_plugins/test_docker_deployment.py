"""Tests for DockerDeploymentPlugin."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml

from hive.plugins.deployment.docker import DockerDeploymentPlugin


@pytest.fixture
def plugin(tmp_path):
    return DockerDeploymentPlugin(workspace=tmp_path)


# ---------------------------------------------------------------------------
# deploy_forager
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_deploy_forager_writes_pipeline_yaml(plugin, tmp_path):
    config = {
        "pipeline_name": "hourly-classify",
        "schedule": "0 * * * *",
        "steps": ["fetch", "classify"],
    }

    # Mock Docker client to avoid needing real Docker
    mock_docker = MagicMock()
    mock_container = MagicMock()
    mock_container.short_id = "abc1234"
    mock_docker.containers.get.side_effect = Exception("not found")
    mock_docker.containers.run.return_value = mock_container

    with patch.object(plugin, "_docker", return_value=mock_docker):
        result = await plugin.deploy_forager("proj_a", config)

    pipeline_yaml = tmp_path / "proj_a" / "pipeline" / "pipeline.yaml"
    assert pipeline_yaml.exists()
    written = yaml.safe_load(pipeline_yaml.read_text())
    assert written["pipeline_name"] == "hourly-classify"
    assert written["steps"] == ["fetch", "classify"]
    assert "abc1234" in result or "hourly-classify" in result


@pytest.mark.asyncio
async def test_deploy_forager_stops_existing_container(plugin, tmp_path):
    config = {"pipeline_name": "p1", "schedule": "0 * * * *", "steps": ["s1"]}

    existing = MagicMock()
    mock_docker = MagicMock()
    mock_docker.containers.get.return_value = existing
    mock_docker.containers.run.return_value = MagicMock(short_id="new1")

    with patch.object(plugin, "_docker", return_value=mock_docker):
        await plugin.deploy_forager("proj_b", config)

    existing.stop.assert_called_once()
    existing.remove.assert_called_once()


@pytest.mark.asyncio
async def test_deploy_forager_graceful_on_docker_error(plugin, tmp_path):
    """If Docker fails, pipeline.yaml is still written and error is reported."""
    config = {"pipeline_name": "p1", "schedule": "0 * * * *", "steps": []}

    mock_docker = MagicMock()
    mock_docker.containers.get.side_effect = Exception("not found")
    mock_docker.containers.run.side_effect = Exception("Docker daemon not running")

    with patch.object(plugin, "_docker", return_value=mock_docker):
        result = await plugin.deploy_forager("proj_c", config)

    pipeline_yaml = tmp_path / "proj_c" / "pipeline" / "pipeline.yaml"
    assert pipeline_yaml.exists()
    assert "Docker start failed" in result or "failed" in result.lower()


# ---------------------------------------------------------------------------
# get_forager_status
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_forager_status_returns_containers(plugin):
    mock_container = MagicMock()
    mock_container.name = "forager-proj_a-hourly"
    mock_container.status = "running"
    mock_container.short_id = "abc123"

    mock_docker = MagicMock()
    mock_docker.containers.list.return_value = [mock_container]

    with patch.object(plugin, "_docker", return_value=mock_docker):
        result = await plugin.get_forager_status("proj_a")

    assert len(result["containers"]) == 1
    assert result["containers"][0]["status"] == "running"
    assert result["containers"][0]["name"] == "forager-proj_a-hourly"


@pytest.mark.asyncio
async def test_get_forager_status_returns_empty_on_error(plugin):
    mock_docker = MagicMock()
    mock_docker.containers.list.side_effect = Exception("Docker unavailable")

    with patch.object(plugin, "_docker", return_value=mock_docker):
        result = await plugin.get_forager_status("proj_x")

    assert result["containers"] == []
    assert "error" in result


@pytest.mark.asyncio
async def test_get_forager_status_no_containers(plugin):
    mock_docker = MagicMock()
    mock_docker.containers.list.return_value = []

    with patch.object(plugin, "_docker", return_value=mock_docker):
        result = await plugin.get_forager_status("proj_empty")

    assert result["containers"] == []
    assert "error" not in result
