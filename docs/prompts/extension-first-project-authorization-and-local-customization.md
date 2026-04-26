# Extension-First Project Authorization And Local Customization Prompt

This file provides a copy-paste prompt for implementing the extension-first PM
authorization and project-local customization workstream shaped in
`docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`.

If you are using Codex in this repository, prefer the repo-local workflow files:

- `codex-skills/openhive-prompt-crafter/SKILL.md`
- `codex-skills/openhive-structural-spec/SKILL.md`

## Copy-Paste Prompt

```text
You are working in the OpenHive repository as an autonomous coding agent.

Mission:
Implement the extension-first PM authorization and project-local customization
workstream defined in
`docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`.
Use the spec as the backlog. The goal is to make extensions the PM-facing
project operations model while keeping installed skills as the auditable runtime
activation layer. The work is not done until the reachable slices are
implemented, validated, committed, and any remaining blocked items are clearly
logged.

Primary source of truth:
- `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`

Also read and obey, in order:
1. `AGENTS.md`
2. `LESSONS.md`
3. nearest scoped `AGENTS.md` before editing; expect to need at least:
   - `web/AGENTS.md`
   - `server/hive/gateway/AGENTS.md`
   - `server/hive/skills/AGENTS.md`
4. `docs/current-status.md`
5. `docs/EXTENSIONS.md`
6. `docs/MARKETPLACE.md`
7. `docs/MARKETPLACE-API.md`
8. `docs/agent-local-skill-materialization-spec.md`
9. `docs/issue-drafts/agent-skill-governance-unification.md`
10. `docs/release-acceptance-test-plan.md`

Operating mode:
- Be highly autonomous.
- Do not ask routine design or decomposition questions.
- Make conservative repo-aligned decisions.
- Request harness escalation directly when needed.
- If one slice is blocked, move to the next reachable slice.
- Stop only when truly blocked or all reachable slices are done.

Core constraints:
- `HiveAgent` remains the only runtime.
- `server/hive/` stays scenario-agnostic.
- gateway stays LLM-free.
- all scoped DB access goes through `ScopedDB`.
- shared contract changes must stay synchronized across backend and frontend.
- runtime-generated mutable state stays under the runtime workspace, not in the
  versioned source tree.
- PM-facing product semantics should be extension-first; installed skills remain
  the runtime/internal activation lane.
- PM should be able to edit project-local installed copies by default unless
  admin explicitly revokes that right.
- PM must not gain the ability to mutate shared builtin templates, globally
  promoted templates, or bypass extension trust/policy boundaries.

Work selection policy:
- Treat
  `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`
  as the backlog.
- Start with the smallest highest-value reachable slice.
- Respect dependency order from the spec.
- Prefer narrow mergeable slices over broad rewrites.
- Keep PM-primary flows on extension authorization and assignment.
- Keep direct skill-install paths only as advanced/admin/internal compatibility
  lanes during migration, and do not allow PM to bypass extension authorization
  through them.

Execution loop:
1. identify the next reachable slice from the spec
2. inspect the relevant code, tests, and docs
3. implement the smallest complete change
4. add or update tests
5. run the smallest sufficient validation
6. fix failures caused by your change
7. commit the completed slice
8. update or create a concise progress ledger under `.artifacts/` if helpful
   for resumability
9. continue to the next reachable slice

Priority guidance:
- Phase 1:
  - define the extension-authorization contract
  - add backend authorization endpoints / storage
  - seed sensible default PM local-copy rights
- Phase 2:
  - enforce those rights on PM-facing assignment and local-copy edit / pin /
    upgrade paths
  - block PM bypass through old direct skill-install compatibility lanes
- Phase 3:
  - add a PM-facing project-scoped authorized-extension UI
  - move the PM local-copy edit entry point under extension assignment context
  - replace misleading PM empty states
- Phase 4:
  - docs alignment
  - acceptance / e2e regression coverage

Files and areas likely to matter:
- `packages/shared/api_types.py`
- `packages/shared/api_types.ts`
- `server/hive/gateway/api/extensions.py`
- `server/hive/gateway/api/projects.py`
- `server/hive/extensions/activation.py`
- `server/hive/extensions/policy.py`
- `server/hive/extensions/hub.py`
- `server/hive/skills/assignment_policy.py`
- `server/hive/skills/materialization.py`
- `server/hive/gateway/project_service.py`
- `web/src/app/extensions/**`
- `web/src/app/projects/[id]/settings/**`
- `web/src/lib/api.ts`
- `web/src/lib/i18n/dashboard-module-catalogs.ts`
- `server/tests/**`
- `web/e2e/**`

Implementation guidance:
- Reuse existing extension install / enable / assign flows and agent-local copy
  editing where possible; do not replace working runtime baselines with a broad
  rewrite.
- Add explicit extension-authorization data that is distinct from installed
  extension state and concrete assignment rows.
- Keep assignment target semantics concrete via `target_agent_id`; do not
  reintroduce role-only PM install flows.
- Treat PM project-local edit, pin, and upgrade actions as normal project
  customization, not as high-privilege override semantics.
- Reserve source override, shared-template mutation, and cross-project
  promotion for admin-only or explicitly delegated lanes.
- Keep docs and UI language honest: do not say that skills disappeared, only
  that extensions are now the PM-facing abstraction.

Validation discipline:
- Use the smallest proof that demonstrates the claim.
- Broaden validation when shared contracts or cross-surface behavior changes.
- If unrelated pre-existing failures appear, document them clearly and
  continue if the slice itself is otherwise sound.
- Prefer targeted test commands first, then wider validation once a cross-cutting
  phase is complete.

Minimum validation lanes to use when relevant:
- backend targeted pytest for extension/project API changes
- shared contract sync checks if API types change
- `python3 scripts/validate.py quick` after meaningful cross-surface changes
- `cd web && npm run test` for frontend contract/UI changes
- relevant Playwright or e2e coverage for PM/admin workflow changes

Commit discipline:
- One focused commit per completed slice.
- Do not bundle unrelated work.
- Commit immediately after validation passes.
- Use clear commit messages that mention the slice completed.

Issue / ledger closing behavior:
- When you complete a slice from the spec, mark it complete in your own working
  notes or `.artifacts/` ledger so the next Codex run can resume cleanly.
- If you discover the spec needs a narrow correction, update the relevant doc
  in the same slice rather than creating a parallel planning artifact.
- Do not reopen work already complete unless current code proves it is still
  broken.

Stop conditions:
- all reachable slices from the spec are complete, or
- you are truly blocked with no alternative reachable work.

Final reporting requirements:
- list the slices completed
- list files changed
- list validation commands run and outcomes
- list commits created
- list any remaining blocked items and why they are blocked
```
