"""Kubernetes-native DeploymentPlugin for pipeline workloads."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Literal, Protocol, cast

import httpx
import structlog
import yaml
from pydantic import BaseModel, ConfigDict, Field

from hive.errors import ConfigError
from hive.plugins.base import DeploymentPlugin
from hive.runtime_workspace import default_projects_root

logger = structlog.get_logger("hive.plugins.deployment.kubernetes")

_PIPELINE_MANAGED_LABEL = "openhive.io/pipeline-managed"
_PIPELINE_MANAGED_VALUE = "kubernetes"
_PROJECT_ID_ANNOTATION = "openhive.io/project-id"
_PIPELINE_NAME_ANNOTATION = "openhive.io/pipeline-name"
_WORKLOAD_NAME_LABEL = "openhive.io/pipeline-workload"
_WORKLOAD_ROLE_LABEL = "openhive.io/pipeline-role"
_RESOURCE_KIND_ANNOTATION = "openhive.io/resource-kind"
_ONE_OFF_MARKERS = {"", "@once", "once", "manual", "on-demand", "ondemand", "adhoc"}


class _KubernetesModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class KubernetesObjectMeta(_KubernetesModel):
    name: str | None = None
    namespace: str | None = None
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    creation_timestamp: str | None = Field(default=None, alias="creationTimestamp")
    resource_version: str | None = Field(default=None, alias="resourceVersion")


class KubernetesConfigMap(_KubernetesModel):
    api_version: str = Field(default="v1", alias="apiVersion")
    kind: Literal["ConfigMap"] = "ConfigMap"
    metadata: KubernetesObjectMeta
    data: dict[str, str] = Field(default_factory=dict)


class KubernetesConfigMapList(_KubernetesModel):
    items: list[KubernetesConfigMap] = Field(default_factory=list)


class KubernetesConfigMapVolumeSource(_KubernetesModel):
    name: str


class KubernetesVolume(_KubernetesModel):
    name: str
    config_map: KubernetesConfigMapVolumeSource | None = Field(default=None, alias="configMap")


class KubernetesVolumeMount(_KubernetesModel):
    name: str
    mount_path: str = Field(alias="mountPath")
    read_only: bool | None = Field(default=None, alias="readOnly")


class KubernetesEnvVar(_KubernetesModel):
    name: str
    value: str


class KubernetesContainer(_KubernetesModel):
    name: str
    image: str
    image_pull_policy: str = Field(alias="imagePullPolicy")
    command: list[str] = Field(default_factory=list)
    env: list[KubernetesEnvVar] = Field(default_factory=list)
    volume_mounts: list[KubernetesVolumeMount] = Field(default_factory=list, alias="volumeMounts")


class KubernetesLabelSelector(_KubernetesModel):
    match_labels: dict[str, str] = Field(default_factory=dict, alias="matchLabels")


class KubernetesPodSpec(_KubernetesModel):
    containers: list[KubernetesContainer] = Field(default_factory=list)
    restart_policy: Literal["Always", "Never", "OnFailure"] = Field(default="Never", alias="restartPolicy")
    volumes: list[KubernetesVolume] = Field(default_factory=list)


class KubernetesPodTemplateSpec(_KubernetesModel):
    metadata: KubernetesObjectMeta | None = None
    spec: KubernetesPodSpec


class KubernetesJobCondition(_KubernetesModel):
    type: str
    status: str
    reason: str | None = None
    message: str | None = None


class KubernetesJobStatus(_KubernetesModel):
    active: int | None = None
    succeeded: int | None = None
    failed: int | None = None
    start_time: str | None = Field(default=None, alias="startTime")
    completion_time: str | None = Field(default=None, alias="completionTime")
    conditions: list[KubernetesJobCondition] = Field(default_factory=list)


class KubernetesJobSpec(_KubernetesModel):
    template: KubernetesPodTemplateSpec
    backoff_limit: int | None = Field(default=None, alias="backoffLimit")


class KubernetesJobTemplateSpec(_KubernetesModel):
    metadata: KubernetesObjectMeta | None = None
    spec: KubernetesJobSpec


class KubernetesJob(_KubernetesModel):
    api_version: str = Field(default="batch/v1", alias="apiVersion")
    kind: Literal["Job"] = "Job"
    metadata: KubernetesObjectMeta
    spec: KubernetesJobSpec
    status: KubernetesJobStatus | None = None


class KubernetesJobList(_KubernetesModel):
    items: list[KubernetesJob] = Field(default_factory=list)


class KubernetesObjectReference(_KubernetesModel):
    name: str | None = None


class KubernetesCronJobStatus(_KubernetesModel):
    active: list[KubernetesObjectReference] = Field(default_factory=list)
    last_schedule_time: str | None = Field(default=None, alias="lastScheduleTime")
    last_successful_time: str | None = Field(default=None, alias="lastSuccessfulTime")


class KubernetesCronJobSpec(_KubernetesModel):
    schedule: str
    suspend: bool | None = None
    job_template: KubernetesJobTemplateSpec = Field(alias="jobTemplate")


class KubernetesCronJob(_KubernetesModel):
    api_version: str = Field(default="batch/v1", alias="apiVersion")
    kind: Literal["CronJob"] = "CronJob"
    metadata: KubernetesObjectMeta
    spec: KubernetesCronJobSpec
    status: KubernetesCronJobStatus | None = None


class KubernetesCronJobList(_KubernetesModel):
    items: list[KubernetesCronJob] = Field(default_factory=list)


class KubernetesWorkloadApi(Protocol):
    async def get_config_map(self, *, namespace: str, name: str) -> KubernetesConfigMap | None: ...

    async def create_config_map(self, *, namespace: str, config_map: KubernetesConfigMap) -> KubernetesConfigMap: ...

    async def replace_config_map(
        self, *, namespace: str, name: str, config_map: KubernetesConfigMap
    ) -> KubernetesConfigMap: ...

    async def delete_config_map(self, *, namespace: str, name: str) -> None: ...

    async def get_job(self, *, namespace: str, name: str) -> KubernetesJob | None: ...

    async def create_job(self, *, namespace: str, job: KubernetesJob) -> KubernetesJob: ...

    async def replace_job(self, *, namespace: str, name: str, job: KubernetesJob) -> KubernetesJob: ...

    async def delete_job(self, *, namespace: str, name: str) -> None: ...

    async def list_jobs(self, *, namespace: str, label_selector: str | None = None) -> list[KubernetesJob]: ...

    async def get_cron_job(self, *, namespace: str, name: str) -> KubernetesCronJob | None: ...

    async def create_cron_job(self, *, namespace: str, cron_job: KubernetesCronJob) -> KubernetesCronJob: ...

    async def replace_cron_job(
        self,
        *,
        namespace: str,
        name: str,
        cron_job: KubernetesCronJob,
    ) -> KubernetesCronJob: ...

    async def delete_cron_job(self, *, namespace: str, name: str) -> None: ...

    async def list_cron_jobs(self, *, namespace: str, label_selector: str | None = None) -> list[KubernetesCronJob]: ...


class HttpKubernetesWorkloadApi:
    """Small HTTP client for the Kubernetes APIs needed by the Pipeline plugin."""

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
    ) -> HttpKubernetesWorkloadApi:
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

        verify: bool | str = True
        ca_path = Path("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt")
        if ca_path.exists():
            verify = str(ca_path)

        return cls(
            api_url=resolved_api_url,
            bearer_token=resolved_token,
            verify=verify,
            timeout_seconds=timeout_seconds,
            transport=transport,
        )

    async def get_config_map(self, *, namespace: str, name: str) -> KubernetesConfigMap | None:
        response = await self._request("GET", f"/api/v1/namespaces/{namespace}/configmaps/{name}")
        if response.status_code == 404:
            return None
        return KubernetesConfigMap.model_validate(response.json())

    async def create_config_map(self, *, namespace: str, config_map: KubernetesConfigMap) -> KubernetesConfigMap:
        response = await self._request(
            "POST",
            f"/api/v1/namespaces/{namespace}/configmaps",
            json_body=config_map.model_dump(by_alias=True, exclude_none=True),
        )
        return KubernetesConfigMap.model_validate(response.json())

    async def replace_config_map(
        self, *, namespace: str, name: str, config_map: KubernetesConfigMap
    ) -> KubernetesConfigMap:
        response = await self._request(
            "PUT",
            f"/api/v1/namespaces/{namespace}/configmaps/{name}",
            json_body=config_map.model_dump(by_alias=True, exclude_none=True),
        )
        return KubernetesConfigMap.model_validate(response.json())

    async def delete_config_map(self, *, namespace: str, name: str) -> None:
        response = await self._request("DELETE", f"/api/v1/namespaces/{namespace}/configmaps/{name}")
        if response.status_code not in {200, 202, 404}:
            raise RuntimeError(
                f"Unexpected Kubernetes status while deleting ConfigMap {namespace}/{name}: {response.status_code}"
            )

    async def get_job(self, *, namespace: str, name: str) -> KubernetesJob | None:
        response = await self._request("GET", f"/apis/batch/v1/namespaces/{namespace}/jobs/{name}")
        if response.status_code == 404:
            return None
        return KubernetesJob.model_validate(response.json())

    async def create_job(self, *, namespace: str, job: KubernetesJob) -> KubernetesJob:
        response = await self._request(
            "POST",
            f"/apis/batch/v1/namespaces/{namespace}/jobs",
            json_body=job.model_dump(by_alias=True, exclude_none=True),
        )
        return KubernetesJob.model_validate(response.json())

    async def replace_job(self, *, namespace: str, name: str, job: KubernetesJob) -> KubernetesJob:
        response = await self._request(
            "PUT",
            f"/apis/batch/v1/namespaces/{namespace}/jobs/{name}",
            json_body=job.model_dump(by_alias=True, exclude_none=True),
        )
        return KubernetesJob.model_validate(response.json())

    async def delete_job(self, *, namespace: str, name: str) -> None:
        response = await self._request("DELETE", f"/apis/batch/v1/namespaces/{namespace}/jobs/{name}")
        if response.status_code not in {200, 202, 404}:
            raise RuntimeError(
                f"Unexpected Kubernetes status while deleting Job {namespace}/{name}: {response.status_code}"
            )

    async def list_jobs(self, *, namespace: str, label_selector: str | None = None) -> list[KubernetesJob]:
        params = {"labelSelector": label_selector} if label_selector else None
        response = await self._request("GET", f"/apis/batch/v1/namespaces/{namespace}/jobs", params=params)
        return KubernetesJobList.model_validate(response.json()).items

    async def get_cron_job(self, *, namespace: str, name: str) -> KubernetesCronJob | None:
        response = await self._request("GET", f"/apis/batch/v1/namespaces/{namespace}/cronjobs/{name}")
        if response.status_code == 404:
            return None
        return KubernetesCronJob.model_validate(response.json())

    async def create_cron_job(self, *, namespace: str, cron_job: KubernetesCronJob) -> KubernetesCronJob:
        response = await self._request(
            "POST",
            f"/apis/batch/v1/namespaces/{namespace}/cronjobs",
            json_body=cron_job.model_dump(by_alias=True, exclude_none=True),
        )
        return KubernetesCronJob.model_validate(response.json())

    async def replace_cron_job(
        self,
        *,
        namespace: str,
        name: str,
        cron_job: KubernetesCronJob,
    ) -> KubernetesCronJob:
        response = await self._request(
            "PUT",
            f"/apis/batch/v1/namespaces/{namespace}/cronjobs/{name}",
            json_body=cron_job.model_dump(by_alias=True, exclude_none=True),
        )
        return KubernetesCronJob.model_validate(response.json())

    async def delete_cron_job(self, *, namespace: str, name: str) -> None:
        response = await self._request("DELETE", f"/apis/batch/v1/namespaces/{namespace}/cronjobs/{name}")
        if response.status_code not in {200, 202, 404}:
            raise RuntimeError(
                f"Unexpected Kubernetes status while deleting CronJob {namespace}/{name}: {response.status_code}"
            )

    async def list_cron_jobs(self, *, namespace: str, label_selector: str | None = None) -> list[KubernetesCronJob]:
        params = {"labelSelector": label_selector} if label_selector else None
        response = await self._request("GET", f"/apis/batch/v1/namespaces/{namespace}/cronjobs", params=params)
        return KubernetesCronJobList.model_validate(response.json()).items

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
            raise RuntimeError(f"Kubernetes API request failed for {method} {path}: {detail}") from exc
        return response


class KubernetesDeploymentPlugin(DeploymentPlugin):
    """Deploy pipelines as Kubernetes Jobs or CronJobs."""

    def __init__(
        self,
        *,
        api: KubernetesWorkloadApi,
        workspace: Path | None = None,
        image: str,
        namespace: str = "hive-sandbox",
        image_pull_policy: str = "IfNotPresent",
        workspace_path: str = "/data/pipelines",
    ) -> None:
        self._api = api
        self._workspace = workspace or default_projects_root()
        self._image = image
        self._namespace = namespace
        self._image_pull_policy = image_pull_policy
        self._workspace_path = workspace_path.rstrip("/") or "/data/pipelines"

    @classmethod
    def from_cluster_env(
        cls,
        *,
        workspace: Path | None = None,
        image: str,
        namespace: str = "hive-sandbox",
        api: KubernetesWorkloadApi | None = None,
    ) -> KubernetesDeploymentPlugin:
        return cls(
            api=api or HttpKubernetesWorkloadApi.from_cluster_env(),
            workspace=workspace,
            image=image,
            namespace=namespace,
        )

    async def deploy_pipeline(self, project_id: str, config: dict) -> str:
        pipeline_config = _pipeline_manifest(project_id, config)
        pipeline_name = str(pipeline_config["pipeline_name"])
        schedule = str(pipeline_config.get("schedule", "") or "")
        workload_kind = _resolve_workload_kind(schedule)
        workload_name = _pipeline_workload_name(project_id, pipeline_name)
        config_map_name = f"{workload_name}-cfg"

        pipeline_dir = self._workspace / project_id / "pipeline"
        pipeline_dir.mkdir(parents=True, exist_ok=True)
        pipeline_yaml = pipeline_dir / "pipeline.yaml"
        pipeline_yaml.write_text(
            yaml.safe_dump(pipeline_config, sort_keys=False),
            encoding="utf-8",
        )

        config_map = self._build_config_map(
            project_id=project_id,
            pipeline_name=pipeline_name,
            config_map_name=config_map_name,
            pipeline_yaml=pipeline_yaml.read_text(encoding="utf-8"),
        )

        try:
            await self._upsert_config_map(config_map_name, config_map)
            await self._delete_stale_workloads(workload_name, keep=workload_kind)
            if workload_kind == "cronjob":
                await self._upsert_cron_job(
                    workload_name,
                    self._build_cron_job(
                        project_id=project_id,
                        pipeline_name=pipeline_name,
                        workload_name=workload_name,
                        config_map_name=config_map_name,
                        schedule=schedule,
                    ),
                )
            else:
                await self._upsert_job(
                    workload_name,
                    self._build_job(
                        project_id=project_id,
                        pipeline_name=pipeline_name,
                        workload_name=workload_name,
                        config_map_name=config_map_name,
                    ),
                )
        except Exception as exc:
            logger.error(
                "deployment.kubernetes_deploy_failed",
                namespace=self._namespace,
                project_id=project_id,
                pipeline=pipeline_name,
                workload_kind=workload_kind,
                error=str(exc),
            )
            return f"Pipeline config written to {pipeline_yaml}. Kubernetes {workload_kind} deployment failed: {exc}."

        logger.info(
            "deployment.kubernetes_pipeline_deployed",
            namespace=self._namespace,
            project_id=project_id,
            pipeline=pipeline_name,
            workload_name=workload_name,
            workload_kind=workload_kind,
        )
        return (
            f"Pipeline '{pipeline_name}' deployed as Kubernetes {workload_kind} "
            f"{self._namespace}/{workload_name}. Schedule: {schedule or 'run-once'}."
        )

    async def get_pipeline_status(self, project_id: str) -> dict:
        try:
            cron_jobs = await self._api.list_cron_jobs(
                namespace=self._namespace,
                label_selector=_managed_label_selector(),
            )
            jobs = await self._api.list_jobs(
                namespace=self._namespace,
                label_selector=_managed_label_selector(),
            )
        except Exception as exc:
            logger.warning(
                "deployment.kubernetes_status_failed",
                namespace=self._namespace,
                project_id=project_id,
                error=str(exc),
            )
            return {"workloads": [], "containers": [], "error": str(exc)}

        project_cron_jobs = [cron_job for cron_job in cron_jobs if _project_id(cron_job.metadata) == project_id]
        project_jobs = [job for job in jobs if _project_id(job.metadata) == project_id]
        jobs_by_workload = _jobs_by_workload(project_jobs)
        workloads: list[dict[str, str | None]] = []

        for cron_job in project_cron_jobs:
            workload_name = cron_job.metadata.name or "unknown"
            last_job = _latest_job(jobs_by_workload.get(workload_name, []), role="cronjob-child")
            last_job_status = _job_runtime_status(last_job) if last_job is not None else None
            status = _cron_job_runtime_status(cron_job, last_job_status=last_job_status)
            workloads.append(
                {
                    "name": workload_name,
                    "kind": "CronJob",
                    "status": status,
                    "id": workload_name,
                    "schedule": cron_job.spec.schedule,
                    "last_run_name": last_job.metadata.name if last_job is not None else None,
                    "last_run_status": last_job_status,
                    "last_schedule_time": _last_schedule_time(cron_job),
                }
            )

        for job in project_jobs:
            if _workload_role(job.metadata) != "job":
                continue
            workload_name = job.metadata.name or "unknown"
            workloads.append(
                {
                    "name": workload_name,
                    "kind": "Job",
                    "status": _job_runtime_status(job),
                    "id": workload_name,
                    "schedule": None,
                    "last_run_name": workload_name,
                    "last_run_status": _job_runtime_status(job),
                    "last_schedule_time": _job_timestamp(job),
                }
            )

        workloads.sort(key=lambda item: (str(item.get("kind")), str(item.get("name"))))
        return {"workloads": workloads, "containers": workloads}

    async def _upsert_config_map(self, name: str, config_map: KubernetesConfigMap) -> None:
        existing = await self._api.get_config_map(namespace=self._namespace, name=name)
        if existing is None:
            await self._api.create_config_map(namespace=self._namespace, config_map=config_map)
            return
        updated = _copy_resource_version(config_map, existing.metadata.resource_version)
        if existing.metadata.resource_version:
            await self._api.replace_config_map(namespace=self._namespace, name=name, config_map=updated)
            return
        await self._api.delete_config_map(namespace=self._namespace, name=name)
        await self._api.create_config_map(namespace=self._namespace, config_map=config_map)

    async def _upsert_job(self, name: str, job: KubernetesJob) -> None:
        existing = await self._api.get_job(namespace=self._namespace, name=name)
        if existing is None:
            await self._api.create_job(namespace=self._namespace, job=job)
            return
        updated = _copy_resource_version(job, existing.metadata.resource_version)
        if existing.metadata.resource_version:
            await self._api.replace_job(namespace=self._namespace, name=name, job=updated)
            return
        await self._api.delete_job(namespace=self._namespace, name=name)
        await self._api.create_job(namespace=self._namespace, job=job)

    async def _upsert_cron_job(self, name: str, cron_job: KubernetesCronJob) -> None:
        existing = await self._api.get_cron_job(namespace=self._namespace, name=name)
        if existing is None:
            await self._api.create_cron_job(namespace=self._namespace, cron_job=cron_job)
            return
        updated = _copy_resource_version(cron_job, existing.metadata.resource_version)
        if existing.metadata.resource_version:
            await self._api.replace_cron_job(namespace=self._namespace, name=name, cron_job=updated)
            return
        await self._api.delete_cron_job(namespace=self._namespace, name=name)
        await self._api.create_cron_job(namespace=self._namespace, cron_job=cron_job)

    async def _delete_stale_workloads(self, workload_name: str, *, keep: Literal["job", "cronjob"]) -> None:
        if keep != "job":
            await self._api.delete_job(namespace=self._namespace, name=workload_name)
        if keep != "cronjob":
            await self._api.delete_cron_job(namespace=self._namespace, name=workload_name)

    def _build_config_map(
        self,
        *,
        project_id: str,
        pipeline_name: str,
        config_map_name: str,
        pipeline_yaml: str,
    ) -> KubernetesConfigMap:
        labels = self._managed_labels("config")
        annotations = {
            _PROJECT_ID_ANNOTATION: project_id,
            _PIPELINE_NAME_ANNOTATION: pipeline_name,
            _RESOURCE_KIND_ANNOTATION: "ConfigMap",
        }
        return KubernetesConfigMap(
            metadata=KubernetesObjectMeta(
                name=config_map_name,
                namespace=self._namespace,
                labels=labels,
                annotations=annotations,
            ),
            data={"pipeline.yaml": pipeline_yaml},
        )

    def _build_job(
        self,
        *,
        project_id: str,
        pipeline_name: str,
        workload_name: str,
        config_map_name: str,
    ) -> KubernetesJob:
        return KubernetesJob(
            metadata=KubernetesObjectMeta(
                name=workload_name,
                namespace=self._namespace,
                labels=self._managed_labels("job") | {_WORKLOAD_NAME_LABEL: workload_name, _WORKLOAD_ROLE_LABEL: "job"},
                annotations={
                    _PROJECT_ID_ANNOTATION: project_id,
                    _PIPELINE_NAME_ANNOTATION: pipeline_name,
                    _RESOURCE_KIND_ANNOTATION: "Job",
                },
            ),
            spec=KubernetesJobSpec(
                template=self._pod_template(
                    project_id=project_id,
                    pipeline_name=pipeline_name,
                    workload_name=workload_name,
                    config_map_name=config_map_name,
                    role="job",
                ),
                backoffLimit=1,
            ),
        )

    def _build_cron_job(
        self,
        *,
        project_id: str,
        pipeline_name: str,
        workload_name: str,
        config_map_name: str,
        schedule: str,
    ) -> KubernetesCronJob:
        return KubernetesCronJob(
            metadata=KubernetesObjectMeta(
                name=workload_name,
                namespace=self._namespace,
                labels=self._managed_labels("cronjob") | {_WORKLOAD_NAME_LABEL: workload_name},
                annotations={
                    _PROJECT_ID_ANNOTATION: project_id,
                    _PIPELINE_NAME_ANNOTATION: pipeline_name,
                    _RESOURCE_KIND_ANNOTATION: "CronJob",
                },
            ),
            spec=KubernetesCronJobSpec(
                schedule=schedule,
                jobTemplate=KubernetesJobTemplateSpec(
                    spec=KubernetesJobSpec(
                        template=self._pod_template(
                            project_id=project_id,
                            pipeline_name=pipeline_name,
                            workload_name=workload_name,
                            config_map_name=config_map_name,
                            role="cronjob-child",
                        ),
                        backoffLimit=1,
                    )
                ),
            ),
        )

    def _pod_template(
        self,
        *,
        project_id: str,
        pipeline_name: str,
        workload_name: str,
        config_map_name: str,
        role: str,
    ) -> KubernetesPodTemplateSpec:
        labels = self._managed_labels("job-pod") | {_WORKLOAD_NAME_LABEL: workload_name, _WORKLOAD_ROLE_LABEL: role}
        annotations = {
            _PROJECT_ID_ANNOTATION: project_id,
            _PIPELINE_NAME_ANNOTATION: pipeline_name,
            _RESOURCE_KIND_ANNOTATION: "PodTemplate",
        }
        return KubernetesPodTemplateSpec(
            metadata=KubernetesObjectMeta(labels=labels, annotations=annotations),
            spec=KubernetesPodSpec(
                restartPolicy="Never",
                containers=[
                    KubernetesContainer(
                        name="pipeline",
                        image=self._image,
                        imagePullPolicy=self._image_pull_policy,
                        command=["python", "-m", "hive.pipelines.job_entrypoint"],
                        env=[
                            KubernetesEnvVar(name="PIPELINE_PROJECT_ID", value=project_id),
                            KubernetesEnvVar(name="HIVE_WORKSPACE", value=self._workspace_path),
                        ],
                        volumeMounts=[
                            KubernetesVolumeMount(
                                name="pipeline-config",
                                mountPath=str(Path(self._workspace_path) / project_id / "pipeline"),
                                readOnly=True,
                            )
                        ],
                    )
                ],
                volumes=[
                    KubernetesVolume(
                        name="pipeline-config",
                        configMap=KubernetesConfigMapVolumeSource(name=config_map_name),
                    )
                ],
            ),
        )

    @staticmethod
    def _managed_labels(component: str) -> dict[str, str]:
        return {
            "app.kubernetes.io/name": "openhive",
            "app.kubernetes.io/component": component,
            _PIPELINE_MANAGED_LABEL: _PIPELINE_MANAGED_VALUE,
        }


def _pipeline_manifest(project_id: str, config: dict) -> dict[str, object]:
    pipeline_name = str(config["pipeline_name"])
    schedule = str(config.get("schedule", "") or "")
    manifest: dict[str, object] = {
        "project_id": project_id,
        "pipeline_name": pipeline_name,
        "schedule": schedule,
        "steps": list(config.get("steps", [])),
    }
    step_configs = config.get("step_configs")
    if isinstance(step_configs, dict) and step_configs:
        manifest["step_configs"] = step_configs
    context = config.get("context")
    if isinstance(context, dict) and context:
        manifest["context"] = context
    return manifest


def _resolve_workload_kind(schedule: str) -> Literal["job", "cronjob"]:
    normalized = schedule.strip().lower()
    if normalized in _ONE_OFF_MARKERS:
        return "job"
    return "cronjob"


def _managed_label_selector() -> str:
    return f"{_PIPELINE_MANAGED_LABEL}={_PIPELINE_MANAGED_VALUE}"


def _pipeline_workload_name(project_id: str, pipeline_name: str) -> str:
    base = _slugify(f"{project_id}-{pipeline_name}") or "pipeline"
    suffix = hashlib.sha1(f"{project_id}:{pipeline_name}".encode()).hexdigest()[:8]
    prefix = "oh-pipeline"
    max_slug_length = 52 - len(prefix) - len(suffix) - 2
    safe_base = base[:max_slug_length].rstrip("-") or "pipeline"
    return f"{prefix}-{safe_base}-{suffix}"


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9-]+", "-", value.lower())
    return re.sub(r"-+", "-", slug).strip("-")


def _project_id(metadata: KubernetesObjectMeta) -> str:
    return metadata.annotations.get(_PROJECT_ID_ANNOTATION, "").strip()


def _workload_role(metadata: KubernetesObjectMeta) -> str:
    return metadata.labels.get(_WORKLOAD_ROLE_LABEL, "").strip()


def _jobs_by_workload(jobs: list[KubernetesJob]) -> dict[str, list[KubernetesJob]]:
    grouped: dict[str, list[KubernetesJob]] = {}
    for job in jobs:
        workload_name = job.metadata.labels.get(_WORKLOAD_NAME_LABEL, "").strip() or (job.metadata.name or "")
        grouped.setdefault(workload_name, []).append(job)
    return grouped


def _latest_job(jobs: list[KubernetesJob], *, role: str) -> KubernetesJob | None:
    candidates = [job for job in jobs if _workload_role(job.metadata) == role]
    if not candidates:
        return None
    return max(candidates, key=lambda job: _job_sort_key(job))


def _job_sort_key(job: KubernetesJob) -> tuple[str, str]:
    return (_job_timestamp(job), job.metadata.name or "")


def _job_timestamp(job: KubernetesJob) -> str:
    if job.status is None:
        return ""
    return job.status.completion_time or job.status.start_time or job.metadata.creation_timestamp or ""


def _job_runtime_status(job: KubernetesJob | None) -> str | None:
    if job is None:
        return None
    status = job.status
    if status is None:
        return "pending"
    if (status.failed or 0) > 0:
        return "failed"
    if (status.active or 0) > 0:
        return "running"
    if (status.succeeded or 0) > 0:
        return "succeeded"
    for condition in status.conditions:
        if condition.type.lower() == "failed" and condition.status == "True":
            return "failed"
        if condition.type.lower() == "complete" and condition.status == "True":
            return "succeeded"
    return "pending"


def _cron_job_runtime_status(cron_job: KubernetesCronJob, *, last_job_status: str | None) -> str:
    if cron_job.spec.suspend:
        return "suspended"
    if cron_job.status is not None and cron_job.status.active:
        return "running"
    if last_job_status == "failed":
        return "failed"
    if last_job_status == "succeeded":
        return "scheduled"
    return "scheduled"


def _last_schedule_time(cron_job: KubernetesCronJob) -> str | None:
    if cron_job.status is None:
        return None
    return cron_job.status.last_schedule_time or cron_job.status.last_successful_time


def _copy_resource_version[T: (KubernetesConfigMap, KubernetesJob, KubernetesCronJob)](
    resource: T,
    resource_version: str | None,
) -> T:
    if not resource_version:
        return resource
    return cast(
        T,
        resource.model_copy(
            update={
                "metadata": resource.metadata.model_copy(update={"resource_version": resource_version}),
            }
        ),
    )
