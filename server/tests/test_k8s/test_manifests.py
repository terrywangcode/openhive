"""L1 — K8s manifest YAML validation.

Parses every YAML in deploy/k8s/base/, validates schema invariants:
- All manifests parse as valid YAML
- Deployment names, namespaces, ports, labels are consistent
- NetworkPolicy labels match deployment labels
- Services target correct ports
- Init container references bootstrap script
"""

from __future__ import annotations

import yaml

from .conftest import (
    K8S_BASE_DIR,
    K8S_JOB_EXTERNAL_POSTGRES_MIGRATION_DIR,
    K8S_OVERLAY_FULL_GATEWAY_RUNTIME_DIR,
    K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _load_all_manifests() -> list[tuple[str, dict]]:
    """Load all YAML files from the K8s base directory."""
    manifests = []
    for path in sorted(K8S_BASE_DIR.glob("*.yaml")):
        if path.name == "kustomization.yaml":
            continue
        text = path.read_text(encoding="utf-8")
        for doc in yaml.safe_load_all(text):
            if doc is not None:
                manifests.append((path.name, doc))
    return manifests


def _manifests_by_kind(kind: str) -> list[tuple[str, dict]]:
    return [(name, doc) for name, doc in _load_all_manifests() if doc.get("kind") == kind]


# ---------------------------------------------------------------------------
# L1 Tests — Manifest schema validation
# ---------------------------------------------------------------------------


class TestManifestParsing:
    """All manifests parse as valid YAML."""

    def test_all_base_manifests_parse(self):
        """Every .yaml in deploy/k8s/base/ must parse without error."""
        for path in K8S_BASE_DIR.glob("*.yaml"):
            text = path.read_text(encoding="utf-8")
            docs = list(yaml.safe_load_all(text))
            assert len(docs) >= 1, f"{path.name} is empty"

    def test_kustomization_references_all_files(self):
        """kustomization.yaml should reference every non-kustomization YAML."""
        kustomization = yaml.safe_load((K8S_BASE_DIR / "kustomization.yaml").read_text(encoding="utf-8"))
        resources = set(kustomization.get("resources", []))
        yaml_files = {p.name for p in K8S_BASE_DIR.glob("*.yaml") if p.name != "kustomization.yaml"}
        assert resources == yaml_files, f"Missing in kustomization: {yaml_files - resources}"


class TestNamespaces:
    """Namespace manifests declare the expected three namespaces."""

    def test_three_namespaces_declared(self):
        namespaces = _manifests_by_kind("Namespace")
        ns_names = {doc["metadata"]["name"] for _, doc in namespaces}
        assert "openhive" in ns_names
        assert "hive-agents" in ns_names
        assert "hive-sandbox" in ns_names


class TestDeployments:
    """Deployment manifests have correct structure."""

    def test_gateway_deployment_basics(self):
        deployments = _manifests_by_kind("Deployment")
        gw = [doc for _, doc in deployments if doc["metadata"]["name"] == "hive-gateway"]
        assert len(gw) == 1
        gw = gw[0]
        assert gw["metadata"]["namespace"] == "openhive"
        container = gw["spec"]["template"]["spec"]["containers"][0]
        assert container["image"] == "ghcr.io/terrywongcode/openhive-gateway:latest"
        assert container["ports"][0]["containerPort"] == 8080
        assert "healthz" in str(gw["spec"]["template"]["spec"])

    def test_agent_deployment_has_init_container(self):
        deployments = _manifests_by_kind("Deployment")
        agent = [doc for _, doc in deployments if doc["metadata"]["name"] == "hive-agent"]
        assert len(agent) == 1
        agent = agent[0]
        assert agent["metadata"]["namespace"] == "hive-agents"
        init_containers = agent["spec"]["template"]["spec"].get("initContainers", [])
        assert len(init_containers) >= 1
        assert "bootstrap" in init_containers[0]["name"]
        assert init_containers[0]["image"] == "ghcr.io/terrywongcode/openhive-agent:latest"
        # Init container must reference the bootstrap script
        assert "bootstrap-config.sh" in str(init_containers[0]["command"])
        container = agent["spec"]["template"]["spec"]["containers"][0]
        assert container["image"] == "ghcr.io/terrywongcode/openhive-agent:latest"

    def test_agent_deployment_mounts_pvc(self):
        deployments = _manifests_by_kind("Deployment")
        agent = [doc for _, doc in deployments if doc["metadata"]["name"] == "hive-agent"][0]
        volumes = agent["spec"]["template"]["spec"]["volumes"]
        pvc_volumes = [v for v in volumes if "persistentVolumeClaim" in v]
        assert len(pvc_volumes) >= 1
        assert pvc_volumes[0]["persistentVolumeClaim"]["claimName"] == "agent-config-pvc"

    def test_agent_deployment_uses_health_only_stub_server(self):
        deployments = _manifests_by_kind("Deployment")
        agent = [doc for _, doc in deployments if doc["metadata"]["name"] == "hive-agent"][0]
        container = agent["spec"]["template"]["spec"]["containers"][0]
        assert container["command"] == ["python", "-c"]
        script = container["args"][0]
        assert '"runtime_ready": False' in script
        assert '"readiness_reason": "health_only_baseline"' in script
        assert 'HTTPServer(("0.0.0.0", 8090), Handler).serve_forever()' in script

    def test_agent_deployment_does_not_inject_vendor_api_keys(self):
        deployments = _manifests_by_kind("Deployment")
        agent = [doc for _, doc in deployments if doc["metadata"]["name"] == "hive-agent"][0]
        container = agent["spec"]["template"]["spec"]["containers"][0]
        env_names = {item.get("name") for item in container.get("env", [])}
        forbidden = {"ANTHROPIC_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "QWEN_API_KEY"}
        assert env_names.isdisjoint(forbidden)

    def test_sandbox_deployment_readonly_root(self):
        deployments = _manifests_by_kind("Deployment")
        sandbox = [doc for _, doc in deployments if doc["metadata"]["name"] == "hive-sandbox"]
        assert len(sandbox) == 1
        sandbox = sandbox[0]
        assert sandbox["metadata"]["namespace"] == "hive-sandbox"
        container = sandbox["spec"]["template"]["spec"]["containers"][0]
        assert container["image"] == "ghcr.io/terrywongcode/openhive-sandbox:latest"
        volume_mounts = {item["name"]: item["mountPath"] for item in container.get("volumeMounts", [])}
        env = {item["name"]: item for item in container.get("env", [])}
        assert env["HOME"]["value"] == "/home/codex"
        assert volume_mounts["sandbox-home"] == "/home/codex"
        assert volume_mounts["sandbox-commands"] == "/sandbox/commands"
        assert volume_mounts["sandbox-tmp"] == "/tmp"
        assert env["DATABASE_URL"]["valueFrom"]["secretKeyRef"] == {
            "name": "openhive-platform-secrets",
            "key": "database-url",
            "optional": True,
        }
        assert env["HIVE_SANDBOX_CODEX_AUTH_MODE"]["value"] == "env"
        assert env["HIVE_SANDBOX_CODEX_SANDBOX_MODE"]["value"] == "danger-full-access"
        assert env["HIVE_SANDBOX_CODEX_ENV_ALLOWLIST"]["value"] == (
            "OPENAI_API_KEY,ANTHROPIC_API_KEY,DEEPSEEK_API_KEY,QWEN_API_KEY"
        )
        for env_name, secret_key in {
            "HIVE_SANDBOX_CODEX_MODEL": "codex-model",
            "HIVE_SANDBOX_CODEX_PROVIDER_ID": "codex-provider-id",
            "HIVE_SANDBOX_CODEX_PROVIDER_NAME": "codex-provider-name",
            "HIVE_SANDBOX_CODEX_BASE_URL": "codex-base-url",
            "HIVE_SANDBOX_CODEX_WIRE_API": "codex-wire-api",
            "HIVE_SANDBOX_CODEX_ENV_KEY": "codex-env-key",
            "HIVE_SANDBOX_CODEX_REQUIRES_OPENAI_AUTH": "codex-requires-openai-auth",
        }.items():
            assert env[env_name]["valueFrom"]["secretKeyRef"] == {
                "name": "openhive-platform-secrets",
                "key": secret_key,
                "optional": True,
            }
        for env_name, secret_key in {
            "OPENAI_API_KEY": "openai-api-key",
            "ANTHROPIC_API_KEY": "anthropic-api-key",
            "DEEPSEEK_API_KEY": "deepseek-api-key",
            "QWEN_API_KEY": "qwen-api-key",
        }.items():
            assert env[env_name]["valueFrom"]["secretKeyRef"] == {
                "name": "openhive-platform-secrets",
                "key": secret_key,
                "optional": True,
            }
        security = container.get("securityContext", {})
        assert security.get("readOnlyRootFilesystem") is True
        assert security.get("allowPrivilegeEscalation") is False
        volume_names = {item["name"] for item in sandbox["spec"]["template"]["spec"].get("volumes", [])}
        assert {"sandbox-home", "sandbox-commands", "sandbox-tasks", "sandbox-tmp"} <= volume_names

    def test_all_deployments_have_health_probes(self):
        for _, doc in _manifests_by_kind("Deployment"):
            containers = doc["spec"]["template"]["spec"]["containers"]
            for c in containers:
                assert "readinessProbe" in c, f"Missing readinessProbe in {doc['metadata']['name']}"
                assert "livenessProbe" in c, f"Missing livenessProbe in {doc['metadata']['name']}"

    def test_all_deployments_use_consistent_labels(self):
        """All deployments must use app.kubernetes.io/name = openhive."""
        for _, doc in _manifests_by_kind("Deployment"):
            labels = doc["metadata"].get("labels", {})
            assert labels.get("app.kubernetes.io/name") == "openhive"
            # Template labels must match selector
            template_labels = doc["spec"]["template"]["metadata"]["labels"]
            selector_labels = doc["spec"]["selector"]["matchLabels"]
            for k, v in selector_labels.items():
                assert template_labels.get(k) == v


class TestServices:
    """Service manifests target correct ports."""

    def test_gateway_service_port_8080(self):
        services = _manifests_by_kind("Service")
        gw = [doc for _, doc in services if doc["metadata"]["name"] == "hive-gateway"]
        assert len(gw) == 1
        ports = gw[0]["spec"]["ports"]
        assert any(p["port"] == 8080 for p in ports)

    def test_agent_service_port_8090(self):
        services = _manifests_by_kind("Service")
        agent = [doc for _, doc in services if doc["metadata"].get("name", "").startswith("hive-agent")]
        assert len(agent) >= 1
        ports = agent[0]["spec"]["ports"]
        assert any(p["port"] == 8090 for p in ports)

    def test_sandbox_service_port_8091(self):
        services = _manifests_by_kind("Service")
        sandbox = [doc for _, doc in services if doc["metadata"].get("name", "").startswith("hive-sandbox")]
        assert len(sandbox) >= 1
        ports = sandbox[0]["spec"]["ports"]
        assert any(p["port"] == 8091 for p in ports)


class TestNetworkPolicies:
    """NetworkPolicy invariants from architecture spec."""

    def test_agents_can_reach_gateway_and_sandbox(self):
        """Agent egress allows gateway:8080 and sandbox:8091."""
        policies = _manifests_by_kind("NetworkPolicy")
        agent_pol = [doc for _, doc in policies if doc["metadata"]["namespace"] == "hive-agents"]
        assert len(agent_pol) >= 1
        egress = agent_pol[0]["spec"].get("egress", [])
        allowed_ports = set()
        for rule in egress:
            for port_spec in rule.get("ports", []):
                allowed_ports.add(port_spec.get("port"))
        assert 8080 in allowed_ports  # gateway
        assert 8091 in allowed_ports  # sandbox

    def test_sandbox_cannot_reach_agents(self):
        """Sandbox egress must NOT include agent port 8090."""
        policies = _manifests_by_kind("NetworkPolicy")
        sandbox_pol = [doc for _, doc in policies if doc["metadata"]["namespace"] == "hive-sandbox"]
        assert len(sandbox_pol) >= 1
        egress = sandbox_pol[0]["spec"].get("egress", [])
        egress_ports = set()
        for rule in egress:
            for port_spec in rule.get("ports", []):
                egress_ports.add(port_spec.get("port"))
        assert 8090 not in egress_ports, "Sandbox must NOT be able to reach agent containers"
        assert 443 in egress_ports, "Sandbox must be able to reach HTTPS providers for direct codex_cli mode"
        assert 5432 in egress_ports, "Sandbox must be able to reach PostgreSQL for dev-task state"

    def test_sandbox_ingress_allows_gateway_and_agents(self):
        """Sandbox ingress must allow both gateway and agent callers on 8091."""
        policies = _manifests_by_kind("NetworkPolicy")
        sandbox_pol = [doc for _, doc in policies if doc["metadata"]["namespace"] == "hive-sandbox"]
        assert len(sandbox_pol) >= 1
        ingress = sandbox_pol[0]["spec"].get("ingress", [])

        allowed_roles = set()
        allowed_ports = set()
        for rule in ingress:
            for peer in rule.get("from", []):
                labels = peer.get("namespaceSelector", {}).get("matchLabels", {})
                role = labels.get("openhive.io/namespace-role")
                if role:
                    allowed_roles.add(role)
            for port_spec in rule.get("ports", []):
                allowed_ports.add(port_spec.get("port"))

        assert 8091 in allowed_ports
        assert {"agents", "gateway"} <= allowed_roles

    def test_dns_allowed_everywhere(self):
        """All NetworkPolicies should allow DNS (port 53)."""
        for _, doc in _manifests_by_kind("NetworkPolicy"):
            egress = doc["spec"].get("egress", [])
            dns_found = False
            for rule in egress:
                for port_spec in rule.get("ports", []):
                    if port_spec.get("port") == 53:
                        dns_found = True
            assert dns_found, f"DNS not allowed in {doc['metadata']['name']}"

    def test_agent_policy_has_no_external_ipblock_egress(self):
        """Agent isolation should not allow broad direct vendor egress."""
        policies = _manifests_by_kind("NetworkPolicy")
        agent_pol = [doc for _, doc in policies if doc["metadata"]["namespace"] == "hive-agents"]
        assert len(agent_pol) >= 1
        egress = agent_pol[0]["spec"].get("egress", [])
        ipblocks = [peer["ipBlock"] for rule in egress for peer in rule.get("to", []) if "ipBlock" in peer]
        assert ipblocks == []


class TestFullGatewayRuntimeOverlay:
    """Overlay invariants for the full Gateway runtime path."""

    def test_overlay_declares_base_and_expected_patches(self):
        kustomization = yaml.safe_load(
            (K8S_OVERLAY_FULL_GATEWAY_RUNTIME_DIR / "kustomization.yaml").read_text(encoding="utf-8")
        )
        assert kustomization["resources"] == ["../../base"]
        patch_paths = [entry["path"] for entry in kustomization["patches"]]
        assert patch_paths == ["gateway-deployment-patch.yaml", "gateway-networkpolicy-patch.yaml"]

    def test_gateway_overlay_switches_to_full_runtime_and_strict_startup(self):
        patch = yaml.safe_load(
            (K8S_OVERLAY_FULL_GATEWAY_RUNTIME_DIR / "gateway-deployment-patch.yaml").read_text(encoding="utf-8")
        )
        pod_spec = patch["spec"]["template"]["spec"]
        container = pod_spec["containers"][0]
        assert pod_spec["serviceAccountName"] == "hive-gateway-runtime"
        assert container["command"][3] == "hive.main:app"
        env = {item["name"]: item for item in container["env"]}
        assert env["HIVE_STRICT_STARTUP"]["value"] == "true"
        assert env["HIVE_WORKSPACE"]["value"] == "/data/hive"
        assert env["HIVE_POOL_BACKEND"]["value"] == "container"
        assert env["HIVE_CONTAINER_RUNTIME_BACKEND"]["value"] == "kubernetes"
        assert env["HIVE_DEPLOYMENT_BACKEND"]["value"] == "kubernetes"
        assert env["HIVE_AGENT_RUNTIME_GATEWAY_URL"]["value"] == "http://hive-gateway.openhive.svc.cluster.local:8080"
        assert env["HIVE_AGENT_RUNTIME_IMAGE"]["value"] == "ghcr.io/terrywongcode/openhive-agent:latest"
        assert env["HIVE_K8S_AGENT_NAMESPACE"]["value"] == "hive-agents"
        assert env["HIVE_PIPELINE_IMAGE"]["value"] == "ghcr.io/terrywongcode/openhive-sandbox:latest"
        assert env["HIVE_K8S_PIPELINE_NAMESPACE"]["value"] == "hive-sandbox"
        assert env["HIVE_SANDBOX_URL"]["value"] == "http://hive-sandbox.hive-sandbox.svc.cluster.local:8091"
        assert env["HIVE_STARTUP_MIGRATION_MODE"]["value"] == "check"
        assert env["HIVE_METADATA_CREATE_ON_STARTUP"]["value"] == "false"
        assert env["DATABASE_URL"]["valueFrom"]["secretKeyRef"]["name"] == "openhive-platform-secrets"
        assert env["DASHBOARD_SESSION_SECRET"]["valueFrom"]["secretKeyRef"]["key"] == "dashboard-session-secret"
        assert env["HIVE_INTERNAL_SECRET"]["valueFrom"]["secretKeyRef"]["key"] == "gateway-internal-secret"
        assert env["HIVE_ADMIN_USERNAME"]["valueFrom"]["secretKeyRef"]["key"] == "admin-username"
        assert env["HIVE_ADMIN_PASSWORD"]["valueFrom"]["secretKeyRef"]["key"] == "admin-password"
        assert container["startupProbe"]["httpGet"]["path"] == "/healthz"
        assert container["volumeMounts"][0]["mountPath"] == "/data/hive"
        volume = patch["spec"]["template"]["spec"]["volumes"][0]
        assert volume["name"] == "gateway-workspace"
        assert volume["emptyDir"] == {}

    def test_gateway_overlay_networkpolicy_allows_dashboard_ingress_and_db_egress(self):
        patch = yaml.safe_load(
            (K8S_OVERLAY_FULL_GATEWAY_RUNTIME_DIR / "gateway-networkpolicy-patch.yaml").read_text(encoding="utf-8")
        )
        ingress_selectors = patch["spec"]["ingress"][0]["from"]
        assert any(
            selector.get("namespaceSelector", {}).get("matchLabels", {}).get("kubernetes.io/metadata.name")
            == "openhive"
            for selector in ingress_selectors
        )
        egress_rules = patch["spec"]["egress"]
        assert any(any(port.get("port") == 5432 for port in rule.get("ports", [])) for rule in egress_rules)
        assert any(any(port.get("port") == 443 for port in rule.get("ports", [])) for rule in egress_rules)
        assert any(any(port.get("port") == 8090 for port in rule.get("ports", [])) for rule in egress_rules)
        assert any(any(port.get("port") == 8091 for port in rule.get("ports", [])) for rule in egress_rules)

    def test_base_kustomization_packages_gateway_runtime_rbac(self):
        kustomization = yaml.safe_load((K8S_BASE_DIR / "kustomization.yaml").read_text(encoding="utf-8"))

        assert "gateway-serviceaccount.yaml" in kustomization["resources"]
        assert "gateway-rbac-agents.yaml" in kustomization["resources"]
        assert "gateway-rbac-sandbox.yaml" in kustomization["resources"]


class TestExternalPostgresMigrationJob:
    """Job invariants for the supported external PostgreSQL path."""

    def test_job_kustomization_points_to_single_job_resource(self):
        kustomization = yaml.safe_load(
            (K8S_JOB_EXTERNAL_POSTGRES_MIGRATION_DIR / "kustomization.yaml").read_text(encoding="utf-8")
        )
        assert kustomization["resources"] == ["namespace-openhive.yaml", "migration-job.yaml"]

    def test_job_runs_alembic_upgrade_head_with_database_secret(self):
        manifest = yaml.safe_load(
            (K8S_JOB_EXTERNAL_POSTGRES_MIGRATION_DIR / "migration-job.yaml").read_text(encoding="utf-8")
        )
        container = manifest["spec"]["template"]["spec"]["containers"][0]
        assert container["image"] == "ghcr.io/terrywongcode/openhive-gateway:latest"
        assert container["command"] == ["alembic", "upgrade", "head"]
        env = {item["name"]: item for item in container["env"]}
        assert env["DATABASE_URL"]["valueFrom"]["secretKeyRef"]["name"] == "openhive-platform-secrets"
        assert env["DATABASE_URL"]["valueFrom"]["secretKeyRef"]["key"] == "database-url"
        assert manifest["spec"]["template"]["spec"]["restartPolicy"] == "OnFailure"


class TestFullPlatformRuntimeOverlay:
    """Overlay invariants for the full dashboard + gateway runtime path."""

    def test_overlay_declares_full_gateway_runtime_and_dashboard_resources(self):
        kustomization = yaml.safe_load(
            (K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR / "kustomization.yaml").read_text(encoding="utf-8")
        )
        assert kustomization["resources"] == [
            "../full-gateway-runtime",
            "dashboard-deployment.yaml",
            "dashboard-service.yaml",
            "platform-ingress.yaml",
        ]

    def test_dashboard_deployment_points_at_in_cluster_gateway_and_local_healthz(self):
        deployment = yaml.safe_load(
            (K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR / "dashboard-deployment.yaml").read_text(encoding="utf-8")
        )
        assert deployment["metadata"]["namespace"] == "openhive"
        container = deployment["spec"]["template"]["spec"]["containers"][0]
        assert container["image"] == "ghcr.io/terrywongcode/openhive-dashboard:latest"
        assert container["ports"][0]["containerPort"] == 3000
        env = {item["name"]: item for item in container["env"]}
        assert env["HIVE_GATEWAY_INTERNAL_URL"]["value"] == ("http://hive-gateway.openhive.svc.cluster.local:8080")
        assert container["readinessProbe"]["httpGet"]["path"] == "/dashboard-healthz"
        assert container["livenessProbe"]["httpGet"]["path"] == "/dashboard-healthz"

    def test_dashboard_service_and_ingress_route_same_origin_platform_traffic(self):
        service = yaml.safe_load(
            (K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR / "dashboard-service.yaml").read_text(encoding="utf-8")
        )
        assert service["spec"]["ports"][0]["port"] == 3000

        ingress = yaml.safe_load(
            (K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR / "platform-ingress.yaml").read_text(encoding="utf-8")
        )
        assert ingress["spec"]["ingressClassName"] == "nginx"
        assert ingress["spec"]["tls"][0]["hosts"] == ["openhive.example.com"]
        paths = ingress["spec"]["rules"][0]["http"]["paths"]
        route_map = {entry["path"]: entry["backend"]["service"]["name"] for entry in paths}
        assert route_map["/api"] == "hive-gateway"
        assert route_map["/healthz"] == "hive-gateway"
        assert route_map["/"] == "hive-dashboard"
