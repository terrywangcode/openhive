---
name: openhive-structural-spec
description: "Convert rough OpenHive requirements, backlog notes, issue comments, or maintainer ideas into a structured implementation spec using OpenHive-specific planning terms and proof semantics. Use when Codex needs to shape requirements into initiatives, epics, stories, enablers, bugs, spikes, tasks, acceptance criteria, validation plans, definition of done, proof levels, or issue-ready backlog items for this repository."
---

# OpenHive Structural Spec

Use this skill to turn rough OpenHive requirements into an execution-ready
structural spec. Keep the output grounded in this repository's architecture,
validation workflow, and proof vocabulary.

## Read Order

Before shaping requirements, read in this order:

1. `AGENTS.md`
2. `LESSONS.md`
3. nearest scoped `AGENTS.md` if the rough requirement points to a specific area
4. if the request continues an existing workstream, the smallest relevant local
   protocol files under `.artifacts/`
5. the smallest set of supporting docs needed for the topic

High-signal docs by area:

- architecture/runtime: `docs/ARCHITECTURE.md`, `docs/container-runtime-contracts.md`
- sandbox/Codex/K8s: `docs/sandbox-validation-plan.md`, `docs/sandbox-bg08-retrospective.md`, `docs/deploy-k8s.md`
- release/validation: `docs/release-acceptance-test-plan.md`, `docs/DEVELOPMENT.md`
- public/product wording: `docs/public-context/`
- resumable work packages: `.artifacts/OH-Codex-Protocol.md`,
  `.artifacts/codex-run-state.md`, `.artifacts/codex-verification-log.md`,
  `.artifacts/codex-backlog-reconciliation.md`

Do not invent product truth from generic agile templates. Treat current code,
tests, docs, and protocol files as source of truth.

## When To Use

Use for requests like:

- "turn these rough requirements into a spec"
- "shape this issue/backlog"
- "break this into epics/stories/tasks"
- "write acceptance criteria and validation plan"
- "classify this as story/enabler/bug/spike"
- "make this OpenHive-ready"

Do not use for ordinary code implementation unless the user asks for planning,
issue shaping, or requirement decomposition first.

## Backlog Reconciliation Rules

If the rough requirement references existing backlog notes, issue IDs, protocol
files, or "next slice" planning:

- reconcile against current code, tests, docs, git state, and local protocol
  files before drafting work items
- do not reopen items already marked `done`, `duplicate`, or `superseded`
- keep environment-gated proof items as `blocked_by_environment` unless real
  evidence exists
- generate only the incremental remaining worklist

If the task is large enough to need resumable execution, shape it to fit
`.artifacts/OH-Codex-Protocol.md` instead of inventing a parallel planning
format.

## Classification Rules

Use these terms consistently:

- **Goal / Vision**: highest-level desired outcome.
- **Initiative**: broad workstream spanning multiple epics.
- **Epic**: large deliverable requiring multiple stories/tasks.
- **Story**: user/operator/maintainer-facing value.
- **Feature**: visible capability delivered by one or more stories.
- **Enabler**: technical support work required for a feature.
- **Task**: concrete implementation action.
- **Bug**: expected behavior differs from actual behavior.
- **Spike**: time-boxed investigation to reduce uncertainty.
- **Acceptance Criteria**: concrete pass/fail conditions.
- **Definition of Done**: completion gates for source, tests, docs, proof.
- **Proof Level**: one of `source_only`, `tested`, `live_proven`, `blocked_by_environment`.

Prefer `enabler` over forced user-story wording for internal runtime,
validation, schema, or deployment prerequisites.

## OpenHive-Specific Proof Semantics

Always separate:

- `source_only`: code/docs changed but not validated.
- `tested`: automated tests or deterministic local validation passed.
- `live_proven`: real environment proof passed with saved evidence.
- `blocked_by_environment`: correct next step depends on unavailable real env,
  credentials, cluster access, external service, or publishable image.

For sandbox, provider, K8s, deploy, and credential-boundary work, never conflate:

- deterministic shim proof
- local real-provider proof
- in-cluster real-provider proof
- fixture-backed web E2E
- live backend / live cluster proof

If a requirement crosses trust boundaries, explicitly name the boundary and the
required proof level.

## OpenHive Decomposition Heuristics

Classify by shape:

- crosses multiple modules and takes days/weeks: `epic`
- describes operator/PM/maintainer value: `story`
- supports a story but is not user-visible: `enabler`
- actual behavior differs from expected behavior: `bug`
- unknowns dominate implementation: `spike`
- one concrete engineering action: `task`

Common OpenHive surfaces:

- backend/runtime: `server/`
- dashboard: `web/`
- shared contracts: `packages/shared/`
- Kubernetes/deploy: `deploy/k8s/`
- docs and proof plans: `docs/`, `.artifacts/`

Shared-contract changes usually require coordinated server and web updates.
Sandbox/provider/K8s work usually needs explicit proof caveats.

## Required Output Shape

By default, produce a spec with these sections:

1. Summary
2. Classification
3. OpenHive Surfaces Affected
4. Scope Breakdown By Epic
5. Stories / Enablers / Bugs / Spikes
6. Validation Plan
7. Definition Of Done
8. Recommended Delivery Order
9. Ticketization
10. OpenHive-Specific Risks And Proof Caveats

For issue-ready output, also include concise titles and labels when useful.
When the request is explicitly backlog-oriented, include status and proof-level
fields for each major item.

## Template

For a full copy-paste structure, read `references/structural-spec-template.md`.
Use the template when the user asks for a full spec or when the rough
requirements are broad, messy, or cross multiple workstreams.

## Validation Guidance

When turning requirements into work items, include the narrowest validation that
would prove each claim:

- backend: targeted pytest and ruff checks
- dashboard: unit tests, build/lint, and relevant Playwright spec
- shared contracts: generated/shared type checks plus server/web consumers
- K8s: manifest tests, kustomize validation, and live proof only when required
- sandbox/provider: distinguish unit/integration proof from real provider and
  in-cluster proof

If no live proof is available, mark the item `blocked_by_environment` rather
than weakening the acceptance criteria.

## OpenHive Planning Conventions

When useful, prefer these OpenHive-oriented fields in the spec:

- current status: `open`, `partially_done`, `blocked`, `done`,
  `duplicate`, `superseded`, `not_reproducible`
- proof level: `source_only`, `tested`, `live_proven`,
  `blocked_by_environment`
- evidence expected: source inspection, targeted tests, fixture-backed E2E,
  live operator proof, cluster/runtime proof
- lane ownership: only split into parallel lanes when write scopes are disjoint

For bug/backlog shaping, explicitly separate:

- current truth
- desired truth
- evidence already available
- missing proof still required

## Output Rules

- Be explicit about assumptions.
- Keep non-goals narrow to prevent scope creep.
- Prefer pass/fail acceptance criteria over vague outcomes.
- Split unrelated concerns into separate epics or issues.
- Preserve OpenHive architecture rules from `AGENTS.md`.
- Mention docs updates when behavior, deployment, proof, or public claims change.
- Do not claim completion; write what would be required to complete.
