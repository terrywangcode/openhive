# Core Runtime Neutrality Audit

This audit captures the baseline findings that motivated the neutrality
hardening workstream. The findings below describe the repository state at the
time of the scan and should be read as historical evidence, not as a claim
that every listed leak is still present.

This document records the repository-grounded audit that motivated
`docs/core-runtime-neutrality-spec.md`.

It is intentionally narrower than a full implementation spec: it captures the
current truth, architectural concern, and recommended priority bucket for each
observed leak.

## Scope

Scanned surfaces:

- `server/hive/agent/`
- `server/hive/governance/`
- `server/skills/core/`
- `packages/shared/`
- `server/hive/gateway/api/projects.py`
- `web/src/lib/api.ts`
- `server/scripts/lint_architecture.py`

Not treated as architecture violations in this audit:

- business plugin implementations under `server/hive/plugins/`
- channel/provider integrations under gateway and notification layers
- test-only examples and fixture content unless they reinforce wrong public
  contract assumptions

## Must-Fix Findings

### 1. Core Keeper tooling defaults to a business plugin implementation

Evidence:

- `server/hive/agent/tools/keeper_tools.py` imports
  `SentimentEvolutionPlugin`
- `ProposeFeedbackChangesTool` instantiates it as the default evolution
  behavior

Why this is a problem:

- generic Keeper tooling should depend only on plugin abstractions
- the current default makes one business implementation part of core runtime
  truth

Recommended disposition:

- move concrete plugin selection to composition/config
- keep only abstract plugin contracts in core tooling

### 2. Core router hardcodes business skill names

Evidence:

- `server/skills/core/router/SKILL.md` defaults `intent_skill` to
  `intent-classifier-hybrid`
- the same file defaults `handler_map` to `data-query-basic` and
  `feedback-detector-sentiment`
- `server/skills/core/router/scripts/run.py` repeats the same concrete names

Why this is a problem:

- core routing should not assume any specific skill package exists
- it breaks the intended model where installed skills and project config decide
  behavior

Recommended disposition:

- replace hardcoded names with capability-based or explicit-config resolution
- fail loudly when required routing capability is missing

### 3. Generic governance infers sentiment-specific config updates

Evidence:

- `server/hive/governance/change_control.py` hardcodes trigger names such as
  `miss_reports`, `false_positives`, and `high_severity`
- the same file hardcodes
  `business_config.classification.confidence_threshold`

Why this is a problem:

- proposal application should not assume one business-specific config topology
- one plugin's current metadata shape has become a generic platform protocol

Recommended disposition:

- require explicit application instructions from proposal producers
- keep scenario-specific interpretation in business/plugin layers

## Should-Fix Findings

### 4. Shared/dashboard contracts still present sentiment metrics as platform primitives

Evidence:

- `packages/shared/api_types.py` defines `today_negative_count`
- `server/hive/gateway/api/projects.py` fills `today_negative_count`
- the metrics API defaults `metric_name` to `negative_count`
- `web/src/lib/api.ts` mirrors the same default

Why this is a problem:

- it makes the product surface look inherently sentiment-monitoring-centric
- it leaks one template's signal model into the generic platform API

Recommended disposition:

- decide whether these fields become generic signals, template-specific fields,
  or a typed extension surface
- migrate in a coordinated backend/frontend/shared-contract change

### 5. Gateway card helpers include business alert/report templates

Evidence:

- `server/hive/gateway/feishu_cards.py` builds negative-feedback alert cards and
  daily sentiment report cards

Why this is a problem:

- gateway is the channel/control plane; alert semantics such as “negative spike”
  or “daily sentiment report” are business-layer concerns

Recommended disposition:

- move business card templates behind plugin/extension-owned builders or a
  project-aware notification layer

### 6. Core post-processor docs/defaults are not neutral enough

Evidence:

- `server/skills/core/post-processor/SKILL.md` uses the default string
  `没有找到相关数据。`
- the same doc shows the example `Today's negative count: 23`
- `server/skills/core/post-processor/scripts/run.py` mirrors the same default
  message

Why this is a problem:

- this is not as severe as hardcoded routing/plugin behavior, but it shows core
  skill docs/defaults still carry scenario and locale assumptions

Recommended disposition:

- use neutral English repo-facing defaults and examples
- leave user-facing localization to config or higher layers

## Later Cleanup

### 7. Scenario-flavored examples remain in comments and mocks

Evidence:

- `server/hive/agent/config.py` uses `keeper:xiaomi_auto` in a comment example
- `server/hive/db/models.py` uses `keeper:xiaomi` in a comment example
- `web/src/lib/api.ts` mock skill catalog still encodes concrete skill names and
  a fixed sample catalog

Why this is a problem:

- low-severity, but it keeps reinforcing the wrong mental model

Recommended disposition:

- normalize examples and mocks after the higher-priority structural issues are
  resolved

## Mechanical Enforcement Gap

Current lint coverage in `server/scripts/lint_architecture.py` does not check:

- core imports of business plugin implementations
- hardcoded concrete skill names inside `server/skills/core/`
- governance-level business trigger leakage

Result:

- these architecture leaks currently rely on reviewer memory rather than
  mechanical proof

Recommended disposition:

- add targeted lint rules and regression tests after the desired neutrality
  rules are finalized

## Priority Summary

### Must fix first

- core tool -> business plugin default dependency
- core router -> hardcoded concrete skill names
- governance -> sentiment-specific trigger/config inference

### Should fix next

- shared/dashboard metric contract generalization
- business card templates in gateway helpers
- neutral defaults/examples in core post-processor

### Later cleanup

- scenario-flavored comments and mocks
- additional example normalization after structural boundaries are enforced
