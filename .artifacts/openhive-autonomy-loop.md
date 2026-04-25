# OpenHive autonomy loop

Worktree: `/tmp/openhive-oh-prr-closure`
Base branch: `feat/oh-prr-workstream`
Base commit: `c722e30e0daf785ae46661a672befa5f0bde971a`

## Slice log
- timestamp: 2026-04-23T00:00:00+0800
  slice: PRR-C1 typed API and shared contract closure
  outcome: done
  commit: 525670c
  validation:
    - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check packages/shared/api_types.py server/hive/gateway/api/projects.py server/scripts/generate_dashboard_api_types.py server/scripts/check_api_contracts.py server/tests/test_gateway/test_api_projects.py`
    - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest server/tests/test_gateway/test_api_projects.py -k 'post_run_review' -q`
    - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python scripts/check_api_contracts.py`
  note: Added typed project-scoped post-run review candidate list/detail/summary routes, shared Python and TypeScript contract models, stable contract generation, and web API client methods.
  residual_risks:
    - `server/tests/test_runtime/test_check_api_contracts.py -q` still reports mismatches in pytest even though the direct contract checker script passes in the same worktree.
- timestamp: 2026-04-23T22:10:03+0800
  slice: PRR-C2 semantic hardening and runtime honesty
  outcome: done
  commit: 2f9d4bf
  validation:
    - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check packages/shared/api_types.py server/hive/governance/post_run_review.py server/hive/governance/change_control.py server/hive/runtime/post_run_review.py server/hive/gateway/api/projects.py server/tests/test_governance/test_post_run_review.py server/tests/test_governance/test_change_control.py server/tests/test_agent/test_runtime.py server/tests/test_gateway/test_api_projects.py`
    - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest server/tests/test_governance/test_post_run_review.py server/tests/test_governance/test_change_control.py server/tests/test_agent/test_runtime.py -k 'post_run_review or memory_promotion' -q`
    - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest server/tests/test_gateway/test_api_projects.py -k 'memory_promotion or post_run_review' -q`
    - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python scripts/check_api_contracts.py`
  note: Introduced explicit memory-promotion audit semantics, kept installed local-copy patch proposals explicit about their target lane, and surfaced deferred installed-skill runtime emission in post-run review events.
  residual_risks:
    - The direct contract checker passes, but the pytest wrapper around `server/tests/test_runtime/test_check_api_contracts.py` still misreports mismatches in this worktree process model.
- timestamp: 2026-04-24T09:11:38+0800
  slice: PRR-C3 dashboard queue, detail, and review actions
  outcome: done
  commit: 35de20c
  validation:
    - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest server/tests/test_gateway/test_api_projects.py -k 'post_run_review' -q`
    - `cd web && ~/.fnm/node-versions/v22.22.0/installation/bin/node ./node_modules/vitest/vitest.mjs run 'src/app/projects/[id]/project-detail-client-page.test.tsx' 'src/app/projects/[id]/page.test.tsx'`
    - `cd web && ~/.fnm/node-versions/v22.22.0/installation/bin/node ./node_modules/typescript/bin/tsc --noEmit >/tmp/openhive-prr-tsc.log 2>&1 || true && if rg -n 'project-detail-client-page|sample-workspace-sections|src/lib/api.ts' /tmp/openhive-prr-tsc.log; then exit 1; else echo 'No targeted TypeScript errors in PRR-C3 files.'; fi`
    - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python - <<'PY'
import json
import sys
from pathlib import Path
repo = Path.cwd().parent
sys.path.insert(0, str(repo))
from scripts.generate_dashboard_api_types import build_openapi_schema, schema_to_ts
schema = build_openapi_schema()
expected_openapi = json.dumps(schema, ensure_ascii=True, indent=2, sort_keys=True)
expected_types = schema_to_ts(schema)
assert (repo / 'packages/shared/dashboard_openapi.json').read_text(encoding='utf-8') == expected_openapi
assert (repo / 'packages/shared/api_types.ts').read_text(encoding='utf-8') == expected_types
print('Shared API contracts match the current FastAPI export in-process.')
PY`
  note: Added typed candidate review actions on the project API, replaced the project review queue with real post-run review candidates, surfaced honest detail and review states in the dashboard, and wired project-side review actions for durable facts, installed local-copy patch proposals, and continuity-note dismissal.
  residual_risks:
    - `cd web && ~/.fnm/node-versions/v22.22.0/installation/bin/node ./node_modules/next/dist/bin/next build` still fails in this worktree because Turbopack rejects the symlinked `web/node_modules` path outside the filesystem root.
    - Full `tsc --noEmit` still reports unrelated pre-existing errors in other web test files and transcript helpers outside the PRR-C3 write set.
    - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python scripts/check_api_contracts.py` still misreports contract mismatches in this worktree process model even when an in-process contract equality check passes.
- timestamp: 2026-04-24T09:16:08+0800
  slice: PRR-C4 lifecycle caller wiring
  outcome: done
  commit: c090742
  validation:
    - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest server/tests/test_gateway/test_api_projects.py -k 'post_run_review' -q`
  note: Wired post-run review lifecycle refresh into the real project API caller path so list/detail/summary/review requests expire stale candidates before they are surfaced, and logged bounded lifecycle refresh results for observability.
  residual_risks:
    - Lifecycle refresh currently runs on demand through project post-run review API calls rather than a background scheduler, so expiry visibility still depends on normal operator traffic to those routes.
- timestamp: 2026-04-24T09:18:27+0800
  slice: PRR-C5 docs and runtime-contract closure
  outcome: done
  commit: e1f0540
  validation:
    - `Manual doc alignment review across docs/runtime-contracts.md, docs/current-status.md, docs/issue-drafts/governed-post-run-review-candidates.md, docs/issue-drafts/governed-post-run-review-closure-spec.md, and docs/ISSUE-DRAFTS.md`
  note: Updated runtime-contract and status docs to describe the shipped typed API, honest review semantics, on-demand lifecycle refresh path, and closure status for the first operator-facing post-run review flow.
  residual_risks:
    - The broader candidate draft remains partially historical design context by intent; future expansion work should continue to distinguish shipped behavior from new issue-shaping proposals.
- timestamp: 2026-04-24T13:56:30+0800
  slice: Review follow-up admin audit serialization hardening
  outcome: done
  commit: 6740b22
  validation:
    - `cd /tmp/openhive-oh-prr-closure/server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_gateway/test_projects_change_serialization.py tests/test_gateway/test_api_projects.py -q`
    - `cd /tmp/openhive-oh-prr-closure/web && ~/.fnm/node-versions/v22.22.0/installation/bin/node ./node_modules/vitest/vitest.mjs run src/components/change-diff.test.tsx`
    - `Local authenticated API check: /api/projects/bgap01_clean_live_proof and /api/projects/bgap01_live_proof both returned 200 after restart`
  note: Fixed a live review regression where admin-authored audit rows caused `/api/projects/{id}` to raise `ValueError: Unsupported triggered_by: 'admin'`, then synchronized the shared contract and dashboard labels so project and audit views render those rows honestly.
  residual_risks:
    - Existing orphaned projects such as `bgap01_clean_live_proof` still lack runtime config files, but the project detail API now degrades safely instead of throwing on historic admin audit rows.
- timestamp: 2026-04-24T14:58:00+0800
  slice: Review follow-up stable local dashboard startup
  outcome: done
  commit: bdfe96e
  validation:
    - `cd /tmp/openhive-oh-prr-closure/server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_gateway/test_main_lifespan.py -q`
    - `curl -sS http://127.0.0.1:8081/healthz`
    - `curl -I -sS http://localhost:3001/login`
    - `curl -sS http://localhost:3001/dashboard-healthz`
    - `Authenticated localhost proxy check: POST http://localhost:3001/api/auth/login -> 200, GET http://localhost:3001/api/projects -> 200`
  note: Added `HIVE_ENABLE_CHANNEL_WS_STARTUP` so review sessions can boot the gateway without starting Feishu, DingTalk, or per-project channel WebSocket listeners; restarted the backend in review-safe mode and confirmed the dashboard proxy works through `localhost:3001`.
  residual_risks:
    - `127.0.0.1:3001` is occupied by an unrelated local app on IPv4 while the OpenHive Next dev server is bound on `localhost:3001`, so browser review should use `http://localhost:3001`, not `http://127.0.0.1:3001`.
- timestamp: 2026-04-24T21:58:06+0800
  slice: Review follow-up governed change approval UX closure
  outcome: done
  commit: 5673fdb
  validation:
    - `cd /tmp/openhive-oh-prr-closure/server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python scripts/check_api_contracts.py`
    - `cd /tmp/openhive-oh-prr-closure/server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check scripts/generate_dashboard_api_types.py hive/gateway/api/projects.py tests/test_gateway/test_api_projects.py ../packages/shared/api_types.py`
    - `cd /tmp/openhive-oh-prr-closure/server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_gateway/test_api_projects.py -q`
    - `cd /tmp/openhive-oh-prr-closure/web && ~/.fnm/node-versions/v22.22.0/installation/bin/node ./node_modules/vitest/vitest.mjs run src/components/change-diff.test.tsx src/app/audit/page.test.tsx`
  note: Added a typed governed-change review endpoint and synchronized shared artifacts, then wired approve/reject actions plus audit deep links into Recent Changes and the audit inspector so installed-skill patch approvals can be completed honestly from the dashboard.
  residual_risks:
    - Manual browser verification should still be done on `http://localhost:3001/projects/bgap01_clean_live_proof` and `http://localhost:3001/audit?scope=project&projectId=bgap01_clean_live_proof&changeId=680` to confirm the live dev servers have hot-reloaded the new actions.
- timestamp: 2026-04-25T13:56:16+0800
  slice: Review follow-up one-step installed-skill approval UX
  outcome: done
  commit: f567a93
  validation:
    - `cd server && .venv/bin/python -m ruff check hive/governance/post_run_review.py hive/gateway/api/projects.py tests/test_governance/test_post_run_review.py tests/test_gateway/test_api_projects.py`
    - `cd server && .venv/bin/python -m pytest tests/test_governance/test_post_run_review.py tests/test_gateway/test_api_projects.py -q`
    - `cd web && ~/.fnm/node-versions/v22.22.0/installation/bin/node ./node_modules/vitest/vitest.mjs run 'src/app/projects/[id]/project-detail-client-page.test.tsx' src/components/change-diff.test.tsx src/app/audit/page.test.tsx`
    - `Live local verification: POST /api/projects/bgap01_clean_live_proof/changes/680/review returned applied after restarting the backend with HIVE_WORKSPACE=/Users/terrywong/Downloads/vibe_coding/openhive/.runtime`
  note: Collapsed installed-skill patch approval into one operator action that still runs through governed change control under the hood, updated dashboard copy to describe the one-step apply path honestly, and exposed retry actions for failed governed changes in project and audit views.
  residual_risks:
    - Local seeded demo review depends on starting the backend against `/Users/terrywong/Downloads/vibe_coding/openhive/.runtime`; launching from a detached worktree-local `.runtime` can still make installed local-copy proposals look missing.
- timestamp: 2026-04-25T21:28:00+0800
  slice: Review follow-up continuity-note queue separation
  outcome: done
  commit: 8c8abf8
  validation:
    - `cd web && ~/.fnm/node-versions/v22.22.0/installation/bin/node ./node_modules/vitest/vitest.mjs run 'src/app/projects/[id]/project-detail-client-page.test.tsx'`
    - `cd web && ~/.fnm/node-versions/v22.22.0/installation/bin/node ./node_modules/vitest/vitest.mjs run src/components/change-diff.test.tsx src/app/audit/page.test.tsx`
  note: Split runtime-only continuity notes out of the main actionable review queue into a separate dashboard section so durable/applyable items remain in the primary operator flow while continuity carryover stays visible and dismissible.
  residual_risks:
    - This refinement is currently project-dashboard scoped; if continuity notes are surfaced elsewhere later, those views should preserve the same distinction between actionable approvals and runtime-only carryover.
- timestamp: 2026-04-25T21:48:48+0800
  slice: Review follow-up continuity-note detail selection fix
  outcome: done
  commit: 54ec578
  validation:
    - `cd web && ~/.fnm/node-versions/v22.22.0/installation/bin/node ./node_modules/vitest/vitest.mjs run 'src/app/projects/[id]/project-detail-client-page.test.tsx'`
  note: Split the continuity-note table column wiring from the actionable review queue so desktop Review item clicks now select the correct runtime note, update the detail panel below, and reflect the active button state consistently.
  residual_risks:
    - This regression test exercises the desktop table path directly; if continuity notes later gain additional surfaces outside the project detail page, they should keep their own selected-item state instead of reusing the actionable queue state.
