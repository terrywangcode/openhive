import type {
  AgentRunDetail,
  AgentRunEventItem,
  AgentRunListItem,
  ChangeRecord,
  ConversationMessageItem,
  ConversationSessionDetail,
  ConversationSessionListItem,
  ProjectSummary,
} from "@/types/api";
import {
  getSampleWorkspaceCatalog,
  type SampleWorkspaceLanguageCode,
} from "@/lib/i18n/sample-workspace-catalogs";
import type {
  SampleProjectCreateDraft,
  SampleReviewDecision,
  SampleWorkspaceFixture,
  SampleWorkspaceId,
} from "@/lib/sample-workspace-types";

export const SAMPLE_WORKSPACE_ID: SampleWorkspaceId = "operations-review-sample";
export const SAMPLE_PROJECT_ID = "sample-operations-review";
export const SAMPLE_TEMPLATE_KEY = "sample_operations_review";
export const SAMPLE_CREATE_SOURCE = "sample";
export const SAMPLE_CREATE_SOURCE_PARAM = "source";
export const SAMPLE_CREATE_SAMPLE_PROJECT_PARAM = "sampleProjectId";
export const SAMPLE_REVIEW_PATH = `/projects/${SAMPLE_PROJECT_ID}/review`;
export const SAMPLE_AUDIT_PATH = `/audit?scope=project&projectId=${SAMPLE_PROJECT_ID}`;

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

function createMessage(message: ConversationMessageItem): ConversationMessageItem {
  return message;
}

function createRunEvents(events: AgentRunEventItem[]): AgentRunEventItem[] {
  return events;
}

function createRunDetailFromListItem(run: AgentRunListItem): AgentRunDetail {
  return {
    ...run,
    error_message: null,
    events: [],
    spans: [],
  };
}

export function buildSampleWorkspace(
  language: SampleWorkspaceLanguageCode = "en",
): SampleWorkspaceFixture {
  const copy = getSampleWorkspaceCatalog(language);

  const auditEntries: ChangeRecord[] = [
    {
      change_id: SAMPLE_PENDING_CHANGE_ID,
      project_id: SAMPLE_PROJECT_ID,
      agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
      change_type: "config_update",
      description: copy.auditDescriptions.pendingChange,
      triggered_by: "keeper",
      status: "pending",
      diff_content: [
        "rule: review_escalation_threshold",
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
      description: copy.auditDescriptions.reviewOpened,
      triggered_by: "pm",
      status: "applied",
      diff_content: "review_window=7d\nqueue=operations-review",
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
      description: copy.auditDescriptions.taxonomyRefresh,
      triggered_by: "keeper",
      status: "applied",
      diff_content: "skills=router,post-processor,workflow-cluster-rollup",
      related_run_id: "run-scout-sample-ops-001",
      related_trace_id: "trace-scout-sample-ops-001",
      created_at: "2026-04-11T16:10:00Z",
      applied_at: "2026-04-11T16:12:00Z",
    },
    {
      change_id: "change-sample-signal-detection-tune",
      project_id: SAMPLE_PROJECT_ID,
      agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
      change_type: "prompt_update",
      description: copy.auditDescriptions.signalDetectionTune,
      triggered_by: "keeper",
      status: "applied",
      diff_content: "added_tags=handoff,routing,repeat_failure",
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
      description: copy.auditDescriptions.projectBootstrap,
      triggered_by: "system",
      status: "applied",
      diff_content: "template=sample_customer_signal_monitor\nmode=fixture_backed",
      related_run_id: null,
      related_trace_id: null,
      created_at: SAMPLE_PROJECT_CREATED_AT,
      applied_at: SAMPLE_PROJECT_CREATED_AT,
    },
  ];

  const runs: AgentRunListItem[] = [
    {
      run_id: "run-scout-sample-customer-002",
      trace_id: "trace-scout-sample-customer-002",
      project_id: SAMPLE_PROJECT_ID,
      agent_id: `scout:${SAMPLE_PROJECT_ID}:client`,
      role: "scout",
      invocation_source: "web_group",
      sender_name: copy.scouts.client.groupName,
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
      sender_name: copy.previewOperatorName,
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
      sender_name: copy.scouts.ops.groupName,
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
      sender_name: copy.scouts.client.groupName,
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
      sender_name: copy.scouts.client.groupName,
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

  const runDetails: Record<string, AgentRunDetail> = Object.fromEntries(
    runs.map((run) => [run.run_id, createRunDetailFromListItem(run)]),
  );

  runDetails[SAMPLE_REVIEW_RUN_ID] = {
    ...runDetails[SAMPLE_REVIEW_RUN_ID],
    events: createRunEvents([
      {
        sequence_no: 1,
        category: "input",
        event_type: "operator_request",
        payload: {
          summary: "Review the routing-drift spike and recommend whether to lower the escalation threshold.",
        },
        created_at: "2026-04-12T09:16:01Z",
      },
      {
        sequence_no: 2,
        category: "analysis",
        event_type: "trend_assessment",
        payload: {
          rising_days: 3,
          repeated_failure_signals: 18,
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
        operation: "keeper.review_pending_workflow_spike",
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
  };

  runDetails["run-scout-sample-backfill-001"] = {
    ...runDetails["run-scout-sample-backfill-001"],
    error_message: "Mock timeout while replaying an earlier workflow-signal batch.",
    events: createRunEvents([
      {
        sequence_no: 1,
        category: "ingest",
        event_type: "batch_started",
        payload: { room: copy.scouts.client.groupName },
        created_at: "2026-04-10T07:55:01Z",
      },
      {
        sequence_no: 2,
        category: "ingest",
        event_type: "batch_failed",
        payload: { reason: "mock_stream_timeout" },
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
        attributes: { sample_mode: true },
      },
    ],
  };

  const sessions: ConversationSessionDetail[] = [
    {
      session_id: SAMPLE_REVIEW_SESSION_ID,
      project_id: SAMPLE_PROJECT_ID,
      agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
      agent_role: "keeper",
      source: "web_direct",
      counterparty_id: "sample-operator",
      counterparty_name: copy.previewOperatorName,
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
          sender_name: copy.previewOperatorName,
          content_text: "Why are repeated follow-up failures showing up more often this week?",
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
          content_text: "Repeated follow-up failures rose for three straight days, mostly around delayed handoffs between intake and review.",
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
          sender_name: copy.previewOperatorName,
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
          content_text: "I proposed lowering the escalation confidence threshold inside this project only. The change is now waiting in review.",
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
      counterparty_name: copy.scouts.client.groupName,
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
          content_text: "I reported the same handoff issue yesterday and still have not heard back.",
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
          content_text: "Tagged as a repeated follow-up failure and added to the ops review cluster.",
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
          content_text: "This is the second time the same workflow ticket was closed without a callback.",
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
          content_text: "Repeated workflow failure detected. Escalation confidence is rising above the current threshold.",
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
      counterparty_name: copy.scouts.ops.groupName,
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
          content_text: "Three workflow failures now share the same follow-up pattern. Recommending Keeper review.",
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

  return {
    sampleId: SAMPLE_WORKSPACE_ID,
    project: {
      project_id: SAMPLE_PROJECT_ID,
      project_name: copy.projectName,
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
          group_name: copy.scouts.client.groupName,
          group_type: "client",
          status: "active",
          installed_skills: ["intent-classifier", "signal-detector"],
          channel_id: null,
          role_description: copy.scouts.client.roleDescription,
          created_at: "2026-04-01T09:05:00Z",
        },
        {
          agent_id: `scout:${SAMPLE_PROJECT_ID}:ops`,
          group_id: "sample-group-ops",
          group_name: copy.scouts.ops.groupName,
          group_type: "internal",
          status: "active",
          installed_skills: ["router", "post-processor", "workflow-cluster-rollup"],
          channel_id: null,
          role_description: copy.scouts.ops.roleDescription,
          created_at: "2026-04-01T09:06:00Z",
        },
      ],
      recent_changes: auditEntries.slice(0, 4),
    },
    metrics: {
      metric_name: "signal_count",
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
    runs,
    runDetails,
    sessions,
    auditEntries,
    templates: [
      {
        key: SAMPLE_TEMPLATE_KEY,
        name: copy.templateName,
        description: copy.templateDescription,
      },
    ],
    narrative: {
      headline: copy.narrative.headline,
      summary: copy.narrative.summary,
      whatThisProjectDoes: copy.narrative.whatThisProjectDoes.map((item) => ({ ...item })),
      recommendedPath: copy.narrative.recommendedPath.map((step, index) => ({
        step: step.step,
        title: step.title,
        href: [SAMPLE_OVERVIEW_PATH, SAMPLE_RUNS_PATH, SAMPLE_SESSIONS_PATH, SAMPLE_REVIEW_PATH][index] ?? SAMPLE_OVERVIEW_PATH,
      })),
      systemShape: copy.narrative.systemShape.map((item) => ({ ...item })),
      recentActivity: [
        {
          id: SAMPLE_PENDING_CHANGE_ID,
          title: copy.narrative.recentActivity.pendingReviewTitle,
          description: copy.narrative.recentActivity.pendingReviewDescription,
          href: SAMPLE_REVIEW_PATH,
          timestamp: SAMPLE_PENDING_CHANGE_CREATED_AT,
        },
        {
          id: SAMPLE_REVIEW_RUN_ID,
          title: copy.narrative.recentActivity.keeperRunTitle,
          description: copy.narrative.recentActivity.keeperRunDescription,
          href: SAMPLE_RUNS_PATH,
          timestamp: "2026-04-12T09:16:52Z",
        },
        {
          id: "sess-scout-sample-customer-001",
          title: copy.narrative.recentActivity.scoutSessionTitle,
          description: copy.narrative.recentActivity.scoutSessionDescription,
          href: SAMPLE_SESSIONS_PATH,
          timestamp: "2026-04-12T09:04:45Z",
        },
        {
          id: "change-sample-scout-taxonomy-refresh",
          title: copy.narrative.recentActivity.taxonomyTitle,
          description: copy.narrative.recentActivity.taxonomyDescription,
          href: SAMPLE_AUDIT_PATH,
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
      title: copy.review.title,
      rationale: copy.review.rationale,
      expectedImpact: copy.review.expectedImpact,
      scope: copy.review.scope,
      beforeSummary: copy.review.beforeSummary,
      afterSummary: copy.review.afterSummary,
      consequencePreview: [...copy.review.consequencePreview],
    },
  };
}

// The first sample slice is fixture-backed on purpose so product review can evolve
// the story without forcing backend contracts to harden too early.
export const SAMPLE_WORKSPACE: SampleWorkspaceFixture = buildSampleWorkspace();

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
    today_signal_count: workspace.metrics.data_points.at(-1)?.value ?? 0,
    pending_feedback_count: workspace.auditEntries.filter((entry) => entry.status === "pending").length,
    created_at: workspace.project.created_at,
  };
}

export function buildSampleProjectCreateHref(
  sampleProjectId: string = SAMPLE_PROJECT_ID,
): string {
  const params = new URLSearchParams({
    [SAMPLE_CREATE_SOURCE_PARAM]: SAMPLE_CREATE_SOURCE,
    [SAMPLE_CREATE_SAMPLE_PROJECT_PARAM]: sampleProjectId,
  });
  return `/projects?${params.toString()}`;
}

export function isSampleProjectCreateSource(
  source: string | null,
  sampleProjectId: string | null,
): boolean {
  return source === SAMPLE_CREATE_SOURCE && sampleProjectId === SAMPLE_PROJECT_ID;
}

export function getSampleProjectCreateDraft(
  language: SampleWorkspaceLanguageCode = "en",
  workspace: SampleWorkspaceFixture = buildSampleWorkspace(language),
): SampleProjectCreateDraft {
  const copy = getSampleWorkspaceCatalog(language);
  const template = workspace.templates.find((item) => item.key === SAMPLE_TEMPLATE_KEY) ?? {
    key: SAMPLE_TEMPLATE_KEY,
    name: copy.templateName,
    description: copy.templateDescription,
  };

  return {
    sourceProjectId: workspace.project.project_id,
    template,
    projectName: copy.projectNameSuggestion,
    keywords: [...copy.templateKeywords],
    href: buildSampleProjectCreateHref(workspace.project.project_id),
  };
}

export function getSampleRuns(
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): AgentRunListItem[] {
  return workspace.runs;
}

export function getSampleRunById(
  runId: string,
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): AgentRunListItem | null {
  return workspace.runs.find((run) => run.run_id === runId) ?? null;
}

export function getSampleRunDetailById(
  runId: string,
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): AgentRunDetail | null {
  const detail = workspace.runDetails?.[runId];
  if (detail) {
    return detail;
  }

  const run = getSampleRunById(runId, workspace);
  return run ? createRunDetailFromListItem(run) : null;
}

export function getSampleHighlightedRun(
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): AgentRunListItem | null {
  return getSampleRunById(workspace.review.linkedRunId, workspace);
}

export function getSampleHighlightedRunDetail(
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): AgentRunDetail | null {
  return getSampleRunDetailById(workspace.review.linkedRunId, workspace);
}

export function getSampleSessionById(
  sessionId: string,
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): ConversationSessionDetail | null {
  return workspace.sessions.find((session) => session.session_id === sessionId) ?? null;
}

export function getSampleSessionListItems(
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): ConversationSessionListItem[] {
  return workspace.sessions.map((session) => ({
    session_id: session.session_id,
    project_id: session.project_id,
    agent_id: session.agent_id,
    agent_role: session.agent_role,
    source: session.source,
    counterparty_id: session.counterparty_id,
    counterparty_name: session.counterparty_name,
    group_id: session.group_id,
    status: session.status,
    message_count: session.message_count,
    started_at: session.started_at,
    last_message_at: session.last_message_at,
    last_trace_id: session.last_trace_id,
  }));
}

export function getSampleHighlightedSession(
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): ConversationSessionDetail | null {
  return getSampleSessionById(workspace.review.linkedSessionId, workspace);
}

export function getSampleAuditSnapshot(
  workspace: SampleWorkspaceFixture = SAMPLE_WORKSPACE,
): ChangeRecord[] {
  const auditSnapshotIds = new Set(workspace.narrative.auditSnapshotIds);
  return workspace.auditEntries.filter((entry) => auditSnapshotIds.has(entry.change_id));
}

function createDecisionAuditEntry(
  decision: Exclude<SampleReviewDecision, "pending">,
  language: SampleWorkspaceLanguageCode,
): ChangeRecord {
  const copy = getSampleWorkspaceCatalog(language);
  return {
    change_id: decision === "approved" ? SAMPLE_APPROVED_AUDIT_ID : SAMPLE_REJECTED_AUDIT_ID,
    project_id: SAMPLE_PROJECT_ID,
    agent_id: `keeper:${SAMPLE_PROJECT_ID}`,
    change_type: "manual",
    description: decision === "approved"
      ? copy.auditDescriptions.decisionApproved
      : copy.auditDescriptions.decisionRejected,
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

function createDecisionActivity(
  decision: Exclude<SampleReviewDecision, "pending">,
  language: SampleWorkspaceLanguageCode,
) {
  const copy = getSampleWorkspaceCatalog(language);
  return {
    id: decision === "approved" ? SAMPLE_APPROVED_AUDIT_ID : SAMPLE_REJECTED_AUDIT_ID,
    title: decision === "approved"
      ? copy.narrative.recentActivity.approvedTitle
      : copy.narrative.recentActivity.rejectedTitle,
    description: decision === "approved"
      ? copy.narrative.recentActivity.approvedDescription
      : copy.narrative.recentActivity.rejectedDescription,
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
  language: SampleWorkspaceLanguageCode = "en",
): SampleWorkspaceFixture {
  if (decision === "pending") {
    return buildSampleWorkspace(language);
  }

  const copy = getSampleWorkspaceCatalog(language);
  const nextWorkspace = cloneSampleWorkspace(workspace);
  const auditEntriesWithoutDecision = nextWorkspace.auditEntries.filter(
    (entry) => entry.change_id !== SAMPLE_APPROVED_AUDIT_ID && entry.change_id !== SAMPLE_REJECTED_AUDIT_ID,
  );
  const updatedAuditEntries = [
    createDecisionAuditEntry(decision, language),
    ...updatePendingChangeStatus(auditEntriesWithoutDecision, decision),
  ];

  nextWorkspace.auditEntries = updatedAuditEntries;
  nextWorkspace.project.recent_changes = updatedAuditEntries.slice(0, 4);
  nextWorkspace.review.status = decision;
  nextWorkspace.review.successNotice = decision === "approved"
    ? copy.review.successApproved
    : copy.review.successRejected;
  nextWorkspace.narrative.recentActivity = [
    createDecisionActivity(decision, language),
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
