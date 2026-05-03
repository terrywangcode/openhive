import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import type { ReactElement } from "react";
import userEvent from "@testing-library/user-event";
import { ChangeDiff } from "./change-diff";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type { ChangeRecord } from "@/types/api";

const baseChange: ChangeRecord = {
  change_id: "1",
  project_id: "proj1",
  agent_id: "keeper:proj1",
  change_type: "config_update",
  description: "Update prompt template",
  triggered_by: "keeper",
  status: "applied",
  diff_content: "--- old\n+++ new\n-old line\n+new line",
  created_at: "2026-03-01T10:00:00Z",
  applied_at: null,
};

function renderWithLanguage(ui: ReactElement) {
  return render(<DashboardLanguageProvider>{ui}</DashboardLanguageProvider>);
}

describe("ChangeDiff", () => {
  it("renders description and change_type badge", () => {
    renderWithLanguage(<ChangeDiff change={baseChange} />);
    expect(screen.getByText("Update prompt template")).toBeInTheDocument();
    expect(screen.getByText("config update")).toBeInTheDocument();
  });

  it("renders triggered_by and status", () => {
    renderWithLanguage(<ChangeDiff change={baseChange} />);
    expect(screen.getByText(/Keeper/)).toBeInTheDocument();
    expect(screen.getByText("applied")).toBeInTheDocument();
  });

  it("renders validator-triggered changes", () => {
    renderWithLanguage(<ChangeDiff change={{ ...baseChange, triggered_by: "validator" }} />);
    expect(screen.getByText(/Validator/)).toBeInTheDocument();
  });

  it("renders admin-triggered changes", () => {
    renderWithLanguage(<ChangeDiff change={{ ...baseChange, triggered_by: "admin" }} />);
    expect(screen.getByText(/Admin/)).toBeInTheDocument();
  });

  it("renders suppressed statuses", () => {
    renderWithLanguage(<ChangeDiff change={{ ...baseChange, status: "suppressed" }} />);
    expect(screen.getByText("suppressed")).toBeInTheDocument();
  });

  it("shows diff toggle when diff_content is present", () => {
    renderWithLanguage(<ChangeDiff change={baseChange} />);
    expect(screen.getByText(/show diff/)).toBeInTheDocument();
  });

  it("expands diff on click", async () => {
    renderWithLanguage(<ChangeDiff change={baseChange} />);
    const toggle = screen.getByRole("button");
    await userEvent.click(toggle);
    expect(screen.getByText(/hide diff/)).toBeInTheDocument();
    expect(screen.getByText("+new line")).toBeInTheDocument();
  });

  it("collapses diff on second click", async () => {
    renderWithLanguage(<ChangeDiff change={baseChange} />);
    const toggle = screen.getByRole("button");
    await userEvent.click(toggle);
    await userEvent.click(toggle);
    expect(screen.getByText(/show diff/)).toBeInTheDocument();
    expect(screen.queryByText("+new line")).not.toBeInTheDocument();
  });

  it("shows no diff toggle when diff_content is null", () => {
    const noDoc: ChangeRecord = { ...baseChange, diff_content: null };
    renderWithLanguage(<ChangeDiff change={noDoc} />);
    expect(screen.queryByText(/show diff/)).not.toBeInTheDocument();
  });

  it("shows applied_at timestamp when present", () => {
    const withApplied: ChangeRecord = {
      ...baseChange,
      applied_at: "2026-03-01T11:00:00Z",
    };
    renderWithLanguage(<ChangeDiff change={withApplied} />);
    // The applied_at section renders "· applied <date>" — at least 2 matches
    // for /applied/ (status badge + applied_at line). Check count >= 2.
    const matches = screen.getAllByText(/applied/);
    expect(matches.length).toBeGreaterThanOrEqual(2);
  });

  it("shows Queen run detail link when the change is tied to a Queen run", () => {
    const queenChange: ChangeRecord = {
      ...baseChange,
      project_id: null,
      agent_id: "queen:__platform__",
      triggered_by: "system",
      related_run_id: "queen-run-1",
      related_trace_id: "trace-queen-1",
    };
    renderWithLanguage(<ChangeDiff change={queenChange} />);
    const link = screen.getByRole("link", { name: "Open Queen run detail" });
    expect(link).toHaveAttribute("href", "/admin?queenRun=queen-run-1");
  });

  it("renders structured skill assignment summary for upgrade audits", async () => {
    const skillChange: ChangeRecord = {
      ...baseChange,
      change_type: "skill_update",
      description: "Updated skill 'project-planner' for keeper in project 'proj1'.",
      diff_content: JSON.stringify({
        event_type: "skill_assignment_upgrade",
        target_agent_role: "keeper",
        group_id: null,
        skill_name: "project-planner",
        requested_version: "2.0.0",
        version: "2.0.0",
        source: "project-local",
        previous_version: "1.0.0",
        previous_source: "project-local",
        install_mode: "override",
        override_reason: "Production fix",
        message: "Skill 'project-planner' upgraded to version 2.0.0 in Keeper.",
      }),
    };

    renderWithLanguage(<ChangeDiff change={skillChange} />);
    await userEvent.click(screen.getByRole("button"));

    expect(screen.getByText("Upgrade")).toBeInTheDocument();
    expect(screen.getByText("Previous 1.0.0")).toBeInTheDocument();
    expect(screen.getByText("Current 2.0.0")).toBeInTheDocument();
    expect(screen.getByText("Project-local")).toBeInTheDocument();
  });

  it("renders structured skill assignment summary for local-copy edit audits", async () => {
    const skillChange: ChangeRecord = {
      ...baseChange,
      change_type: "skill_update",
      description: "Edited skill 'project-planner' for keeper in project 'proj1'.",
      diff_content: JSON.stringify({
        event_type: "skill_assignment_edit",
        target_agent_role: "keeper",
        target_agent_id: "keeper:proj1",
        group_id: null,
        skill_name: "project-planner",
        template_name: "project-planner",
        version: "2.0.0",
        source: "project-local",
        local_state: "dirty",
        install_mode: "catalog",
        message: "Updated the materialized local copy for skill 'project-planner' on target agent keeper:proj1.",
      }),
    };

    renderWithLanguage(<ChangeDiff change={skillChange} />);
    await userEvent.click(screen.getByRole("button"));

    expect(screen.getByText("Edit")).toBeInTheDocument();
    expect(screen.getByText("Local copy changed")).toBeInTheDocument();
    expect(screen.getByText("Current 2.0.0")).toBeInTheDocument();
  });

  it("shows governed change review actions for pending changes and forwards callbacks", async () => {
    const onApproveChange = vi.fn();
    const onRejectChange = vi.fn();

    renderWithLanguage(
      <ChangeDiff
        change={{ ...baseChange, status: "pending" }}
        projectId="proj1"
        onApproveChange={onApproveChange}
        onRejectChange={onRejectChange}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Approve change" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Approve change" }));
    await userEvent.click(screen.getByRole("button", { name: "Reject change" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Reject change" }));

    expect(onApproveChange).toHaveBeenCalledTimes(1);
    expect(onRejectChange).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("link", { name: "Open in audit" })).toHaveAttribute(
      "href",
      "/audit?scope=project&projectId=proj1&changeId=1",
    );
  });

  it("shows retry actions for failed governed changes and forwards callbacks", async () => {
    const onApproveChange = vi.fn();
    const onRejectChange = vi.fn();

    renderWithLanguage(
      <ChangeDiff
        change={{ ...baseChange, status: "failed" }}
        projectId="proj1"
        onApproveChange={onApproveChange}
        onRejectChange={onRejectChange}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Retry apply" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Retry apply" }));
    await userEvent.click(screen.getByRole("button", { name: "Reject change" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Reject change" }));

    expect(onApproveChange).toHaveBeenCalledTimes(1);
    expect(onRejectChange).toHaveBeenCalledTimes(1);
  });

  it("renders valid customer operational action metadata", () => {
    renderWithLanguage(<ChangeDiff change={{
      ...baseChange,
      change_type: "business_action",
      status: "pending",
      description: "Renewal or churn risk detected",
      proposal_metadata: customerOperationalMetadata,
    }} />);

    expect(screen.getByText("Customer Exceptions")).toBeInTheDocument();
    expect(screen.getAllByText("Renewal or churn risk detected").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Acme Retail")).toBeInTheDocument();
    expect(screen.getByText(/pause expansion/)).toBeInTheDocument();
    expect(screen.getByText("Notify CSM and create escalation note")).toBeInTheDocument();
  });

  it("renders valid policy operational action metadata through the same card", () => {
    renderWithLanguage(<ChangeDiff change={{
      ...baseChange,
      change_type: "business_action",
      status: "pending",
      description: "Compliance deadline detected",
      proposal_metadata: policyOperationalMetadata,
    }} />);

    expect(screen.getByText("Policy Exceptions")).toBeInTheDocument();
    expect(screen.getAllByText("Compliance deadline detected").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Example Data Protection Bulletin")).toBeInTheDocument();
    expect(screen.getByText(/within 30 days/)).toBeInTheDocument();
    expect(screen.getByText("Assign compliance deadline review")).toBeInTheDocument();
  });

  it("falls back safely for malformed operational action metadata", () => {
    renderWithLanguage(<ChangeDiff change={{
      ...baseChange,
      change_type: "business_action",
      status: "pending",
      description: "Malformed business action",
      proposal_metadata: { proposal_schema: "operational_action.v1" },
    }} />);

    expect(screen.getByText("Operational action metadata unavailable")).toBeInTheDocument();
    expect(screen.getByText(/could not be rendered safely/)).toBeInTheDocument();
  });
});

const customerOperationalMetadata = {
  proposal_schema: "operational_action.v1",
  finding: {
    type: "churn_risk",
    title: "Renewal or churn risk detected",
    summary: "A customer indicates renewal or expansion risk that needs owner follow-up.",
    severity: "high",
    subject: { kind: "customer", label: "Acme Retail" },
    confidence: 0.86,
  },
  evidence_packet: {
    source_signal_ids: [1],
    refs: [{ ref_type: "signal", ref_id: "1", label: "Customer group signal" }],
    excerpts: [{ text: "If this is not fixed before renewal next week, we will pause expansion.", sender: "Morgan Lee" }],
    why_it_matters: "Renewal risk should be reviewed before the account owner misses the promised follow-up window.",
  },
  proposed_action: {
    type: "notify_owner",
    title: "Notify CSM and create escalation note",
    summary: "Record an approved escalation note for the customer owner to follow up before renewal.",
    target: { system: "openhive", label: "CSM follow-up" },
    payload: {},
    requires_approval: true,
  },
  display: {
    inbox_title: "Customer Exceptions",
    subject_label: "Customer",
    action_label: "Suggested action",
  },
  application: {
    type: "business_action",
    action: "record_approved_action",
    path: "actions/customer-signal-triage.md",
    mode: "append",
  },
};

const policyOperationalMetadata = {
  proposal_schema: "operational_action.v1",
  finding: {
    type: "deadline",
    title: "Compliance deadline detected",
    summary: "The policy text includes a deadline that needs owner review.",
    severity: "high",
    subject: { kind: "policy", label: "Example Data Protection Bulletin" },
    confidence: 0.84,
  },
  evidence_packet: {
    source_signal_ids: [2],
    refs: [{ ref_type: "signal", ref_id: "2", label: "Policy update fixture" }],
    excerpts: [{ text: "New reporting controls are required within 30 days of the effective date." }],
    why_it_matters: "Deadlines need a visible review action so the organization can assign ownership before the date passes.",
  },
  proposed_action: {
    type: "create_task_stub",
    title: "Assign compliance deadline review",
    summary: "Record a local compliance review note with the deadline evidence.",
    target: { system: "openhive", label: "Compliance review" },
    payload: {},
    requires_approval: true,
  },
  display: {
    inbox_title: "Policy Exceptions",
    subject_label: "Policy",
    action_label: "Review action",
  },
  application: {
    type: "business_action",
    action: "record_approved_action",
    path: "actions/policy-monitor.md",
    mode: "append",
  },
};
