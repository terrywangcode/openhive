import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import {
  MobileReviewQueueList,
  MobileScoutsList,
  ProjectConsoleMap,
  ProjectAgentCard,
  ReviewQueueActionCell,
  ReviewQueueDetailPanel,
  ScoutGroupCell,
  ScoutSkillsCell,
} from "./project-detail-client-page";
import type { AgentStatus, SignalRecord, InstalledSkillAssignmentInfo, ScoutInfo } from "@/types/api";

const scout: ScoutInfo = {
  agent_id: "scout:operations-review:very-long-identifier",
  channel_id: "channel-001",
  group_id: "oc_very_long_group_identifier_for_wrapping_checks",
  group_name: "Open Workspace Operations Review - Extended Coordination And Runbook Verification",
  group_type: "client",
  role_description: "Coordinate longer-running operations reviews, summarize outstanding items, and keep the workflow aligned across the full transcript.",
  status: "active",
  installed_skills: [
    "intent-classifier",
    "workflow-summarizer",
    "handoff-recommendations",
  ],
  installed_skill_assignments: [
    { name: "intent-classifier", version: "1.0.0", source: "builtin" },
    { name: "workflow-summarizer", version: "2.1.0", source: "project-local" },
    { name: "handoff-recommendations", version: "3.0.0", source: "builtin" },
  ],
  created_at: "2026-04-15T00:00:00Z",
};

const feedbackItem: SignalRecord = {
  signal_id: "fb-001",
  project_id: "proj-001",
  group_id: "oc_grp1",
  raw_content: "App keeps crashing on startup when the operator opens the settings drawer after login.",
  signal_type: "bug_report",
  severity: "high",
  status: "pending",
  created_at: "2026-04-15T09:00:00Z",
  processed_at: null,
};

const keeper: AgentStatus = {
  agent_id: "keeper:xiaomi_auto_sentiment_monitor",
  agent_type: "keeper",
  status: "active",
  last_active: null,
  error_message: null,
};

const keeperAssignments: InstalledSkillAssignmentInfo[] = [
  { name: "project-planner", version: "1.3.0", source: "builtin" },
  { name: "route-review", version: "0.9.0", source: "project-local" },
];

const manyKeeperAssignments: InstalledSkillAssignmentInfo[] = Array.from({ length: 120 }, (_, index) => ({
  name: `skill-${String(index + 1).padStart(3, "0")}`,
  version: `1.0.${index + 1}`,
  source: index % 5 === 0 ? "project-local" : "builtin",
}));

function renderWithDashboardLanguage(ui: React.ReactElement) {
  return render(<DashboardLanguageProvider>{ui}</DashboardLanguageProvider>);
}

describe("ScoutGroupCell", () => {
  it("wraps long group names and role descriptions instead of truncating them", () => {
    renderWithDashboardLanguage(<ScoutGroupCell scout={scout} />);

    const groupName = screen.getByText(/Open Workspace Operations Review/i);
    const roleDescription = screen.getByText(/Coordinate longer-running operations reviews/i);

    expect(groupName).toHaveClass("[overflow-wrap:anywhere]");
    expect(roleDescription).toHaveClass("[overflow-wrap:anywhere]");
  });
});

describe("ScoutSkillsCell", () => {
  it("renders version and source badges for installed skills and breaks long group ids", () => {
    renderWithDashboardLanguage(<ScoutSkillsCell scout={scout} />);

    const skillBadge = screen.getByText("intent-classifier v1.0.0");
    const projectLocalBadge = screen.getByText("Project-local");
    const groupId = screen.getByText(/oc_very_long_group_identifier_for_wrapping_checks/i);

    expect(skillBadge).toHaveClass("[overflow-wrap:anywhere]");
    expect(projectLocalBadge).toBeInTheDocument();
    expect(groupId).toHaveClass("break-all");
  });
});

describe("ReviewQueueActionCell", () => {
  it("renders a visible review action for each queue row", () => {
    renderWithDashboardLanguage(
      <ReviewQueueActionCell
        active={false}
        onReview={() => {}}
      />,
    );

    expect(screen.getByRole("button", { name: "Review item" })).toBeInTheDocument();
  });
});

describe("MobileReviewQueueList", () => {
  it("renders a stacked mobile card with explicit review action", () => {
    renderWithDashboardLanguage(
      <MobileReviewQueueList
        items={[feedbackItem]}
        activeFeedbackId={null}
        onReview={() => {}}
      />,
    );

    expect(screen.getByText(feedbackItem.raw_content)).toBeInTheDocument();
    expect(screen.getByText(feedbackItem.group_id)).toHaveClass("break-all");
    expect(screen.getByRole("button", { name: "Review item" })).toBeInTheDocument();
  });
});

describe("ProjectAgentCard", () => {
  it("shows keeper skill badges with versions and sources on the project detail page", () => {
    renderWithDashboardLanguage(
      <ProjectAgentCard
        agent={keeper}
        installedSkillAssignments={keeperAssignments}
      />,
    );

    expect(screen.getByText("project-planner v1.3.0")).toBeInTheDocument();
    expect(screen.getByText("route-review v0.9.0")).toBeInTheDocument();
    expect(screen.getByText("Project-local")).toBeInTheDocument();
    expect(screen.getByText("Keeper")).toBeInTheDocument();
  });

  it("switches to a compact searchable skill browser when an agent has a large skill set", async () => {
    const user = userEvent.setup();

    renderWithDashboardLanguage(
      <ProjectAgentCard
        agent={keeper}
        installedSkillAssignments={manyKeeperAssignments}
      />,
    );

    expect(screen.getByText("120 skills")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Show all 120 skills" })).toBeInTheDocument();
    expect(screen.queryByText("skill-120 v1.0.120")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Show all 120 skills" }));

    expect(screen.getByRole("button", { name: "Collapse skills" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByPlaceholderText("Search skill name, version, or source")).toBeInTheDocument();
    expect(screen.getByText("Showing 120 of 120")).toBeInTheDocument();
    expect(screen.getByText("skill-120 v1.0.120")).toBeInTheDocument();

    await user.type(screen.getByPlaceholderText("Search skill name, version, or source"), "skill-120");

    expect(screen.getByText("Showing 1 of 120")).toBeInTheDocument();
    expect(screen.getByText("skill-120 v1.0.120")).toBeInTheDocument();
    expect(screen.queryByText("skill-119 v1.0.119")).not.toBeInTheDocument();
  });
});

describe("MobileScoutsList", () => {
  it("renders Scout cards without table-only layout on narrow screens", () => {
    renderWithDashboardLanguage(<MobileScoutsList scouts={[scout]} />);

    expect(screen.getByText(scout.group_name)).toBeInTheDocument();
    expect(screen.getByText(scout.group_id)).toHaveClass("break-all");
    expect(screen.getByText("intent-classifier v1.0.0")).toBeInTheDocument();
  });
});

describe("ReviewQueueDetailPanel", () => {
  it("shows full signal context and linked operator next steps", () => {
    renderWithDashboardLanguage(
      <ReviewQueueDetailPanel
        item={feedbackItem}
        projectId="proj-001"
      />,
    );

    expect(screen.getByRole("heading", { name: "Selected review item" })).toBeInTheDocument();
    expect(screen.getByText(feedbackItem.raw_content)).toBeInTheDocument();
    expect(screen.getByText(feedbackItem.group_id)).toHaveClass("break-all");
    expect(screen.getByRole("link", { name: "Open sessions" })).toHaveAttribute(
      "href",
      "/projects/proj-001/sessions",
    );
    expect(screen.getByRole("link", { name: "Open audit" })).toHaveAttribute(
      "href",
      "/audit?scope=project&projectId=proj-001",
    );
  });
});

describe("ProjectConsoleMap", () => {
  it("surfaces monitoring and configuration as first-class overview launch points", () => {
    renderWithDashboardLanguage(<ProjectConsoleMap projectId="proj-001" />);

    expect(screen.getByRole("link", { name: "Monitoring" })).toHaveAttribute(
      "href",
      "/projects/proj-001/usage",
    );
    expect(screen.getByRole("link", { name: "Configuration" })).toHaveAttribute(
      "href",
      "/projects/proj-001/settings",
    );
    expect(screen.getByRole("link", { name: "Pair Keeper" })).toHaveAttribute(
      "href",
      "#keeper-pairing",
    );
  });
});
