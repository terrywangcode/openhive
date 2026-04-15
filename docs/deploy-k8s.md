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

## Full Gateway Runtime Overlay

The base deployment intentionally keeps Gateway on the health-only
`hive.container.gateway_entrypoint:app` entrypoint so low-level image and probe
checks stay lightweight.

To run the real OpenHive control plane in-cluster, use:

```bash
kubectl kustomize deploy/k8s/overlays/full-gateway-runtime
kubectl apply -k deploy/k8s/overlays/full-gateway-runtime
```

This overlay keeps the same Service and image, but patches the Gateway
deployment to:

- start `hive.main:app`
- mount a writable workspace at `/data/hive`
- enable `HIVE_STRICT_STARTUP=true` so missing secrets or DB startup failures
  crash the pod instead of serving a degraded control plane
- switch startup into `HIVE_STARTUP_MIGRATION_MODE=check`, which requires the
  DB schema to already be at the current Alembic head
- disable `HIVE_METADATA_CREATE_ON_STARTUP` so the K8s path does not mutate the
  schema outside the explicit migration flow
- add a `startupProbe` on `/healthz` so migrations and startup wiring can
  complete before liveness checks take over
- widen Gateway ingress to the `openhive` namespace so an in-cluster dashboard
  can reach the API
- allow Gateway egress to TCP `5432` for the first external PostgreSQL target

Create the required secret before applying the overlay:

```bash
kubectl create secret generic openhive-platform-secrets -n openhive \
  --from-literal=database-url='postgresql+asyncpg://hive:password@postgres.example:5432/hive' \
  --from-literal=dashboard-session-secret='replace-with-random-secret' \
  --from-literal=gateway-internal-secret='replace-with-internal-relay-secret'
```

Minimum env/secret surface for the full runtime overlay:

- `DATABASE_URL`
- `DASHBOARD_SESSION_SECRET`
- `HIVE_INTERNAL_SECRET`
- `HIVE_WORKSPACE=/data/hive`
- `HIVE_STRICT_STARTUP=true`
- `HIVE_STARTUP_MIGRATION_MODE=check`
- `HIVE_METADATA_CREATE_ON_STARTUP=false`

## Supported Kubernetes DB Mode

The first supported Kubernetes DB mode is intentionally narrow:

- operator-managed external PostgreSQL
- no bundled in-cluster PostgreSQL deployment yet
- no automatic DB backup, restore, or lifecycle ownership by OpenHive

That means:

- OpenHive expects a reachable PostgreSQL URL in `DATABASE_URL`
- operators own PostgreSQL provisioning, TLS, backup, restore, and retention
- OpenHive only owns the migration execution contract described next

## Repeatable Migration Job

Run Alembic migrations in-cluster with the dedicated Job manifests before
starting or upgrading the full Gateway runtime:

```bash
kubectl delete job openhive-db-migrate -n openhive --ignore-not-found=true
kubectl apply -k deploy/k8s/jobs/external-postgres-migration
kubectl wait -n openhive --for=condition=complete job/openhive-db-migrate --timeout=180s
kubectl logs -n openhive job/openhive-db-migrate
```

The migration Job:

- reuses the `openhive-gateway:dev` image
- runs `alembic upgrade head`
- reads only `DATABASE_URL` from the same `openhive-platform-secrets` secret
- is safe to rerun after deleting the previous Job object

Recommended order for the current productized preview slice:

1. create or update `openhive-platform-secrets`
2. run the migration Job and wait for completion
3. apply `deploy/k8s/overlays/full-gateway-runtime`
4. verify `kubectl logs -n openhive deploy/hive-gateway`
5. verify `kubectl get pods -n openhive`

Failure behavior is intentionally explicit:

- if the migration Job fails, do not start the full Gateway runtime yet
- if Gateway starts before migrations are current, `HIVE_STARTUP_MIGRATION_MODE=check`
  makes the pod fail with a clear startup error instructing the operator to run
  the migration Job
- if PostgreSQL is unreachable, both the Job and the strict Gateway startup
  fail fast instead of serving a degraded control plane

## Backup And Restore Expectations

In this first Kubernetes DB mode, PostgreSQL backups and restores remain an
operator responsibility. Before applying migrations in production-like
environments, take an external backup such as:

```bash
PGPASSWORD="$DB_PASSWORD" pg_dump \
  --format=custom \
  --host="$DB_HOST" \
  --port="${DB_PORT:-5432}" \
  --username="$DB_USER" \
  --dbname="$DB_NAME" \
  > openhive-pre-migration.dump
```

OpenHive's migration Job does not create backups, does not drop databases, and
does not own restore orchestration for external PostgreSQL.

Operator notes:

- the overlay assumes PostgreSQL is reachable on TCP `5432`; patch the
  NetworkPolicy if your managed DB uses a different port or a narrower egress CIDR
- the workspace mount is currently `emptyDir`, which is enough for startup and
  API reachability checks but not yet a durable multi-pod storage story
- this overlay is the control-plane runtime step; dashboard deployment and the
  fuller DB install/migration story land in later Kubernetes productization issues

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
