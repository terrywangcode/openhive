import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import {
  ReviewQueueActionCell,
  ReviewQueueDetailPanel,
  ScoutGroupCell,
  ScoutSkillsCell,
} from "./project-detail-client-page";
import type { FeedbackRecord, ScoutInfo } from "@/types/api";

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

const feedbackItem: FeedbackRecord = {
  feedback_id: "fb-001",
  project_id: "proj-001",
  group_id: "oc_grp1",
  raw_content: "App keeps crashing on startup when the operator opens the settings drawer after login.",
  feedback_type: "bug_report",
  severity: "high",
  status: "pending",
  created_at: "2026-04-15T09:00:00Z",
  processed_at: null,
};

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

describe("ReviewQueueDetailPanel", () => {
  it("shows full feedback context and linked operator next steps", () => {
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
