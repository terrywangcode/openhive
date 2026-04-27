import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { GovernedChangeReviewPanel } from "./governed-change-review-panel";
import type { ChangeRecord } from "@/types/api";

const pendingChange: ChangeRecord = {
  change_id: "chg-001",
  project_id: "proj-001",
  related_run_id: "run-001",
  agent_id: "keeper:proj-001",
  agent_role: "keeper",
  agent_name: "Keeper",
  summary: "Update guided sample copy",
  diff_summary: "Renames the sample action and refreshes onboarding text.",
  rationale: "Align dashboard copy with the real guided sample flow.",
  created_at: "2026-04-01T10:00:00Z",
  status: "pending",
  reviewed_by: null,
  reviewed_at: null,
};

describe("GovernedChangeReviewPanel", () => {
  it("confirms approvals before calling onApprove", async () => {
    const user = userEvent.setup();
    const onApprove = vi.fn();

    render(
      <GovernedChangeReviewPanel
        change={pendingChange}
        projectId="proj-001"
        onApprove={onApprove}
        onReject={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Approve change" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Approve governed change" })).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Approve change" }));
    expect(onApprove).toHaveBeenCalledTimes(1);
  });

  it("lets reviewers cancel a rejection dialog safely", async () => {
    const user = userEvent.setup();
    const onReject = vi.fn();

    render(
      <GovernedChangeReviewPanel
        change={pendingChange}
        projectId="proj-001"
        onApprove={vi.fn()}
        onReject={onReject}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Reject change" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("The governed change stays closed without mutating the project workspace.")).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(onReject).not.toHaveBeenCalled();
  });
});
