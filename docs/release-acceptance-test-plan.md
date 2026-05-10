# Release Acceptance Test Plan

Comprehensive pre-release verification covering functional E2E scenarios,
non-functional quality gates, and dogfooding validation. Every item here
must pass before cutting a release tag.

Supplements the existing checklists:

- `docs/e2e-test-checklist.md` — manual Feishu/Dashboard smoke test
- `docs/preview-release-checklist.md` — 0.9.0-preview scope & gates
- `docs/current-status.md` — current execution focus and hardening gaps
- `docs/credential-isolation-validation-plan.md` — trust-boundary and
  secret-residency validation plan
- `docs/issue-drafts/credential-isolation-and-relay-hardening.md` — follow-up
  drafts for the credential-isolation gaps
- `docs/issue-drafts/skill-governance-and-validation-gaps.md` — follow-up
  drafts for the skill/runtime governance gaps

---

## 1. Test Dimensions

| Dimension | Focus | Method | Pass Criteria |
|-----------|-------|--------|---------------|
| Functional correctness | Agent completes business scenarios | Scenario-driven E2E | All 6 core scenarios green |
| Data consistency | DB / filesystem / git stay in sync | Triple-source assertions | No orphan rows, no partial writes |
| Isolation boundaries | Projects / groups / agents never leak | Cross-scope injection tests | ScopedDB rejects every attempt |
| Error recovery | System resumes correctly after failures | Fault injection | No data corruption, re-entrant |
| Performance & resources | Long sessions, large outputs, concurrency | Stress tests | No leaks, no deadlocks |
| Security baseline | Credentials, sandbox, permissions | Scanner + penetration | No credential leaks, no sandbox escape, and no direct vendor access from isolated runtimes |

---

## 2. Release Gates (hard requirements)

Executable harness entry points:

- local baseline: `python3 scripts/validate.py quick`
- CI-profile run: `python3 scripts/validate.py quick --profile ci`
- AI-native wedge offline release lane: `make eval-customer-delivery-risk`
- release-oriented frontend harness run: `python3 scripts/validate.py full --profile release --scope frontend`
- mandatory live-backend release lane: `python3 scripts/validate.py full --profile release --include-live-backend`
- full-stack live user-flow lane: `python3 scripts/validate.py full --profile release --include-live-backend --include-live-user-flow`
- Business Operations closed-loop readiness gate: `python3 scripts/verify/business_ops_readiness.py --strict`

Current proof taxonomy:

- fixture-backed frontend regression
  - `web/e2e/**`
  - real browser + production dashboard build, but API responses are intercepted with fixtures
  - includes PM extension-first project operations coverage in `web/e2e/project-extension-operations.spec.ts`
- hermetic backend acceptance
  - `server/tests/test_acceptance/**`
  - real runtime orchestration inside a deterministic harness, but selected external I/O is scripted or mocked
- live backend smoke / integration
  - `scripts/verify/api_smoke.py`
  - `server/tests/test_e2e/**`
  - requires a running backend server plus release-test credentials
- live full-stack user-flow acceptance
  - `scripts/verify/live_user_flow_acceptance.mjs`
  - real browser flow over activation, login, project creation, Keeper chat,
    sandbox approve/reject, and PM auth denial
  - requires a running backend server, dashboard, sandbox, and admin creds
- trust-boundary / relay proof
  - `scripts/verify/trust_boundary.py`
  - targeted executable checks for documented secret-boundary behavior
- Customer & Delivery Risk wedge proof
  - `scripts/evals/run_customer_delivery_risk_benchmark.py`
  - `server/tests/test_external_systems/**`
  - versioned corpus and thresholds under `evals/datasets/` and
    `evals/thresholds/`; local scorecards under `.artifacts/evals/`
  - deterministic Feishu-shaped simulator coverage for outcome tracking,
    signed webhooks, duplicate delivery, polling replay, orphan reconciliation,
    idempotency, and named upstream failures
- Business Operations closed-loop readiness proof
  - `scripts/verify/business_ops_readiness.py --strict`
  - `scripts/verify/business_ops_readiness.py --strict --lane <specific-lane>`
  - `python3 scripts/validate.py quick --include-business-ops-readiness`
  - loads configured readiness env metadata without printing values, verifies
    required proof artifacts, and fails if sanitized proof artifacts contain
    configured secret-like env values such as tokens, credentials, passwords, or
    API keys
  - default strict mode enforces the current release proof set while still
    reporting future ecosystem lanes as non-blocking blockers unless they are
    explicitly requested with `--lane`
  - live-proof claims should not be published unless this gate is clean for the
    claimed proof lanes

```
Phase 1 — Baseline
  □ make test (all backend tests pass, ≤ 1 skipped Linux-only)
  □ cd web && npm test (vitest green)
  □ cd web && npm run build (TypeScript compiles clean, no any leaks)
  □ DB migration forward + rollback verified (alembic upgrade head && alembic downgrade -1)

Phase 2 — Functional E2E
  □ Scenario 1: Keeper project bootstrap — PASS
  □ Scenario 2: Scout skill execution — PASS
  □ Scenario 3: Signal evolution loop — PASS
  □ Scenario 4: Dev Task sandbox integration — PASS
  □ Scenario 5: Skill draft → evaluate → promote — PASS
  □ Scenario 6: Dogfooding week (see docs/dogfooding-test-scenario.md) — PASS
  □ Playwright fixture-backed dashboard regression green (`web/e2e/`)
  □ Live backend smoke lane green (`python3 scripts/validate.py full --profile release --include-live-backend`)
  □ Live full-stack user-flow lane green (`python3 scripts/validate.py full --profile release --include-live-backend --include-live-user-flow`)
  □ Customer & Delivery Risk offline release lane green (`make eval-customer-delivery-risk`)

Phase 3 — Non-functional
  □ Load test: 100 consecutive messages, no crash
  □ Large output: 2 MB tool result correctly artifacts
  □ Subprocess output: skill and sandbox command failures expose bounded summaries/previews, while full logs require explicit retrieval
  □ Long context: 50-message session triggers compaction, key info retained
  □ Concurrency: 10 agents simultaneously, no data cross-talk
  □ Crash recovery: kill -9 mid-run → checkpoint restore succeeds
  □ DB disconnect: stop postgres mid-run → graceful degrade, reconnect
  □ LLM timeout: 30 s injected delay → timeout handler fires, no hang
  □ LLM error: 429/500 → retry + fallback model
  □ Security scan: no HIGH/CRITICAL findings
  □ Credential scan: no sk-*/token/password in logs or prompts
  □ Subprocess env scan: inherited provider keys, DB creds, relay/internal secrets, and app credentials are scrubbed from governed subprocesses unless explicitly allowlisted for direct-env `codex_cli`
  □ Trust-boundary validation: the documented runtime path either proves gateway-only vendor-secret residency or explicitly documents the remaining preview limitation
  □ Relay enforcement: isolated agent/sandbox runtimes cannot bypass the gateway relay to reach vendor APIs directly

Phase 4 — Human verification
  □ 5-minute manual smoke test with real LLM (live Keeper conversation)
  □ Documentation review (AGENTS.md, getting-started.md, README)
  □ Minimal runnable example in examples/ works from scratch
  □ Release notes drafted
```

---

## 3. Core E2E Scenarios

### Test Infrastructure

All 6 scenarios share the same test harness:

```
server/tests/test_acceptance/
  conftest.py                          # Shared fixtures (below)
  test_scenario_project_setup.py       # Scenario 1
  test_scenario_scout_skill.py         # Scenario 2
  test_scenario_signal_evolution.py  # Scenario 3
  test_scenario_dev_task.py            # Scenario 4
  test_scenario_skill_lifecycle.py     # Scenario 5
  test_scenario_dogfooding_week.py     # Scenario 6
```

#### Core fixtures (conftest.py)

**ScriptedLLMProvider** — deterministic LLM substitute that returns pre-arranged
responses (including `tool_use` blocks) in sequence. Exercises the real runtime
loop, message assembly, tool registry, and memory — everything except the
network call.

**In-memory DB** — async SQLite via `aiosqlite`, tables created from
`Base.metadata`. Each test gets a fresh database.

**Agent factory** — builds a real `HiveAgent` with real `ToolRegistry`,
real `MemorySystem`, wired to the in-memory DB and a `ScriptedLLMProvider`.

---

### Scenario 1 — Keeper Project Bootstrap

**Story**: PM asks Keeper to set up a new project from scratch.

| Step | Agent action | Assertions |
|------|-------------|------------|
| 1 | PM: "为客户群 oc_xxx 创建 Scout" | LLM calls `create_scout` |
| 2 | Tool executes | DB: `groups` + `agents` rows inserted |
| 3 | — | FS: `config.yaml`, `MEMORY.md`, `SCOUTS_REGISTRY.md` created |
| 4 | PM: "安装 intent-classifier 技能" | `install_skill` → security scan passes → config.yaml updated |
| 5 | PM: "再安装 data-query-basic" | Second skill appended, first not overwritten |
| 6 | PM: "部署数据管道，每小时执行" | `deploy_pipeline` → `pipeline.yaml` written |
| 7 | Final state check | DB rows, files, git commits all consistent |

**Error variant**: Step 4 with a CRITICAL-risk skill → install blocked, helpful
error message returned.

**Idempotency variant**: Run step 1 twice → second call returns "already exists",
no duplicate DB rows.

**Governance variant**:

- new project skill policy resolves PM install authority to fail closed by
  default
- the install API returns a typed conflict response when the selected target
  agent already owns the requested runtime skill name
- overwrite or rename only proceeds after an explicit operator choice

---

### Scenario 2 — Scout Message → Skill → Signal

**Story**: User message enters a Scout group, Scout classifies it via skill,
records signals for Keeper.

| Step | Agent action | Assertions |
|------|-------------|------------|
| 1 | User message arrives at Scout | System prompt includes group memory |
| 2 | LLM calls `run_skill("intent-classifier", ...)` | SkillPipeline spawns subprocess, JSON stdin/stdout correct |
| 3 | Skill returns classification | Result injected into `stage_results`, LLM receives it |
| 4 | LLM calls `record_signal(type="issue", severity="high")` | `signal_queue` row inserted, `processed=False` |
| 5 | LLM generates final reply | Reply text returned to caller |
| 6 | Post-run checks | `agent_runs` + `agent_run_events` spine complete, `tool_artifacts` for large skill output |

**Error variant**: Skill subprocess times out → `skill_subprocess_timed_out`
event emitted, agent continues with error message.

**Governance variant**: `run_skill` is attempted for a skill that is discoverable
in the registry but missing from the Scout's installed assignment set → the call
is rejected and no skill subprocess is started.

---

### Scenario 3 — Signal-Driven Evolution Loop

**Story**: Accumulated signals trigger Keeper analysis → evolution plugin
proposes changes → PM approves → config updated.

| Step | Agent action | Assertions |
|------|-------------|------------|
| 1 | Pre-seed 5 "miss" signal rows | `signal_queue` has 5 rows, `processed=False` |
| 2 | Scheduler wakes Keeper: "处理反馈队列" | Keeper calls `query_data("unprocessed_signals")` |
| 3 | Keeper calls `propose_signal_changes()` | pending proposal rows persisted with risk level, signal context, and shadow-test result |
| 4 | Keeper calls `notify_pm(proposal_summary)` | `NotificationPlugin.notify_pm()` called with correct message |
| 5 | PM approves → `approve_change(id, True)` | review metadata records the approval before application starts |
| 6 | Config change applied | `config.yaml` threshold value updated, proposal row ends in `applied`, and a git commit hash is stored |

---

### Scenario 4 — Dev Task Sandbox Integration

**Story**: PM requests a code fix, Keeper creates sandbox task, reviews diff,
applies patch.

| Step | Agent action | Assertions |
|------|-------------|------------|
| 1 | PM: "给 router.py 加个日志" | LLM calls `start_dev_task(target_paths=["router.py"])` |
| 2 | Sandbox API returns task_id | `DevTaskSpec` correctly constructed, `network_mode=disabled` |
| 3 | LLM polls `get_dev_task_status(task_id)` | Status transitions: `queued` → `running` → `awaiting_approval` |
| 4 | LLM presents diff, calls `apply_dev_task_patch(task_id, True)` | Patch applied to workspace |
| 5 | Audit trail | `agent_runs` + `agent_run_events` record the full flow |

Current coverage is split:

- real sandbox-app lifecycle coverage exists for deterministic temp-repo execution
- real Keeper-tool coverage exists against that sandbox app
- real `agent.run()` acceptance coverage now drives that same sandbox-backed
  lifecycle deterministically, without requiring a live external Codex install
- the authenticated project-scoped Gateway review path also has backend
  integration coverage against the same sandbox app for PM review and approval

---

### Scenario 5 — Skill Draft → Evaluate → Promote

**Story**: Keeper writes a new skill, it passes security review, gets promoted
to production, installed on a Scout, and then executed successfully.

Draft creation and evaluation are safe Keeper automations. Promotion and
install/upgrade remain privileged Keeper mutations and must stay auditable in
run data and `agent_changes`.

| Step | Agent action | Assertions |
|------|-------------|------------|
| 1 | `upsert_draft("data-cleaner", skill_md, script)` | `drafts/data-cleaner/SKILL.md` + `scripts/run.py` created |
| 2 | `evaluate_draft("data-cleaner")` | `SecurityScanner` runs, `.evaluation.json` written |
| 3 | Evaluation passes (risk=LOW) | `promotion_ready=True` |
| 4 | `promote_draft("data-cleaner")` | `promoted/data-cleaner/` created, fingerprint verified |
| 5 | `security-scan("data-cleaner")` | API resolves the promoted project-local skill and reports the expected risk level |
| 6 | `install_skill(group_id, "data-cleaner", source="project-local")` | Scout config stores pinned `{name, version, source}` assignment |
| 7 | Scout calls `run_skill("data-cleaner", ...)` | New skill executes successfully using the pinned assignment |

### Scenario 7 — Extension-first PM assignment and project-local customization

**Story**: Admin grants one extension entitlement to a PM user, PM assigns it to
one concrete target agent in a project they manage, then edits the derived
project-local copy without using the raw skill-governance page.

| Step | Agent action | Assertions |
|------|-------------|------------|
| 1 | Admin grants one PM user entitlement for the extension | Entitlement record is distinct from install state and concrete assignment rows, with default `can_assign=true`, `can_edit_local_copy=true`, `can_pin_version=true`, and `can_upgrade_version=true` |
| 2 | PM opens project settings | PM sees only entitled extensions in `project-extension-operations`; raw skill governance is not the main PM surface |
| 3 | PM assigns the extension to one concrete Keeper or Scout target | Assignment uses concrete `target_agent_id` semantics and materializes extension-managed installed-skill copies |
| 4 | Project detail/runtime reads the assignment | Derived installed copies expose `managed_by_extensions`, `local_path`, and `local_state` so extension context can open the local editor |
| 5 | PM edits the installed local copy from extension context | Edit API/dashboard persists `SKILL.md` and `scripts/run.py`, keeps the shared template unchanged, and marks the local copy dirty |
| 6 | Admin revokes `can_edit_local_copy` and PM retries | Dashboard disables the edit action and backend rejects the edit if attempted directly |
| 7 | PM unassigns the extension while entitlement remains active | Runtime capability is revoked and the assignment disappears from the PM extension surface without mutating shared templates |
| 8 | Runtime or project detail reads one legacy installed assignment with no `local_path` yet | The system lazy-backfills a deterministic agent-local copy when the template is still available, persists `local_path` / `materialized_fingerprint`, and keeps the runtime working |
| 9 | Runtime or project detail reads one legacy installed assignment whose exact historical template is no longer available | The system preserves the legacy assignment without a silent overwrite, reports no local copy yet, and still allows admin compatibility operations to move that assignment onto the new lane |

**Error variant**: Tamper `scripts/run.py` after evaluation → `promote_draft`
raises `ProjectSkillPromotionConflictError` (fingerprint mismatch).

**Governance variant**: Call `run_skill("data-cleaner", ...)` before
installation → execution is rejected because the skill is not yet installed for
that Scout.

---

### Scenario 6 — Dogfooding Week

See **`docs/dogfooding-test-scenario.md`** for the full specification.

This is the ultimate pre-release validation. It simulates a complete Monday-to-
Sunday work week of the OpenHive team using their own platform to manage
development, operations, open-source, marketing, and customer success.

Quick summary of the 20 steps:

| Day | Events | Agents involved |
|-----|--------|----------------|
| Mon AM | Queen health check, Keeper weekly planning | Queen, Keeper |
| Mon PM | GitHub issue arrives, triaged by Scout | github-maintainer Scout |
| Tue AM | Keeper processes signals, creates dev task | Keeper |
| Wed PM | Changelog generation, cross-Scout delegation via Keeper child-agent tools | Keeper → marketing Scout |
| Thu | Customer health check, at-risk detection | customer-success Scout |
| Fri | Production incident, multi-Scout coordination | dev-team, community, marketing Scouts |
| Sun | Weekly reflection, skill evolution & upgrade | Keeper, evolution plugin |

---

## 4. Non-Functional Test Matrix

| Category | Scenario | Setup | Pass criteria |
|----------|----------|-------|---------------|
| **Load** | 100 turns in one session | Single agent, scripted LLM | Memory < 500 MB, avg response < 2 s |
| **Large output** | Tool returns 2 MB JSON | Single tool call | Artifact persisted to `tool_artifacts`, context not exceeded |
| **Long context** | 50-message conversation | Keeper with memory enabled | Auto-compaction triggers, critical facts retained in summary |
| **Concurrency** | 10 agents in one pool | Parallel `agent.run()` calls | No deadlock, no cross-scope data, all 10 complete |
| **Crash recovery** | `kill -9` mid agent loop | Kill after tool call, before LLM response | `agent_checkpoints` restore succeeds, next `run()` continues |
| **DB disconnect** | Stop postgres during `agent.run()` | Network partition simulation | `OperationalError` caught, no partial writes, reconnect works |
| **LLM timeout** | 30 s delay injected | Slow `ScriptedLLMProvider` | Timeout handler fires, `HiveError` raised, memory saved |
| **LLM rate limit** | Return 429 on first call | Provider returns error then success | Retry succeeds, rate limiter state updated |
| **LLM overflow** | Return `context_length_exceeded` | Provider returns overflow error | Messages pruned to last 2, retry succeeds |
| **Sandbox escape** | Skill attempts `curl` | Linux with `--net unshare` | Network access blocked, skill returns error |
| **Credential leak** | Scan all logs after full scenario run | Regex for `sk-`, `token=`, passwords | Zero matches |
| **Secret residency** | Inspect isolated runtime env + process inputs during one model-backed run | Agent/sandbox started under test harness | No long-lived vendor API key is present outside the gateway |
| **Relay bypass** | Attempt direct vendor API egress from isolated runtime | Network-restricted test env | Direct egress fails closed; relay-backed call still succeeds |
| **Memory corruption** | Truncate MEMORY.md mid-write | Kill during `maybe_save()` | Next load falls back gracefully, no crash |

---

## 5. Gap-Driven Regression Matrix

These cases specifically target the governance and validation gaps found during
the April 14, 2026 repository review.

| Level | Target gap | Suggested test surface | Pass criteria |
|-------|------------|------------------------|---------------|
| Smoke | Project-local skill lifecycle | Manual API or dashboard flow | Draft, evaluate, scan, promote, install, and execute all succeed in sequence |
| Smoke | Curated starter extension closed loop | `server/tests/test_e2e/test_api_smoke.py` starter-extension lane | Built-in catalog entry is visible, install -> enable -> assign succeeds, Keeper config gains document-reader skills, and disable removes them |
| Integration | Keeper-installed skill foundation | `server/tests/test_agent/test_config.py` + `server/tests/test_agent/test_tools/test_keeper_skill_runtime.py` | Keeper loads installed skill assignments, rejects incompatible installs, and runs only installed Keeper skills |
| Integration | Extension-managed starter activation | `server/tests/test_extensions/test_starter_activation.py` + `server/tests/test_gateway/test_api_extensions.py` + `server/tests/test_agent/test_tools/test_capability_discovery.py` | Skill-pack and bundle assignment materialize document-reader skills into Keeper or Scout configs, provenance is preserved, cleanup revokes access, and capability discovery stops recommending installation after activation |
| Integration | Actor-aware skill grant policy | `server/tests/test_skills/test_assignment_policy.py` + Keeper install tool tests | PM allowlists are enforced, admin override installs require explicit reason, and effective install catalogs follow the configured grants |
| Integration | Installed-skill enforcement | `server/tests/test_agent/test_tools/test_scout_tools.py` | Uninstalled skills are rejected before subprocess launch |
| Integration | Project-local security-scan routing | `server/tests/test_gateway/test_api_project_skills.py` | Draft and promoted skills resolve from the correct project tree |
| Integration | Validation entry point | `python3 scripts/validate.py quick` | Canonical quick validation passes without local exceptions |
| Integration | Built-in document reader skill execution | `server/tests/test_skills/test_document_reader_skills.py` | PDF, DOCX, and XLSX starter skills read local files through the normal subprocess contract |
| E2E | Full privileged lifecycle | `server/tests/test_acceptance/test_scenario_skill_lifecycle.py` | Draft -> evaluate -> promote -> install -> execute is green end to end |
| E2E | Extension Hub starter activation | `web/e2e/extensions.spec.ts` | Operators can see the built-in document starter entries, install and enable the bundle, assign it to a project or Scout, and observe the resulting installed skills in the dashboard flow |
| Acceptance | Curated starter extension module | `server/tests/test_acceptance/test_scenario_curated_starter_extensions.py` | Catalog -> install -> enable -> assign -> execute -> disable/remove is deterministic and closed loop |
| Integration | Keeper and Scout least-privilege credential sets | pool + skill metadata tests | Installed skill `required_credentials` drive the allowed key set for Keeper and Scout; no wildcard Keeper fallback remains |
| Integration | Agent-side auxiliary secret reads | `server/tests/test_agent/test_memory_search.py` and related runtime tests | No cloud secret is read directly from settings inside agent-only helper paths |
| Integration | Isolated runtime relay bootstrap | `server/tests/test_container/test_agent_runtime_bootstrap.py` | Separated agent runtimes rebuild with `api_key=None` and a gateway relay client instead of direct provider keys |
| E2E | Gateway-only vendor-secret residency | `server/tests/test_container/test_local_agent_runtime.py` | Keeper and Scout succeed in a separated subprocess without long-lived vendor keys in agent env/process memory |
| Smoke | Relay bypass and deployment boundary | `server/tests/test_k8s/test_manifests.py` | Agent manifests inject no vendor API keys and do not declare broad external egress |
| Release helper | Trust-boundary executable subset | `python3 scripts/verify/trust_boundary.py` | Targeted relay/bootstrap, vendor-egress fail-closed, and secret-scrub checks stay green; optional output-path scans report no secret leaks |
| Smoke | Preview messaging truthfulness | `README.md` + preview docs review | Docs no longer claim completed secret isolation for the in-process preview path |
| E2E | Registry bypass prevention | `server/tests/test_acceptance/test_scenario_scout_skill.py` | Registry-discoverable but uninstalled skills are denied |

---

## 6. Scope Isolation Tests

These run independently of the 6 scenarios and verify the most critical
security invariant: **agents cannot access data outside their scope**.

| Test | Action | Expected |
|------|--------|----------|
| Cross-project query | Agent A (project=X) queries signals for project=Y | Returns 0 rows (ScopedDB injects project_id) |
| Cross-group memory | Scout for group=A reads MEMORY.md of group=B | File path rejected or returns own memory |
| Cross-project tool | Keeper in project=X calls `create_scout` for project=Y | Scope mismatch error |
| Pool isolation | Two agents in same pool, different projects | Neither sees the other's DB rows |
| Session isolation | Load session transcript for another project's session | Returns 404 or empty |

---

## 7. Assertion Patterns

Every scenario must verify across **three sources of truth**:

### Database assertions

```python
# Example: after Scenario 1
agents = await db.execute(select(Agent).where(Agent.project_id == "test"))
assert len(agents) == 1
assert agents[0].role == "scout"

groups = await db.execute(select(Group).where(Group.project_id == "test"))
assert len(groups) == 1
assert groups[0].chat_id == "oc_xxx"
```

### Filesystem assertions

```python
# Example: after Scenario 1
config = yaml.safe_load((tmp_path / "config.yaml").read_text())
assert "intent-classifier" in [s["name"] for s in config["installed_skills"]]
assert (tmp_path / "MEMORY.md").exists()
assert (tmp_path / "SCOUTS_REGISTRY.md").read_text().count("oc_xxx") >= 1
```

### Tracing assertions

```python
# Example: after Scenario 2
runs = await db.execute(select(AgentRun).where(...))
assert len(runs) == 1
events = await db.execute(select(AgentRunEvent).where(...))
assert any(e.event_type == "tool_call" for e in events)
assert any(e.event_type == "skill_subprocess_completed" for e in events)
```

---

## 7. Execution Order

```
Phase 1 (baseline):     make test + npm test + npm run build
Phase 2 (functional):   Scenarios 1-5 → Scenario 6 (dogfooding)
Phase 3 (non-functional): Performance → Fault injection → Security
Phase 4 (human):        Manual smoke test → Docs review → Release
```

Record results in `docs/release-notes/vX.Y.Z-qa-report.md` after each
release cycle.
