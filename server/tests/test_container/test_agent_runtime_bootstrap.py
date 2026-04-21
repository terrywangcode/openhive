"""Tests for separated agent runtime bootstrap helpers."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from hive import runtime_workspace
from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.scope import AgentScope
from hive.container.agent_runtime_bootstrap import (
    build_agent_runtime_from_env,
    decode_agent_config,
    encode_agent_config,
)
from hive.container.task_relay_client import GatewayTaskRelayHTTPClient


def _config() -> AgentConfig:
    return AgentConfig(
        agent_id="keeper:test",
        role="keeper",
        system_prompt="You are a test agent.",
        scope=AgentScope(project_id="test", agent_id="keeper:test"),
        memory_config=MemoryConfig(path="projects/test/MEMORY.md"),
        llm=LLMConfig(model="qwen3-max", fallback_model="gpt-4.1-mini"),
        tools=[],
    )


def test_encode_decode_agent_config_resolves_workspace_relative_memory_path(tmp_path: Path) -> None:
    encoded = encode_agent_config(_config())

    decoded = decode_agent_config(encoded, workspace_root=tmp_path)

    assert decoded.agent_id == "keeper:test"
    assert decoded.llm.model == "qwen3-max"
    assert decoded.llm.fallback_model == "gpt-4.1-mini"
    assert decoded.memory_config.path == str(tmp_path / "projects/test/MEMORY.md")


def test_decode_agent_config_resolves_relative_workspace_against_repo_root(monkeypatch) -> None:
    repo_root = Path("/tmp/openhive-repo")
    monkeypatch.setattr(runtime_workspace, "_REPO_ROOT", repo_root)
    monkeypatch.setenv("HIVE_WORKSPACE", ".runtime")

    decoded = decode_agent_config(encode_agent_config(_config()), workspace_root=Path(".runtime"))

    assert decoded.memory_config.path == str(repo_root / ".runtime" / "projects" / "test" / "MEMORY.md")


def test_build_agent_runtime_from_env_uses_relay_without_plaintext_api_key(monkeypatch) -> None:
    monkeypatch.setenv("HIVE_AGENT_CONFIG_JSON", encode_agent_config(_config()))
    monkeypatch.setenv("HIVE_WORKSPACE", "/tmp/agent-workspace")
    monkeypatch.setenv("HIVE_DEPLOYMENT_BACKEND", "kubernetes")
    monkeypatch.setenv("HIVE_PIPELINE_IMAGE", "openhive-sandbox:test")
    monkeypatch.setenv("HIVE_K8S_PIPELINE_NAMESPACE", "sandbox-jobs")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    deployment_plugin = MagicMock()
    evolution_plugin = MagicMock()

    with (
        patch("hive.container.agent_runtime_bootstrap.HiveAgent") as mock_agent,
        patch(
            "hive.container.agent_runtime_bootstrap.build_deployment_plugin",
            return_value=(deployment_plugin, "kubernetes"),
        ) as build_plugin,
        patch(
            "hive.container.agent_runtime_bootstrap.resolve_project_evolution_plugin",
            return_value=evolution_plugin,
        ) as resolve_evolution_plugin,
    ):
        runtime, engine = build_agent_runtime_from_env()

    assert runtime is mock_agent.return_value
    assert engine is None
    assert mock_agent.call_args.kwargs["api_key"] is None
    assert isinstance(mock_agent.call_args.kwargs["llm_relay"], GatewayTaskRelayHTTPClient)
    assert mock_agent.call_args.kwargs["session_factory"] is None
    assert mock_agent.call_args.kwargs["deployment_plugin"] is deployment_plugin
    assert mock_agent.call_args.kwargs["evolution_plugin"] is evolution_plugin
    build_settings = build_plugin.call_args.kwargs["settings"]
    assert build_settings.hive_deployment_backend == "kubernetes"
    assert build_settings.hive_pipeline_image == "openhive-sandbox:test"
    assert build_settings.hive_k8s_pipeline_namespace == "sandbox-jobs"
    resolve_evolution_plugin.assert_called_once()


def test_build_agent_runtime_from_env_returns_none_without_config(monkeypatch) -> None:
    monkeypatch.delenv("HIVE_AGENT_CONFIG_JSON", raising=False)

    runtime, engine = build_agent_runtime_from_env()

    assert runtime is None
    assert engine is None
