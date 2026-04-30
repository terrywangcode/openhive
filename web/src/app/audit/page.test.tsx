import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { DASHBOARD_LANGUAGE_STORAGE_KEY } from "@/lib/dashboard-language";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import { SAMPLE_PROJECT_ID } from "@/lib/sample-workspace";
import { normalizeAuditScope, resolveEffectiveAuditProjectId } from "./page-state";
import { AuditInspectorPanel, AuditMobileRecordList, getAuditStatusLabel } from "./audit-records";
import type { ChangeRecord, ProjectSummary } from "@/types/api";

const baseChange: ChangeRecord = {
  change_id: "chg-1",
  project_id: "proj-001",
  agent_id: "keeper:proj-001:very-long-agent-identifier-with-extra-context",
  change_type: "config_update",
  description: "BLOCKED discover_capabilities: Role whitelist: tool 'discover_capabilities' is not permitted for Keeper agents.",
  triggered_by: "keeper",
  status: "failed",
  diff_content: "@@ old\n+new",
  created_at: "2026-04-10T09:00:00Z",
  applied_at: null,
  related_run_id: "run-001",
  related_trace_id: "trace-001",
};

describe("AuditInspectorPanel", () => {
  it("splits long selected-event descriptions into a compact headline and detail block", () => {
    render(<AuditInspectorPanel change={baseChange} />);

    expect(screen.getByText("Failed")).toBeInTheDocument();

    const title = screen.getByRole("heading", {
      name: /BLOCKED discover_capabilities:/i,
      level: 2,
    });
    expect(title).toHaveClass("max-w-full");
    expect(title).toHaveClass("text-[0.82rem]");
    expect(title).toHaveClass("font-medium");
    expect(title.parentElement).toHaveClass("w-full");
    expect(title.parentElement).toHaveClass("rounded-[1rem]");
    expect(title.parentElement).toHaveClass("space-y-2.5");
    expect(title).toHaveClass("whitespace-pre-wrap");
    expect(title).toHaveClass("break-words");
    const details = screen.getByText(/Role whitelist: tool 'discover_capabilities' is not permitted/i);
    expect(details.parentElement).toHaveClass("rounded-[1rem]");
    expect(details).toHaveClass(
      "whitespace-pre-wrap",
    );
    expect(details).toHaveClass("break-words");

    const agentId = screen.getByText(baseChange.agent_id);
    expect(agentId).toHaveClass("break-all");
  });

  it("wraps non-mono inspector values inside summary cards", () => {
    render(<AuditInspectorPanel change={baseChange} />);

    const scopeValue = screen.getByText(baseChange.project_id!);
    expect(scopeValue).toHaveClass("[overflow-wrap:anywhere]");
    expect(scopeValue.parentElement).toHaveClass("min-w-0");
  });

  it("renders a mobile-friendly diff payload block", () => {
    render(<AuditInspectorPanel change={baseChange} />);

    expect(screen.getByText("2 lines")).toBeInTheDocument();
    expect(screen.getByText(/Wrapped on small screens/i)).toBeInTheDocument();

    const diffLine = screen.getByText("@@ old");
    expect(diffLine).toHaveClass("whitespace-pre-wrap");
    expect(diffLine).toHaveClass("break-words");
  });

  it("uses centralized translated labels for non-English locales", () => {
    window.localStorage.setItem(DASHBOARD_LANGUAGE_STORAGE_KEY, "zh-CN");

    render(
      <DashboardLanguageProvider
        initialResolvedLanguage={{ preference: "zh-CN", effective: "zh-CN", source: "explicit" }}
      >
        <AuditInspectorPanel change={baseChange} />
      </DashboardLanguageProvider>,
    );

    expect(screen.getByText("失败")).toBeInTheDocument();
    expect(screen.getByText("2 行")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "打开" })).toHaveLength(2);

    window.localStorage.removeItem(DASHBOARD_LANGUAGE_STORAGE_KEY);
  });

  it("renders structured skill assignment audit details when the payload is a skill mutation", () => {
    const skillChange: ChangeRecord = {
      ...baseChange,
      change_id: "chg-skill-1",
      change_type: "skill_update",
      description: "Removed skill 'intent-classifier' for scout in project 'proj-001'.",
      diff_content: JSON.stringify({
        event_type: "skill_assignment_remove",
        target_agent_role: "scout",
        group_id: "oc_grp1",
        skill_name: "intent-classifier",
        requested_version: null,
        version: "1.0.0",
        source: "builtin",
        previous_version: "1.0.0",
        previous_source: "builtin",
        install_mode: "catalog",
        override_reason: null,
        message: "Skill 'intent-classifier' removed from Scout oc_grp1.",
      }),
    };

    render(<AuditInspectorPanel change={skillChange} />);

    expect(screen.getByText("Remove")).toBeInTheDocument();
    expect(screen.getByText("Group oc_grp1")).toBeInTheDocument();
    expect(screen.getAllByText("Built-in").length).toBeGreaterThan(0);
    expect(screen.getByText("Current 1.0.0")).toBeInTheDocument();
  });

  it("shows governed change review actions for pending project-scoped changes", () => {
    render(
      <AuditInspectorPanel
        change={{ ...baseChange, status: "pending", project_id: "proj-001" }}
        onApprove={vi.fn()}
        onReject={vi.fn()}
      />
    );

    expect(screen.getByRole("button", { name: "Approve change" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject change" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open in audit" })).toHaveAttribute(
      "href",
      "/audit?scope=project&projectId=proj-001&changeId=chg-1",
    );
  });

  it("shows retry actions for failed governed project-scoped changes", () => {
    render(
      <AuditInspectorPanel
        change={{ ...baseChange, status: "failed", project_id: "proj-001" }}
        onApprove={vi.fn()}
        onReject={vi.fn()}
      />
    );

    expect(screen.getByRole("button", { name: "Retry apply" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject change" })).toBeInTheDocument();
  });
});

describe("AuditMobileRecordList", () => {
  it("renders compact mobile cards and keeps the Queen run action available", () => {
    const queenChange: ChangeRecord = {
      ...baseChange,
      change_id: "chg-2",
      project_id: null,
      agent_id: "queen:__platform__",
      triggered_by: "system",
      related_run_id: "queen-run-1",
      related_trace_id: "trace-queen-1",
    };

    render(
      <AuditMobileRecordList
        changes={[baseChange, queenChange]}
        activeChangeId={queenChange.change_id}
        onSelect={vi.fn()}
      />,
    );

    expect(screen.getAllByText(/BLOCKED discover_capabilities/i)).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Open run" })).toHaveAttribute(
      "href",
      "/admin?queenRun=queen-run-1",
    );
  });
});

describe("getAuditStatusLabel", () => {
  it("maps audit statuses through the shared catalog", () => {
    expect(getAuditStatusLabel("en", "pending")).toBe("Pending");
    expect(getAuditStatusLabel("zh-CN", "failed")).toBe("失败");
  });
});

describe("audit page normalization", () => {
  const projects: ProjectSummary[] = [
    {
      project_id: "proj-001",
      project_name: "A",
      status: "active",
      pm_user_id: "pm-a",
      keeper_status: "active",
      scout_count: 1,
      pipeline_status: null,
      today_signal_count: 0,
      pending_signal_count: 0,
      created_at: "2026-04-10T00:00:00Z",
    },
    {
      project_id: "proj-002",
      project_name: "B",
      status: "active",
      pm_user_id: "pm-b",
      keeper_status: "idle",
      scout_count: 2,
      pipeline_status: "running",
      today_signal_count: 1,
      pending_signal_count: 1,
      created_at: "2026-04-11T00:00:00Z",
    },
  ];

  it("normalizes platform scope back to project for non-admin viewers", () => {
    expect(normalizeAuditScope("platform", false)).toBe("project");
    expect(normalizeAuditScope("platform", true)).toBe("platform");
  });

  it("requires an explicit project selection instead of falling back to the first project", () => {
    expect(resolveEffectiveAuditProjectId({
      scope: "project",
      explicitProjectId: "",
      projectIdParam: null,
      projects,
    })).toBe("");
  });

  it("keeps a valid explicit or sample project selection and clears stale ids", () => {
    expect(resolveEffectiveAuditProjectId({
      scope: "project",
      explicitProjectId: SAMPLE_PROJECT_ID,
      projectIdParam: null,
      projects: [],
    })).toBe(SAMPLE_PROJECT_ID);

    expect(resolveEffectiveAuditProjectId({
      scope: "project",
      explicitProjectId: "",
      projectIdParam: "proj-002",
      projects,
    })).toBe("proj-002");

    expect(resolveEffectiveAuditProjectId({
      scope: "project",
      explicitProjectId: "missing-project",
      projectIdParam: null,
      projects,
    })).toBe("");
  });

});
