"""Kubernetes-backed agent runtime backend for ContainerAgentPool.

This module manages one agent-runtime Pod plus one Service per OpenHive agent
identity. The Pod carries the exact ``agent_id`` and ``controller_id`` in
annotations so list/reconciliation logic can map OpenHive runtime rows back to
Kubernetes resources without relying on lossy label-safe rewrites.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field

from hive.agent.config import AgentConfig
from hive.container.agent_runtime_bootstrap import encode_agent_config
from hive.errors import ConfigError, PoolError
from hive.pool.runtime_contracts import AgentContainerRecord

_RUNTIME_MANAGED_LABEL = "openhive.io/runtime-backend"
_RUNTIME_MANAGED_VALUE = "kubernetes"
_RUNTIME_NAME_LABEL = "openhive.io/runtime-name"
_AGENT_ID_ANNOTATION = "openhive.io/agent-id"
_CONTROLLER_ID_ANNOTATION = "openhive.io/controller-id"
_PROJECT_ID_ANNOTATION = "openhive.io/project-id"
_AGENT_ROLE_ANNOTATION = "openhive.io/agent-role"
_GROUP_ID_ANNOTATION = "openhive.io/group-id"


class KubernetesRuntimeError(PoolError):
    """Raised when the Kubernetes runtime backend cannot manage agent lifecycles."""


class _KubernetesModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class KubernetesObjectMeta(_KubernetesModel):
    name: str | None = None
    namespace: str | None = None
    uid: str | None = None
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    deletion_timestamp: str | None = Field(default=None, alias="deletionTimestamp")


class KubernetesEnvVar(_KubernetesModel):
    name: str
    value: str


class KubernetesContainerPort(_KubernetesModel):
    name: str | None = None
    container_port: int = Field(alias="containerPort")


class KubernetesServicePort(_KubernetesModel):
    name: str | None = None
    port: int
    target_port: str | int = Field(alias="targetPort")


class KubernetesHTTPGetAction(_KubernetesModel):
    path: str
    port: str | int


class KubernetesProbe(_KubernetesModel):
    http_get: KubernetesHTTPGetAction = Field(alias="httpGet")


class KubernetesVolumeMount(_KubernetesModel):
    name: str
    mount_path: str = Field(alias="mountPath")


class KubernetesEmptyDirVolumeSource(_KubernetesModel):
    medium: str | None = None


class KubernetesVolume(_KubernetesModel):
    name: str
    empty_dir: KubernetesEmptyDirVolumeSource | None = Field(default=None, alias="emptyDir")


class KubernetesContainer(_KubernetesModel):
    name: str
    image: str
    image_pull_policy: str = Field(alias="imagePullPolicy")
    command: list[str] = Field(default_factory=list)
    env: list[KubernetesEnvVar] = Field(default_factory=list)
    ports: list[KubernetesContainerPort] = Field(default_factory=list)
    readiness_probe: KubernetesProbe | None = Field(default=None, alias="readinessProbe")
    liveness_probe: KubernetesProbe | None = Field(default=None, alias="livenessProbe")
    volume_mounts: list[KubernetesVolumeMount] = Field(default_factory=list, alias="volumeMounts")


class KubernetesPodSpec(_KubernetesModel):
    init_containers: list[KubernetesContainer] = Field(default_factory=list, alias="initContainers")
    containers: list[KubernetesContainer] = Field(default_factory=list)
    restart_policy: Literal["Always", "Never", "OnFailure"] = Field(default="Always", alias="restartPolicy")
    volumes: list[KubernetesVolume] = Field(default_factory=list)


class KubernetesPodStatus(_KubernetesModel):
    phase: str | None = None


class KubernetesPod(_KubernetesModel):
    api_version: str = Field(default="v1", alias="apiVersion")
    kind: Literal["Pod"] = "Pod"
    metadata: KubernetesObjectMeta
    spec: KubernetesPodSpec | None = None
    status: KubernetesPodStatus | None = None


class KubernetesPodList(_KubernetesModel):
    items: list[KubernetesPod] = Field(default_factory=list)


class KubernetesServiceSpec(_KubernetesModel):
    selector: dict[str, str] = Field(default_factory=dict)
    ports: list[KubernetesServicePort] = Field(default_factory=list)
    type: str | None = None


class KubernetesService(_KubernetesModel):
    api_version: str = Field(default="v1", alias="apiVersion")
    kind: Literal["Service"] = "Service"
    metadata: KubernetesObjectMeta
    spec: KubernetesServiceSpec | None = None


class KubernetesServiceList(_KubernetesModel):
    items: list[KubernetesService] = Field(default_factory=list)


class KubernetesResourceApi(Protocol):
    """Minimal Kubernetes resource API needed by the runtime backend."""

    async def get_pod(self, *, namespace: str, name: str) -> KubernetesPod | None:
        """Return one Pod or ``None`` when it does not exist."""
        ...

    async def create_pod(self, *, namespace: str, pod: KubernetesPod) -> KubernetesPod:
        """Create one Pod resource."""
        ...

    async def delete_pod(self, *, namespace: str, name: str) -> None:
        """Delete one Pod if it exists."""
        ...

    async def list_pods(
        self,
        *,
        namespace: str,
        label_selector: str | None = None,
    ) -> list[KubernetesPod]:
        """List Pods in one namespace."""
        ...

    async def get_service(self, *, namespace: str, name: str) -> KubernetesService | None:
        """Return one Service or ``None`` when it does not exist."""
        ...

    async def create_service(self, *, namespace: str, service: KubernetesService) -> KubernetesService:
        """Create one Service resource."""
        ...

    async def delete_service(self, *, namespace: str, name: str) -> None:
        """Delete one Service if it exists."""
        ...


class HttpKubernetesResourceApi:
    """Small HTTP client for the Kubernetes core v1 API."""

    def __init__(
        self,
        *,
        api_url: str,
        bearer_token: str | None = None,
        verify: bool | str = True,
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_url = api_url.rstrip("/")
        self._bearer_token = bearer_token.strip() if isinstance(bearer_token, str) else ""
        self._verify = verify
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    @classmethod
    def from_cluster_env(
        cls,
        *,
        api_url: str | None = None,
        bearer_token: str | None = None,
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> HttpKubernetesResourceApi:
        resolved_api_url = api_url or os.getenv("HIVE_K8S_API_URL", "").strip()
        if not resolved_api_url:
            host = os.getenv("KUBERNETES_SERVICE_HOST", "").strip()
            port = os.getenv("KUBERNETES_SERVICE_PORT_HTTPS", "443").strip() or "443"
            if not host:
                raise ConfigError("Kubernetes API URL is not configured. Set HIVE_K8S_API_URL or run in-cluster.")
            resolved_api_url = f"https://{host}:{port}"

        resolved_token = bearer_token or os.getenv("HIVE_K8S_BEARER_TOKEN", "").strip()
        if not resolved_token:
            token_path = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
            if token_path.exists():
                resolved_token = token_path.read_text(encoding="utf-8").strip()

        ca_path = Path("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt")
        verify: bool | str = True
        if ca_path.exists():
            verify = str(ca_path)

        return cls(
            api_url=resolved_api_url,
            bearer_token=resolved_token,
            verify=verify,
            timeout_seconds=timeout_seconds,
            transport=transport,
        )

    async def get_pod(self, *, namespace: str, name: str) -> KubernetesPod | None:
        response = await self._request("GET", f"/api/v1/namespaces/{namespace}/pods/{name}")
        if response.status_code == 404:
            return None
        return KubernetesPod.model_validate(response.json())

    async def create_pod(self, *, namespace: str, pod: KubernetesPod) -> KubernetesPod:
        response = await self._request(
            "POST",
            f"/api/v1/namespaces/{namespace}/pods",
            json_body=pod.model_dump(by_alias=True, exclude_none=True),
        )
        return KubernetesPod.model_validate(response.json())

    async def delete_pod(self, *, namespace: str, name: str) -> None:
        response = await self._request("DELETE", f"/api/v1/namespaces/{namespace}/pods/{name}")
        if response.status_code not in {200, 202, 404}:
            raise KubernetesRuntimeError(
                f"Unexpected Kubernetes status while deleting Pod {namespace}/{name}: {response.status_code}"
            )

    async def list_pods(
        self,
        *,
        namespace: str,
        label_selector: str | None = None,
    ) -> list[KubernetesPod]:
        params = {"labelSelector": label_selector} if label_selector else None
        response = await self._request("GET", f"/api/v1/namespaces/{namespace}/pods", params=params)
        return KubernetesPodList.model_validate(response.json()).items

    async def get_service(self, *, namespace: str, name: str) -> KubernetesService | None:
        response = await self._request("GET", f"/api/v1/namespaces/{namespace}/services/{name}")
        if response.status_code == 404:
            return None
        return KubernetesService.model_validate(response.json())

    async def create_service(self, *, namespace: str, service: KubernetesService) -> KubernetesService:
        response = await self._request(
            "POST",
            f"/api/v1/namespaces/{namespace}/services",
            json_body=service.model_dump(by_alias=True, exclude_none=True),
        )
        return KubernetesService.model_validate(response.json())

    async def delete_service(self, *, namespace: str, name: str) -> None:
        response = await self._request("DELETE", f"/api/v1/namespaces/{namespace}/services/{name}")
        if response.status_code not in {200, 202, 404}:
            raise KubernetesRuntimeError(
                f"Unexpected Kubernetes status while deleting Service {namespace}/{name}: {response.status_code}"
            )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: dict | None = None,
    ) -> httpx.Response:
        headers = {"Accept": "application/json"}
        if self._bearer_token:
            headers["Authorization"] = f"Bearer {self._bearer_token}"

        async with httpx.AsyncClient(
            base_url=self._api_url,
            headers=headers,
            verify=self._verify,
            timeout=self._timeout_seconds,
            transport=self._transport,
        ) as client:
            response = await client.request(method, path, params=params, json=json_body)

        if response.status_code == 404:
            return response
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            body = exc.response.text.strip()
            detail = body or exc.response.reason_phrase
            raise KubernetesRuntimeError(f"Kubernetes API request failed for {method} {path}: {detail}") from exc
        return response


class KubernetesAgentRuntime:
    """Kubernetes-backed ``AgentContainerRuntime`` implementation."""

    def __init__(
        self,
        *,
        api: KubernetesResourceApi,
        gateway_url: str,
        internal_secret: str,
        image: str,
        namespace: str = "hive-agents",
        controller_id: str = "gateway",
        image_pull_policy: str = "IfNotPresent",
        workspace_path: str = "/data/config",
        service_port: int = 8090,
        service_scheme: str = "http",
        cluster_domain: str = "cluster.local",
        bootstrap_source: str = "/app/defaults/agent",
        bootstrap_version: str = "v2.0-w24",
        extra_env: dict[str, str] | None = None,
    ) -> None:
        self._api = api
        self._gateway_url = gateway_url.rstrip("/")
        self._internal_secret = internal_secret
        self._image = image
        self._namespace = namespace
        self._controller_id = controller_id
        self._image_pull_policy = image_pull_policy
        self._workspace_path = workspace_path
        self._service_port = service_port
        self._service_scheme = service_scheme
        self._cluster_domain = cluster_domain.strip(".")
        self._bootstrap_source = bootstrap_source
        self._bootstrap_version = bootstrap_version
        self._extra_env = dict(extra_env or {})

    @classmethod
    def from_cluster_env(
        cls,
        *,
        gateway_url: str,
        internal_secret: str,
        image: str,
        namespace: str = "hive-agents",
        controller_id: str = "gateway",
        api: KubernetesResourceApi | None = None,
        extra_env: dict[str, str] | None = None,
    ) -> KubernetesAgentRuntime:
        return cls(
            api=api or HttpKubernetesResourceApi.from_cluster_env(),
            gateway_url=gateway_url,
            internal_secret=internal_secret,
            image=image,
            namespace=namespace,
            controller_id=controller_id,
            extra_env=extra_env,
        )

    async def ensure_agent(self, config: AgentConfig) -> AgentContainerRecord:
        runtime_name = _runtime_name_for_agent(config.agent_id)
        await self._ensure_service(runtime_name)
        existing = await self._api.get_pod(namespace=self._namespace, name=runtime_name)
        if existing is not None:
            self._validate_existing_pod(existing, expected_agent_id=config.agent_id)
            if not _is_terminal_pod(existing):
                return self._record_from_pod(existing)
            await self._api.delete_pod(namespace=self._namespace, name=runtime_name)

        created = await self._api.create_pod(
            namespace=self._namespace,
            pod=self._build_pod(runtime_name=runtime_name, config=config),
        )
        return self._record_from_pod(created)

    async def stop_agent(self, *, agent_id: str, container_id: str) -> None:
        service_name = _runtime_name_for_agent(agent_id)
        pod_name = container_id.strip() or service_name
        await self._api.delete_pod(namespace=self._namespace, name=pod_name)
        await self._api.delete_service(namespace=self._namespace, name=service_name)

    async def list_agents(self) -> list[AgentContainerRecord]:
        pods = await self._api.list_pods(namespace=self._namespace, label_selector=_runtime_label_selector())
        rows: list[AgentContainerRecord] = []
        for pod in pods:
            annotations = pod.metadata.annotations
            agent_id = annotations.get(_AGENT_ID_ANNOTATION, "").strip()
            if not agent_id:
                continue
            rows.append(self._record_from_pod(pod))
        return sorted(rows, key=lambda row: row.agent_id)

    async def _ensure_service(self, runtime_name: str) -> None:
        existing = await self._api.get_service(namespace=self._namespace, name=runtime_name)
        if existing is not None:
            return
        await self._api.create_service(
            namespace=self._namespace,
            service=self._build_service(runtime_name),
        )

    def _build_pod(self, *, runtime_name: str, config: AgentConfig) -> KubernetesPod:
        labels = self._runtime_labels(runtime_name)
        annotations = {
            _AGENT_ID_ANNOTATION: config.agent_id,
            _CONTROLLER_ID_ANNOTATION: self._controller_id,
            _PROJECT_ID_ANNOTATION: config.scope.project_id,
            _AGENT_ROLE_ANNOTATION: config.role,
        }
        if config.scope.group_id:
            annotations[_GROUP_ID_ANNOTATION] = config.scope.group_id
        volume_mount = KubernetesVolumeMount(name="workspace", mountPath=self._workspace_path)
        env_vars = [
            KubernetesEnvVar(name="HIVE_WORKSPACE", value=self._workspace_path),
            KubernetesEnvVar(name="HIVE_GATEWAY_URL", value=self._gateway_url),
            KubernetesEnvVar(name="HIVE_INTERNAL_SECRET", value=self._internal_secret),
            KubernetesEnvVar(name="HIVE_AGENT_CONFIG_JSON", value=encode_agent_config(config)),
        ]
        for key, value in sorted(self._extra_env.items()):
            env_vars.append(KubernetesEnvVar(name=key, value=value))

        container = KubernetesContainer(
            name="agent",
            image=self._image,
            imagePullPolicy=self._image_pull_policy,
            env=env_vars,
            ports=[KubernetesContainerPort(name="http", containerPort=self._service_port)],
            readinessProbe=KubernetesProbe(httpGet=KubernetesHTTPGetAction(path="/healthz", port="http")),
            livenessProbe=KubernetesProbe(httpGet=KubernetesHTTPGetAction(path="/healthz", port="http")),
            volumeMounts=[volume_mount],
        )
        init_container = KubernetesContainer(
            name="config-bootstrap",
            image=self._image,
            imagePullPolicy=self._image_pull_policy,
            command=["/bin/sh", "/app/scripts/k8s/bootstrap-config.sh"],
            env=[
                KubernetesEnvVar(name="BOOTSTRAP_SOURCE", value=self._bootstrap_source),
                KubernetesEnvVar(name="BOOTSTRAP_TARGET", value=self._workspace_path),
                KubernetesEnvVar(name="BOOTSTRAP_VERSION", value=self._bootstrap_version),
            ],
            volumeMounts=[volume_mount],
        )
        return KubernetesPod(
            metadata=KubernetesObjectMeta(
                name=runtime_name,
                namespace=self._namespace,
                labels=labels,
                annotations=annotations,
            ),
            spec=KubernetesPodSpec(
                initContainers=[init_container],
                containers=[container],
                volumes=[
                    KubernetesVolume(
                        name="workspace",
                        emptyDir=KubernetesEmptyDirVolumeSource(),
                    )
                ],
            ),
        )

    def _build_service(self, runtime_name: str) -> KubernetesService:
        return KubernetesService(
            metadata=KubernetesObjectMeta(
                name=runtime_name,
                namespace=self._namespace,
                labels=self._runtime_labels(runtime_name),
            ),
            spec=KubernetesServiceSpec(
                selector={_RUNTIME_NAME_LABEL: runtime_name},
                ports=[
                    KubernetesServicePort(
                        name="http",
                        port=self._service_port,
                        targetPort="http",
                    )
                ],
            ),
        )

    def _record_from_pod(self, pod: KubernetesPod) -> AgentContainerRecord:
        runtime_name = pod.metadata.name
        if not runtime_name:
            raise KubernetesRuntimeError("Managed agent Pod is missing metadata.name.")
        annotations = pod.metadata.annotations
        agent_id = annotations.get(_AGENT_ID_ANNOTATION, "").strip()
        if not agent_id:
            raise KubernetesRuntimeError(f"Managed agent Pod {runtime_name!r} is missing {_AGENT_ID_ANNOTATION!r}.")
        return AgentContainerRecord(
            agent_id=agent_id,
            container_id=runtime_name,
            base_url=self._service_base_url(runtime_name),
            status=_pod_status(pod),
            owner_id=annotations.get(_CONTROLLER_ID_ANNOTATION),
        )

    def _runtime_labels(self, runtime_name: str) -> dict[str, str]:
        return {
            "app.kubernetes.io/name": "openhive",
            "app.kubernetes.io/component": "agent-runtime",
            _RUNTIME_MANAGED_LABEL: _RUNTIME_MANAGED_VALUE,
            _RUNTIME_NAME_LABEL: runtime_name,
        }

    def _service_base_url(self, runtime_name: str) -> str:
        return (
            f"{self._service_scheme}://{runtime_name}.{self._namespace}.svc.{self._cluster_domain}:{self._service_port}"
        )

    @staticmethod
    def _validate_existing_pod(pod: KubernetesPod, *, expected_agent_id: str) -> None:
        pod_name = pod.metadata.name or "<unnamed>"
        actual_agent_id = pod.metadata.annotations.get(_AGENT_ID_ANNOTATION, "").strip()
        if not actual_agent_id:
            raise KubernetesRuntimeError(f"Existing agent Pod {pod_name!r} is missing {_AGENT_ID_ANNOTATION!r}.")
        if actual_agent_id != expected_agent_id:
            raise KubernetesRuntimeError(
                f"Existing agent Pod {pod_name!r} belongs to {actual_agent_id!r}, not {expected_agent_id!r}."
            )


def _runtime_label_selector() -> str:
    return ",".join(
        [
            "app.kubernetes.io/name=openhive",
            "app.kubernetes.io/component=agent-runtime",
            f"{_RUNTIME_MANAGED_LABEL}={_RUNTIME_MANAGED_VALUE}",
        ]
    )


def _runtime_name_for_agent(agent_id: str) -> str:
    slug = re.sub(r"[^a-z0-9-]+", "-", agent_id.lower())
    slug = re.sub(r"-+", "-", slug).strip("-") or "agent"
    digest = hashlib.sha1(agent_id.encode("utf-8")).hexdigest()[:10]
    prefix = "oh-agent"
    max_slug_length = 63 - len(prefix) - len(digest) - 2
    safe_slug = slug[:max_slug_length].rstrip("-") or "agent"
    return f"{prefix}-{safe_slug}-{digest}"


def _pod_status(pod: KubernetesPod) -> str:
    if pod.metadata.deletion_timestamp:
        return "terminating"
    phase = (pod.status.phase if pod.status is not None else "") or "Unknown"
    return phase.lower()


def _is_terminal_pod(pod: KubernetesPod) -> bool:
    return _pod_status(pod) in {"failed", "succeeded", "exited"}
