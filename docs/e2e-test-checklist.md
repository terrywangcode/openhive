# End-to-End Test Checklist

Manual verification checklist for the full OpenHive pipeline.
Run after any significant change or before a release.

**Prerequisites:** Server running, PostgreSQL up, Feishu bot configured, ngrok tunnel active.

---

## 1. Project Creation via Feishu

- [ ] Send `创建项目 Alpha 项目` to the Hive bot in a private chat
- [ ] Bot replies with confirmation and project_id
- [ ] Project appears in Dashboard at `http://localhost:3000/projects`
- [ ] Project status is `active`, keeper_status is `active`

## 2. Keeper Conversation

- [ ] Send `你好` to the Keeper (the bot in your private chat, after project creation)
- [ ] Keeper responds with a greeting referencing the project
- [ ] Send `给我一份项目摘要` — Keeper generates a summary (may be empty if no data)
- [ ] Memory is saved: `projects/<id>/MEMORY.md` exists and has content

## 3. Scout Creation & Group Routing

- [ ] In Keeper chat: `为群 [group_chat_id] 创建 Scout`
- [ ] Scout appears in Dashboard project detail (Scouts table)
- [ ] Send a message in the Feishu group — Scout processes it
- [ ] `scout_tasks` table has a record with `state=completed`

## 4. Feedback Pipeline

- [ ] Send a message in the group that should be captured as actionable feedback (e.g., 一个需要跟进的客户问题)
- [ ] `feedback_queue` table has a new row within ~30 seconds
- [ ] Keeper receives the feedback notification from Scout
- [ ] If a notification workflow is configured, a follow-up card is sent to the PM's private chat

## 5. Feishu Interactive Card

- [ ] The operational card shows summary counts, source group, and action buttons
- [ ] Click **"标记处理"** button → card updates and feedback is marked processed
- [ ] `feedback_queue` row has `processed=True`
- [ ] Scheduled operational report card is sent at the configured time
- [ ] Approval card shown when Keeper proposes a config change

## 6. Dashboard — Project Overview

- [ ] `http://localhost:3000/projects` loads in < 2s
- [ ] All projects visible with correct keeper_status indicators
- [ ] Clicking a project card navigates to project detail

## 7. Dashboard — Project Detail

- [ ] Agents section shows Keeper (active) and Scout(s)
- [ ] Signal Trend chart renders (may be empty for new projects)
- [ ] 7D / 30D range selector works
- [ ] Scouts table shows group name, type, status
- [ ] Recent Changes section shows last 10 changes

## 8. Dashboard — Audit Log (requires Issue #1)

- [ ] `http://localhost:3000/audit` loads
- [ ] Filter by change_type: config_update / skill_install
- [ ] Filter by date range works
- [ ] Clicking a change shows the diff inline
- [ ] Pagination works (if > 20 changes)

## 9. Dashboard — Admin Page

- [ ] `http://localhost:3000/admin` loads
- [ ] Add a new user via form — appears in table
- [ ] Generate invite code — appears in table with `active` status
- [ ] PM cannot access `/admin` (gets 403)

## 10. Session & Auth

- [ ] Visiting any protected page without session cookie redirects to 401
- [ ] Session token expires after 7 days (check `exp` in token payload)
- [ ] Logout clears session — subsequent requests return 401

## 11. Project-Local Skill Governance Smoke

- [ ] Create a draft skill through the project skill API or dashboard control
- [ ] Evaluate the draft and confirm `.evaluation.json` is written under
      `projects/<id>/skills/drafts/<skill_name>/`
- [ ] Run the skill security scan for the same draft and confirm the report
      resolves the project-local skill instead of a builtin skill with the same
      name
- [ ] Promote the draft and confirm the promoted copy exists under
      `projects/<id>/skills/promoted/<skill_name>/`
- [ ] Install the promoted skill into one Scout and confirm the Scout config
      stores pinned `name`, `version`, and `source`
- [ ] Attempt `run_skill` before installation on another Scout and confirm the
      request is rejected
- [ ] Execute the promoted skill after installation and confirm the Scout uses
      the installed assignment successfully
- [ ] Confirm the installed assignment reports `template_name`, `local_path`,
      and local state metadata in the project detail payload
- [ ] Edit the installed local copy through the dashboard and confirm the save
      succeeds without mutating the shared promoted template
- [ ] Confirm the edited local copy reports `local_state=dirty`
- [ ] Repeat the install with the same runtime name and confirm the dashboard
      shows the overwrite/rename conflict decision instead of silently
      replacing the local copy
- [ ] Seed one legacy installed assignment without `local_path` metadata,
      reopen the project detail or runtime path, and confirm the system
      materializes a deterministic agent-local copy and persists
      `local_path` / `materialized_fingerprint` when the template is still
      available

## 12. Curated Starter Extensions — Document Reader Loop

- [ ] Open the Extension Hub and confirm these built-in entries are visible:
      `skill_pack.document.reader`, `bundle.document.assistant`, and
      `blueprint.document.assistant`
- [ ] Install and enable `bundle.document.assistant` or
      `skill_pack.document.reader`
- [ ] Assign the enabled starter extension to a project and confirm the target
      Keeper shows installed `document-reader-pdf`,
      `document-reader-docx`, and `document-reader-xlsx` skills
- [ ] Assign the enabled starter extension to a specific Scout and confirm the
      selected Scout shows the same installed document-reader skills
- [ ] Ask Keeper or Scout to read a local PDF, DOCX, or XLSX file and confirm
      the response comes back through the normal skill-backed path
- [ ] Disable the starter extension and confirm the derived document-reader
      skills disappear from the target config and the same skill call is denied
- [ ] Remove the starter extension and confirm the runtime capability stays
      revoked

---

## Automated API Smoke Tests

Run the API-level integration tests (no Feishu required):

```bash
# Start server first: make run
export TEST_ADMIN_TOKEN="<generate with encode_session_token>"
cd server && .venv/bin/python -m pytest tests/test_e2e/ -v --tb=short -m integration
```

Expected: all tests pass in < 5 seconds.
