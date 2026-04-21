"""L8 — Kubernetes productization acceptance contracts.

This layer sits above the lower-level manifest, runtime, and plugin tests and
verifies that the repo contains the concrete control-plane, agent-runtime,
Pipeline, packaging, and diagnostics artifacts promised by the Kubernetes
productization epic.

Real-cluster smoke remains opt-in under ``test_k8s_smoke.py`` via
``HIVE_K8S_SMOKE=1``. The tests here intentionally run without a live cluster
so the acceptance surface stays validated in normal CI and local quick runs.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import yaml

from hive.container.kubernetes_agent_runtime import KubernetesAgentRuntime, KubernetesPodStatus
from hive.main import _build_agent_pool
from hive.plugins.deployment.kubernetes import (
    _PIPELINE_MANAGED_LABEL,
    _PIPELINE_MANAGED_VALUE,
    _PIPELINE_NAME_ANNOTATION,
    _PROJECT_ID_ANNOTATION,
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
from tests.test_container.test_kubernetes_agent_runtime import _config, _FakeKubernetesApi
from tests.test_k8s.conftest import (
    K8S_JOB_EXTERNAL_POSTGRES_MIGRATION_DIR,
    K8S_OVERLAY_FULL_GATEWAY_RUNTIME_DIR,
    K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR,
    REPO_ROOT,
)
from tests.test_k8s.test_preview_installer import _run_installer, _write_env_file
from tests.test_plugins.test_kubernetes_deployment import _FakeKubernetesWorkloadApi

DEPLOY_K8S_DOC = REPO_ROOT / "docs" / "deploy-k8s.md"
OPERATIONS_DOC = REPO_ROOT / "docs" / "operations.md"
K8S_ACCEPTANCE_DOC = REPO_ROOT / "docs" / "kubernetes-productization-acceptance.md"
K8S_SMOKE_TEST = REPO_ROOT / "server" / "tests" / "test_k8s" / "test_k8s_smoke.py"


def _yaml_from(path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _text(path) -> str:
    return path.read_text(encoding="utf-8")


class TestGate1PlatformRuntime:
    """Platform runtime acceptance gate."""

    def test_full_gateway_runtime_overlay_runs_real_control_plane(self) -> None:
        patch_manifest = _yaml_from(K8S_OVERLAY_FULL_GATEWAY_RUNTIME_DIR / "gateway-deployment-patch.yaml")

        container = patch_manifest["spec"]["template"]["spec"]["containers"][0]
        env = {item["name"]: item for item in container["env"]}

        assert container["command"][3] == "hive.main:app"
        assert env["HIVE_STRICT_STARTUP"]["value"] == "true"
        assert env["HIVE_POOL_BACKEND"]["value"] == "container"
        assert env["HIVE_CONTAINER_RUNTIME_BACKEND"]["value"] == "kubernetes"
        assert env["HIVE_STARTUP_MIGRATION_MODE"]["value"] == "check"
        assert env["HIVE_METADATA_CREATE_ON_STARTUP"]["value"] == "false"
        assert env["HIVE_AGENT_RUNTIME_GATEWAY_URL"]["value"] == (
            "http://hive-gateway.openhive.svc.cluster.local:8080"
        )

    def test_dashboard_overlay_supports_same_origin_platform_access(self) -> None:
        deployment = _yaml_from(K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR / "dashboard-deployment.yaml")
        service = _yaml_from(K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR / "dashboard-service.yaml")
        ingress = _yaml_from(K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR / "platform-ingress.yaml")

        container = deployment["spec"]["template"]["spec"]["containers"][0]
        env = {item["name"]: item for item in container["env"]}
        route_map = {
            entry["path"]: entry["backend"]["service"]["name"]
            for entry in ingress["spec"]["rules"][0]["http"]["paths"]
        }

        assert container["image"] == "ghcr.io/terrywongcode/openhive-dashboard:latest"
        assert env["HIVE_GATEWAY_INTERNAL_URL"]["value"] == (
            "http://hive-gateway.openhive.svc.cluster.local:8080"
        )
        assert container["readinessProbe"]["httpGet"]["path"] == "/dashboard-healthz"
        assert service["spec"]["ports"][0]["port"] == 3000
        assert route_map["/api"] == "hive-gateway"
        assert route_map["/healthz"] == "hive-gateway"
        assert route_map["/"] == "hive-dashboard"

    def test_external_postgres_and_repeatable_migrations_are_documented_and_packaged(self) -> None:
        migration_job = _yaml_from(K8S_JOB_EXTERNAL_POSTGRES_MIGRATION_DIR / "migration-job.yaml")
        deploy_doc = _text(DEPLOY_K8S_DOC)
        acceptance_doc = _text(K8S_ACCEPTANCE_DOC)

        container = migration_job["spec"]["template"]["spec"]["containers"][0]

        assert container["command"] == ["alembic", "upgrade", "head"]
        assert "external PostgreSQL" in deploy_doc
        assert "kubectl delete job openhive-db-migrate" in deploy_doc
        assert "dashboard login works" in acceptance_doc.lower()
        assert "migrations can be applied repeatably in-cluster" in acceptance_doc.lower()


class TestGate2AgentLifecycle:
    """Agent lifecycle acceptance gate."""

    @pytest.mark.asyncio
    async def test_application_can_start_in_container_pool_mode_with_kubernetes_runtime(self, tmp_path) -> None:
        settings = SimpleNamespace(
            hive_pool_backend="container",
            hive_container_runtime_backend="kubernetes",
            gateway_internal_secret="relay-secret",
            hive_agent_runtime_image="openhive-agent:test",
            hive_k8s_agent_namespace="hive-agents",
        )
        workspace = tmp_path / "projects"
        workspace.mkdir()
        pool = MagicMock()
        runtime = MagicMock()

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
        assert controller_id == "gateway"
        runtime_cls.assert_called_once()
        pool_cls.assert_called_once_with(runtime=runtime, controller_id="gateway")

    @pytest.mark.asyncio
    async def test_kubernetes_runtime_can_create_reuse_list_and_release_agent_identity(self) -> None:
        api = _FakeKubernetesApi()
        runtime = KubernetesAgentRuntime(
            api=api,
            gateway_url="http://hive-gateway.openhive.svc.cluster.local:8080",
            internal_secret="internal-secret",
            image="openhive-agent:dev",
            controller_id="gateway-a",
            extra_env={"HIVE_DEPLOYMENT_BACKEND": "kubernetes"},
        )

        first_record = await runtime.ensure_agent(_config())
        runtime_name = first_record.container_id
        created_pod = api.pods[runtime_name]
        api.pods[runtime_name] = created_pod.model_copy(update={"status": KubernetesPodStatus(phase="Running")})

        reused_record = await runtime.ensure_agent(_config())
        rows = await runtime.list_agents()
        await runtime.stop_agent(agent_id=first_record.agent_id, container_id=first_record.container_id)

        assert reused_record.container_id == first_record.container_id
        assert rows[0].agent_id == "keeper:test"
        assert rows[0].owner_id == "gateway-a"
        assert created_pod.metadata.annotations["openhive.io/agent-id"] == "keeper:test"
        assert created_pod.metadata.annotations["openhive.io/controller-id"] == "gateway-a"
        assert api.deleted_pods == [runtime_name]
        assert api.deleted_services == [runtime_name]


class TestGate3PipelineWorkloads:
    """Pipeline workload acceptance gate."""

    @pytest.mark.asyncio
    async def test_deploy_pipeline_uses_kubernetes_native_workloads(self, tmp_path) -> None:
        api = _FakeKubernetesWorkloadApi()
        plugin = KubernetesDeploymentPlugin(
            api=api,
            workspace=tmp_path,
            image="openhive-sandbox:test",
            namespace="hive-sandbox",
        )

        recurring_result = await plugin.deploy_pipeline(
            "proj-a",
            {
                "pipeline_name": "hourly-classify",
                "schedule": "0 * * * *",
                "steps": ["fetch", "classify"],
            },
        )
        one_off_result = await plugin.deploy_pipeline(
            "proj-a",
            {
                "pipeline_name": "manual-refresh",
                "schedule": "@once",
                "steps": ["fetch"],
            },
        )

        assert "cronjob" in recurring_result.lower()
        assert "job" in one_off_result.lower()
        assert api.created_config_maps
        assert api.created_cron_jobs
        assert api.created_jobs

    @pytest.mark.asyncio
    async def test_pipeline_status_surfaces_failed_workloads_without_pod_shell_access(self) -> None:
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
                template=KubernetesPodTemplateSpec(spec=KubernetesPodSpec(containers=[])),
            ),
            status=KubernetesJobStatus(failed=1, startTime="2026-04-15T10:00:01Z"),
        )
        api.jobs[failed_job.metadata.name or ""] = failed_job

        result = await plugin.get_pipeline_status("proj_c")

        assert "error" not in result
        assert result["workloads"][0]["kind"] == "CronJob"
        assert result["workloads"][0]["status"] == "failed"
        assert result["workloads"][0]["last_run_name"] == failed_job.metadata.name


class TestGate4PackagingAndDiagnostics:
    """Packaging and diagnostics acceptance gate."""

    def test_preview_installer_provides_repeatable_install_surface(self, tmp_path) -> None:
        env_file = tmp_path / "preview.env"
        output_dir = tmp_path / "rendered"
        _write_env_file(env_file)

        result = _run_installer("plan", "--env-file", str(env_file), "--output-dir", str(output_dir))

        assert result.returncode == 0, result.stderr
        assert "kubectl apply -f" in result.stdout
        assert "preview-installer/migration" in result.stdout
        assert "preview-installer/runtime" in result.stdout
        assert "deployment/hive-dashboard" in result.stdout

    def test_docs_cover_validation_steps_and_operator_diagnostics(self) -> None:
        deploy_doc = _text(DEPLOY_K8S_DOC)
        operations_doc = _text(OPERATIONS_DOC)

        assert "make k8s-preview-plan" in deploy_doc
        assert "make k8s-preview-install" in deploy_doc
        assert "if the migration Job fails" in deploy_doc
        assert "/dashboard-healthz" in operations_doc
        assert "kubectl get pods -A -o wide" in operations_doc
        assert "openhive.io/agent-id" in operations_doc
        assert "[docs/deploy-k8s.md](deploy-k8s.md)" in operations_doc


class TestProductizationExitReadiness:
    """Repo-level readiness for the documented Kubernetes exit scenario."""

    def test_exit_scenario_has_install_surface_acceptance_gates_and_live_smoke_entrypoint(self) -> None:
        acceptance_doc = _text(K8S_ACCEPTANCE_DOC)
        smoke_test = _text(K8S_SMOKE_TEST)

        assert "deploy OpenHive through the documented install surface" in acceptance_doc
        assert "create one project" in acceptance_doc
        assert "deploy one Pipeline workload through the platform" in acceptance_doc
        assert "HIVE_K8S_SMOKE=1" in smoke_test
        assert "kubectl apply" in smoke_test
