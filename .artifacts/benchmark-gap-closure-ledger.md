# Benchmark Gap Closure Ledger

## OH-BGAP-01
- status: closed
- proof level: live_proven
- summary: Released Keeper web-session agents after every dashboard turn, added live benchmark idle-state proof capture to the harness, and verified repeated GAIA, Keeper, and artifact-workflow runs against one isolated backend workspace.
- commands run:
  - `cd server && .venv/bin/python -m pytest tests/test_gateway/test_api_sessions.py -q`
  - `cd server && .venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
  - `cd server && .venv/bin/python -m ruff check hive/gateway/api/projects.py tests/test_gateway/test_api_sessions.py tests/test_runtime/test_eval_harness.py ../scripts/evals/run_live_benchmark.py`
  - `cd server && HIVE_WORKSPACE=../.artifacts/runtime-bgap01 .venv/bin/python -m uvicorn hive.main:app --port 8081`
  - `python3 - <<'PY' ... create disposable project on http://127.0.0.1:8081 ... PY`
  - `cd server && .venv/bin/python ../scripts/evals/run_live_benchmark.py --benchmark gaia --source evals/samples/benchmark-sources/gaia-smoke.jsonl --project-id bgap01_clean_live_proof --api-base-url http://127.0.0.1:8081 --label bgap01-gaia-clean-a --meta workstream=bgap01`
  - `cd server && .venv/bin/python ../scripts/evals/run_live_benchmark.py --benchmark keeper-web --source evals/samples/benchmark-sources/keeper-web-smoke.jsonl --project-id bgap01_clean_live_proof --api-base-url http://127.0.0.1:8081 --label bgap01-keeper-clean-a --meta workstream=bgap01`
  - `cd server && .venv/bin/python ../scripts/evals/run_live_benchmark.py --benchmark terminal-bench --source evals/samples/benchmark-sources/terminal-bench-artifact-workflows.json --profile evals/profiles/terminal-bench.artifact-workflow.template.json --project-id bgap01_clean_live_proof --api-base-url http://127.0.0.1:8081 --label bgap01-artifact-clean-a --meta workstream=bgap01`
- artifact paths:
  - `.artifacts/evals/gaia-gaia-smoke/20260424T031357.958699+0000-gaia-gaia-smoke-bgap01-gaia-clean-a`
  - `.artifacts/evals/gaia-gaia-smoke/20260424T031357.958699+0000-gaia-gaia-smoke-bgap01-gaia-clean-a/platform-health.json`
  - `.artifacts/evals/keeper-web-keeper-web-smoke/20260424T031953.213307+0000-keeper-web-keeper-web-smoke-bgap01-keeper-clean-a`
  - `.artifacts/evals/keeper-web-keeper-web-smoke/20260424T031953.213307+0000-keeper-web-keeper-web-smoke-bgap01-keeper-clean-a/platform-health.json`
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T032220.795295+0000-terminal-bench-terminal-bench-artifact-workflows-bgap01-artifact-clean-a`
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T032220.795295+0000-terminal-bench-terminal-bench-artifact-workflows-bgap01-artifact-clean-a/platform-health.json`
- next reachable slice: `OH-BGAP-02`

## OH-BGAP-02
- status: closed
- proof level: source_only
- summary: Added a repo-local browser execution model note that distinguishes the shipped local HTML reader from a future governed browser runtime and defines a sandbox-backed session-oriented tool MVP.
- commands run:
  - `rg -n "html|search|pptx|browser|playwright|web search|workspace search|presentation|slides|powerpoint" server/skills server/hive scripts/evals docs -g '*.py' -g '*.md' -g '*.yaml' -g '*.yml'`
  - `find server/skills -maxdepth 3 -type f | sort`
  - `rg -n "browser-execution-model-spike|live-search-contract-spike|pptx-generation-path-decision" docs/issue-drafts/benchmark-surface-gap-closure.md docs/issue-drafts/benchmark-surface-gap-closure-implementation-draft.md docs/issue-drafts/benchmark-surface-gap-closure-tickets.md evals/samples/README.md`
- artifact paths:
  - `docs/issue-drafts/browser-execution-model-spike.md`
- next reachable slice: `OH-BGAP-04`

## OH-BGAP-04
- status: closed
- proof level: source_only
- summary: Added a repo-local live-search contract note that distinguishes seeded workspace search from live search and defines a provenance-rich adapter-backed tool contract.
- commands run:
  - `rg -n "html|search|pptx|browser|playwright|web search|workspace search|presentation|slides|powerpoint" server/skills server/hive scripts/evals docs -g '*.py' -g '*.md' -g '*.yaml' -g '*.yml'`
  - `rg -n "browser-execution-model-spike|live-search-contract-spike|pptx-generation-path-decision" docs/issue-drafts/benchmark-surface-gap-closure.md docs/issue-drafts/benchmark-surface-gap-closure-implementation-draft.md docs/issue-drafts/benchmark-surface-gap-closure-tickets.md evals/samples/README.md`
- artifact paths:
  - `docs/issue-drafts/live-search-contract-spike.md`
- next reachable slice: `OH-BGAP-06`

## OH-BGAP-06
- status: closed
- proof level: source_only
- summary: Added a repo-local PPTX generation decision note that keeps generation sandbox-backed and explicitly defers Scout and Keeper first-class PPTX generation claims.
- commands run:
  - `sed -n '1,260p' scripts/evals/judges/workspace_artifact.py`
  - `find evals/samples/workspace-seeds -maxdepth 3 -type f | sort`
  - `rg -n "pptxgenjs|pptx generation|generate.*pptx|write_pptx|presentation generation|slides" -g '*.py' -g '*.ts' -g '*.js' -g '*.md' .`
  - `for path in docs/issue-drafts/browser-execution-model-spike.md docs/issue-drafts/live-search-contract-spike.md docs/issue-drafts/pptx-generation-path-decision.md; do test -f "$path" || exit 1; done && echo ok`
- artifact paths:
  - `docs/issue-drafts/pptx-generation-path-decision.md`
- next reachable slice: `OH-BGAP-07`

## OH-BGAP-07
- status: closed
- proof level: live_proven
- summary: Added a deterministic sandbox-backed PPTX-generation benchmark case, taught the artifact judge to overlay declared target paths from the final sandbox workspace so untracked binary deliverables remain reviewable, and live-proved both the single PPTX slice and the full artifact-workflow pack on an isolated gateway+sandbox pair.
- commands run:
  - `cd server && .venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
  - `cd server && .venv/bin/python -m ruff check tests/test_runtime/test_eval_harness.py ../scripts/evals/judges/workspace_artifact.py`
  - `docker exec -i openhive-postgres-1 psql -U hive -d postgres -c "CREATE DATABASE hive_bgap07 TEMPLATE template0;"`
  - `DATABASE_URL=postgresql+asyncpg://hive:hive@localhost:5432/hive_bgap07 HIVE_WORKSPACE=../.artifacts/runtime-bgap07 .venv/bin/python -m uvicorn hive.container.sandbox_entrypoint:app --port 8092 --log-level info`
  - `DATABASE_URL=postgresql+asyncpg://hive:hive@localhost:5432/hive_bgap07 HIVE_WORKSPACE=../.artifacts/runtime-bgap07 HIVE_SANDBOX_URL=http://127.0.0.1:8092 .venv/bin/python -m uvicorn hive.main:app --port 8082 --log-level info`
  - `curl -sS http://127.0.0.1:8092/healthz`
  - `curl -sS http://127.0.0.1:8082/healthz`
  - `curl -sS -c .artifacts/logs/bgap07-cookie-8082.txt -H 'Content-Type: application/json' -d '{"username":"admin","password":"admin123"}' http://127.0.0.1:8082/api/auth/login`
  - `curl -sS -b .artifacts/logs/bgap07-cookie-8082.txt -H 'Content-Type: application/json' -d '{"project_name":"BGAP07 PPTX Proof Clean","keywords":["benchmark","pptx"]}' http://127.0.0.1:8082/api/projects`
  - `cd server && .venv/bin/python ../scripts/evals/run_live_benchmark.py --benchmark terminal-bench --source .artifacts/evals/benchmark-sources/terminal-bench-artifact-workflows-pptx-only.json --profile evals/profiles/terminal-bench.artifact-workflow.template.json --project-id bgap07_pptx_proof_clean --api-base-url http://127.0.0.1:8082 --label bgap07-artifact-pptx-only-isolated-pair --meta workstream=bgap07`
  - `cd server && .venv/bin/python ../scripts/evals/run_live_benchmark.py --benchmark terminal-bench --source evals/samples/benchmark-sources/terminal-bench-artifact-workflows.json --profile evals/profiles/terminal-bench.artifact-workflow.template.json --project-id bgap07_pptx_proof_clean --api-base-url http://127.0.0.1:8082 --label bgap07-artifact-pack-isolated-pair --meta workstream=bgap07`
- artifact paths:
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows-pptx-only/20260424T065113.032315+0000-terminal-bench-terminal-bench-artifact-workflows-pptx-only-bgap07-artifact-pptx-only-isolated-pair`
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows-pptx-only/20260424T065113.032315+0000-terminal-bench-terminal-bench-artifact-workflows-pptx-only-bgap07-artifact-pptx-only-isolated-pair/platform-health.json`
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair`
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair/platform-health.json`
- next reachable slice: `OH-BGAP-08`

## OH-BGAP-08
- status: closed
- proof level: live_proven
- summary: Consolidated the benchmark docs so the repo now names sandbox-backed PPTX generation as a shipped artifact-workflow surface with saved proof, while keeping browser, live-search, and Scout/Keeper PPTX-generation claims deferred.
- commands run:
  - `sed -n '70,120p' evals/samples/README.md`
  - `sed -n '1,40p' docs/issue-drafts/benchmark-surface-gap-closure.md`
  - `sed -n '250,340p' docs/issue-drafts/benchmark-surface-gap-closure-implementation-draft.md`
  - `sed -n '292,420p' docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`
- artifact paths:
  - `evals/samples/README.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-implementation-draft.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair`
- next reachable slice: `OH-BGAP-03 or OH-BGAP-05 remains blocked pending real runtime surfaces`

## OH-BGAP-03
- status: closed
- completed slices:
  - `slice1-browser-contract-and-capability-skeleton`
    - proof level: `tested`
    - commands:
      - `cd server && .venv/bin/python -m pytest tests/test_capabilities/test_bindings.py tests/test_capabilities/test_registry.py -q`
      - `cd server && uv run ruff check hive/browser hive/capabilities tests/test_capabilities`
    - artifact paths:
      - `server/hive/browser/types.py`
      - `server/hive/browser/errors.py`
      - `server/hive/browser/__init__.py`
      - `docs/CAPABILITIES.md`
  - `slice2-browser-service-and-tool-wiring`
    - proof level: `tested`
    - commands:
      - `cd server && .venv/bin/python -m pytest tests/test_browser/ tests/test_agent/test_tools/test_browser_tools.py tests/test_agent/test_config.py tests/test_agent/test_tools/test_tool_registry_audit.py -q`
      - `cd server && uv run ruff check hive/browser hive/agent/config.py hive/agent/tools/__init__.py hive/agent/tools/browser_tools.py hive/agent/tools/registry.py tests/test_browser tests/test_agent/test_tools/test_browser_tools.py tests/test_agent/test_config.py tests/test_agent/test_tools/test_tool_registry_audit.py`
    - artifact paths:
      - `server/hive/browser/service.py`
      - `server/hive/browser/playwright_backend.py`
      - `server/hive/browser/playwright_driver.mjs`
      - `server/hive/agent/tools/browser_tools.py`
  - `slice3-browser-fixture-and-benchmark-contract`
    - proof level: `tested`
    - commands:
      - `cd server && .venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
      - `cd server && uv run ruff check ../scripts/evals/materialize_browser_fixtures.py ../scripts/evals/serve_browser_fixtures.py tests/test_runtime/test_eval_harness.py`
    - artifact paths:
      - `evals/samples/browser-fixtures/app/index.html`
      - `evals/samples/browser-fixtures/app/review.html`
      - `evals/samples/browser-fixtures/app/app.js`
      - `scripts/evals/materialize_browser_fixtures.py`
      - `scripts/evals/serve_browser_fixtures.py`
      - `evals/samples/benchmark-sources/keeper-web-browser-tool-use.jsonl`
  - `slice4-browser-live-proof-plumbing-and-docs`
    - proof level: `live_proven`
    - commands:
      - `cd server && .venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q -k 'keeper_browser_benchmark_source or run_live_benchmark_starts_browser_fixture_server_for_browser_cases'`
      - `cd server && .venv/bin/python -m pytest tests/test_security/test_skill_call_validator.py -q`
      - `cd server && .venv/bin/python -m ruff check ../scripts/evals/run_live_benchmark.py tests/test_runtime/test_eval_harness.py tests/test_security/test_skill_call_validator.py`
      - `cd /Users/terrywong/Downloads/vibe_coding/openhive/server && HIVE_WORKSPACE=/Users/terrywong/Downloads/vibe_coding/openhive/.runtime nohup .venv/bin/python -m uvicorn hive.main:app --port 8084 --log-level warning </dev/null > /Users/terrywong/Downloads/vibe_coding/openhive/.artifacts/logs/bgap03-8084.log 2>&1 & echo $! > /Users/terrywong/Downloads/vibe_coding/openhive/.artifacts/logs/bgap03-8084.pid && sleep 3 && cat /Users/terrywong/Downloads/vibe_coding/openhive/.artifacts/logs/bgap03-8084.pid && printf '\n---LOG---\n' && sed -n '1,220p' /Users/terrywong/Downloads/vibe_coding/openhive/.artifacts/logs/bgap03-8084.log`
      - `curl -sS http://127.0.0.1:8084/healthz`
      - `curl -sS -c .artifacts/logs/bgap03-8084-cookie.txt -H 'Content-Type: application/json' -d '{"username":"admin","password":"admin123"}' http://127.0.0.1:8084/api/auth/login`
      - `curl -sS -b .artifacts/logs/bgap03-8084-cookie.txt -H 'Content-Type: application/json' -d '{"project_name":"BGAP03 Browser Proof Clean","keywords":["benchmark","browser","clean"]}' http://127.0.0.1:8084/api/projects`
      - `cd /Users/terrywong/Downloads/vibe_coding/openhive/server && .venv/bin/python ../scripts/evals/run_live_benchmark.py --benchmark keeper-web --source evals/samples/benchmark-sources/keeper-web-browser-tool-use.jsonl --profile evals/profiles/keeper-web.tool-contract.exact.template.json --pack-id keeper-web-browser-tool-use --project-id bgap03_browser_proof_clean --api-base-url http://127.0.0.1:8084 --label bgap03-browser-local-proof-clean --meta workstream=bgap03`
    - artifact paths:
      - `scripts/evals/run_live_benchmark.py`
      - `server/policy/skill_execution.yaml`
      - `server/tests/test_runtime/test_eval_harness.py`
      - `server/tests/test_security/test_skill_call_validator.py`
      - `evals/samples/benchmark-sources/keeper-web-browser-tool-use.jsonl`
      - `evals/samples/README.md`
      - `.artifacts/logs/bgap03-8084.log`
      - `.artifacts/logs/bgap03-8084.pid`
      - `.artifacts/evals/keeper-web-browser-tool-use/20260426T011518.190926+0000-keeper-web-browser-tool-use-bgap03-browser-local-proof-clean`
      - `.artifacts/evals/keeper-web-browser-tool-use/20260426T011518.190926+0000-keeper-web-browser-tool-use-bgap03-browser-local-proof-clean/platform-health.json`
      - `.artifacts/evals/external_cases/keeper-web/keeper-browser-tooluse-governed-review/output.json`
      - `.artifacts/evals/external_cases/keeper-web/keeper-browser-tooluse-governed-review/result.json`
- next reachable slice: `OH-BGAP-05 slice1 live-search contract and capability skeleton`

## OH-BGAP-05
- status: blocked
- proof level: source_only
- summary: Live search remains deferred because the repo still has no shipped typed live-search runtime/tool surface; only the design spike exists.
- commands run:
  - `sed -n '1,220p' docs/issue-drafts/live-search-contract-spike.md`
- artifact paths:
  - `docs/issue-drafts/live-search-contract-spike.md`
- next reachable slice: `none`

## OH-KPPTX-04-contract
- status: closed
- proof level: source_only
- summary: Added a repo-local benchmark contract for the future Keeper-invoked sandbox PPTX lane, defining the truthful proof boundary, required runner and judge semantics, and deterministic artifact validation without overclaiming an in-process PPTX tool.
- commands run:
  - `sed -n '1,260p' docs/issue-drafts/keeper-sandbox-pptx-generation.md`
  - `sed -n '1,260p' docs/issue-drafts/pptx-generation-path-decision.md`
  - `sed -n '1,260p' evals/samples/README.md`
  - `sed -n '1,260p' scripts/evals/judges/tool_contract.py`
  - `sed -n '1,260p' scripts/evals/judges/workspace_artifact.py`
  - `sed -n '1,260p' scripts/evals/runners/live_keeper_session.py`
- artifact paths:
  - `docs/issue-drafts/keeper-sandbox-pptx-benchmark-contract.md`
  - `docs/issue-drafts/keeper-sandbox-pptx-generation.md`
  - `evals/samples/README.md`
- next reachable slice: `OH-KPPTX-01`

## OH-KPPTX-05
- status: closed
- proof level: live_proven
- summary: Tightened the Keeper sandbox PPTX benchmark so it now fails closed on source mutation and runaway tool loops, then re-proved the case on a clean backend with bounded live tool noise and exact workspace semantics.
- commands run:
  - `cd server && .venv/bin/python -m pytest tests/test_agent/test_tools/test_dev_task_tools.py tests/test_agent/test_config.py tests/test_runtime/test_eval_harness.py -q`
  - `cd server && .venv/bin/python -m ruff check hive/agent/config.py hive/agent/tools/keeper_tools.py tests/test_agent/test_config.py tests/test_agent/test_tools/test_dev_task_tools.py tests/test_runtime/test_eval_harness.py ../scripts/evals/judges/tool_contract.py`
  - `env HIVE_WORKSPACE=../.artifacts/runtime-keeper-pptx-truth-fix .venv/bin/python -m uvicorn hive.main:app --port 8083 --log-level warning`
  - `curl -sS http://127.0.0.1:8083/healthz`
  - `python3 scripts/evals/run_live_benchmark.py --benchmark keeper-web --source .artifacts/keeper-sandbox-pptx-live/keeper-sandbox-pptx-live.jsonl --profile evals/profiles/keeper-web.tool-contract.template.json --pack-id keeper-sandbox-pptx-live --project-id keeper_sandbox_pptx_truth_fix_retry_4_1777121337 --api-base-url http://127.0.0.1:8083 --label keeper-sandbox-pptx-live-20260425-truth-fix-clean-rerun-4 --meta workstream=keeper_pptx`
  - `python3 scripts/evals/run_live_benchmark.py --benchmark keeper-web --source .artifacts/keeper-sandbox-pptx-live/keeper-sandbox-pptx-live.jsonl --profile evals/profiles/keeper-web.tool-contract.exact.template.json --pack-id keeper-sandbox-pptx-live-exact --project-id keeper_sandbox_pptx_exact_1777121928 --api-base-url http://127.0.0.1:8083 --label keeper-sandbox-pptx-live-20260425-exact-clean --meta workstream=keeper_pptx`
- artifact paths:
  - `.artifacts/keeper-sandbox-pptx-live/keeper-sandbox-pptx-live.jsonl`
  - `.artifacts/evals/keeper-sandbox-pptx-live/20260425T124910.595179+0000-keeper-sandbox-pptx-live-keeper-sandbox-pptx-live-20260425-truth-fix-clean-rerun-4`
  - `.artifacts/evals/keeper-sandbox-pptx-live/20260425T124910.595179+0000-keeper-sandbox-pptx-live-keeper-sandbox-pptx-live-20260425-truth-fix-clean-rerun-4/platform-health.json`
  - `.artifacts/evals/keeper-sandbox-pptx-live-exact/20260425T125901.578942+0000-keeper-sandbox-pptx-live-exact-keeper-sandbox-pptx-live-20260425-exact-clean`
  - `.artifacts/evals/keeper-sandbox-pptx-live-exact/20260425T125901.578942+0000-keeper-sandbox-pptx-live-exact-keeper-sandbox-pptx-live-20260425-exact-clean/platform-health.json`
  - `.artifacts/evals/external_cases/keeper-web/keeper-tooluse-sandbox-pptx-review/output.json`
  - `.artifacts/evals/external_cases/keeper-web/keeper-tooluse-sandbox-pptx-review/result.json`
- next reachable slice: `OH-BGAP-03 or OH-BGAP-05 remains blocked pending real runtime surfaces`
