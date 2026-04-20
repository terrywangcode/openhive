"""L7 — K8s smoke tests against a real cluster.

These tests are skipped by default. To run:

    HIVE_K8S_SMOKE=1 pytest server/tests/test_k8s/test_k8s_smoke.py

Prerequisites:
- A running K3s or Kubernetes cluster reachable via kubectl
- Images openhive-gateway:dev, openhive-agent:dev, openhive-sandbox:dev
  available in the cluster (built locally and imported, or pushed to registry)
- kubectl on PATH

The smoke tests apply the base manifests, wait for pods ready, and verify
healthz endpoints on all three services.
"""

from __future__ import annotations

import json
import subprocess
import time

import pytest

from .conftest import K8S_BASE_DIR, skip_unless_k8s_smoke


def _kubectl(*args: str, check: bool = True, timeout: int = 60) -> subprocess.CompletedProcess:
    """Run kubectl with given args."""
    return subprocess.run(
        ["kubectl", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=check,
    )


def _wait_for_pods_ready(namespace: str, label_selector: str, timeout: int = 180) -> bool:
    """Poll until all pods matching the selector are Ready."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        result = _kubectl(
            "get", "pods",
            "-n", namespace,
            "-l", label_selector,
            "-o", "json",
            check=False,
        )
        if result.returncode != 0:
            time.sleep(2)
            continue
        data = json.loads(result.stdout)
        items = data.get("items", [])
        if not items:
            time.sleep(2)
            continue
        all_ready = True
        for pod in items:
            conditions = pod.get("status", {}).get("conditions", [])
            ready = next((c for c in conditions if c.get("type") == "Ready"), None)
            if ready is None or ready.get("status") != "True":
                all_ready = False
                break
        if all_ready:
            return True
        time.sleep(2)
    return False


def _exec_json_http_get(*, namespace: str, deployment: str, url: str) -> dict[str, object]:
    """Fetch one in-cluster JSON endpoint via the container's Python runtime."""
    script = "\n".join(
        [
            "import json",
            "import urllib.request",
            f"with urllib.request.urlopen('{url}', timeout=10) as response:",
            "    body = json.load(response)",
            "print(json.dumps(body))",
        ]
    )
    result = _kubectl(
        "exec",
        "-n",
        namespace,
        f"deployment/{deployment}",
        "--",
        "python3",
        "-c",
        script,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    return json.loads(result.stdout)


@pytest.fixture(scope="module", autouse=True)
def _apply_and_cleanup_base_manifests():
    """Apply the base manifests once for the full smoke module, then cleanup."""
    apply = _kubectl("apply", "-k", str(K8S_BASE_DIR), check=False, timeout=120)
    if apply.returncode != 0:
        pytest.fail(f"kubectl apply failed:\n{apply.stderr}")

    readiness_targets = (
        ("openhive", "app.kubernetes.io/component=gateway", "Gateway"),
        ("hive-agents", "app.kubernetes.io/component=agent", "Agent"),
        ("hive-sandbox", "app.kubernetes.io/component=sandbox", "Sandbox"),
    )
    for namespace, selector, label in readiness_targets:
        if not _wait_for_pods_ready(namespace, selector):
            pytest.fail(f"{label} pod did not become Ready within timeout")

    yield

    # Cleanup: delete namespaces (cascading deletion handles everything)
    for ns in ("openhive", "hive-agents", "hive-sandbox"):
        _kubectl("delete", "namespace", ns, "--ignore-not-found=true", check=False, timeout=60)


@skip_unless_k8s_smoke
class TestK8sBaseApply:
    """Apply base manifests and verify pods come up healthy."""

    def test_namespaces_exist(self):
        """All three namespaces should exist after apply."""
        for ns in ("openhive", "hive-agents", "hive-sandbox"):
            result = _kubectl("get", "namespace", ns, check=False)
            assert result.returncode == 0, f"Namespace {ns} not found"

    def test_gateway_pod_ready(self):
        """Gateway pod must reach Ready state."""
        assert _wait_for_pods_ready(
            "openhive",
            "app.kubernetes.io/component=gateway",
        ), "Gateway pod did not become Ready within timeout"

    def test_agent_pod_ready(self):
        """Agent pod must reach Ready state (with init container bootstrap)."""
        assert _wait_for_pods_ready(
            "hive-agents",
            "app.kubernetes.io/component=agent",
        ), "Agent pod did not become Ready within timeout"

    def test_sandbox_pod_ready(self):
        """Sandbox pod must reach Ready state."""
        assert _wait_for_pods_ready(
            "hive-sandbox",
            "app.kubernetes.io/component=sandbox",
        ), "Sandbox pod did not become Ready within timeout"


@skip_unless_k8s_smoke
class TestK8sHealthzSmoke:
    """Exec into pods to verify healthz endpoints respond."""

    def test_gateway_healthz_reachable(self):
        """Gateway /healthz via kubectl exec."""
        body = _exec_json_http_get(
            namespace="openhive",
            deployment="hive-gateway",
            url="http://localhost:8080/healthz",
        )
        assert body["role"] == "gateway"

    def test_agent_healthz_reachable(self):
        """Agent /healthz via kubectl exec."""
        body = _exec_json_http_get(
            namespace="hive-agents",
            deployment="hive-agent",
            url="http://localhost:8090/healthz",
        )
        assert body["role"] == "agent"
        assert body["status"] == "ready"
        assert body["runtime_ready"] is False
        assert body["readiness_reason"] == "health_only_baseline"


@skip_unless_k8s_smoke
class TestK8sSandboxCommandSmoke:
    """Run one real sandbox command through the in-cluster API."""

    def test_sandbox_executes_one_real_command(self):
        script = "\n".join(
            [
                "import json",
                "import time",
                "import urllib.request",
                "base = 'http://localhost:8091'",
                "headers = {'X-Project-Id': 'smoke-proj', 'Content-Type': 'application/json'}",
                "payload = json.dumps({",
                "  'project_id': 'smoke-proj',",
                "  'command': ['python3', '--version'],",
                "  'cwd': '/tmp',",
                "  'network_mode': 'disabled',",
                "}).encode()",
                "request = urllib.request.Request(f'{base}/commands', data=payload, headers=headers, method='POST')",
                "with urllib.request.urlopen(request, timeout=10) as response:",
                "    body = json.load(response)",
                "command_id = body['command_id']",
                "for _ in range(80):",
                "    status_request = urllib.request.Request(",
                "        f'{base}/commands/{command_id}',",
                "        headers={'X-Project-Id': 'smoke-proj'},",
                "    )",
                "    with urllib.request.urlopen(status_request, timeout=10) as response:",
                "        body = json.load(response)",
                "    if body['state'] != 'running':",
                "        break",
                "    time.sleep(0.05)",
                "if body['state'] != 'completed':",
                "    raise SystemExit(json.dumps(body))",
                "logs_request = urllib.request.Request(",
                "    f'{base}/commands/{command_id}/logs',",
                "    headers={'X-Project-Id': 'smoke-proj'},",
                ")",
                "with urllib.request.urlopen(logs_request, timeout=10) as response:",
                "    logs = json.load(response)",
                "if 'Python' not in logs.get('stdout', ''):",
                "    raise SystemExit(logs.get('stdout', ''))",
                "print(json.dumps({'command_id': command_id, 'state': body['state']}))",
            ]
        )
        result = _kubectl(
            "exec", "-n", "hive-sandbox",
            "deployment/hive-sandbox",
            "--", "python3", "-c", script,
            check=False, timeout=60,
        )
        assert result.returncode == 0, result.stderr or result.stdout
        payload = json.loads(result.stdout.strip().splitlines()[-1])
        assert payload["state"] == "completed"


@skip_unless_k8s_smoke
class TestK8sNetworkPolicyEnforcement:
    """Verify NetworkPolicy rules behave correctly in the cluster.

    Note: These tests depend on CNI support for NetworkPolicy. Calico, Cilium,
    and K3s with Traefik configured for NetworkPolicy support this.
    """

    def test_sandbox_cannot_reach_agent(self):
        """Sandbox → agent:8090 must be blocked by NetworkPolicy."""
        script = "\n".join(
            [
                "import socket",
                "import sys",
                "try:",
                "    sock = socket.create_connection((",
                "        'hive-agent.hive-agents.svc.cluster.local',",
                "        8090,",
                "    ), timeout=3)",
                "except OSError:",
                "    sys.exit(1)",
                "else:",
                "    sock.close()",
                "    sys.exit(0)",
            ]
        )
        result = _kubectl(
            "exec", "-n", "hive-sandbox",
            "deployment/hive-sandbox",
            "--", "python3", "-c", script,
            check=False, timeout=30,
        )
        assert result.returncode != 0, "Sandbox should NOT be able to reach agent port 8090"
