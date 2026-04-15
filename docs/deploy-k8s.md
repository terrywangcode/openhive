# OpenHive Kubernetes Baseline

This document describes the first preview-era Kubernetes deployment baseline
for issue `#35` and `#36`.

## Scope

The baseline adds:

- separate images for Gateway, Agent runtime, and Sandbox runtime
- three namespaces: `openhive`, `hive-agents`, `hive-sandbox`
- default-deny-style NetworkPolicy boundaries for agent and sandbox traffic
- an init-container bootstrap flow that copies default agent config files into a PVC without overwriting local edits

It does not yet implement `ContainerAgentPool`. The Agent and Sandbox images
are intended to make the runtime surfaces deployable and probeable while
container orchestration work lands. The Agent image can now bootstrap one real
isolated agent runtime when `HIVE_AGENT_CONFIG_JSON`, `HIVE_GATEWAY_URL`, and
`HIVE_INTERNAL_SECRET` are provided, but the base manifest still runs the
health-only baseline until per-agent lifecycle wiring lands. The sandbox
deployment also carries the experimental dev-task API used by the governed
workspace-task lane, but that lane is not yet a fully supported
`preview_local` operator workflow.

This Kubernetes baseline therefore complements the source-based
`preview_local` guide rather than replacing it. In local preview docs, the
matching sandbox operator surface is still the optional `make run-sandbox`
workflow on port `8091` with `HIVE_SANDBOX_URL=http://127.0.0.1:8091`.

For the role-by-role runtime contract behind these manifests, see
[`docs/container-runtime-contracts.md`](container-runtime-contracts.md).

## Build Images

```bash
docker build -f Dockerfile.gateway -t openhive-gateway:dev .
docker build -f Dockerfile.agent -t openhive-agent:dev .
docker build -f Dockerfile.sandbox -t openhive-sandbox:dev .
```

## Render and Apply

```bash
kubectl kustomize deploy/k8s/base
kubectl apply -k deploy/k8s/base
```

CI and local validation:

```bash
make k8s-validate
./scripts/k8s/verify-bootstrap.sh
```

## Config Bootstrap Flow

The agent deployment mounts `agent-config-pvc` at `/data/config` and runs the
`config-bootstrap` init container before the main container starts.

Bootstrap behavior:

- source defaults: `/app/defaults/agent`
- target volume: `/data/config`
- copy mode: only copy files that do not already exist
- version marker: write `/data/config/.version`

To verify no-clobber behavior:

1. `kubectl exec -n hive-agents deploy/hive-agent -- sh -c "echo custom > /data/config/HEARTBEAT.md"`
2. Restart the pod: `kubectl rollout restart -n hive-agents deploy/hive-agent`
3. Confirm the edit survived: `kubectl exec -n hive-agents deploy/hive-agent -- cat /data/config/HEARTBEAT.md`
4. Update the image tag or bootstrap version, then confirm newly added default files appear without replacing edited files

## NetworkPolicy Assertions

These are the minimum checks before closing `#35`:

1. Agent pod can reach Gateway on port `8080`
2. Agent pod can reach Sandbox on port `8091`
3. Agent pod cannot reach an arbitrary external address
4. Sandbox pod can reach Gateway on port `8080`
5. Sandbox pod cannot reach Agent on port `8090`

Example manual checks:

```bash
kubectl exec -n hive-agents deploy/hive-agent -- wget -qO- http://hive-gateway.openhive.svc.cluster.local:8080/healthz
kubectl exec -n hive-agents deploy/hive-agent -- wget -qO- http://hive-sandbox.hive-sandbox.svc.cluster.local:8091/healthz
kubectl exec -n hive-sandbox deploy/hive-sandbox -- wget -qO- http://hive-gateway.openhive.svc.cluster.local:8080/healthz
```

Expected blocked checks:

```bash
kubectl exec -n hive-agents deploy/hive-agent -- wget -T 3 -qO- https://example.com
kubectl exec -n hive-sandbox deploy/hive-sandbox -- wget -T 3 -qO- http://hive-agent.hive-agents.svc.cluster.local:8090/healthz
```

## Per-Skill External Whitelist

The base sandbox policy denies arbitrary external egress. Add per-environment
whitelists through an overlay that appends explicit `ipBlock` egress rules for
the sandbox namespace.

Example:

```bash
kubectl kustomize deploy/k8s/overlays/sandbox-whitelist-example
```

## Runtime Contract Summary

The Kubernetes baseline assumes these writable paths:

- Gateway: no required writable volume in the health-only baseline
- Agent: `/data/config`
- Sandbox: `/sandbox/tasks` and `/tmp`

The sandbox deployment mounts explicit writable volumes because the runtime
contract keeps the root filesystem read-only while still allowing task-local
logs, scratch files, and artifacts.
