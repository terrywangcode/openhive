# OpenHive Public Doc Promotion Backlog

This document tracks which maintainer-only notes from the private companion
docs repo should be promoted into public documentation under `docs/`.

Use it when:

- a private design note contains contributor-relevant conclusions
- a maintainer wants to turn internal architecture work into public contracts
- the project needs a prioritized queue for public doc upgrades

Use this together with:

- `docs/private-docs-boundary.md`
- `docs/ARCHITECTURE.md`
- `docs/runtime-contracts.md`
- `docs/ROADMAP.md`
- `docs/VERSIONING.md`

## Promotion Rule

Promote a private note when outside contributors or operators need the result
to understand OpenHive correctly.

Do not promote the raw note as-is when it is:

- strategy-heavy
- roadmap-heavy beyond public commitments
- high-churn working material
- security-sensitive
- mostly an internal checklist or execution memo

Instead, extract the stable conclusion and rewrite it as a public doc.

## Priority Queue

### P0 - Promote next

These topics are strong candidates for the next public docs pass because they
affect contributor understanding of the runtime and platform contract.

| Priority | Public output | Why it should become public | Suggested source themes from the private companion repo |
| --- | --- | --- | --- |
| P0 | Expand `docs/runtime-contracts.md` or split it into a small runtime-governance doc set | The public repo still lacks a clear, durable explanation of how context governance, memory ownership, compaction, and runtime policy fit together. | context governance, runtime policy, memory ownership, memory-surface ADR |
| P0 | Add `docs/runtime-hooks.md` | Hooks are becoming a first-class runtime extension seam. Contributors need a public contract before implementation spreads across modules. | runtime hooks |
| P0 | Add `docs/delegation-model.md` | Delegation now appears in roadmap and code-adjacent planning, but the public repo does not yet explain the intended parent/child contract and invariants. | delegation contract |
| P0 | Add `docs/llm-configuration.md` | Model/provider choice, secret residency, and admin-vs-project override boundaries affect both operator setup and architecture review. | LLM configuration management |
| P0 | Add `docs/channel-trust-baseline.md` or expand `docs/CHANNELS.md` and `docs/onboarding-flow.md` | The current Keeper/Scout trust model is important for contributors working on auth, pairing, and routing, even if the implementation is still Feishu-first. | Keeper/Scout security and pairing baseline |

### P1 - Promote after the runtime-governance pass

These topics are valuable, but they should follow the P0 architecture pass so
the public docs stay coherent.

| Priority | Public output | Why it is useful | Suggested source themes from the private companion repo |
| --- | --- | --- | --- |
| P1 | Add `docs/official-templates.md` | The roadmap already names official workload families, but the public repo does not yet explain what makes a template "official". | official templates definition |
| P1 | Add `docs/research-monitoring-template-family.md` | This would turn one concrete template family into a legible public example of bundles, blueprints, and skill-pack composition. | research-monitoring blueprint, bundle, report, and skill-matrix notes |
| P1 | Add `docs/observability-model.md` | Observability is becoming a platform surface, but the public repo mostly documents validation rather than the model itself. | command runtime observability, run observability relations |
| P1 | Add generated or code-backed schema references under `docs/` if needed | Contributors may eventually benefit from public schema maps, but these should be generated from code rather than copied from static private notes. | database table catalog, run observability table relations |

## Already Covered Publicly

These internal topics already have enough public coverage that they do not need
direct promotion right now.

- container runtime role contracts are already public in
  `docs/container-runtime-contracts.md`
- Kubernetes productization already has public docs in:
  - `docs/kubernetes-productization.md`
  - `docs/kubernetes-productization-spec.md`
  - `docs/kubernetes-productization-implementation-plan.md`
  - `docs/kubernetes-productization-acceptance.md`
- release semantics and roadmap staging already have public homes in:
  - `docs/VERSIONING.md`
  - `docs/ROADMAP.md`
- the high-level architecture boundary already has a public home in
  `docs/ARCHITECTURE.md`

## Keep Private

These categories should stay in the private companion repo unless a very small,
rewritten subset becomes clearly useful for the public repo.

- founder strategy, internal operating model, and six-month planning
- unpublished product positioning experiments and website briefs
- internal issue maps, implementation checklists, and execution memos
- dashboard-first sample workspace planning and onboarding experiments
- vendor/comparative borrowing notes and pre-commit design exploration
- raw LLM KB source notes, audits, prompts, and graph-maintenance material
- security and deployment notes that go beyond the public operator contract

## Suggested Execution Order

1. Expand public runtime documentation first.
2. Publish one public doc for hooks and one for delegation.
3. Publish model-configuration and channel-trust docs.
4. Only then promote template-family documentation.
5. Keep schema catalogs generated from code if they become public at all.

## Maintainer Note

This backlog intentionally records topic areas, not full internal note dumps.
When promoting a topic, prefer:

- fresh public wording
- explicit file and code references
- stable contract language
- minimal dependence on private planning context
