import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { ScoutGroupCell, ScoutSkillsCell } from "./project-detail-client-page";
import type { ScoutInfo } from "@/types/api";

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
  created_at: "2026-04-15T00:00:00Z",
};

describe("ScoutGroupCell", () => {
  it("wraps long group names and role descriptions instead of truncating them", () => {
    render(<ScoutGroupCell scout={scout} />);

    const groupName = screen.getByText(/Open Workspace Operations Review/i);
    const roleDescription = screen.getByText(/Coordinate longer-running operations reviews/i);

    expect(groupName).toHaveClass("[overflow-wrap:anywhere]");
    expect(roleDescription).toHaveClass("[overflow-wrap:anywhere]");
  });
});

describe("ScoutSkillsCell", () => {
  it("wraps long installed-skills text and breaks long group ids", () => {
    render(<ScoutSkillsCell scout={scout} />);

    const skills = screen.getByText(/intent-classifier, workflow-summarizer, handoff-recommendations/i);
    const groupId = screen.getByText(/oc_very_long_group_identifier_for_wrapping_checks/i);

    expect(skills).toHaveClass("[overflow-wrap:anywhere]");
    expect(groupId).toHaveClass("break-all");
  });
});
