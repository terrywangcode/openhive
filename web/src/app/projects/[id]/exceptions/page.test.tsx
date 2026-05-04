import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ProjectExceptionsPage from "./page";
import type { OperationalActionProposalPage, ProjectDetail } from "@/types/api";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "proj-123" }),
  usePathname: () => "/projects/proj-123/exceptions",
}));

const { projectsApi } = vi.hoisted(() => ({
  projectsApi: {
    get: vi.fn(),
    listOperationalActions: vi.fn(),
    getOperationalAction: vi.fn(),
    reviewChange: vi.fn(),
    recordOperationalOutcome: vi.fn(),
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

const actionPage: OperationalActionProposalPage = {
  total_count: 1,
  items: [
    {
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
    },
  ],
};

beforeEach(() => {
  vi.clearAllMocks();
  projectsApi.get.mockResolvedValue(project);
  projectsApi.listOperationalActions.mockResolvedValue(actionPage);
  projectsApi.getOperationalAction.mockResolvedValue({
    ...actionPage.items[0],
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
});

describe("ProjectExceptionsPage", () => {
  it("renders operational evidence, policy, and approval controls", async () => {
    renderWithClient(<ProjectExceptionsPage />);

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
    renderWithClient(<ProjectExceptionsPage />);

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
      ...actionPage.items[0],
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
    renderWithClient(<ProjectExceptionsPage />);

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
});

function renderWithClient(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}
