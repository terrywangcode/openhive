import type {
  AgentRunDetail,
  AgentRunEventItem,
  AgentRunListItem,
  ChangeRecord,
  ConversationMessageItem,
  ConversationSessionDetail,
  ProjectSummary,
} from "@/types/api";
import type {
  SampleReviewDecision,
  SampleWorkspaceFixture,
  SampleWorkspaceId,
} from "@/lib/sample-workspace-types";

export const SAMPLE_WORKSPACE_ID: SampleWorkspaceId = "customer-signal-monitor";
export const SAMPLE_PROJECT_ID = "sample-customer-signal-monitor";
export const SAMPLE_TEMPLATE_KEY = "sample_customer_signal_monitor";
export const SAMPLE_REVIEW_PATH = `/projects/${SAMPLE_PROJECT_ID}/review`;

const SAMPLE_OVERVIEW_PATH = `/projects/${SAMPLE_PROJECT_ID}`;
const SAMPLE_RUNS_PATH = `${SAMPLE_OVERVIEW_PATH}/runs`;
const SAMPLE_SESSIONS_PATH = `${SAMPLE_OVERVIEW_PATH}/sessions`;

const SAMPLE_PENDING_CHANGE_ID = "change-sample-threshold-update";
const SAMPLE_REVIEW_RUN_ID = "run-keeper-sample-review-001";
const SAMPLE_REVIEW_SESSION_ID = "sess-keeper-sample-review-001";

const SAMPLE_APPROVED_AUDIT_ID = "change-sample-threshold-update-approved";
const SAMPLE_REJECTED_AUDIT_ID = "change-sample-threshold-update-rejected";

const SAMPLE_PENDING_CHANGE_CREATED_AT = "2026-04-12T09:20:00Z";
const SAMPLE_APPROVED_AUDIT_CREATED_AT = "2026-04-12T09:24:00Z";
const SAMPLE_REJECTED_AUDIT_CREATED_AT = "2026-04-12T09:24:00Z";

const SAMPLE_PROJECT_CREATED_AT = "2026-04-01T09:00:00Z";

function cloneSampleWorkspace<T>(value: T): T {
  return structuredClone(value);
}

function createMessage(
  message: ConversationMessageItem,
): ConversationMessageItem {
  return message;
}

function createRunEvents(
  events: AgentRunEventItem[],
): AgentRunEventItem[] {
  return events;
}

const INITIAL_AUDIT_ENTRIES: ChangeRecord[] = [
  {
    change_id: SAMPLE_PENDING_CHANGE_ID,
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
    change_type: "config_update",
    description: "Tighten the safety-escalation threshold after a complaint spike.",
    triggered_by: "keeper",
    status: "pending",
    diff_content: [
      "rule: safety_escalation_threshold",
      "before: confidence >= 0.86 AND severity in {high, critical}",
      "after: confidence >= 0.72 AND severity in {medium, high, critical}",
    ].join("\n"),
    related_run_id: SAMPLE_REVIEW_RUN_ID,
    related_trace_id: "trace-keeper-sample-review-001",
    created_at: SAMPLE_PENDING_CHANGE_CREATED_AT,
    applied_at: null,
  },
  {
    change_id: "change-sample-risk-review-opened",
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
    change_type: "manual",
    description: "Operator opened a project review after repeated safety-tag complaints.",
    triggered_by: "pm",
    status: "applied",
    diff_content: "review_window=7d\nqueue=safety-review",
    related_run_id: SAMPLE_REVIEW_RUN_ID,
    related_trace_id: "trace-keeper-sample-review-001",
    created_at: "2026-04-12T09:18:00Z",
    applied_at: "2026-04-12T09:18:00Z",
  },
  {
    change_id: "change-sample-scout-taxonomy-refresh",
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `scout:${SAMPLE_PROJECT_ID}:ops`,
    change_type: "skill_update",
    description: "Updated the internal triage taxonomy for safety-related complaints.",
    triggered_by: "keeper",
    status: "applied",
    diff_content: "skills=router,post-processor,safety-cluster-rollup",
    related_run_id: "run-scout-sample-ops-001",
    related_trace_id: "trace-scout-sample-ops-001",
    created_at: "2026-04-11T16:10:00Z",
    applied_at: "2026-04-11T16:12:00Z",
  },
  {
    change_id: "change-sample-feedback-detection-tune",
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
    change_type: "prompt_update",
    description: "Improved the complaint detector prompt for safety-sensitive language.",
    triggered_by: "keeper",
    status: "applied",
    diff_content: "added_tags=safety,recall,repeat_failure",
    related_run_id: "run-scout-sample-customer-001",
    related_trace_id: "trace-scout-sample-customer-001",
    created_at: "2026-04-09T11:40:00Z",
    applied_at: "2026-04-09T11:43:00Z",
  },
  {
    change_id: "change-sample-project-bootstrap",
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
    change_type: "manual",
    description: "Created the guided sample workspace for first-run evaluation.",
    triggered_by: "system",
    status: "applied",
    diff_content: "template=sample_customer_signal_monitor\nmode=fixture_backed",
    related_run_id: null,
    related_trace_id: null,
    created_at: SAMPLE_PROJECT_CREATED_AT,
    applied_at: SAMPLE_PROJECT_CREATED_AT,
  },
];

const SAMPLE_RUNS: AgentRunListItem[] = [
  {
    run_id: "run-scout-sample-customer-002",
    trace_id: "trace-scout-sample-customer-002",
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
    role: "scout",
    invocation_source: "web_group",
    sender_name: "Customer Safety Signals",
    status: "running",
    llm_calls: 1,
    tool_calls: 1,
    total_input_tokens: 780,
    total_output_tokens: 342,
    duration_ms: 31_000,
    started_at: "2026-04-12T09:22:00Z",
    finished_at: null,
  },
  {
    run_id: SAMPLE_REVIEW_RUN_ID,
    trace_id: "trace-keeper-sample-review-001",
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
    role: "keeper",
    invocation_source: "web_direct",
    sender_name: "Preview Operator",
    status: "completed",
    llm_calls: 3,
    tool_calls: 2,
    total_input_tokens: 2_840,
    total_output_tokens: 1_102,
    duration_ms: 52_000,
    started_at: "2026-04-12T09:16:00Z",
    finished_at: "2026-04-12T09:16:52Z",
  },
  {
    run_id: "run-scout-sample-ops-001",
    trace_id: "trace-scout-sample-ops-001",
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `scout:${SAMPLE_PROJECT_ID}:ops`,
    role: "scout",
    invocation_source: "web_group",
    sender_name: "Ops Review Room",
    status: "completed",
    llm_calls: 2,
    tool_calls: 1,
    total_input_tokens: 1_340,
    total_output_tokens: 566,
    duration_ms: 38_000,
    started_at: "2026-04-11T16:04:00Z",
    finished_at: "2026-04-11T16:04:38Z",
  },
  {
    run_id: "run-scout-sample-customer-001",
    trace_id: "trace-scout-sample-customer-001",
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
    role: "scout",
    invocation_source: "web_group",
    sender_name: "Customer Safety Signals",
    status: "completed",
    llm_calls: 2,
    tool_calls: 2,
    total_input_tokens: 1_890,
    total_output_tokens: 744,
    duration_ms: 47_000,
    started_at: "2026-04-10T08:42:00Z",
    finished_at: "2026-04-10T08:42:47Z",
  },
  {
    run_id: "run-scout-sample-backfill-001",
    trace_id: "trace-scout-sample-backfill-001",
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
    role: "scout",
    invocation_source: "web_group",
    sender_name: "Customer Safety Signals",
    status: "failed",
    llm_calls: 1,
    tool_calls: 0,
    total_input_tokens: 420,
    total_output_tokens: 0,
    duration_ms: 9_000,
    started_at: "2026-04-10T07:55:00Z",
    finished_at: "2026-04-10T07:55:09Z",
  },
];

const SAMPLE_RUN_DETAILS: Record<string, AgentRunDetail> = {
  [SAMPLE_REVIEW_RUN_ID]: {
    ...SAMPLE_RUNS[1],
    events: createRunEvents([
      {
        sequence_no: 1,
        category: "input",
        event_type: "operator_request",
        payload: {
          summary: "Review complaint spike and recommend whether to tighten the escalation rule.",
        },
        created_at: "2026-04-12T09:16:01Z",
      },
      {
        sequence_no: 2,
        category: "analysis",
        event_type: "trend_assessment",
        payload: {
          rising_days: 3,
          safety_tagged_messages: 18,
          suggested_action: "propose_threshold_update",
        },
        created_at: "2026-04-12T09:16:14Z",
      },
      {
        sequence_no: 3,
        category: "review",
        event_type: "change_proposed",
        payload: {
          change_id: SAMPLE_PENDING_CHANGE_ID,
          review_path: SAMPLE_REVIEW_PATH,
        },
        created_at: "2026-04-12T09:16:41Z",
      },
    ]),
    spans: [
      {
        span_id: "span-keeper-sample-review-root",
        parent_span_id: null,
        operation: "keeper.review_pending_signal_spike",
        status: "ok",
        start_time: "2026-04-12T09:16:00Z",
        duration_ms: 52_000,
        attributes: {
          sample_mode: true,
          linked_session_id: SAMPLE_REVIEW_SESSION_ID,
        },
      },
      {
        span_id: "span-keeper-sample-review-evidence",
        parent_span_id: "span-keeper-sample-review-root",
        operation: "keeper.collect_evidence",
        status: "ok",
        start_time: "2026-04-12T09:16:09Z",
        duration_ms: 19_000,
        attributes: {
          source_session_ids: [
            "sess-scout-sample-customer-001",
            "sess-scout-sample-ops-001",
          ],
        },
      },
    ],
  },
  "run-scout-sample-backfill-001": {
    ...SAMPLE_RUNS[4],
    events: createRunEvents([
      {
        sequence_no: 1,
        category: "ingest",
        event_type: "batch_started",
        payload: {
          room: "Customer Safety Signals",
        },
        created_at: "2026-04-10T07:55:01Z",
      },
      {
        sequence_no: 2,
        category: "ingest",
        event_type: "batch_failed",
        payload: {
          reason: "mock_stream_timeout",
        },
        created_at: "2026-04-10T07:55:09Z",
      },
    ]),
    spans: [
      {
        span_id: "span-scout-sample-backfill-root",
        parent_span_id: null,
        operation: "scout.backfill_messages",
        status: "error",
        start_time: "2026-04-10T07:55:00Z",
        duration_ms: 9_000,
        attributes: {
          sample_mode: true,
        },
      },
    ],
    error_message: "Mock timeout while replaying an earlier complaint batch.",
  },
};

const SAMPLE_SESSIONS: ConversationSessionDetail[] = [
  {
    session_id: SAMPLE_REVIEW_SESSION_ID,
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
    agent_role: "keeper",
    source: "web_direct",
    counterparty_id: "sample-operator",
    counterparty_name: "Preview Operator",
    group_id: null,
    status: "active",
    message_count: 4,
    started_at: "2026-04-12T09:12:00Z",
    last_message_at: "2026-04-12T09:16:52Z",
    last_trace_id: "trace-keeper-sample-review-001",
    messages: [
      createMessage({
        message_id: "msg-sample-review-001",
        session_id: SAMPLE_REVIEW_SESSION_ID,
        project_id: SAMPLE_PROJECT_ID,
        agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
        run_id: null,
        trace_id: null,
        role: "user",
        sender_id: "sample-operator",
        sender_name: "Preview Operator",
        content_text: "Why are safety complaints suddenly showing up more often this week?",
        created_at: "2026-04-12T09:12:00Z",
      }),
      createMessage({
        message_id: "msg-sample-review-002",
        session_id: SAMPLE_REVIEW_SESSION_ID,
        project_id: SAMPLE_PROJECT_ID,
        agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
        run_id: SAMPLE_REVIEW_RUN_ID,
        trace_id: "trace-keeper-sample-review-001",
        role: "assistant",
        sender_id: `keeper:${SAMPLE_PROJECT_ID}`,
        sender_name: "Keeper",
        content_text: "Safety-tagged complaints rose for three straight days, mostly around delayed follow-up on recall questions.",
        created_at: "2026-04-12T09:12:18Z",
      }),
      createMessage({
        message_id: "msg-sample-review-003",
        session_id: SAMPLE_REVIEW_SESSION_ID,
        project_id: SAMPLE_PROJECT_ID,
        agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
        run_id: SAMPLE_REVIEW_RUN_ID,
        trace_id: "trace-keeper-sample-review-001",
        role: "user",
        sender_id: "sample-operator",
        sender_name: "Preview Operator",
        content_text: "Recommend one project-scoped change if we want to react earlier without changing global policy.",
        created_at: "2026-04-12T09:15:44Z",
      }),
      createMessage({
        message_id: "msg-sample-review-004",
        session_id: SAMPLE_REVIEW_SESSION_ID,
        project_id: SAMPLE_PROJECT_ID,
        agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
        run_id: SAMPLE_REVIEW_RUN_ID,
        trace_id: "trace-keeper-sample-review-001",
        role: "assistant",
        sender_id: `keeper:${SAMPLE_PROJECT_ID}`,
        sender_name: "Keeper",
        content_text: "I proposed lowering the safety-escalation confidence threshold inside this project only. The change is now waiting in review.",
        created_at: "2026-04-12T09:16:52Z",
      }),
    ],
  },
  {
    session_id: "sess-scout-sample-customer-001",
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
    agent_role: "scout",
    source: "web_group",
    counterparty_id: "sample-group-client",
    counterparty_name: "Customer Safety Signals",
    group_id: "sample-group-client",
    status: "active",
    message_count: 4,
    started_at: "2026-04-12T08:58:00Z",
    last_message_at: "2026-04-12T09:04:45Z",
    last_trace_id: "trace-scout-sample-customer-002",
    messages: [
      createMessage({
        message_id: "msg-sample-customer-001",
        session_id: "sess-scout-sample-customer-001",
        project_id: SAMPLE_PROJECT_ID,
        agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
        run_id: "run-scout-sample-customer-001",
        trace_id: "trace-scout-sample-customer-001",
        role: "user",
        sender_id: "customer-101",
        sender_name: "Alex P.",
        content_text: "I reported a brake warning yesterday and still have not heard back.",
        created_at: "2026-04-12T08:58:00Z",
      }),
      createMessage({
        message_id: "msg-sample-customer-002",
        session_id: "sess-scout-sample-customer-001",
        project_id: SAMPLE_PROJECT_ID,
        agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
        run_id: "run-scout-sample-customer-001",
        trace_id: "trace-scout-sample-customer-001",
        role: "assistant",
        sender_id: `scout:${SAMPLE_PROJECT_ID}:client`,
        sender_name: "Scout",
        content_text: "Tagged as safety-sensitive and added to the complaint cluster for ops review.",
        created_at: "2026-04-12T08:58:16Z",
      }),
      createMessage({
        message_id: "msg-sample-customer-003",
        session_id: "sess-scout-sample-customer-001",
        project_id: SAMPLE_PROJECT_ID,
        agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
        run_id: "run-scout-sample-customer-002",
        trace_id: "trace-scout-sample-customer-002",
        role: "user",
        sender_id: "customer-212",
        sender_name: "R. Chen",
        content_text: "This is the second time the same safety ticket was closed without a callback.",
        created_at: "2026-04-12T09:04:11Z",
      }),
      createMessage({
        message_id: "msg-sample-customer-004",
        session_id: "sess-scout-sample-customer-001",
        project_id: SAMPLE_PROJECT_ID,
        agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
        run_id: "run-scout-sample-customer-002",
        trace_id: "trace-scout-sample-customer-002",
        role: "assistant",
        sender_id: `scout:${SAMPLE_PROJECT_ID}:client`,
        sender_name: "Scout",
        content_text: "Repeated safety complaint detected. Escalation confidence is rising above the current threshold.",
        created_at: "2026-04-12T09:04:45Z",
      }),
    ],
  },
  {
    session_id: "sess-scout-sample-ops-001",
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `scout:${SAMPLE_PROJECT_ID}:ops`,
    agent_role: "scout",
    source: "web_group",
    counterparty_id: "sample-group-ops",
    counterparty_name: "Ops Review Room",
    group_id: "sample-group-ops",
    status: "active",
    message_count: 3,
    started_at: "2026-04-11T16:00:00Z",
    last_message_at: "2026-04-11T16:04:38Z",
    last_trace_id: "trace-scout-sample-ops-001",
    messages: [
      createMessage({
        message_id: "msg-sample-ops-001",
        session_id: "sess-scout-sample-ops-001",
        project_id: SAMPLE_PROJECT_ID,
        agent_id: `scout:${SAMPLE_PROJECT_ID}:ops`,
        run_id: "run-scout-sample-ops-001",
        trace_id: "trace-scout-sample-ops-001",
        role: "assistant",
        sender_id: `scout:${SAMPLE_PROJECT_ID}:ops`,
        sender_name: "Scout",
        content_text: "Three safety-tagged complaints now share the same follow-up failure pattern. Recommending Keeper review.",
        created_at: "2026-04-11T16:00:18Z",
      }),
      createMessage({
        message_id: "msg-sample-ops-002",
        session_id: "sess-scout-sample-ops-001",
        project_id: SAMPLE_PROJECT_ID,
        agent_id: `scout:${SAMPLE_PROJECT_ID}:ops`,
        run_id: "run-scout-sample-ops-001",
        trace_id: "trace-scout-sample-ops-001",
        role: "user",
        sender_id: "ops-lead",
        sender_name: "Ops Lead",
        content_text: "Open a project-scoped review. We should adjust only this workflow first.",
        created_at: "2026-04-11T16:03:11Z",
      }),
      createMessage({
        message_id: "msg-sample-ops-003",
        session_id: "sess-scout-sample-ops-001",
        project_id: SAMPLE_PROJECT_ID,
        agent_id: `scout:${SAMPLE_PROJECT_ID}:ops`,
        run_id: "run-scout-sample-ops-001",
        trace_id: "trace-scout-sample-ops-001",
        role: "assistant",
        sender_id: `scout:${SAMPLE_PROJECT_ID}:ops`,
        sender_name: "Scout",
        content_text: "Review opened and linked for Keeper analysis.",
        created_at: "2026-04-11T16:04:38Z",
      }),
    ],
  },
];

function buildInitialWorkspace(): SampleWorkspaceFixture {
  const auditEntries = cloneSampleWorkspace(INITIAL_AUDIT_ENTRIES);

  return {
    sampleId: SAMPLE_WORKSPACE_ID,
    project: {
      project_id: SAMPLE_PROJECT_ID,
      project_name: "Customer Signal Monitor",
      status: "active",
      pm_user_id: "sample-operator",
      created_at: SAMPLE_PROJECT_CREATED_AT,
      agents: [
        {
          agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
          agent_type: "keeper",
          status: "active",
          last_active: "2026-04-12T09:16:52Z",
          error_message: null,
        },
        {
          agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
          agent_type: "scout",
          status: "active",
          last_active: "2026-04-12T09:22:00Z",
          error_message: null,
        },
        {
          agent_id: `scout:${SAMPLE_PROJECT_ID}:ops`,
          agent_type: "scout",
          status: "active",
          last_active: "2026-04-11T16:04:38Z",
          error_message: null,
        },
      ],
      scouts: [
        {
          agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
          group_id: "sample-group-client",
          group_name: "Customer Safety Signals",
          group_type: "client",
          status: "active",
          installed_skills: ["intent-classifier", "feedback-detector"],
          channel_id: null,
          role_description: "Collects customer issue signals and tags safety-sensitive patterns.",
          created_at: "2026-04-01T09:05:00Z",
        },
        {
          agent_id: `scout:${SAMPLE_PROJECT_ID}:ops`,
          group_id: "sample-group-ops",
          group_name: "Ops Review Room",
          group_type: "internal",
          status: "active",
          installed_skills: ["router", "post-processor", "safety-cluster-rollup"],
          channel_id: null,
          role_description: "Routes triage follow-up and prepares project-scoped reviews for Keeper.",
          created_at: "2026-04-01T09:06:00Z",
        },
      ],
      recent_changes: auditEntries.slice(0, 4),
    },
    metrics: {
      metric_name: "negative_count",
      data_points: [
        { date: "2026-04-06", value: 5 },
        { date: "2026-04-07", value: 6 },
        { date: "2026-04-08", value: 7 },
        { date: "2026-04-09", value: 9 },
        { date: "2026-04-10", value: 11 },
        { date: "2026-04-11", value: 16 },
        { date: "2026-04-12", value: 18 },
      ],
      total: 72,
    },
    runs: cloneSampleWorkspace(SAMPLE_RUNS),
    runDetails: cloneSampleWorkspace(SAMPLE_RUN_DETAILS),
    sessions: cloneSampleWorkspace(SAMPLE_SESSIONS),
    auditEntries,
    templates: [
      {
        key: SAMPLE_TEMPLATE_KEY,
        name: "Customer Signal Monitor",
        description: "Guided sample for project-shaped first-run evaluation.",
      },
    ],
    narrative: {
      headline: "See how OpenHive runs and governs one project",
      summary: "This guided sample shows how Scouts surface a rising safety issue, Keeper proposes a scoped fix, and an operator reviews the change before rollout.",
      whatThisProjectDoes: [
        {
          key: "detect",
          title: "Detect",
          description: "Scouts cluster customer complaints and flag safety-sensitive follow-up failures.",
        },
        {
          key: "propose",
          title: "Propose",
          description: "Keeper studies the complaint spike and drafts one project-scoped threshold change.",
        },
        {
          key: "govern",
          title: "Govern",
          description: "The review decision updates audit history so the sample feels like governed operations, not a chat demo.",
        },
      ],
      recommendedPath: [
        { step: 1, title: "Open the project overview", href: SAMPLE_OVERVIEW_PATH },
        { step: 2, title: "Inspect the linked Keeper run", href: SAMPLE_RUNS_PATH },
        { step: 3, title: "Read the linked session", href: SAMPLE_SESSIONS_PATH },
        { step: 4, title: "Approve or reject the pending review", href: SAMPLE_REVIEW_PATH },
      ],
      systemShape: [
        {
          key: "keeper",
          title: "Keeper",
          description: "Coordinates evidence and proposes the project-scoped change.",
          metric: "1 pending review",
        },
        {
          key: "scouts",
          title: "Scouts",
          description: "Cover customer and internal triage lanes with different roles.",
          metric: "2 active Scout lanes",
        },
        {
          key: "workflow",
          title: "Workflow",
          description: "Tracks a seven-day complaint trend that justifies the review.",
          metric: "72 signals in 7 days",
        },
      ],
      recentActivity: [
        {
          id: SAMPLE_PENDING_CHANGE_ID,
          title: "Pending review opened",
          description: "Keeper proposed a lower safety-escalation threshold after the latest complaint spike.",
          href: SAMPLE_REVIEW_PATH,
          timestamp: SAMPLE_PENDING_CHANGE_CREATED_AT,
        },
        {
          id: SAMPLE_REVIEW_RUN_ID,
          title: "Keeper linked evidence to the review",
          description: "The highlighted Keeper run connects the trend, rationale, and proposed scope.",
          href: SAMPLE_RUNS_PATH,
          timestamp: "2026-04-12T09:16:52Z",
        },
        {
          id: "sess-scout-sample-customer-001",
          title: "Customer Scout surfaced repeated follow-up failures",
          description: "A customer-facing Scout grouped the safety-tagged complaints into one cluster.",
          href: SAMPLE_SESSIONS_PATH,
          timestamp: "2026-04-12T09:04:45Z",
        },
        {
          id: "change-sample-scout-taxonomy-refresh",
          title: "Ops triage taxonomy was refreshed",
          description: "The audit timeline shows earlier setup work that made the review possible.",
          href: SAMPLE_OVERVIEW_PATH,
          timestamp: "2026-04-11T16:12:00Z",
        },
      ],
      auditSnapshotIds: [
        SAMPLE_PENDING_CHANGE_ID,
        "change-sample-risk-review-opened",
        "change-sample-scout-taxonomy-refresh",
      ],
    },
    review: {
      pendingChangeId: SAMPLE_PENDING_CHANGE_ID,
      linkedRunId: SAMPLE_REVIEW_RUN_ID,
      linkedSessionId: SAMPLE_REVIEW_SESSION_ID,
      status: "pending",
      title: "Tighten escalation threshold for safety complaints",
      rationale: "Safety-tagged follow-up failures rose for three straight days, and the current threshold is missing repeated medium-confidence cases.",
      expectedImpact: "Escalate risky complaints earlier while keeping the change limited to this sample project's workflow.",
      scope: "Applies only to the Customer Signal Monitor project.",
      beforeSummary: "Only escalate when safety severity is high and model confidence is at least 0.86.",
      afterSummary: "Escalate safety-tagged complaints once confidence reaches 0.72, even when severity starts at medium.",
      consequencePreview: [
        "The review decision writes a fresh audit event.",
        "The change stays project-scoped instead of changing platform policy.",
        "The next step shifts toward turning the sample into a real project.",
      ],
    },
  };
}

// The first sample slice is fixture-backed on purpose so product review can evolve
// the story without forcing backend contracts to harden too early.
export const SAMPLE_WORKSPACE: SampleWorkspaceFixture = buildInitialWorkspace();

export function getSampleProjectSummary(
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): ProjectSummary {
  const keeper = workspace.project.agents.find((agent) => agent.agent_type === "keeper");

  return {
    project_id: workspace.project.project_id,
    project_name: workspace.project.project_name,
    status: workspace.project.status,
    pm_user_id: workspace.project.pm_user_id,
    keeper_status: keeper?.status ?? "idle",
    scout_count: workspace.project.scouts.length,
    forager_status: null,
    today_negative_count: workspace.metrics.data_points.at(-1)?.value ?? 0,
    pending_feedback_count: workspace.auditEntries.filter((entry) => entry.status === "pending").length,
    created_at: workspace.project.created_at,
  };
}

export function getSampleHighlightedRun(
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): AgentRunListItem | null {
  return workspace.runs.find((run) => run.run_id === workspace.review.linkedRunId) ?? null;
}

export function getSampleHighlightedRunDetail(
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): AgentRunDetail | null {
  return workspace.runDetails?.[workspace.review.linkedRunId] ?? null;
}

export function getSampleHighlightedSession(
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): ConversationSessionDetail | null {
  return workspace.sessions.find((session) => session.session_id === workspace.review.linkedSessionId) ?? null;
}

export function getSampleAuditSnapshot(
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): ChangeRecord[] {
  const auditSnapshotIds = new Set(workspace.narrative.auditSnapshotIds);
  return workspace.auditEntries.filter((entry) => auditSnapshotIds.has(entry.change_id));
}

function createDecisionAuditEntry(decision: Exclude<SampleReviewDecision, "pending">): ChangeRecord {
  return {
    change_id: decision === "approved" ? SAMPLE_APPROVED_AUDIT_ID : SAMPLE_REJECTED_AUDIT_ID,
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
    change_type: "manual",
    description: decision === "approved"
      ? "Preview Operator approved the safety-escalation update."
      : "Preview Operator rejected the safety-escalation update and kept the current rule.",
    triggered_by: "pm",
    status: "applied",
    diff_content: decision === "approved"
      ? "decision=approved\nnext_step=rollout_within_project"
      : "decision=rejected\nnext_step=keep_current_threshold",
    related_run_id: SAMPLE_REVIEW_RUN_ID,
    related_trace_id: "trace-keeper-sample-review-001",
    created_at: decision === "approved" ? SAMPLE_APPROVED_AUDIT_CREATED_AT : SAMPLE_REJECTED_AUDIT_CREATED_AT,
    applied_at: decision === "approved" ? SAMPLE_APPROVED_AUDIT_CREATED_AT : SAMPLE_REJECTED_AUDIT_CREATED_AT,
  };
}

function createDecisionActivity(decision: Exclude<SampleReviewDecision, "pending">) {
  return {
    id: decision === "approved" ? SAMPLE_APPROVED_AUDIT_ID : SAMPLE_REJECTED_AUDIT_ID,
    title: decision === "approved" ? "Review approved" : "Review rejected",
    description: decision === "approved"
      ? "The audit history now shows the operator approving the project-scoped rollout."
      : "The audit history now shows the operator rejecting the rollout and keeping the current rule.",
    href: SAMPLE_REVIEW_PATH,
    timestamp: decision === "approved" ? SAMPLE_APPROVED_AUDIT_CREATED_AT : SAMPLE_REJECTED_AUDIT_CREATED_AT,
  };
}

function updatePendingChangeStatus(
  entries: ChangeRecord[],
  decision: SampleReviewDecision,
): ChangeRecord[] {
  return entries.map((entry) => {
    if (entry.change_id !== SAMPLE_PENDING_CHANGE_ID) {
      return entry;
    }

    return {
      ...entry,
      status: decision,
      applied_at: decision === "approved" ? SAMPLE_APPROVED_AUDIT_CREATED_AT : null,
    };
  });
}

export function applySampleReviewDecision(
  workspace: SampleWorkspaceFixture,
  decision: SampleReviewDecision,
): SampleWorkspaceFixture {
  if (decision === "pending") {
    return buildInitialWorkspace();
  }

  const nextWorkspace = cloneSampleWorkspace(workspace);
  const auditEntriesWithoutDecision = nextWorkspace.auditEntries.filter(
    (entry) => entry.change_id !== SAMPLE_APPROVED_AUDIT_ID && entry.change_id !== SAMPLE_REJECTED_AUDIT_ID,
  );
  const updatedAuditEntries = [
    createDecisionAuditEntry(decision),
    ...updatePendingChangeStatus(auditEntriesWithoutDecision, decision),
  ];

  nextWorkspace.auditEntries = updatedAuditEntries;
  nextWorkspace.project.recent_changes = updatedAuditEntries.slice(0, 4);
  nextWorkspace.review.status = decision;
  nextWorkspace.review.successNotice = decision === "approved"
    ? "Approved. The sample now shows a governed project rollout path."
    : "Rejected. The sample now shows that operators can stop a project change before rollout.";
  nextWorkspace.narrative.recentActivity = [
    createDecisionActivity(decision),
    ...nextWorkspace.narrative.recentActivity.filter(
      (activity) => activity.id !== SAMPLE_APPROVED_AUDIT_ID && activity.id !== SAMPLE_REJECTED_AUDIT_ID,
    ),
  ].slice(0, 4);
  nextWorkspace.narrative.auditSnapshotIds = [
    decision === "approved" ? SAMPLE_APPROVED_AUDIT_ID : SAMPLE_REJECTED_AUDIT_ID,
    SAMPLE_PENDING_CHANGE_ID,
    "change-sample-risk-review-opened",
  ];

  return nextWorkspace;
}
