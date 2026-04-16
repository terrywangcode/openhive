---
name: openhive-public-surfaces
description: "Maintain OpenHive public-facing product context across the main repo, website repo, and marketplace repo. Use when Codex needs to: (1) scan product or docs changes for public-surface impact, (2) update `docs/public-context/` before touching downstream sites, (3) run the public-surface validation and sync scripts, or (4) audit drift between product truth and public-facing docs, marketplace copy, and website context."
---

# OpenHive Public Surfaces

Use this skill for repository-grounded public-doc and public-site maintenance.
Treat `openhive` as the source of truth. Do not update website, marketplace, or
docs copy from generic product-writing instincts alone.

## Read Order

Before updating public-facing material, read in this order:

1. `AGENTS.md`
2. `LESSONS.md`
3. `docs/public-context/index.md`
4. the smallest set of supporting docs needed for the change

For most OpenHive public-surface tasks, the highest-signal supporting docs are:

- `docs/ARCHITECTURE.md`
- `docs/CAPABILITIES.md`
- `docs/EXTENSIONS.md`
- `docs/MARKETPLACE.md`
- `docs/CHANNELS.md`
- `docs/WEB-CHANNEL.md`
- `docs/positioning.md`

If the task is driven by a code diff, also inspect the changed files and the
relevant runtime or contract docs before editing public wording.

## Workflow Modes

Choose one mode before acting.

### 1. `impact-scan`

Use when the goal is to understand what changed and which public-facing files
should be updated.

Run:

- `python3 scripts/update_public_surfaces.py scan`

Focus on:

1. changed code or docs paths
2. matching `docs/public-context/update-rules.json` rules
3. `must update` shared-context files
4. `should review` public docs and downstream surfaces

Use this as the default starting point when the user says "refresh docs" or
"sync public context" after a feature change.

### 2. `shared-context-update`

Use when product truth, terminology, public-safe architecture wording, FAQ
answers, or marketplace framing changed.

Focus order:

1. update `docs/public-context/`
2. keep claims within `docs/public-context/claims-policy.md`
3. revalidate with `python3 scripts/validate_public_context.py`
4. only then sync or rewrite downstream repos

### 3. `sync-and-validate`

Use when the shared context is already correct and the task is to propagate or
verify it.

Run:

- `python3 scripts/update_public_surfaces.py validate`
- `python3 scripts/update_public_surfaces.py sync`
- or `python3 scripts/update_public_surfaces.py all`

If sibling repos are not present locally, report that explicitly and complete
the repo-local validation path anyway.

### 4. `drift-audit`

Use when the question is whether OpenHive public-facing surfaces still match the
current product truth and repo workflow.

Look for:

- stale public claims
- glossary drift
- architecture wording that overstates implementation
- marketplace wording that overstates support or compatibility
- missing changelog entries for public-facing impact

### 5. `follow-through`

Use when the user wants one pass that:

1. scans the impact of a change
2. updates shared public context
3. syncs what can be synced
4. summarizes remaining manual work for site, marketplace, or docs

This is the default escalation path when the task says "refresh everything" or
"keep public docs in sync with this change."

## OpenHive-Specific Invariants

Always preserve these public-facing truths:

- `HiveAgent` remains the only agent runtime.
- Keeper, Scout, and Queen are configured instances, not separate runtimes.
- `server/hive/` remains scenario-agnostic.
- gateway flows stay LLM-free unless the docs explicitly describe a bounded
  relay path
- extension and skill wording stays consistent with the actual product model
- marketplace wording does not imply blanket compatibility, review, or support

When in doubt, narrow the claim instead of expanding it.

## Command Guide

Use these commands from the OpenHive repo root:

```bash
python3 scripts/update_public_surfaces.py scan
python3 scripts/update_public_surfaces.py validate
python3 scripts/update_public_surfaces.py sync
python3 scripts/update_public_surfaces.py all
python3 scripts/validate_public_context.py
```

Useful targeted variants:

```bash
python3 scripts/update_public_surfaces.py scan --changed-path docs/positioning.md
python3 scripts/update_public_surfaces.py all --strict-targets
python3 scripts/update_public_surfaces.py sync \
  --site-root ../openhive-site \
  --marketplace-root ../openhive-marketplace
```

## Change Checklist

When updating public-facing material, walk this checklist:

1. Confirm the product truth actually changed.
2. Confirm the change belongs in shared public context, not only in a
   downstream site repo.
3. Confirm claims remain within `claims-policy.md`.
4. Confirm glossary terms still match `glossary.md`.
5. Confirm plugin, skill, and marketplace wording still matches the product
   model.
6. Confirm the changelog captures downstream follow-up needs.
7. Confirm sync and validation were run when appropriate.

## Output Format

Respond with:

- current mode
- changed paths or trigger context
- shared-context files updated or recommended
- validation and sync commands run
- downstream repos synced, skipped, or still requiring manual follow-through
- remaining risks or review items

If no shared-context changes are needed, say that explicitly and explain why the
change is presentation-only or already covered.
