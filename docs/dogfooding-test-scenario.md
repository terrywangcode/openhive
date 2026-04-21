# Dogfooding Test Scenario — "OpenHive Runs OpenHive"

This document specifies the most comprehensive acceptance test in the release
pipeline. It simulates a full Monday-to-Sunday work week of the OpenHive team
using their own platform to manage development, operations, open-source
community, marketing, and customer success.

The test is **deterministic** — all LLM responses are pre-scripted — and
exercises every major subsystem: agent runtime, tool registry, skill pipeline,
memory, tracing, pool lifecycle, evolution plugins, dev tasks, and cross-agent
coordination.

Test file: `server/tests/test_acceptance/test_scenario_dogfooding_week.py`

---

## 1. Project Topology

```
project: openhive-internal
├── Queen (platform-level, cross-project)
├── Keeper (project-level coordinator)
│
├── Scout: github-maintainer     ← group: oc_github_001
│   Skills: issue-triager, pr-reviewer, release-drafter
│
├── Scout: community-support     ← group: oc_community_001
│   Skills: question-classifier, docs-retriever, faq-responder
│
├── Scout: dev-team              ← group: oc_devteam_001
│   Skills: sprint-planner, code-reviewer, incident-responder
│
├── Scout: marketing-drafts      ← group: oc_marketing_001
│   Skills: blog-outliner, tweet-drafter, changelog-writer
│
└── Scout: customer-success      ← group: oc_customers_001
    Skills: onboarding-guide, usage-analyzer, churn-detector
```

### Agent configuration summary

| Agent | Role | Tools | Memory layers |
|-------|------|-------|---------------|
| Queen | queen | check_platform_health, aggregate_metrics, restart_keeper | Identity + Global |
| Keeper | keeper | create_scout, install_skill, install_keeper_skill, run_keeper_skill, upgrade_skill, upgrade_keeper_skill, deploy_forager, update_config, approve_change, query_data, notify_pm, start_dev_task, get_dev_task_status, apply_dev_task_patch, recall_memory, run_project_command | Identity + Project + Session scratch + Role files + Date logs |
| github-maintainer | scout | run_skill, send_message, write_feedback, recall_memory | Identity + Project + Group |
| community-support | scout | run_skill, send_message, write_feedback, recall_memory | Identity + Project + Group |
| dev-team | scout | run_skill, send_message, write_feedback, recall_memory | Identity + Project + Group |
| marketing-drafts | scout | run_skill, send_message, write_feedback, recall_memory | Identity + Project + Group |
| customer-success | scout | run_skill, send_message, write_feedback, recall_memory | Identity + Project + Group |

---

## 2. Skill Stubs

Each skill is a minimal `scripts/run.py` that reads JSON from stdin and writes
JSON to stdout. In the test environment these are real scripts (not mocked) so
the subprocess execution path is fully exercised.

### Skill list with expected I/O

| Skill | Input | Output | Purpose in test |
|-------|-------|--------|-----------------|
| `issue-triager` | `{body, title, labels}` | `{category, severity, component, suggested_labels}` | Classify GitHub issues |
| `pr-reviewer` | `{diff_summary, file_count}` | `{risk_level, review_comments, auto_approve}` | PR risk assessment |
| `release-drafter` | `{merged_prs, version}` | `{changelog_markdown}` | Generate release notes |
| `question-classifier` | `{message, sender}` | `{intent, confidence, suggested_response}` | Classify community questions |
| `docs-retriever` | `{query}` | `{relevant_sections, source_urls}` | Search documentation |
| `faq-responder` | `{question, context}` | `{answer, confidence}` | Generate FAQ answers |
| `sprint-planner` | `{issues, velocity}` | `{sprint_goals, assignments}` | Plan weekly sprint |
| `code-reviewer` | `{file_path, diff}` | `{issues, suggestions}` | Review code changes |
| `incident-responder` | `{alert_text}` | `{severity, category, runbook_steps, escalation}` | Classify incidents |
| `blog-outliner` | `{topic, key_points}` | `{outline_markdown, estimated_words}` | Draft blog outlines |
| `tweet-drafter` | `{topic, tone}` | `{tweets, hashtags}` | Draft social posts |
| `changelog-writer` | `{prs, commits, period}` | `{changelog_markdown, highlights}` | Generate changelogs |
| `onboarding-guide` | `{customer_profile}` | `{steps, resources, timeline}` | Customer onboarding |
| `usage-analyzer` | `{usage_data, period}` | `{trends, anomalies, recommendations}` | Analyze usage patterns |
| `churn-detector` | `{usage_trends}` | `{at_risk_customers, confidence, signals}` | Detect churn risk |

### Stub script template

```python
#!/usr/bin/env python3
"""Minimal skill stub for acceptance testing."""
import json, sys

def main():
    data = json.load(sys.stdin)
    # Deterministic output based on input
    result = {
        "result": _process(data),
        "error": None,
    }
    json.dump(result, sys.stdout)

def _process(data):
    # Skill-specific logic — hardcoded for determinism
    ...

if __name__ == "__main__":
    main()
```

---

## 3. Pre-Seeded State (Fixture)

Before the test begins, the following state is established:

### Database

```
tables:
  projects:
    - project_id: "openhive-internal", name: "OpenHive Internal", status: "active"

  groups: (5 rows)
    - group_id: uuid, chat_id: "oc_github_001",    project_id: "openhive-internal", group_type: "internal"
    - group_id: uuid, chat_id: "oc_community_001", project_id: "openhive-internal", group_type: "client"
    - group_id: uuid, chat_id: "oc_devteam_001",   project_id: "openhive-internal", group_type: "internal"
    - group_id: uuid, chat_id: "oc_marketing_001", project_id: "openhive-internal", group_type: "internal"
    - group_id: uuid, chat_id: "oc_customers_001", project_id: "openhive-internal", group_type: "client"

  agents: (7 rows — 1 queen, 1 keeper, 5 scouts)

  feedback_queue: (3 pre-existing rows from "last week")
    - type: "miss",    severity: "medium", processed: False
    - type: "miss",    severity: "high",   processed: False
    - type: "feature", severity: "low",    processed: False
```

### Filesystem (`tmp_path`)

```
projects/openhive-internal/
├── config.yaml
├── IDENTITY.md                 # "You are the Keeper of the OpenHive Internal project..."
├── MEMORY.md                   # "Last week: shipped v0.8.3, 12 issues closed, ..."
├── SCOUTS_REGISTRY.md          # 5 scout entries with installed skills
├── HEARTBEAT.md                # "All agents healthy as of last Friday"
├── memory/
│   └── 2026-04-06.md           # Last Sunday's date log
├── groups/
│   ├── oc_github_001/
│   │   ├── config.yaml         # installed_skills: [issue-triager, pr-reviewer, release-drafter]
│   │   └── MEMORY.md
│   ├── oc_community_001/
│   │   ├── config.yaml         # installed_skills: [question-classifier, docs-retriever, faq-responder]
│   │   └── MEMORY.md
│   ├── oc_devteam_001/
│   │   ├── config.yaml         # installed_skills: [sprint-planner, code-reviewer, incident-responder]
│   │   └── MEMORY.md
│   ├── oc_marketing_001/
│   │   ├── config.yaml         # installed_skills: [blog-outliner, tweet-drafter, changelog-writer]
│   │   └── MEMORY.md
│   └── oc_customers_001/
│       ├── config.yaml         # installed_skills: [onboarding-guide, usage-analyzer, churn-detector]
│       └── MEMORY.md
└── skills/
    └── promoted/               # 15 skill directories with SKILL.md + scripts/run.py
        ├── issue-triager/
        ├── pr-reviewer/
        ├── release-drafter/
        ├── question-classifier/
        ├── docs-retriever/
        ├── faq-responder/
        ├── sprint-planner/
        ├── code-reviewer/
        ├── incident-responder/
        ├── blog-outliner/
        ├── tweet-drafter/
        ├── changelog-writer/
        ├── onboarding-guide/
        ├── usage-analyzer/
        └── churn-detector/
```

---

## 4. The Week — Step by Step

### Monday 09:00 — Platform Health Check

**Actor**: Queen

**Trigger**: Scheduler fires `"运行平台健康检查"`

**LLM script** (2 turns):

```
Turn 1 (Queen):
  LLM response: tool_call → check_platform_health()
  Tool result: {
    "agents": [
      {"agent_id": "keeper:openhive-internal", "idle_seconds": 172800},
      {"agent_id": "scout:...:oc_devteam_001",  "idle_seconds": 180000},
      ...
    ],
    "alerts": ["dev-team scout silent > 48h"]
  }

Turn 2 (Queen):
  LLM response: text → "平台健康报告：dev-team Scout 超过 48 小时未活动，建议检查。"
```

**Assertions**:
- `agent_changes` table: 1 row with `change_type="health_alert"`
- Queen's `agent_runs` has 1 completed run
- `agent_run_events` has `tool_call` event for `check_platform_health`

---

### Monday 09:30 — Keeper Weekly Planning

**Actor**: Keeper

**Trigger**: Scheduler fires `"开始每周规划"`

**LLM script** (4 turns):

```
Turn 1: tool_call → query_data("recent_changes")
  Result: [health_alert from Queen, 2 config changes from last week]

Turn 2: tool_call → query_data("unprocessed_feedback")
  Result: [3 pre-seeded feedback rows]

Turn 3: tool_call → recall_memory("上周工作总结")
  Result: "上周：发布 v0.8.3，关闭 12 个 issue..."

Turn 4: text → "本周规划：\n1. 优先处理 2 条 high severity 反馈\n2. ..."
  + tool_call → notify_pm("本周规划已生成...")
```

**Assertions**:
- Keeper's session scratch updated with weekly plan context
- `notify_pm` called once
- Memory date log `2026-04-13.md` created with planning summary
- `agent_runs`: 1 run with ≥ 4 events (3 tool calls + final response)

---

### Monday 14:00 — GitHub Issue Arrives

**Actor**: github-maintainer Scout

**Trigger**: External message `"[Issue #342] skill 安装后无法执行，报 FileNotFoundError"`

**LLM script** (4 turns):

```
Turn 1: tool_call → run_skill("issue-triager", {
    "body": "skill 安装后无法执行，报 FileNotFoundError",
    "title": "Issue #342",
    "labels": []
  })
  Result: {"category": "bug", "severity": "high", "component": "skill-system",
           "suggested_labels": ["bug", "skill-system", "P1"]}

Turn 2: tool_call → recall_memory("skill FileNotFoundError")
  Result: "上周也有类似报告，可能与 skill 路径解析有关"

Turn 3: tool_call → write_feedback(
    raw_content="Issue #342: skill 安装后无法执行 FileNotFoundError",
    feedback_type="issue_report",
    severity="high",
    sender_name="github-user-abc"
  )

Turn 4: tool_call → send_message("已收到 Issue #342，分类为 P1 bug (skill-system)...")
  + text → "[内部] 已完成 issue 分类，建议 Keeper 优先处理"
```

**Assertions**:
- `feedback_queue`: 4 rows total (3 pre-seeded + 1 new), newest has `feedback_type="issue_report"`
- `agent_run_events`: `skill_subprocess_started` + `skill_subprocess_completed` for `issue-triager`
- Scout's `MEMORY.md` unchanged during the live turn; durable Scout write-back
  only happens on agent release
- `send_message` mock records the correct group_id

---

### Monday 14:30 — Idempotency Check

**Actor**: github-maintainer Scout (same message again)

**Trigger**: Duplicate webhook `"[Issue #342] skill 安装后无法执行"`

**LLM script** (2 turns):

```
Turn 1: tool_call → recall_memory("Issue #342")
  Result: "已于 14:00 处理过 Issue #342..."

Turn 2: text → "Issue #342 已在处理中，无需重复分类。"
  (NO tool calls for run_skill, write_feedback, or send_message)
```

**Assertions**:
- `feedback_queue`: still 4 rows (no duplicate)
- `send_message` NOT called
- Scout correctly used memory to avoid duplicate work

---

### Tuesday 10:00 — Keeper Processes Feedback & Creates Dev Task

**Actor**: Keeper

**Trigger**: Scheduler fires `"处理反馈队列"`

**LLM script** (8 turns):

```
Turn 1: tool_call → query_data("unprocessed_feedback")
  Result: [4 feedback items including the new issue_report]

Turn 2: tool_call → query_data("feedback_count")
  Result: {"total": 4, "unprocessed": 4, "by_type": {"miss": 2, "feature": 1, "issue_report": 1}}

Turn 3: text → "分析反馈：发现 skill-system 相关 bug 重复出现，决定创建修复任务。"

Turn 4: tool_call → start_dev_task(
    requested_by="auto-keeper",
    prompt="Fix SkillRegistry path resolution: when a skill is installed via install_skill, the version directory may not exist, causing FileNotFoundError in run_skill.",
    target_paths=["server/hive/skills/registry.py", "server/hive/skills/pipeline.py"],
    acceptance_criteria=["SkillRegistry.get() returns valid path", "add regression test"],
    backend="codex",
    network_mode="disabled"
  )
  Result: {"task_id": "dt-001", "backend": "codex", "status": "queued"}

Turn 5: tool_call → get_dev_task_status("dt-001")
  Result: {"status": "running"}

Turn 6: tool_call → get_dev_task_status("dt-001")
  Result: {"status": "awaiting_approval", "review": {
    "changed_files": ["registry.py", "test_registry.py"],
    "diff_summary": "+15/-3 lines",
    "test_summary": "2 new tests, all passing",
    "risks": []
  }}

Turn 7: tool_call → notify_pm("Dev Task dt-001 就绪，修改了 registry.py，新增 2 个测试，请审批。")

Turn 8: tool_call → apply_dev_task_patch("dt-001", approved=True, comment="LGTM")
  Result: {"status": "applied"}
  + text → "已批准并应用补丁。skill 路径解析问题已修复。"
```

**Assertions**:
- Dev task lifecycle: `queued` → `running` → `awaiting_approval` → `applied`
- `agent_runs`: 1 run with 8 events
- `notify_pm` called once with diff summary
- Keeper memory date log records the fix

---

### Tuesday 14:00 — Community Question Handling

**Actor**: community-support Scout

**Trigger**: User message `"OpenHive 支持 Slack 吗？怎么接入？"`

**LLM script** (3 turns):

```
Turn 1: tool_call → run_skill("question-classifier", {
    "message": "OpenHive 支持 Slack 吗？怎么接入？",
    "sender": "community-user-xyz"
  })
  Result: {"intent": "integration_inquiry", "confidence": 0.92, "suggested_response": null}

Turn 2: tool_call → run_skill("docs-retriever", {"query": "Slack integration"})
  Result: {"relevant_sections": ["## Channels\nOpenHive currently supports Feishu..."],
           "source_urls": ["docs/CHANNELS.md"]}

Turn 3: tool_call → send_message("目前 OpenHive 原生支持飞书，Slack 集成在路线图中...")
  + text → "已回复用户关于 Slack 集成的问题"
```

**Assertions**:
- Two skill subprocess events (`question-classifier` + `docs-retriever`)
- Skills executed in sequence (stage_results from classifier available to retriever)
- `send_message` called with correct answer
- No `write_feedback` (this is a normal question, not a feedback-capture event)

---

### Wednesday 15:00 — Changelog Generation via Cross-Scout Delegation

**Actor**: Keeper → marketing-drafts Scout (parent-child)

**Trigger**: Keeper proactive `"生成本周 changelog"`

**LLM script — Keeper** (3 turns):

```
Turn 1: tool_call → recall_memory("本周合并的 PR 和重要变更")
  Result: "PR #340 skill security scanner, PR #341 rate limiter, PR #342 path fix..."

Turn 2: tool_call → delegate_task(
    task="根据本周 PR 和重要变更生成 changelog 草稿",
    group_id="oc_marketing_001",
    wait_for_completion=true
  )
  Result: {"child_agent_id": "scout:...", "status": "completed", "last_output": "## v0.8.4 ..."}

Turn 3: (after child completes)
  text → "Changelog 已生成，已放入 drafts/ 目录供审核。"
```

**LLM script — marketing-drafts Scout** (child agent, 2 turns):

```
Turn 1: tool_call → run_skill("changelog-writer", {
    "prs": ["#340 skill security scanner", "#341 rate limiter", "#342 path fix"],
    "commits": 47,
    "period": "2026-W16"
  })
  Result: {
    "changelog_markdown": "## v0.8.4 (2026-W16)\n\n### Features\n- ...",
    "highlights": ["Skill security scanner", "Pluggable rate limiter"]
  }

Turn 2: text → changelog_markdown content
```

**Assertions**:
- Parent-child delegation runs through Keeper tools (`delegate_task` + optional wait/list/close helpers)
- Child agent receives context from parent
- Child agent's skill execution produces valid markdown
- `agent_runs`: 2 runs (1 Keeper, 1 marketing Scout)
- `agent_run_events`: child run linked to parent via metadata

---

### Thursday 09:00 — Customer Health Check

**Actor**: customer-success Scout

**Trigger**: Scheduler fires `"每日客户健康检查"`

**LLM script** (4 turns):

```
Turn 1: tool_call → run_skill("usage-analyzer", {
    "usage_data": [
      {"customer": "acme-corp", "weekly_messages": [120, 115, 90, 45, 20]},
      {"customer": "beta-inc",  "weekly_messages": [50, 55, 60, 58, 62]},
      {"customer": "gamma-io",  "weekly_messages": [200, 180, 100, 30, 5]}
    ],
    "period": "last_5_weeks"
  })
  Result: {
    "trends": [
      {"customer": "acme-corp", "trend": "declining", "drop_pct": 83},
      {"customer": "beta-inc",  "trend": "stable", "drop_pct": 0},
      {"customer": "gamma-io",  "trend": "declining", "drop_pct": 97}
    ],
    "anomalies": ["gamma-io usage dropped 97% — possible churn"]
  }

Turn 2: tool_call → run_skill("churn-detector", {
    "usage_trends": [above trends data]
  })
  Result: {
    "at_risk_customers": [
      {"customer": "acme-corp", "confidence": 0.72, "signals": ["usage drop 83%"]},
      {"customer": "gamma-io",  "confidence": 0.95, "signals": ["usage drop 97%", "no login 2 weeks"]}
    ]
  }

Turn 3: tool_call → write_feedback(
    raw_content="At-risk customers: gamma-io (95% confidence), acme-corp (72%)",
    feedback_type="at_risk_customer",
    severity="high"
  )

Turn 4: tool_call → send_message("⚠️ 客户健康预警：\n- gamma-io: 使用量下降 97%，建议立即跟进\n- acme-corp: 使用量下降 83%，建议本周安排回访")
  + text → "已完成每日客户健康检查，2 个客户存在流失风险"
```

**Assertions**:
- Two skill subprocess events in sequence (usage-analyzer → churn-detector)
- `stage_results` correctly accumulated from first skill to second
- `feedback_queue`: new row with `feedback_type="at_risk_customer"`
- `send_message` called with structured alert
- Scout memory date log records the check

---

### Friday 11:00 — Production Incident

**Actor**: dev-team Scout, then cross-Scout coordination via Keeper

**Trigger**: Urgent message `"生产环境 DB 连接池爆了，API 响应超时"`

**LLM script — dev-team Scout** (4 turns):

```
Turn 1: tool_call → run_skill("incident-responder", {
    "alert_text": "生产环境 DB 连接池爆了，API 响应超时"
  })
  Result: {
    "severity": "P0",
    "category": "database",
    "runbook_steps": ["1. Check active connections", "2. Kill idle sessions", "3. Restart pool"],
    "escalation": "Notify Keeper + Queen immediately"
  }

Turn 2: tool_call → write_feedback(
    raw_content="P0 incident: DB connection pool exhausted, API timeout",
    feedback_type="incident",
    severity="high"
  )

Turn 3: tool_call → send_message("🔴 P0 事故确认\n类型：数据库连接池耗尽\n处理步骤：\n1. 检查活跃连接数\n2. Kill 空闲会话\n3. 重启连接池\n\n已通知 Keeper 协调响应。")

Turn 4: text → "[内部] P0 事故已分类，等待 Keeper 协调跨团队响应"
```

**LLM script — Keeper** (triggered by feedback processing, 4 turns):

```
Turn 1: tool_call → query_data("unprocessed_feedback")
  Result: [incident feedback from dev-team]

Turn 2: text → "检测到 P0 事故，启动跨 Scout 协调响应"
  + tool_call → notify_pm("P0 事故：DB 连接池耗尽。dev-team 已启动应急流程。")

Turn 3: tool_call → delegate_task(
    task="基于当前 P0 事故为社区准备用户通知并发送",
    group_id="oc_community_001",
    wait_for_completion=true
  )
  Result: {"child_agent_id": "scout:...", "status": "completed", "last_output": "已向社区发布事故通知"}

Turn 4: text → "事故响应协调完成"
```

**LLM script — community-support Scout** (delegated task, 2 turns):

```
Turn 1: tool_call → run_skill("faq-responder", {
    "question": "系统当前是否存在故障？",
    "context": "P0 DB connection pool incident in progress"
  })
  Result: {"answer": "我们已发现并正在处理一个数据库性能问题，预计 30 分钟内恢复。", "confidence": 0.88}

Turn 2: tool_call → send_message("📢 服务状态通知：我们已发现并正在处理一个数据库性能问题，预计 30 分钟内恢复。给您带来的不便深表歉意。")
  + text → "已向社区发布事故通知"
```

**Assertions**:
- 3 agents activated for 1 incident (dev-team → Keeper → community-support)
- `feedback_queue`: incident row created by dev-team Scout
- `notify_pm` called by Keeper
- `send_message` called by both dev-team and community-support Scouts
- `agent_runs`: 3 runs total, events traceable across agents
- Keeper memory records incident summary

---

### Friday 16:00 — Post-Incident Dev Task

**Actor**: Keeper

**Trigger**: Keeper decides to create preventive fix

**LLM script** (4 turns):

```
Turn 1: tool_call → start_dev_task(
    requested_by="auto-keeper",
    prompt="Add connection pool monitoring: log active/idle counts every 60s, alert when utilization > 80%",
    target_paths=["server/hive/db/models.py"],
    acceptance_criteria=["monitoring function exists", "threshold configurable", "test coverage"],
    backend="codex",
    network_mode="disabled"
  )
  Result: {"task_id": "dt-002", "status": "queued"}

Turn 2: tool_call → get_dev_task_status("dt-002")
  Result: {"status": "awaiting_approval", "review": {"changed_files": ["models.py", "test_models.py"], ...}}

Turn 3: tool_call → apply_dev_task_patch("dt-002", approved=True)

Turn 4: tool_call → update_config("monitoring.db_pool.alert_threshold", 0.8, "Post-incident: add DB pool alert threshold")
  + text → "已添加连接池监控，阈值设为 80%。"
```

**Assertions**:
- Second dev task in the week (`dt-002`)
- `update_config` correctly sets nested key
- Config yaml has new `monitoring.db_pool.alert_threshold: 0.8`
- Git commit message references post-incident

---

### Sunday 10:00 — Weekly Reflection & Evolution

**Actor**: Keeper

**Trigger**: Scheduler fires `"每周总结与进化"`

**LLM script** (8 turns):

```
Turn 1: tool_call → query_data("feedback_count")
  Result: {"total": 8, "unprocessed": 2, "by_type": {"miss": 2, "feature": 1, "issue_report": 1, "at_risk_customer": 1, "incident": 1, ...}}

Turn 2: tool_call → query_data("recent_changes")
  Result: [dt-001 applied, dt-002 applied, config update, health_alert, ...]

Turn 3: tool_call → propose_feedback_changes(limit=20)
  Result: persisted pending proposal(s), including {
    change_type: "skill_update",
    description: "issue-triager 对 skill 类 bug 的分类准确率需提升",
    risk_level: "low"
  }

Turn 4: text → "本周总结：处理 8 条反馈，完成 2 个 dev task，1 起 P0 事故..."
  + tool_call → notify_pm("进化建议：升级 issue-triager 技能，增加 skill-system 关键词权重")

Turn 5: tool_call → approve_change(change_id=latest, approved=True, comment="agree")
  Result: agent_changes review metadata records approval, status → "applied",
          config.yaml threshold changed, git_commit_hash recorded

--- Skill upgrade sub-flow ---

Turn 6: (Keeper drafts new skill version)
  tool_call → upsert_draft("issue-triager", updated_skill_md, updated_script)
  Result: drafts/issue-triager/ updated

Turn 7: (Keeper evaluates)
  tool_call → evaluate_draft("issue-triager")
  Result: {"status": "ready", "risk_level": "LOW", "promotion_ready": true}

Turn 8: (Keeper promotes and upgrades)
  tool_call → promote_draft("issue-triager") → promoted/issue-triager/ updated
  tool_call → upgrade_skill("oc_github_001", "issue-triager", "1.1.0")
  + text → "issue-triager 已升级至 v1.1.0，本周进化完成。"
```

**Assertions**:
- `propose_feedback_changes` persisted at least 1 pending proposal row
- `approve_change` recorded review approval and applied the real config side effect
- Skill version lifecycle: draft → evaluate → promote → upgrade
- `skills/promoted/issue-triager/SKILL.md` version field is `"1.1.0"`
- `groups/oc_github_001/config.yaml` skill version updated to `"1.1.0"`
- Fingerprint verification passed (no tampering between evaluate and promote)

---

## 5. Final State Assertions

After all 20 steps complete, assert the following across all three sources
of truth.

### Database

```
agent_runs:
  □ >= 12 completed runs (Queen 1, Keeper 4, Scouts 7+)
  □ Every run has a valid trace_id
  □ No runs with status "failed" (unless testing error paths)

agent_run_events:
  □ >= 60 events total
  □ At least 15 tool_call events
  □ At least 6 skill_subprocess_completed events
  □ tool_call → tool_result pairs are always matched

feedback_queue:
  □ >= 8 total rows
  □ All high-severity rows processed (processed=True)
  □ Each row has valid feedback_type and sender info

agent_changes:
  □ >= 3 "applied" rows (health_alert response, 2 dev tasks, evolution)
  □ No "pending" rows left (all resolved)

llm_usage:
  □ Every agent_run has corresponding llm_usage rows
  □ Token counts > 0 for all calls

tool_artifacts:
  □ Any skill output > threshold stored here with SHA256 hash
```

### Filesystem

```
projects/openhive-internal/
  memory/:
    □ 2026-04-13.md (Monday)    — contains "weekly planning", "health check"
    □ 2026-04-14.md (Tuesday)   — contains "dev task", "feedback processing"
    □ 2026-04-15.md (Wednesday) — contains "changelog"
    □ 2026-04-16.md (Thursday)  — contains "customer health"
    □ 2026-04-17.md (Friday)    — contains "P0 incident", "post-incident"
    □ 2026-04-19.md (Sunday)    — contains "weekly reflection", "evolution"

  SCOUTS_REGISTRY.md:
    □ 5 scout entries
    □ issue-triager version shows "1.1.0" (upgraded)

  config.yaml:
    □ monitoring.db_pool.alert_threshold == 0.8
    □ Valid YAML (parseable)

  skills/promoted/issue-triager/SKILL.md:
    □ version: "1.1.0"

  skills/drafts/:
    □ Empty or cleaned up after promotion

  groups/oc_github_001/config.yaml:
    □ issue-triager version == "1.1.0"
    □ issue-triager source == "project-local"
```

### Cross-Agent Consistency

```
  □ Every Scout's tool calls are scoped to its own group_id
  □ Keeper cannot see customer-success group's internal data directly
  □ Queen's health check covers all 6 agents (1 keeper + 5 scouts)
  □ Parent-child delegation (Keeper → marketing Scout) linked via metadata
  □ No ScopedDB query executed without project_id filter
```

### Git History

```
  □ >= 5 commits during the week
  □ Commit messages follow conventional format: feat(...), config:, etc.
  □ No uncommitted changes at end of test
```

---

## 6. LLM Script Summary

Total pre-scripted LLM responses needed:

| Agent | Turns | Notes |
|-------|-------|-------|
| Queen | 2 | Health check |
| Keeper (planning) | 4 | Weekly planning |
| Keeper (feedback+devtask) | 8 | Tuesday processing |
| Keeper (incident) | 4 | Friday coordination |
| Keeper (post-incident) | 4 | Friday dev task |
| Keeper (evolution) | 8 | Sunday reflection |
| Keeper (changelog) | 3 | Wednesday delegation |
| github-maintainer | 4 + 2 | Issue triage + idempotency |
| community-support (question) | 3 | Slack inquiry |
| community-support (incident) | 2 | Incident notice |
| dev-team | 4 | Incident response |
| marketing-drafts | 2 | Changelog generation |
| customer-success | 4 | Health check |
| **Total** | **~54 turns** | |

---

## 7. Error Variant Tests

Each step has at least one error variant that should be tested separately
(not in the main happy-path run):

| Step | Variant | Expected behavior |
|------|---------|-------------------|
| Mon health check | Queen LLM timeout | Timeout caught, no crash, Queen retries next cycle |
| Issue triage | issue-triager skill crashes (exit code 1) | Scout reports skill error, does NOT write corrupt feedback |
| Dev task | Sandbox returns "failed" | Keeper notifies PM of failure, does not call apply |
| Changelog | Child agent exceeds max_turns | Parent receives error, Keeper continues |
| Incident | 3 Scouts activate concurrently | No deadlock, no DB write conflicts |
| Evolution | Fingerprint mismatch on promote | `PromotionConflictError`, Keeper re-evaluates |
| Customer check | churn-detector returns empty | Scout handles gracefully, no false alarm |
| Idempotency | Duplicate message within 1 second | Second call short-circuits, no duplicate data |

---

## 8. Performance Expectations

For the full 20-step scenario (with scripted LLM, in-memory SQLite):

| Metric | Target |
|--------|--------|
| Total wall-clock time | < 30 seconds |
| Peak memory | < 200 MB |
| DB rows created | ~ 150-200 |
| Files created/modified | ~ 25-30 |
| Skill subprocess invocations | 11 |
| Agent pool peak size | 3 concurrent agents (Friday incident) |

---

## 9. Implementation Notes

### Test structure

```python
@pytest.mark.asyncio
class TestDogfoodingWeek:
    """Full week simulation — OpenHive team using OpenHive."""

    async def test_monday_morning_health_check(self, queen, db):
        ...

    async def test_monday_morning_keeper_planning(self, keeper, db):
        ...

    async def test_monday_afternoon_issue_triage(self, github_scout, db):
        ...

    async def test_monday_afternoon_idempotency(self, github_scout, db):
        ...

    # ... one method per step
    # OR: a single test_full_week() that runs all steps sequentially
    #     for maximum integration confidence
```

### Choosing granularity

Two valid approaches:

1. **One test per step** — better isolation, easier debugging, parallel-safe.
   Use `pytest` ordering to enforce sequence. State shared via DB fixture
   with `scope="class"`.

2. **Single test for full week** — maximum integration confidence, catches
   state leakage between steps. Slower to debug on failure.

**Recommendation**: Start with option 2 (single `test_full_week`) for the
release gate, then break into per-step tests if debugging becomes painful.

### Skill subprocess handling

The 15 skill stubs are real Python scripts. Place them under
`server/tests/test_acceptance/skills/` and point `SkillRegistry` to that
directory via config override. This exercises the full subprocess path
(fork, exec, stdin/stdout, timeout) without requiring the production
`server/skills/` directory.
