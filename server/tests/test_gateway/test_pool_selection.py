"""Tests for composition-root AgentPool selection in ``hive.main``."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from hive.errors import StartupError
from hive.main import _build_agent_pool


@pytest.mark.asyncio
async def test_build_agent_pool_defaults_to_local_backend(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("HOSTNAME", raising=False)
    pool = MagicMock()
    deployment_plugin = MagicMock()
    settings = SimpleNamespace(
        hive_max_active_agents=37,
        hive_agent_idle_timeout=123,
    )
    workspace = tmp_path / "projects"
    workspace.mkdir()

    with patch("hive.main.LocalAgentPool", return_value=pool) as local_pool:
        built_pool, backend, runtime_backend, controller_id = _build_agent_pool(
            settings=settings,
            session_factory=MagicMock(),
            workspace=workspace,
            credential_proxy=MagicMock(),
            rate_limit_backend=MagicMock(),
            deployment_plugin=deployment_plugin,
            deployment_env={"HIVE_DEPLOYMENT_BACKEND": "none"},
        )

    assert built_pool is pool
    assert backend == "local"
    assert runtime_backend is None
    assert controller_id == "gateway"
    local_pool.assert_called_once()
    assert local_pool.call_args.kwargs["workspace"] == workspace
    assert local_pool.call_args.kwargs["deployment_plugin"] is deployment_plugin
    assert local_pool.call_args.kwargs["max_active"] == 37
    assert local_pool.call_args.kwargs["idle_timeout"] == 123


@pytest.mark.asyncio
async def test_build_agent_pool_selects_local_subprocess_container_runtime(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HOSTNAME", "gateway-pod-a")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-gateway-only")
    pool = MagicMock()
    runtime = MagicMock()
    settings = SimpleNamespace(
        hive_pool_backend="container",
        hive_container_runtime_backend="local_subprocess",
        gateway_internal_secret="relay-secret",
    )
    workspace = tmp_path / "projects"
    workspace.mkdir()

    with (
        patch("hive.main.LocalSubprocessAgentRuntime", return_value=runtime) as runtime_cls,
        patch("hive.main.ContainerAgentPool", return_value=pool) as pool_cls,
    ):
        built_pool, backend, runtime_backend, controller_id = _build_agent_pool(
            settings=settings,
            session_factory=MagicMock(),
            workspace=workspace,
            credential_proxy=MagicMock(),
            rate_limit_backend=MagicMock(),
            deployment_env={"HIVE_DEPLOYMENT_BACKEND": "docker"},
        )

    assert built_pool is pool
    assert backend == "container"
    assert runtime_backend == "local_subprocess"
    assert controller_id == "gateway-pod-a"
    runtime_cls.assert_called_once()
    assert runtime_cls.call_args.kwargs["gateway_url"] == "http://127.0.0.1:8080"
    assert runtime_cls.call_args.kwargs["internal_secret"] == "relay-secret"
    assert runtime_cls.call_args.kwargs["workspace_root"] == tmp_path
    assert runtime_cls.call_args.kwargs["controller_id"] == "gateway-pod-a"
    assert runtime_cls.call_args.kwargs["base_env"]["HIVE_DEPLOYMENT_BACKEND"] == "docker"
    assert "OPENAI_API_KEY" not in runtime_cls.call_args.kwargs["base_env"]
    pool_cls.assert_called_once_with(runtime=runtime, controller_id="gateway-pod-a")


@pytest.mark.asyncio
async def test_build_agent_pool_selects_kubernetes_container_runtime(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HOSTNAME", "gateway-pod-a")
    pool = MagicMock()
    runtime = MagicMock()
    settings = SimpleNamespace(
        hive_pool_backend="container",
        hive_container_runtime_backend="kubernetes",
        gateway_internal_secret="relay-secret",
        hive_agent_runtime_image="openhive-agent:test",
        hive_k8s_agent_namespace="custom-agents",
    )
    workspace = tmp_path / "projects"
    workspace.mkdir()

    with (
        patch("hive.main.KubernetesAgentRuntime.from_cluster_env", return_value=runtime) as runtime_cls,
        patch("hive.main.ContainerAgentPool", return_value=pool) as pool_cls,
    ):
        built_pool, backend, runtime_backend, controller_id = _build_agent_pool(
            settings=settings,
            session_factory=MagicMock(),
            workspace=workspace,
            credential_proxy=MagicMock(),
            rate_limit_backend=MagicMock(),
            deployment_env={
                "HIVE_DEPLOYMENT_BACKEND": "kubernetes",
                "HIVE_PIPELINE_IMAGE": "openhive-sandbox:test",
                "HIVE_K8S_PIPELINE_NAMESPACE": "hive-sandbox",
            },
        )

    assert built_pool is pool
    assert backend == "container"
    assert runtime_backend == "kubernetes"
    assert controller_id == "gateway-pod-a"
    runtime_cls.assert_called_once_with(
        gateway_url="http://hive-gateway.openhive.svc.cluster.local:8080",
        internal_secret="relay-secret",
        image="openhive-agent:test",
        namespace="custom-agents",
        controller_id="gateway-pod-a",
        extra_env={
            "HIVE_DEPLOYMENT_BACKEND": "kubernetes",
            "HIVE_PIPELINE_IMAGE": "openhive-sandbox:test",
            "HIVE_K8S_PIPELINE_NAMESPACE": "hive-sandbox",
        },
    )
    pool_cls.assert_called_once_with(runtime=runtime, controller_id="gateway-pod-a")


@pytest.mark.asyncio
async def test_build_agent_pool_rejects_invalid_pool_backend(tmp_path) -> None:
    settings = SimpleNamespace(hive_pool_backend="sidecar")
    workspace = tmp_path / "projects"
    workspace.mkdir()

    with pytest.raises(StartupError, match="Invalid HIVE_POOL_BACKEND"):
        _build_agent_pool(
            settings=settings,
            session_factory=MagicMock(),
            workspace=workspace,
            credential_proxy=MagicMock(),
            rate_limit_backend=MagicMock(),
        )


@pytest.mark.asyncio
async def test_build_agent_pool_rejects_invalid_container_runtime_backend(tmp_path) -> None:
    settings = SimpleNamespace(
        hive_pool_backend="container",
        hive_container_runtime_backend="docker",
        gateway_internal_secret="relay-secret",
    )
    workspace = tmp_path / "projects"
    workspace.mkdir()

    with pytest.raises(StartupError, match="Invalid HIVE_CONTAINER_RUNTIME_BACKEND"):
        _build_agent_pool(
            settings=settings,
            session_factory=MagicMock(),
            workspace=workspace,
            credential_proxy=MagicMock(),
            rate_limit_backend=MagicMock(),
        )


@pytest.mark.asyncio
async def test_build_agent_pool_rejects_blank_kubernetes_image(tmp_path) -> None:
    settings = SimpleNamespace(
        hive_pool_backend="container",
        hive_container_runtime_backend="kubernetes",
        gateway_internal_secret="relay-secret",
        hive_agent_runtime_image="",
    )
    workspace = tmp_path / "projects"
    workspace.mkdir()

    with pytest.raises(StartupError, match="HIVE_AGENT_RUNTIME_IMAGE"):
        _build_agent_pool(
            settings=settings,
            session_factory=MagicMock(),
            workspace=workspace,
            credential_proxy=MagicMock(),
            rate_limit_backend=MagicMock(),
        )
