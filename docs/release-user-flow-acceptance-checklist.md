# Release User-Flow Acceptance Checklist

This checklist supplements:

- `docs/release-acceptance-test-plan.md`
- `docs/preview-release-checklist.md`
- `docs/e2e-test-checklist.md`
- `docs/sandbox-validation-plan.md`
- `docs/credential-isolation-validation-plan.md`

Use this document when the release question is not only "do tests pass?" but
also "will a real user get stuck during setup, login, chat, task review, or
recovery?"

The goal is to reduce user-visible stuck states such as:

- first-run setup that never reaches a usable login flow
- dashboard pages that load with no actionable result
- Keeper or Scout requests that never complete after startup or restart
- dev tasks that remain in `queued`, `running`, or `awaiting_approval`
  without recovery
- real messaging flows that work in mocks but fail in live routing
- deployment paths that pass manifest validation but fail basic runtime smoke

This checklist is intentionally narrower than a full quality program and more
practical than a broad roadmap. Treat every item here as release-blocking if it
fails on the supported release path.

## Acceptance Layers

### Layer A — Must-Run Automated Gates

Run these before any manual smoke:

```bash
python3 scripts/validate.py full --profile release --include-live-backend --include-live-user-flow
./server/.venv/bin/python scripts/verify/trust_boundary.py
```

Required outcome:

- release-profile validation passes end to end
- live backend smoke lane passes with real auth and webhook test inputs
- live browser user-flow lane passes with real activation, Keeper, sandbox, and auth checks
- trust-boundary verifier passes with no leak findings

Operational notes:

- if `scripts/validate.py` is interrupted by a local port/process conflict,
  resolve the environment issue and rerun the failed step plus the live smoke
  commands explicitly; do not mark the lane green from partial output alone
- keep the frontend fixture-backed proof and the live backend proof distinct in
  release notes and sign-off comments

### Layer B — Must-Run Semi-Automated User Journeys

These flows should be executed against a live backend and live dashboard. Use
real infrastructure where the preview/release path expects it, and use explicit
operator actions instead of mocked API intercepts.

#### B1. Clean-Room First Run

Purpose:

- prove a new operator can reach a usable dashboard without repo-specific tribal
  knowledge

Run:

1. copy `.env.example` to `.env`
2. `docker compose up -d postgres`
3. `cd server && uv sync --all-extras && uv run alembic upgrade head`
4. start backend and dashboard from source
5. log in with `HIVE_ADMIN_USERNAME` / `HIVE_ADMIN_PASSWORD`
6. create one project from the dashboard

Pass criteria:

- login works on the first documented path
- project creation returns promptly and the new project appears in `/projects`
- the new project detail page loads without blank or spinner-only states
- no manual DB edits or hidden env tweaks are needed

#### B2. Keeper Happy Path With Real Model Response

Purpose:

- prove a real user can send Keeper a request and receive a final answer instead
  of an indefinite wait

Run:

1. open one project-scoped Keeper surface
2. send a greeting
3. send one realistic operator request such as a short status summary or setup
   question
4. verify the run appears in sessions/runs UI

Pass criteria:

- user receives a final Keeper response within the expected timeout window
- the run is visible in the dashboard with events/traces
- no silent empty reply, duplicate reply, or stuck "processing" state occurs

#### B3. Scout Routing Happy Path

Purpose:

- prove real inbound group traffic reaches the correct Scout and terminates
  cleanly

Run:

1. create one Scout from Keeper or the dashboard-supported path
2. send one real group message from the supported IM channel
3. verify Scout response or side effect
4. verify the session/run history is visible in the dashboard

Pass criteria:

- the message routes to the intended Scout exactly once
- no wrong-project or wrong-group cross-talk occurs
- the user sees either a direct reply or an expected side effect, not silence

#### B4. Feedback and PM Notification Flow

Purpose:

- prove the operator does not get stuck after the system detects actionable
  feedback

Run:

1. send a message that should create feedback
2. verify `feedback_queue` entry creation through the product surface or DB
3. verify Keeper/PM notification path
4. verify the operator can inspect the resulting signal in the dashboard or IM

Pass criteria:

- feedback enters the queue within the expected window
- the PM-facing path is actionable
- no notification loop, duplicate card, or silent drop occurs

#### B5. Default Sandbox Dev-Task Flow

Purpose:

- prove the supported local/release dev-task path does not leave users stranded
  in task review

Run on the documented default path, not only the explicit relay helper proof
mode.

Run:

1. start the sandbox using the documented local operator flow
2. create one real dev task from Keeper or the project dashboard
3. wait for the task to reach review state
4. inspect status, events, and artifacts from the dashboard
5. approve one patch and confirm it lands in the intended workspace
6. reject one patch and confirm the workspace remains unchanged

Pass criteria:

- task status progresses through a terminal review/apply path
- operator-visible status and artifacts remain queryable throughout
- approval changes only the intended workspace files
- rejection leaves the workspace unchanged
- no task remains indefinitely in `queued`, `running`, or
  `awaiting_approval`

#### B6. Restart and Recovery Drill

Purpose:

- prove a user request does not stay stuck after process interruption

Run both drills:

1. submit a Keeper or Scout request, interrupt backend during processing, then
   restart backend
2. start a sandbox task, interrupt sandbox while the task is active, then
   restart sandbox

Pass criteria:

- backend restart recovers pending messages or marks them failed with an
  actionable status
- sandbox restart resumes or terminates tasks cleanly; no orphan task remains
  in a forever-running state
- dashboard surfaces reflect the recovered or failed terminal state clearly

#### B7. Auth and Session Failure Drill

Purpose:

- prove users are rejected cleanly instead of looping or hanging when auth is
  wrong or expired

Run:

1. load a protected page without a valid session
2. load with an invalid/tampered session token
3. log out and retry a protected route
4. if PM/admin roles are both used in the release, verify PM denial on admin
   surfaces

Pass criteria:

- the product returns a clear auth failure path
- no redirect loop or endless loading state occurs
- role denial is explicit and recoverable

#### B8. Kubernetes Real Smoke (Only For K8s Releases)

Purpose:

- prove the deployed runtime can serve basic user flows, not only build
  manifests

Run:

```bash
HIVE_K8S_SMOKE=1 ./server/.venv/bin/python -m pytest server/tests/test_k8s/test_k8s_smoke.py -q
```

Pass criteria:

- gateway, agent, and sandbox pods become Ready
- healthz endpoints respond in-cluster
- sandbox executes one real command in-cluster
- NetworkPolicy smoke behaves as expected

### Layer C — Must-Run Manual Smoke

These checks should be short, but they must be performed by a human using the
release candidate environment.

#### C1. Five-Minute Real LLM Conversation

- hold one short real conversation with Keeper
- ask at least one follow-up question that depends on prior context
- confirm the user experience feels responsive and complete

#### C2. Dashboard Operator Walkthrough

- log in as admin
- open projects, one project detail, sessions, runs, usage, settings, and admin
- confirm no page is blank, spinner-only, or blocked by stale client state

#### C3. Admin Recovery Path

- reissue one activation link or reset one password in a non-production-safe
  environment
- confirm the recovery path is understandable without shell access

#### C4. Observability Sanity Check

- inspect backend and sandbox logs during the above flows
- confirm there is no obvious retry storm, repeated invalid session spam,
  repeated startup recovery loop, or permanently stale task heartbeat

## Release Blocking Failure Patterns

Do not ship if any of the following is observed, even if automated tests are
otherwise green:

- a documented first-run step requires an undocumented fix
- a protected dashboard route shows an endless spinner or blank shell
- a Keeper or Scout request produces no final user-visible outcome
- a sandbox task remains in a non-terminal state without visible heartbeat or
  recovery
- a restart leaves pending work invisible to both operators and users
- live IM routing works only in mocks, not on the supported real channel
- K8s deployment passes manifest validation but fails basic runtime smoke on the
  intended release topology

## What This Checklist Does Not Replace

This checklist does not replace:

- the broader scenario coverage in `docs/release-acceptance-test-plan.md`
- the trust-boundary gate in `scripts/verify/trust_boundary.py`
- the existing IM-specific manual checklist in `docs/e2e-test-checklist.md`
- the sandbox-specific validation matrix in `docs/sandbox-validation-plan.md`

Instead, it defines the minimum extra acceptance work needed to believe that
users will not get stuck on the supported release path.
