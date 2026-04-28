# Subprocess Runtime Hardening Gap-Closure Ledger

## Reconcile Current Gap State

- status: `done`
- proof level: `source_only`
- files changed: `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run: none
- validation caveats: requested primary gap-closure spec/file-plan/checklist files were not present in this branch; the checklist was reconstructed from the execution prompt and the supporting implementation docs. Pre-existing untracked supporting docs remain unmodified.
- remaining follow-up: continue with source-tested phases using the reconstructed checklist and supporting implementation docs.

## Phase B - Skill Output Summary Integration

- status: `done`
- proof level: `tested`
- files changed: `server/hive/runtime/command_output.py`, `server/hive/skills/pipeline.py`, `server/tests/test_runtime/test_command_output.py`, `server/tests/test_skills/test_pipeline_extra.py`, `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run:
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_runtime/test_command_output.py tests/test_skills/test_pipeline.py tests/test_skills/test_pipeline_extra.py -v`
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check hive/runtime/command_output.py hive/skills/pipeline.py tests/test_runtime/test_command_output.py tests/test_skills/test_pipeline_extra.py`
- remaining follow-up: integrate the shared output summary contract into sandbox command status/log surfaces in Phase C.

## Phase C - Sandbox Command Preview And Log Contract

- status: `done`
- proof level: `tested`
- files changed: `server/hive/sandbox/local_command_service.py`, `server/hive/sandbox/api.py`, `server/tests/test_container/test_sandbox_command_api.py`, `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run:
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_container/test_sandbox_command_api.py tests/test_runtime/test_command_output.py -v`
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check hive/sandbox/local_command_service.py hive/sandbox/api.py tests/test_container/test_sandbox_command_api.py hive/runtime/command_output.py`
- remaining follow-up: Phase D should decide whether these existing sandbox command ids are sufficient for the governed process-session contract or need an agent-facing wrapper/list API.

## Phase D - Governed Process-Session Contract

- status: `done`
- proof level: `tested`
- files changed: `server/hive/sandbox/local_command_service.py`, `server/hive/sandbox/api.py`, `server/tests/test_container/test_sandbox_command_api.py`, `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run:
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_container/test_sandbox_command_api.py -v`
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check hive/sandbox/local_command_service.py hive/sandbox/api.py tests/test_container/test_sandbox_command_api.py`
- remaining follow-up: no arbitrary process creation API was added; this slice exposes list/poll/log/cancel over existing governed sandbox command ids only. Dev-task command ids and dashboard shared-contract exposure remain separate future design work if PM UI needs them.
