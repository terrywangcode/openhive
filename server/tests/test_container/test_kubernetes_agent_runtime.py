"""Tests for the Kubernetes-backed agent runtime backend."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.scope import AgentScope
from hive.container.kubernetes_agent_runtime import (
    _AGENT_ID_ANNOTATION,
    _AGENT_ROLE_ANNOTATION,
    _CONTROLLER_ID_ANNOTATION,
    _GROUP_ID_ANNOTATION,
    _PROJECT_ID_ANNOTATION,
    _RUNTIME_MANAGED_LABEL,
    HttpKubernetesResourceApi,
    KubernetesAgentRuntime,
    KubernetesObjectMeta,
    KubernetesPod,
    KubernetesPodStatus,
    KubernetesService,
    _runtime_name_for_agent,
)


def _config(agent_id: str = "keeper:test") -> AgentConfig:
    return AgentConfig(
        agent_id=agent_id,
        role="keeper",
        system_prompt="test",
        scope=AgentScope(project_id="proj-test", agent_id=agent_id),
        memory_config=MemoryConfig(path="projects/proj-test/MEMORY.md"),
        llm=LLMConfig(model="claude-sonnet-4-6"),
        tools=[],
    )


@dataclass(slots=True)
class _FakeKubernetesApi:
    pods: dict[str, KubernetesPod] = field(default_factory=dict)
    services: dict[str, KubernetesService] = field(default_factory=dict)
    created_pods: list[str] = field(default_factory=list)
    deleted_pods: list[str] = field(default_factory=list)
    created_services: list[str] = field(default_factory=list)
    deleted_services: list[str] = field(default_factory=list)

    async def get_pod(self, *, namespace: str, name: str) -> KubernetesPod | None:
        del namespace
        return self.pods.get(name)

    async def create_pod(self, *, namespace: str, pod: KubernetesPod) -> KubernetesPod:
        del namespace
        assert pod.metadata.name is not None
        created = pod.model_copy(update={"status": KubernetesPodStatus(phase="Pending")})
        self.created_pods.append(pod.metadata.name)
        self.pods[pod.metadata.name] = created
        return created

    async def delete_pod(self, *, namespace: str, name: str) -> None:
        del namespace
        self.deleted_pods.append(name)
        self.pods.pop(name, None)

    async def list_pods(self, *, namespace: str, label_selector: str | None = None) -> list[KubernetesPod]:
        del namespace
        if not label_selector:
            return list(self.pods.values())
        required = {}
        for part in label_selector.split(","):
            key, value = part.split("=", 1)
            required[key] = value
        return [
            pod
            for pod in self.pods.values()
            if all(pod.metadata.labels.get(key) == value for key, value in required.items())
        ]

    async def get_service(self, *, namespace: str, name: str) -> KubernetesService | None:
        del namespace
        return self.services.get(name)

    async def create_service(self, *, namespace: str, service: KubernetesService) -> KubernetesService:
        del namespace
        assert service.metadata.name is not None
        self.created_services.append(service.metadata.name)
        self.services[service.metadata.name] = service
        return service

    async def delete_service(self, *, namespace: str, name: str) -> None:
        del namespace
        self.deleted_services.append(name)
        self.services.pop(name, None)


@pytest.mark.asyncio
async def test_kubernetes_agent_runtime_creates_service_and_pod() -> None:
    api = _FakeKubernetesApi()
    runtime = KubernetesAgentRuntime(
        api=api,
        gateway_url="http://hive-gateway.openhive.svc.cluster.local:8080",
        internal_secret="internal-secret",
        image="openhive-agent:dev",
        controller_id="gateway-a",
        extra_env={"HIVE_DEPLOYMENT_BACKEND": "kubernetes"},
    )

    record = await runtime.ensure_agent(_config())

    runtime_name = _runtime_name_for_agent("keeper:test")
    assert record.agent_id == "keeper:test"
    assert record.container_id == runtime_name
    assert record.owner_id == "gateway-a"
    assert record.base_url == f"http://{runtime_name}.hive-agents.svc.cluster.local:8090"
    assert api.created_services == [runtime_name]
    assert api.created_pods == [runtime_name]

    pod = api.pods[runtime_name]
    env = {item.name: item.value for item in pod.spec.containers[0].env}
    assert env["HIVE_WORKSPACE"] == "/data/config"
    assert env["HIVE_GATEWAY_URL"] == "http://hive-gateway.openhive.svc.cluster.local:8080"
    assert env["HIVE_INTERNAL_SECRET"] == "internal-secret"
    assert env["HIVE_AGENT_CONFIG_JSON"]
    assert env["HIVE_DEPLOYMENT_BACKEND"] == "kubernetes"
    assert pod.metadata.annotations[_AGENT_ID_ANNOTATION] == "keeper:test"
    assert pod.metadata.annotations[_CONTROLLER_ID_ANNOTATION] == "gateway-a"
    assert pod.metadata.annotations[_PROJECT_ID_ANNOTATION] == "proj-test"
    assert pod.metadata.annotations[_AGENT_ROLE_ANNOTATION] == "keeper"
    assert pod.metadata.labels[_RUNTIME_MANAGED_LABEL] == "kubernetes"
    assert len(record.container_id) <= 63


@pytest.mark.asyncio
async def test_kubernetes_agent_runtime_adds_group_annotation_when_present() -> None:
    api = _FakeKubernetesApi()
    runtime = KubernetesAgentRuntime(
        api=api,
        gateway_url="http://gateway.test",
        internal_secret="internal-secret",
        image="openhive-agent:dev",
        controller_id="gateway-a",
    )

    config = AgentConfig(
        agent_id="scout:proj-test:group-1",
        role="scout",
        system_prompt="test",
        scope=AgentScope(project_id="proj-test", group_id="group-1", agent_id="scout:proj-test:group-1"),
        memory_config=MemoryConfig(path="projects/proj-test/groups/group-1/MEMORY.md"),
        llm=LLMConfig(model="claude-sonnet-4-6"),
        tools=[],
    )

    await runtime.ensure_agent(config)

    runtime_name = _runtime_name_for_agent("scout:proj-test:group-1")
    pod = api.pods[runtime_name]
    assert pod.metadata.annotations[_GROUP_ID_ANNOTATION] == "group-1"


@pytest.mark.asyncio
async def test_kubernetes_agent_runtime_reuses_existing_running_pod() -> None:
    runtime_name = _runtime_name_for_agent("keeper:test")
    pod = KubernetesPod(
        metadata=KubernetesObjectMeta(
            name=runtime_name,
            namespace="hive-agents",
            labels={
                "app.kubernetes.io/name": "openhive",
                "app.kubernetes.io/component": "agent-runtime",
                _RUNTIME_MANAGED_LABEL: "kubernetes",
            },
            annotations={
                _AGENT_ID_ANNOTATION: "keeper:test",
                _CONTROLLER_ID_ANNOTATION: "gateway-old",
            },
        ),
        status=KubernetesPodStatus(phase="Running"),
    )
    api = _FakeKubernetesApi(pods={runtime_name: pod})
    runtime = KubernetesAgentRuntime(
        api=api,
        gateway_url="http://gateway.test",
        internal_secret="secret",
        image="openhive-agent:dev",
        controller_id="gateway-new",
    )

    record = await runtime.ensure_agent(_config())

    assert record.container_id == runtime_name
    assert record.owner_id == "gateway-old"
    assert api.created_pods == []
    assert api.created_services == [runtime_name]


@pytest.mark.asyncio
async def test_kubernetes_agent_runtime_recreates_terminal_pod() -> None:
    runtime_name = _runtime_name_for_agent("keeper:test")
    failed_pod = KubernetesPod(
        metadata=KubernetesObjectMeta(
            name=runtime_name,
            namespace="hive-agents",
            labels={
                "app.kubernetes.io/name": "openhive",
                "app.kubernetes.io/component": "agent-runtime",
                _RUNTIME_MANAGED_LABEL: "kubernetes",
            },
            annotations={
                _AGENT_ID_ANNOTATION: "keeper:test",
                _CONTROLLER_ID_ANNOTATION: "gateway-old",
            },
        ),
        status=KubernetesPodStatus(phase="Failed"),
    )
    api = _FakeKubernetesApi(pods={runtime_name: failed_pod})
    runtime = KubernetesAgentRuntime(
        api=api,
        gateway_url="http://gateway.test",
        internal_secret="secret",
        image="openhive-agent:dev",
        controller_id="gateway-new",
    )

    record = await runtime.ensure_agent(_config())

    assert api.deleted_pods == [runtime_name]
    assert api.created_pods == [runtime_name]
    assert record.owner_id == "gateway-new"
    assert record.status == "pending"


@pytest.mark.asyncio
async def test_kubernetes_agent_runtime_lists_managed_pods_only() -> None:
    managed_name = _runtime_name_for_agent("keeper:test")
    orphan_name = "manual-pod"
    managed = KubernetesPod(
        metadata=KubernetesObjectMeta(
            name=managed_name,
            namespace="hive-agents",
            labels={
                "app.kubernetes.io/name": "openhive",
                "app.kubernetes.io/component": "agent-runtime",
                _RUNTIME_MANAGED_LABEL: "kubernetes",
            },
            annotations={
                _AGENT_ID_ANNOTATION: "keeper:test",
                _CONTROLLER_ID_ANNOTATION: "gateway-a",
            },
        ),
        status=KubernetesPodStatus(phase="Running"),
    )
    unmanaged = KubernetesPod(
        metadata=KubernetesObjectMeta(
            name=orphan_name,
            namespace="hive-agents",
            labels={"app.kubernetes.io/name": "custom"},
            annotations={_AGENT_ID_ANNOTATION: "ignored"},
        ),
        status=KubernetesPodStatus(phase="Running"),
    )
    api = _FakeKubernetesApi(pods={managed_name: managed, orphan_name: unmanaged})
    runtime = KubernetesAgentRuntime(
        api=api,
        gateway_url="http://gateway.test",
        internal_secret="secret",
        image="openhive-agent:dev",
        controller_id="gateway-a",
    )

    rows = await runtime.list_agents()

    assert len(rows) == 1
    assert rows[0].agent_id == "keeper:test"
    assert rows[0].container_id == managed_name
    assert rows[0].status == "running"
    assert rows[0].owner_id == "gateway-a"


@pytest.mark.asyncio
async def test_kubernetes_agent_runtime_stop_agent_deletes_pod_and_service() -> None:
    api = _FakeKubernetesApi()
    runtime = KubernetesAgentRuntime(
        api=api,
        gateway_url="http://gateway.test",
        internal_secret="secret",
        image="openhive-agent:dev",
    )
    runtime_name = _runtime_name_for_agent("keeper:test")

    await runtime.stop_agent(agent_id="keeper:test", container_id=runtime_name)

    assert api.deleted_pods == [runtime_name]
    assert api.deleted_services == [runtime_name]


@pytest.mark.asyncio
async def test_http_kubernetes_resource_api_uses_expected_paths_and_headers(tmp_path: Path) -> None:
    requests: list[tuple[str, str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(
            (
                request.method,
                str(request.url),
                request.headers.get("Authorization"),
            )
        )
        if request.url.path.endswith("/services/runtime-a"):
            return httpx.Response(404, json={"kind": "Status", "code": 404})
        if request.url.path.endswith("/pods") and request.method == "GET":
            label_selector = parse_qs(request.url.query.decode()).get("labelSelector", [""])[0]
            assert "app.kubernetes.io/component=agent-runtime" in label_selector
            return httpx.Response(200, json={"items": []})
        return httpx.Response(200, json={"metadata": {"name": "runtime-a"}, "status": {"phase": "Running"}})

    token_file = tmp_path / "token.txt"
    token_file.write_text("token-from-file", encoding="utf-8")
    api = HttpKubernetesResourceApi(
        api_url="https://kubernetes.example",
        bearer_token=token_file.read_text(encoding="utf-8"),
        verify=False,
        transport=httpx.MockTransport(handler),
    )

    service = await api.get_service(namespace="hive-agents", name="runtime-a")
    pods = await api.list_pods(
        namespace="hive-agents",
        label_selector="app.kubernetes.io/component=agent-runtime",
    )

    assert service is None
    assert pods == []
    assert requests[0][0] == "GET"
    assert requests[0][1] == "https://kubernetes.example/api/v1/namespaces/hive-agents/services/runtime-a"
    assert requests[0][2] == "Bearer token-from-file"
    assert requests[1][1].startswith("https://kubernetes.example/api/v1/namespaces/hive-agents/pods?")
