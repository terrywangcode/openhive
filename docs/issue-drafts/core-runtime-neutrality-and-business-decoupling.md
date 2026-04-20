# Core Runtime Neutrality And Business Decoupling Draft

This issue draft records the umbrella problem statement that existed before the
neutrality hardening workstream was implemented. Keep it as backlog/history
context; do not read the "current repository state" wording below as a claim
about the already-fixed codebase.

## Metadata

- Repo: `openhive`
- Suggested labels:
  - `backend`
  - `area:policy`
  - `area:extensions`
  - `area:dashboard`
  - `type:hardening`
  - `P1`
- Current status: `historical_draft`
- Proof level target: `tested`

## Summary

Remove scenario-specific defaults from OpenHive core/runtime surfaces so generic
platform behavior comes from plugin injection, installed skills, capabilities,
and project config rather than sentiment-monitoring assumptions.

## Problem

Current repository state still contains multiple core/business boundary leaks:

- generic Keeper tooling defaults to `SentimentEvolutionPlugin`
- core router defaults to concrete skill names such as
  `intent-classifier-hybrid`, `data-query-basic`, and
  `feedback-detector-sentiment`
- generic change application assumes sentiment-specific triggers and a fixed
  `business_config.classification.confidence_threshold` path
- shared/dashboard contracts expose `today_negative_count` and default
  `negative_count` as if they were platform-level primitives

This violates the documented invariant that `server/hive/` stays
scenario-agnostic and that business behavior is injected through plugins and
skills.

## Why It Matters Now

- it makes core behavior depend on one template/business shape
- it blocks clean project-local skill substitution and capability-based routing
- it turns architecture enforcement into reviewer memory instead of mechanical
  proof
- it risks future regressions whenever contributors copy existing defaults from
  core files into new runtime surfaces

## Narrow Scope

This issue should cover the smallest durable set of changes that restores the
architecture boundary:

1. remove core default dependency on concrete business plugin implementations
2. remove concrete business skill-name defaults from `server/skills/core/`
3. stop generic governance helpers from inferring sentiment-specific config
   updates
4. define the follow-up migration path for public/shared/dashboard sentiment
   fields
5. add mechanical lint/tests that block reintroduction of the same leaks

## Non-Goals

- redesign the full plugin architecture
- remove existing sentiment-monitoring business plugins or templates
- remove channel-specific Feishu/Telegram/DingTalk integrations
- rewrite all dashboard metrics in the same patch without a migration plan

## Acceptance Criteria

- no file under generic Keeper tooling defaults to a concrete business plugin
  implementation
- no file under `server/skills/core/` hardcodes a concrete business skill name
  as the default routing truth
- generic governance helpers do not hardcode sentiment-specific triggers or a
  scenario-specific config path
- the repository has a documented decision for how generic/capability-based
  routing works after the hardcoded names are removed
- the repository has a documented migration plan for `today_negative_count` /
  `negative_count` contract generalization or containment
- architecture lint or targeted tests fail if core/business neutrality is
  violated again

## Validation Target

Minimum validation for implementation slices should include targeted backend
pytest and architecture-lint coverage, with coordinated server/web/shared
validation for any contract migration.

Suggested checks:

- `cd server && .venv/bin/python -m pytest tests/test_agent/test_tools tests/test_governance tests/test_skills/test_skill_scripts.py tests/test_runtime/test_lint_architecture.py -q`
- `python3 scripts/validate.py quick` for any shared/dashboard contract changes

## Current Truth / Evidence

- `server/hive/agent/tools/keeper_tools.py` defaults to `SentimentEvolutionPlugin`
- `server/skills/core/router/SKILL.md` and `server/skills/core/router/scripts/run.py` hardcode concrete skill names
- `server/hive/governance/change_control.py` hardcodes `miss_reports`,
  `false_positives`, `high_severity`, and a fixed classification threshold path
- `packages/shared/api_types.py`, `server/hive/gateway/api/projects.py`, and
  `web/src/lib/api.ts` still use `today_negative_count` / `negative_count`

## Proof Caveats

- source-only refactors are not enough; tests must prove the new generic paths
  and refusal paths
- public contract migration should not be overclaimed as complete without
  synchronized backend/frontend validation
- removing one hardcoded name does not satisfy the issue if governance or public
  contracts still encode the same business assumption elsewhere

## Related Docs

- `docs/core-runtime-neutrality-spec.md`
- `docs/core-runtime-neutrality-audit.md`
- `docs/ARCHITECTURE.md`
