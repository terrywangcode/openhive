"""Tests for KubernetesDeploymentPlugin."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest
import yaml

from hive.plugins.deployment.kubernetes import (
    _PIPELINE_MANAGED_LABEL,
    _PIPELINE_MANAGED_VALUE,
    _PIPELINE_NAME_ANNOTATION,
    _PROJECT_ID_ANNOTATION,
    KubernetesConfigMap,
    KubernetesCronJob,
    KubernetesCronJobStatus,
    KubernetesDeploymentPlugin,
    KubernetesJob,
    KubernetesJobSpec,
    KubernetesJobStatus,
    KubernetesObjectMeta,
    KubernetesPodSpec,
    KubernetesPodTemplateSpec,
)


@dataclass(slots=True)
class _FakeKubernetesWorkloadApi:
    config_maps: dict[str, KubernetesConfigMap] = field(default_factory=dict)
    jobs: dict[str, KubernetesJob] = field(default_factory=dict)
    cron_jobs: dict[str, KubernetesCronJob] = field(default_factory=dict)
    created_config_maps: list[str] = field(default_factory=list)
    replaced_config_maps: list[str] = field(default_factory=list)
    deleted_config_maps: list[str] = field(default_factory=list)
    created_jobs: list[str] = field(default_factory=list)
    replaced_jobs: list[str] = field(default_factory=list)
    deleted_jobs: list[str] = field(default_factory=list)
    created_cron_jobs: list[str] = field(default_factory=list)
    replaced_cron_jobs: list[str] = field(default_factory=list)
    deleted_cron_jobs: list[str] = field(default_factory=list)

    async def get_config_map(self, *, namespace: str, name: str) -> KubernetesConfigMap | None:
        del namespace
        return self.config_maps.get(name)

    async def create_config_map(self, *, namespace: str, config_map: KubernetesConfigMap) -> KubernetesConfigMap:
        del namespace
        assert config_map.metadata.name is not None
        self.created_config_maps.append(config_map.metadata.name)
        self.config_maps[config_map.metadata.name] = config_map
        return config_map

    async def replace_config_map(
        self, *, namespace: str, name: str, config_map: KubernetesConfigMap
    ) -> KubernetesConfigMap:
        del namespace
        self.replaced_config_maps.append(name)
        self.config_maps[name] = config_map
        return config_map

    async def delete_config_map(self, *, namespace: str, name: str) -> None:
        del namespace
        self.deleted_config_maps.append(name)
        self.config_maps.pop(name, None)

    async def get_job(self, *, namespace: str, name: str) -> KubernetesJob | None:
        del namespace
        return self.jobs.get(name)

    async def create_job(self, *, namespace: str, job: KubernetesJob) -> KubernetesJob:
        del namespace
        assert job.metadata.name is not None
        self.created_jobs.append(job.metadata.name)
        self.jobs[job.metadata.name] = job
        return job

    async def replace_job(self, *, namespace: str, name: str, job: KubernetesJob) -> KubernetesJob:
        del namespace
        self.replaced_jobs.append(name)
        self.jobs[name] = job
        return job

    async def delete_job(self, *, namespace: str, name: str) -> None:
        del namespace
        self.deleted_jobs.append(name)
        self.jobs.pop(name, None)

    async def list_jobs(self, *, namespace: str, label_selector: str | None = None) -> list[KubernetesJob]:
        del namespace
        return _filter_by_label_selector(list(self.jobs.values()), label_selector)

    async def get_cron_job(self, *, namespace: str, name: str) -> KubernetesCronJob | None:
        del namespace
        return self.cron_jobs.get(name)

    async def create_cron_job(self, *, namespace: str, cron_job: KubernetesCronJob) -> KubernetesCronJob:
        del namespace
        assert cron_job.metadata.name is not None
        self.created_cron_jobs.append(cron_job.metadata.name)
        self.cron_jobs[cron_job.metadata.name] = cron_job
        return cron_job

    async def replace_cron_job(self, *, namespace: str, name: str, cron_job: KubernetesCronJob) -> KubernetesCronJob:
        del namespace
        self.replaced_cron_jobs.append(name)
        self.cron_jobs[name] = cron_job
        return cron_job

    async def delete_cron_job(self, *, namespace: str, name: str) -> None:
        del namespace
        self.deleted_cron_jobs.append(name)
        self.cron_jobs.pop(name, None)

    async def list_cron_jobs(self, *, namespace: str, label_selector: str | None = None) -> list[KubernetesCronJob]:
        del namespace
        return _filter_by_label_selector(list(self.cron_jobs.values()), label_selector)


def _filter_by_label_selector(resources: list, label_selector: str | None):
    if not label_selector:
        return resources
    key, value = label_selector.split("=", 1)
    return [resource for resource in resources if resource.metadata.labels.get(key) == value]


@pytest.mark.asyncio
async def test_deploy_pipeline_creates_config_map_and_cron_job(tmp_path) -> None:
    api = _FakeKubernetesWorkloadApi()
    plugin = KubernetesDeploymentPlugin(
        api=api,
        workspace=tmp_path,
        image="openhive-sandbox:test",
        namespace="hive-sandbox",
    )

    result = await plugin.deploy_pipeline(
        "proj_a",
        {
            "pipeline_name": "hourly-classify",
            "schedule": "0 * * * *",
            "steps": ["fetch", "classify"],
        },
    )

    assert "cronjob" in result.lower()
    pipeline_yaml = tmp_path / "proj_a" / "pipeline" / "pipeline.yaml"
    assert pipeline_yaml.exists()
    written = yaml.safe_load(pipeline_yaml.read_text(encoding="utf-8"))
    assert written["project_id"] == "proj_a"
    assert written["steps"] == ["fetch", "classify"]

    assert len(api.created_config_maps) == 1
    config_map = api.config_maps[api.created_config_maps[0]]
    assert "pipeline.yaml" in config_map.data
    assert config_map.metadata.annotations[_PROJECT_ID_ANNOTATION] == "proj_a"

    assert len(api.created_cron_jobs) == 1
    cron_job = api.cron_jobs[api.created_cron_jobs[0]]
    assert cron_job.spec.schedule == "0 * * * *"
    container = cron_job.spec.job_template.spec.template.spec.containers[0]
    assert container.command == ["python", "-m", "hive.pipelines.job_entrypoint"]
    env = {item.name: item.value for item in container.env}
    assert env["PIPELINE_PROJECT_ID"] == "proj_a"
    assert env["HIVE_WORKSPACE"] == "/data/pipelines"


@pytest.mark.asyncio
async def test_deploy_pipeline_updates_existing_workload_and_switches_to_job(tmp_path) -> None:
    api = _FakeKubernetesWorkloadApi()
    plugin = KubernetesDeploymentPlugin(
        api=api,
        workspace=tmp_path,
        image="openhive-sandbox:test",
        namespace="hive-sandbox",
    )

    first_result = await plugin.deploy_pipeline(
        "proj_b",
        {
            "pipeline_name": "manual-refresh",
            "schedule": "0 * * * *",
            "steps": ["fetch"],
        },
    )
    assert "cronjob" in first_result.lower()

    workload_name = api.created_cron_jobs[0]
    config_map_name = api.created_config_maps[0]
    existing_cron_job = api.cron_jobs[workload_name]
    api.cron_jobs[workload_name] = existing_cron_job.model_copy(
        update={
            "metadata": existing_cron_job.metadata.model_copy(update={"resource_version": "5"}),
        }
    )
    existing_config_map = api.config_maps[config_map_name]
    api.config_maps[config_map_name] = existing_config_map.model_copy(
        update={
            "metadata": existing_config_map.metadata.model_copy(update={"resource_version": "8"}),
        }
    )

    second_result = await plugin.deploy_pipeline(
        "proj_b",
        {
            "pipeline_name": "manual-refresh",
            "schedule": "@once",
            "steps": ["fetch", "report"],
        },
    )

    assert "job" in second_result.lower()
    assert workload_name in api.deleted_cron_jobs
    assert workload_name in api.created_jobs
    assert config_map_name in api.replaced_config_maps
    assert workload_name not in api.cron_jobs
    assert api.jobs[workload_name].metadata.annotations[_PIPELINE_NAME_ANNOTATION] == "manual-refresh"


@pytest.mark.asyncio
async def test_get_pipeline_status_reports_failed_cron_job_runs() -> None:
    api = _FakeKubernetesWorkloadApi()
    plugin = KubernetesDeploymentPlugin(
        api=api,
        workspace=None,
        image="openhive-sandbox:test",
        namespace="hive-sandbox",
    )

    cron_job = KubernetesCronJob(
        metadata=KubernetesObjectMeta(
            name="oh-pipeline-proj-c-hourly-000001",
            namespace="hive-sandbox",
            labels={
                _PIPELINE_MANAGED_LABEL: _PIPELINE_MANAGED_VALUE,
                "app.kubernetes.io/name": "openhive",
            },
            annotations={
                _PROJECT_ID_ANNOTATION: "proj_c",
                _PIPELINE_NAME_ANNOTATION: "hourly-refresh",
            },
        ),
        spec=plugin._build_cron_job(
            project_id="proj_c",
            pipeline_name="hourly-refresh",
            workload_name="oh-pipeline-proj-c-hourly-000001",
            config_map_name="oh-pipeline-proj-c-hourly-000001-cfg",
            schedule="0 * * * *",
        ).spec,
        status=KubernetesCronJobStatus(lastScheduleTime="2026-04-15T10:00:00Z"),
    )
    api.cron_jobs[cron_job.metadata.name or ""] = cron_job

    failed_job = KubernetesJob(
        metadata=KubernetesObjectMeta(
            name="oh-pipeline-proj-c-hourly-000001-290001",
            namespace="hive-sandbox",
            labels={
                _PIPELINE_MANAGED_LABEL: _PIPELINE_MANAGED_VALUE,
                "app.kubernetes.io/name": "openhive",
                "openhive.io/pipeline-workload": "oh-pipeline-proj-c-hourly-000001",
                "openhive.io/pipeline-role": "cronjob-child",
            },
            annotations={
                _PROJECT_ID_ANNOTATION: "proj_c",
                _PIPELINE_NAME_ANNOTATION: "hourly-refresh",
            },
        ),
        spec=KubernetesJobSpec(
            template=KubernetesPodTemplateSpec(
                spec=KubernetesPodSpec(containers=[]),
            )
        ),
        status=KubernetesJobStatus(failed=1, startTime="2026-04-15T10:00:01Z"),
    )
    api.jobs[failed_job.metadata.name or ""] = failed_job

    result = await plugin.get_pipeline_status("proj_c")

    assert "error" not in result
    assert len(result["workloads"]) == 1
    workload = result["workloads"][0]
    assert workload["kind"] == "CronJob"
    assert workload["status"] == "failed"
    assert workload["last_run_status"] == "failed"
    assert workload["last_run_name"] == failed_job.metadata.name
