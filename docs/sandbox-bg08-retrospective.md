# BG-08 Sandbox Retrospective and Runbook

This document captures the durable lessons from `BG-08`, the OpenHive sandbox
hardening slice that proved the real provider-backed `codex_cli` path in local
and in-cluster execution.

Use it together with:

- `docs/container-runtime-contracts.md`
- `docs/deploy-k8s.md`
- `docs/sandbox-validation-plan.md`
- `server/tests/test_container/test_sandbox_api.py`

## Why BG-08 Took Longer Than Expected

`BG-08` looked like one issue, but it was actually a stack of failures across
multiple trust boundaries:

- real `codex_cli` execution instead of a deterministic proof shim
- provider config and auth behavior inside the sandbox runtime
- container runtime constraints around inner sandboxing and writable home
- Kubernetes egress and proxy behavior
- approval/apply semantics across different workspace roots
- operator-host workspace mutation from a remote sandbox pod

Each individual fix exposed the next boundary. The main takeaway is that this
class of work should be treated as a systems-integration task, not as a single
backend bug.

## What BG-08 Actually Proved

The final proof established all of the following:

- local real provider-backed `codex_cli` execution works
- in-cluster real provider-backed `codex_cli` execution works
- the task reaches `awaiting_approval`
- runtime events and patch artifacts are emitted correctly
- PM approval transitions the task to `applied`
- the original operator workspace changes from `before` to `after`

This matters because earlier proof variants only established subsets of that
chain:

- deterministic shim proof proved the review/apply control loop
- local real-provider proof proved the default runtime path on one machine
- final cluster proof proved the same path under Kubernetes constraints

Do not collapse these proof levels into one claim.

## The Three Workspace Model

Any future remote sandbox work should model three separate filesystem roots:

1. the original operator workspace
2. the sandbox task repo
3. the sandbox artifact storage

These are not interchangeable.

### Original Operator Workspace

- may live on the maintainer laptop or another host-local path
- is the workspace that the operator actually wants to mutate
- may be invisible to the sandbox pod

### Sandbox Task Repo

- is the execution workspace inside the sandbox
- may be a direct bind/visible path or an archive-seeded copy
- is the place where Codex produces the candidate change

### Artifact Storage

- stores patch, changed-files, summary, and logs
- must never be treated as the writable project workspace

The biggest BG-08 failure mode came from applying a patch to the wrong
workspace root.

## Root Causes Found During BG-08

### 1. Remote Sandbox Could Not See Host Paths

Passing `workspace_path=/Users/...` through Gateway to a sandbox pod does not
mean the pod can access that path.

Durable fix:

- support `workspace_archive_b64`
- seed the sandbox repo from the uploaded archive when the workspace path is
  not sandbox-visible

### 2. Archive-Seeded Approval Could Not Apply Back Safely

Once Codex edits the archive-seeded sandbox repo, applying the generated patch
to that same repo during approval fails because the repo already contains the
change.

Durable fix:

- preserve `requested_workspace_path` through the full task handoff
- prefer applying back to the original requested workspace when that path is
  reachable
- fail closed when it is not reachable instead of silently applying to the
  sandbox repo

### 3. Remote Pods Still Needed a Host-Side Apply Path

Even after preserving `requested_workspace_path`, the sandbox pod still could
not mutate the operator host filesystem.

Durable fix:

- add optional operator-local apply relay configuration:
  - `HIVE_SANDBOX_WORKSPACE_APPLY_RELAY_URL`
  - `HIVE_SANDBOX_WORKSPACE_APPLY_RELAY_TOKEN`

This relay is not a model relay. It is an approval-time apply-back channel.

### 4. Provider Proxy Env Intercepted Internal Relay Traffic

The sandbox runtime may need `HTTP_PROXY` / `HTTPS_PROXY` for real provider
access. Those same env vars can break internal callbacks to a host-local apply
relay.

Durable fix:

- internal apply-relay HTTP clients must use `trust_env=False`

### 5. Inner Codex Sandbox Was Incompatible With Container Runtime

The default inner Codex sandbox mode relies on namespace features that are not
available in this container runtime.

Durable fix:

- use `HIVE_SANDBOX_CODEX_SANDBOX_MODE=danger-full-access` inside the pod
- treat the Kubernetes sandbox pod as the outer isolation boundary

### 6. Real Codex Needed a Stable Writable Home

Real non-ephemeral Codex runs stalled when the runtime used `/tmp` directly as
`HOME`.

Durable fix:

- mount a dedicated writable home such as `/home/codex`

### 7. Real Proof Required Real Runtime Dependencies

The sandbox image needed more than just the Python app:

- Linux `node`
- real `codex`
- `git`

Without those, tasks could start but fail to produce reviewable artifacts or
provider-backed execution.

## Bitter Lessons

### Do Not Overclaim From the Wrong Proof Type

A deterministic proof shim is useful, but it does not prove:

- real provider compatibility
- real container runtime behavior
- real network policy behavior
- real approval/apply on operator workspaces

Every proof statement should say whether it came from:

- unit or integration coverage
- deterministic local proof
- real local provider proof
- real in-cluster provider proof

### Apply-Back Is a Different Problem Than Patch Generation

A correct patch artifact does not mean approval will succeed.

Patch generation and patch application happen at different boundaries. Always
ask:

- where was the patch generated?
- where is it being applied?
- is that target still at the expected base state?

### Proxy Configuration Is Part Of Runtime Logic

Network proxy env is not just deployment wiring. It can change the behavior of
internal control-plane callbacks and produce misleading 4xx/5xx failures.

### Full Docker Rebuild Is Not The Only Risk

The code may be correct and still be blocked by:

- Docker Hub auth timeouts
- missing cached base images
- cluster egress rules
- port-forward drift

Plan for proof-path recovery options, not just source fixes.

## Recommended Playbook For Similar Work

### Step 1: Name The Proof Level Up Front

Before changing code, say which of these you are trying to prove:

- local deterministic control-loop proof
- local real-provider proof
- cluster real-provider proof

Do not mark the issue done until the required proof level is actually met.

### Step 2: Write The Boundary Inventory

List:

- source workspace owner and visibility
- task execution workspace
- artifact storage root
- approval/apply target
- required secrets
- required proxies
- required egress ports
- required writable volumes

### Step 3: Add Regression Tests Before Live Proof

At minimum, cover:

- archive-seeded workspace behavior
- apply-back target resolution
- fail-closed behavior when original workspace is unavailable
- relay behavior for host-only workspaces
- proxy bypass for internal relay traffic

### Step 4: Keep Live Proof Artifacts Rich

Always save:

- task statuses over time
- runtime events
- patch artifact content
- approval response
- post-approval task state
- original workspace content before and after approval

Without this evidence, later failures become much harder to diagnose.

### Step 5: Separate Production Contract From Proof-Only Wiring

If a temporary proof needs live-only exceptions such as:

- extra egress ports
- local host relay endpoints
- patched local image tags

document them as proof-only and avoid turning them into default production
claims.

## Success Checklist For Future Remote Sandbox Work

Do not declare a similar task complete until all of these are true:

- the sandbox can start the real backend path
- the provider config is valid in runtime, not only on the maintainer host
- the task reaches `awaiting_approval`
- patch artifacts are readable and structurally correct
- approval returns `applied`
- the original intended workspace changes as expected
- the proof clearly states whether it was local or in-cluster

## Current Durable Contract After BG-08

After this slice, the expected OpenHive behavior is:

- use `workspace_archive_b64` when the sandbox cannot see the original path
- preserve `requested_workspace_path` end to end
- apply back locally when that path is reachable
- otherwise use the explicit operator apply relay when configured
- bypass inherited proxy env for internal apply-relay callbacks
- use a dedicated writable Codex home in containerized runtimes
- use container-appropriate inner Codex sandbox settings

That is the baseline future changes should preserve.
