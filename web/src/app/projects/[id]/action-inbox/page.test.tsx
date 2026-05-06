import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ProjectActionInboxPage from "./page";
import type { OperationalActionProposalPage, OperationalActionProposalRecord, ProjectDetail } from "@/types/api";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "proj-123" }),
  usePathname: () => "/projects/proj-123/action-inbox",
}));

const { projectsApi } = vi.hoisted(() => ({
  projectsApi: {
    get: vi.fn(),
    getConnectors: vi.fn(),
    listOperationalActions: vi.fn(),
    getOperationalAction: vi.fn(),
    getOperationalActionWorkRunIntent: vi.fn(),
    reviewChange: vi.fn(),
    recordOperationalOutcome: vi.fn(),
    syncOperationalOutcome: vi.fn(),
    retryOperationalExecution: vi.fn(),
    createWorkRun: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({ projectsApi }));

const project: ProjectDetail = {
  project_id: "proj-123",
  project_name: "Operations Hub",
  status: "active",
  pm_user_id: "pm-alice",
  created_at: "2026-05-03T00:00:00Z",
  agents: [],
  scouts: [],
  recent_changes: [],
};

const primaryActionProposal: OperationalActionProposalRecord = {
  proposal_id: "20",
  project_id: "proj-123",
  proposal_key: "proposal:customer_signal_triage:churn_risk:notify_owner:31",
  finding_id: "10",
  change_id: "101",
  title: "Notify CSM and create escalation note",
  summary: "Create a reviewed escalation note for the account owner.",
  action_type: "notify_owner",
  target: { system: "local_record", label: "Project workspace" },
  payload: { application: { path: "actions/customer-signal-triage.md" }, secret_token: "do-not-render" },
  approval_policy: {
    approval_required: true,
    required_role: "pm",
    explanation: "Operator approval is required before this action can execute.",
  },
  status: "pending",
  finding: {
    finding_id: "10",
    project_id: "proj-123",
    finding_key: "finding:customer_signal_triage:churn_risk:31",
    title: "Renewal risk detected",
    summary: "The account may churn before renewal.",
    severity: "high",
    confidence: 0.86,
    subject: { kind: "customer", label: "Acme Retail" },
    status: "open",
    evidence: {
      why_it_matters: "The renewal window is short.",
      excerpts: [{ text: "We may cancel before renewal.", sender: "Morgan Lee" }],
      refs: [{ ref_type: "signal", ref_id: "31", label: "Signal 31" }],
    },
    source_pack_id: "customer_signal_triage",
    rule_id: "churn_risk",
    metadata: {},
    created_at: "2026-05-03T00:00:00Z",
    updated_at: "2026-05-03T00:00:00Z",
  },
  latest_execution: null,
  audit_events: [],
  created_at: "2026-05-03T00:00:00Z",
  updated_at: "2026-05-03T00:00:00Z",
};

const actionPage: OperationalActionProposalPage = {
  total_count: 1,
  items: [primaryActionProposal],
};

const marketIntelProposal: OperationalActionProposalRecord = {
  ...primaryActionProposal,
  proposal_id: "21",
  proposal_key: "proposal:market_intelligence:competitor_launch:work_run_report:88",
  finding_id: "11",
  change_id: "102",
  title: "Generate competitor launch brief",
  summary: "Create a governed report artifact from launch-related market signals.",
  action_type: "work_run_report",
  target: { system: "openhive", label: "Work Runs" },
  payload: {
    operational_pack_id: "market_intelligence",
    run_kind: "market_intelligence_report",
    artifact_kind: "report",
    requires_review_before_publish: true,
  },
  status: "applied",
  finding: {
    finding_id: "11",
    project_id: "proj-123",
    finding_key: "finding:market_intelligence:competitor_launch:88",
    title: "Competitor launch detected",
    summary: "A competing product launch appeared in monitored signals.",
    severity: "medium",
    confidence: 0.82,
    subject: { kind: "product", label: "Aurora Sparkling Tea" },
    status: "open",
    evidence: {
      why_it_matters: "Launch evidence should be reviewed before any report is published.",
      excerpts: [{ text: "Rival brand announced a sparkling tea line.", sender: "market-feed" }],
      refs: [{ ref_type: "signal", ref_id: "88", label: "Authorized social feed" }],
    },
    source_pack_id: "market_intelligence",
    rule_id: "competitor_launch_report",
    metadata: {},
    created_at: "2026-05-03T00:03:00Z",
    updated_at: "2026-05-03T00:03:00Z",
  },
  latest_execution: {
    execution_id: "502",
    project_id: "proj-123",
    proposal_id: "21",
    change_id: "102",
    connector_id: "fixture.external_action",
    status: "succeeded",
    dry_run_result: {
      redacted_payload_preview: { target_binding_id: "analyst-review" },
    },
    result: { target_binding_id: "analyst-review" },
    external_ref: { system: "fixture", label: "Report WR-502", secret_token: "do-not-render" },
    affected_paths: [],
    idempotency_key: "idem-502",
    attempt_count: 1,
    created_at: "2026-05-03T00:04:00Z",
    updated_at: "2026-05-03T00:04:00Z",
    completed_at: "2026-05-03T00:04:00Z",
  },
  latest_outcome: {
    outcome_id: "703",
    outcome_key: "outcome:proj-123:21",
    project_id: "proj-123",
    proposal_id: "21",
    execution_id: "502",
    connector_id: "fixture.external_action",
    external_ref: { system: "fixture", label: "Report WR-502", secret_token: "do-not-render" },
    status: "escalated",
    summary: "Analyst requested a deeper source review.",
    source: "manual",
    sync_status: "not_synced",
    sync_error: null,
    metadata: {},
    observed_at: "2026-05-03T00:05:00Z",
    observed_by: "analyst",
    created_at: "2026-05-03T00:05:00Z",
    updated_at: "2026-05-03T00:05:00Z",
    last_synced_at: null,
  },
  audit_events: [],
  created_at: "2026-05-03T00:03:00Z",
  updated_at: "2026-05-03T00:04:00Z",
};

beforeEach(() => {
  vi.clearAllMocks();
  projectsApi.get.mockResolvedValue(project);
  projectsApi.getConnectors.mockResolvedValue({
    connectors: [
      {
        connector_id: "fixture.publish",
        connector_type: "publish",
        display_name: "Fixture Publish",
        capabilities: ["fixture.publish.create"],
        supports_dry_run: true,
        supports_idempotency: true,
        supports_status_sync: true,
        external_write: true,
        credential_classes: ["fixture_handle"],
      },
    ],
    installations: [],
    target_bindings: [
      {
        binding_id: "fixture.publish.default",
        project_id: "proj-123",
        connector_id: "fixture.publish",
        capability_id: "fixture.publish.create",
        target_type: "fixture_publish_space",
        target_ref: { channel: "fixture.default" },
        display_name: "Fixture publish target",
        allowed_actions: ["publish_artifact"],
        approval_policy_ref: "default.business_action",
        credential_ref: null,
        credential_attached: true,
        credential_handle_fingerprint: "fixture123456",
        credential_label: "fixture-handle",
        enabled: true,
      },
    ],
    source_bindings: [],
    boundary_notes: [],
  });
  projectsApi.listOperationalActions.mockResolvedValue(actionPage);
  projectsApi.getOperationalAction.mockResolvedValue({
    ...primaryActionProposal,
    latest_execution: {
      execution_id: "501",
      project_id: "proj-123",
      proposal_id: "20",
      change_id: "101",
      connector_id: "fixture.external_action",
      status: "succeeded",
      dry_run_result: {
        redacted_payload_preview: { target_binding_id: "fixture.owner-task" },
      },
      result: { target_binding_id: "fixture.owner-task" },
      external_ref: { system: "fixture", label: "Task EXT-501", secret_token: "do-not-render" },
      affected_paths: [],
      idempotency_key: "idem-501",
      attempt_count: 1,
      created_at: "2026-05-03T00:01:00Z",
      updated_at: "2026-05-03T00:01:00Z",
      completed_at: "2026-05-03T00:01:00Z",
    },
    latest_outcome: {
      outcome_id: "701",
      outcome_key: "outcome:proj-123:20",
      project_id: "proj-123",
      proposal_id: "20",
      execution_id: "501",
      connector_id: "fixture.external_action",
      external_ref: { system: "fixture", label: "Task EXT-501", secret_token: "do-not-render" },
      status: "resolved",
      summary: "Owner confirmed follow-up is complete.",
      source: "manual",
      sync_status: "synced",
      sync_error: null,
      metadata: {},
      observed_at: "2026-05-03T00:02:00Z",
      observed_by: "pm-alice",
      created_at: "2026-05-03T00:02:00Z",
      updated_at: "2026-05-03T00:02:00Z",
      last_synced_at: "2026-05-03T00:02:00Z",
    },
    audit_events: [
      {
        event_id: "40",
        project_id: "proj-123",
        proposal_id: "20",
        execution_id: null,
        change_id: "101",
        event_type: "proposal_materialized",
        actor_id: null,
        message: "Operational action proposal linked to governed change.",
        metadata: {},
        created_at: "2026-05-03T00:00:00Z",
      },
    ],
  });
  projectsApi.reviewChange.mockResolvedValue({
    change_id: "101",
    requested_decision: "approve",
    result_status: "applied",
    message: "Change #101 approved and applied.",
    reviewed_change: {
      change_id: "101",
      project_id: "proj-123",
      agent_id: "keeper:proj-123",
      change_type: "business_action",
      description: "Notify CSM and create escalation note",
      triggered_by: "keeper",
      status: "applied",
      diff_content: null,
      proposal_risk_level: "high",
      proposal_auto_apply: false,
      proposal_application_safe: true,
      proposal_metadata: null,
      shadow_test_result: null,
      related_run_id: null,
      related_trace_id: null,
      created_at: "2026-05-03T00:00:00Z",
      applied_at: "2026-05-03T00:01:00Z",
    },
    affected_paths: ["actions/customer-signal-triage.md"],
    commit_hash: null,
  });
  projectsApi.recordOperationalOutcome.mockResolvedValue({
    outcome_id: "702",
    outcome_key: "outcome:proj-123:20",
    project_id: "proj-123",
    proposal_id: "20",
    execution_id: "501",
    connector_id: "fixture.external_action",
    external_ref: { system: "fixture", label: "Task EXT-501" },
    status: "resolved",
    summary: "Manually marked resolved from Action Inbox.",
    source: "manual",
    sync_status: "manual",
    sync_error: null,
    metadata: {},
    observed_at: "2026-05-03T00:02:00Z",
  });
  projectsApi.syncOperationalOutcome.mockResolvedValue({
    outcome_id: "704",
    outcome_key: "outcome:proj-123:20",
    project_id: "proj-123",
    proposal_id: "20",
    execution_id: "501",
    connector_id: "fixture.external_action",
    external_ref: { system: "fixture", label: "Task EXT-501" },
    status: "resolved",
    summary: "Fixture connector reported the external action is resolved.",
    source: "connector_sync",
    sync_status: "succeeded",
    sync_error: null,
    metadata: {},
    observed_at: "2026-05-03T00:03:00Z",
  });
  projectsApi.retryOperationalExecution.mockResolvedValue({
    change_id: "101",
    requested_decision: "approve",
    result_status: "applied",
    message: "Change #101 approved and applied.",
    reviewed_change: {
      change_id: "101",
      project_id: "proj-123",
      agent_id: "keeper:proj-123",
      change_type: "business_action",
      description: "Retry operational execution.",
      triggered_by: "keeper",
      status: "applied",
      diff_content: null,
      proposal_risk_level: "high",
      proposal_auto_apply: false,
      proposal_application_safe: true,
      proposal_metadata: null,
      shadow_test_result: null,
      related_run_id: null,
      related_trace_id: null,
      created_at: "2026-05-03T00:00:00Z",
      applied_at: "2026-05-03T00:03:00Z",
    },
    affected_paths: [],
    commit_hash: null,
  });
  projectsApi.getOperationalActionWorkRunIntent.mockResolvedValue({
    proposal_id: "21",
    project_id: "proj-123",
    action_type: "start_work_run_report",
    source_refs: [{ ref_type: "signal", ref_id: "88", label: "Authorized social feed" }],
    safety_notes: ["Intent generation does not start a Work Run by itself."],
    work_run_request: {
      project_id: "proj-123",
      requested_by: "dashboard",
      requested_via_agent_id: "keeper:proj-123",
      backend: "codex",
      run_kind: "market_intelligence_report",
      network_mode: "disabled",
      prompt: "Generate a cited report.",
      acceptance_criteria: ["Do not publish."],
      target_paths: [],
    },
  });
  projectsApi.createWorkRun.mockResolvedValue({
    work_run_id: "work-run-21",
    project_id: "proj-123",
    requested_by: "dashboard",
    requested_via_agent_id: "keeper:proj-123",
    backend: "codex",
    run_kind: "market_intelligence_report",
    status: "queued",
    review_status: "not_ready",
    network_mode: "disabled",
    recipe_id: null,
    execution_profile_id: null,
    workspace_path: null,
    target_paths: [],
    prompt: "Generate a cited report.",
    acceptance_criteria: ["Do not publish."],
    result_summary: null,
    artifact_manifest: {},
    created_at: "2026-05-03T00:06:00Z",
    started_at: null,
    finished_at: null,
    latest_event: null,
    runtime: null,
  });
});

describe("ProjectActionInboxPage", () => {
  it("renders operational evidence, policy, and approval controls", async () => {
    renderWithClient(<ProjectActionInboxPage />);

    expect(await screen.findByRole("heading", { name: "Action Inbox" })).toBeInTheDocument();
    expect((await screen.findAllByText("Notify CSM and create escalation note")).length).toBeGreaterThan(0);
    expect(screen.getByText("The renewal window is short.")).toBeInTheDocument();
    expect(screen.getByText("Operator approval is required before this action can execute.")).toBeInTheDocument();
    expect(screen.getByText("actions/customer-signal-triage.md")).toBeInTheDocument();
    expect((await screen.findAllByText("Task EXT-501 (fixture)")).length).toBeGreaterThan(0);
    expect(screen.getByText("Owner confirmed follow-up is complete.")).toBeInTheDocument();
    expect(screen.queryByText(/do-not-render/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve change" })).toBeInTheDocument();
  });

  it("submits approval through the governed review API", async () => {
    const user = userEvent.setup();
    renderWithClient(<ProjectActionInboxPage />);

    await screen.findAllByText("Notify CSM and create escalation note");
    await user.click(screen.getByRole("button", { name: "Approve change" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Approve change" }));

    await waitFor(() => {
      expect(projectsApi.reviewChange).toHaveBeenCalledWith("proj-123", "101", { approved: true });
    });
  });

  it("records a manual outcome for an executed action before connector sync exists", async () => {
    const user = userEvent.setup();
    projectsApi.getOperationalAction.mockResolvedValue({
      ...primaryActionProposal,
      latest_execution: {
        execution_id: "501",
        project_id: "proj-123",
        proposal_id: "20",
        change_id: "101",
        connector_id: "fixture.external_action",
        status: "succeeded",
        dry_run_result: {},
        result: {},
        external_ref: { system: "fixture", label: "Task EXT-501" },
        affected_paths: [],
        idempotency_key: "idem-501",
        attempt_count: 1,
        created_at: "2026-05-03T00:01:00Z",
        updated_at: "2026-05-03T00:01:00Z",
        completed_at: "2026-05-03T00:01:00Z",
      },
      latest_outcome: null,
      audit_events: [],
    });
    renderWithClient(<ProjectActionInboxPage />);

    expect((await screen.findAllByText("fixture.external_action")).length).toBeGreaterThan(0);
    expect(screen.getByText(/No outcome recorded yet/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Mark resolved" }));

    await waitFor(() => {
      expect(projectsApi.recordOperationalOutcome).toHaveBeenCalledWith("proj-123", "501", {
        status: "resolved",
        summary: "Manually marked resolved from Action Inbox.",
        external_ref: { system: "fixture", label: "Task EXT-501" },
        metadata: { source_surface: "action_inbox" },
      });
    });
  });

  it("syncs an execution outcome through the connector API helper", async () => {
    const user = userEvent.setup();
    renderWithClient(<ProjectActionInboxPage />);

    expect(await screen.findByRole("button", { name: "Sync connector outcome" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sync connector outcome" }));

    await waitFor(() => {
      expect(projectsApi.syncOperationalOutcome).toHaveBeenCalledWith("proj-123", "501");
    });
    expect(await screen.findByText("Connector outcome synced: resolved")).toBeInTheDocument();
    expect(screen.queryByText(/do-not-render/)).not.toBeInTheDocument();
  });

  it("retries a failed execution through the governed retry API", async () => {
    const user = userEvent.setup();
    projectsApi.getOperationalAction.mockResolvedValue({
      ...primaryActionProposal,
      status: "failed",
      latest_execution: {
        execution_id: "501",
        project_id: "proj-123",
        proposal_id: "20",
        change_id: "101",
        connector_id: "fixture.external_action",
        status: "retryable",
        dry_run_result: { redacted_payload_preview: { target_binding_id: "fixture.owner-task" } },
        result: { target_binding_id: "fixture.owner-task" },
        external_ref: { system: "fixture", label: "Task EXT-501", secret_token: "do-not-render" },
        affected_paths: [],
        error_detail: "Fixture connector simulated retryable.",
        idempotency_key: "idem-501",
        attempt_count: 1,
        created_at: "2026-05-03T00:01:00Z",
        updated_at: "2026-05-03T00:01:00Z",
        completed_at: "2026-05-03T00:01:00Z",
      },
      latest_outcome: null,
      audit_events: [],
    });
    renderWithClient(<ProjectActionInboxPage />);

    expect(await screen.findByRole("button", { name: "Retry execution" })).toBeInTheDocument();
    expect(screen.getByText("Attempt count")).toBeInTheDocument();
    expect(screen.getByText("Target binding")).toBeInTheDocument();
    expect(screen.getByText("fixture.owner-task")).toBeInTheDocument();
    expect(screen.getByText("Error detail")).toBeInTheDocument();
    expect(screen.getByText("Fixture connector simulated retryable.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry execution" }));

    await waitFor(() => {
      expect(projectsApi.retryOperationalExecution).toHaveBeenCalledWith("proj-123", "501", {
        comment: "Retried from Action Inbox.",
      });
    });
    expect(await screen.findByText("Retry submitted: applied")).toBeInTheDocument();
    expect(screen.queryByText(/do-not-render/)).not.toBeInTheDocument();
  });

  it("filters and renders a market-intelligence action without scenario-specific UI", async () => {
    const user = userEvent.setup();
    projectsApi.listOperationalActions.mockResolvedValue({
      total_count: 2,
      items: [primaryActionProposal, marketIntelProposal],
    });
    projectsApi.getOperationalAction.mockImplementation((_projectId: string, proposalId: string) => {
      if (proposalId === "21") return Promise.resolve(marketIntelProposal);
      return Promise.resolve(primaryActionProposal);
    });

    renderWithClient(<ProjectActionInboxPage />);

    expect(await screen.findByRole("heading", { name: "Action Inbox" })).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Pack"), "market_intelligence");
    await user.selectOptions(screen.getByLabelText("Entity"), "Aurora Sparkling Tea");
    await user.selectOptions(screen.getByLabelText("Source"), "Authorized social feed");
    await user.selectOptions(screen.getByLabelText("Outcome"), "escalated");

    await waitFor(() => {
      expect(screen.getAllByText("Generate competitor launch brief").length).toBeGreaterThan(0);
      expect(screen.queryByText("Notify CSM and create escalation note")).not.toBeInTheDocument();
    });
    expect(screen.getByText("Launch evidence should be reviewed before any report is published.")).toBeInTheDocument();
    expect(screen.getByText("market_intelligence · Authorized social feed")).toBeInTheDocument();
    expect(screen.getByText("Analyst requested a deeper source review.")).toBeInTheDocument();
    expect(screen.queryByText(/do-not-render/)).not.toBeInTheDocument();
  });

  it("starts a Work Run from an approved Work Run proposal through the intent API", async () => {
    const user = userEvent.setup();
    const workRunProposal: OperationalActionProposalRecord = {
      ...marketIntelProposal,
      action_type: "start_work_run_report",
      status: "applied",
      latest_execution: null,
      latest_outcome: null,
    };
    projectsApi.listOperationalActions.mockResolvedValue({
      total_count: 1,
      items: [workRunProposal],
    });
    projectsApi.getOperationalAction.mockResolvedValue(workRunProposal);

    renderWithClient(<ProjectActionInboxPage />);

    await screen.findAllByText("Generate competitor launch brief");
    await user.click(screen.getByRole("button", { name: "Start Work Run" }));

    await waitFor(() => {
      expect(projectsApi.getOperationalActionWorkRunIntent).toHaveBeenCalledWith("proj-123", "21");
      expect(projectsApi.createWorkRun).toHaveBeenCalledWith("proj-123", {
        project_id: "proj-123",
        requested_by: "dashboard",
        requested_via_agent_id: "keeper:proj-123",
        backend: "codex",
        run_kind: "market_intelligence_report",
        network_mode: "disabled",
        prompt: "Generate a cited report.",
        acceptance_criteria: ["Do not publish."],
        target_paths: [],
      });
    });
    expect(screen.getByText("Work Run started: work-run-21")).toBeInTheDocument();
  });

  it("approves a target-bound proposal with a generic compatible binding", async () => {
    const user = userEvent.setup();
    const publishProposal: OperationalActionProposalRecord = {
      ...marketIntelProposal,
      proposal_id: "22",
      change_id: "103",
      action_type: "propose_publish_report",
      status: "pending",
      latest_execution: null,
      latest_outcome: null,
      payload: {
        artifact_kind: "report",
        publish_policy: "separate_approval_required",
        requires_review_before_publish: true,
        requires_target_binding: true,
        connector_action: "publish_artifact",
      },
    };
    projectsApi.listOperationalActions.mockResolvedValue({
      total_count: 1,
      items: [publishProposal],
    });
    projectsApi.getOperationalAction.mockResolvedValue(publishProposal);

    renderWithClient(<ProjectActionInboxPage />);

    await screen.findAllByText("Generate competitor launch brief");
    expect(screen.queryByRole("button", { name: "Approve change" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject change" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Approve with selected target binding" }));

    await waitFor(() => {
      expect(projectsApi.getConnectors).toHaveBeenCalledWith("proj-123");
      expect(projectsApi.reviewChange).toHaveBeenCalledWith("proj-123", "103", {
        approved: true,
        target_binding_id: "fixture.publish.default",
      });
    });
  });

  it("does not offer target bindings that are missing required credential handles", async () => {
    const publishProposal: OperationalActionProposalRecord = {
      ...marketIntelProposal,
      proposal_id: "22",
      change_id: "103",
      action_type: "propose_publish_report",
      status: "pending",
      latest_execution: null,
      latest_outcome: null,
      payload: {
        artifact_kind: "report",
        publish_policy: "separate_approval_required",
        requires_review_before_publish: true,
        requires_target_binding: true,
        connector_action: "publish_artifact",
      },
    };
    projectsApi.getConnectors.mockResolvedValue({
      connectors: [
        {
          connector_id: "fixture.publish",
          connector_type: "publish",
          display_name: "Fixture Publish",
          capabilities: ["fixture.publish.create"],
          supports_dry_run: true,
          supports_idempotency: true,
          supports_status_sync: true,
          external_write: true,
          credential_classes: ["fixture_handle"],
        },
      ],
      installations: [],
      target_bindings: [
        {
          binding_id: "fixture.publish.missing-credential",
          project_id: "proj-123",
          connector_id: "fixture.publish",
          capability_id: "fixture.publish.create",
          target_type: "fixture_publish_space",
          target_ref: { channel: "fixture.default" },
          display_name: "Fixture publish target without credential",
          allowed_actions: ["publish_artifact"],
          approval_policy_ref: "default.business_action",
          credential_ref: null,
          credential_attached: false,
          credential_handle_fingerprint: null,
          credential_label: null,
          enabled: true,
        },
      ],
      source_bindings: [],
      boundary_notes: [],
    });
    projectsApi.listOperationalActions.mockResolvedValue({
      total_count: 1,
      items: [publishProposal],
    });
    projectsApi.getOperationalAction.mockResolvedValue(publishProposal);

    renderWithClient(<ProjectActionInboxPage />);

    await screen.findAllByText("Generate competitor launch brief");
    expect(await screen.findByText("No compatible target bindings")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve with selected target binding" })).toBeDisabled();
    expect(projectsApi.reviewChange).not.toHaveBeenCalled();
  });
});

function renderWithClient(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}
