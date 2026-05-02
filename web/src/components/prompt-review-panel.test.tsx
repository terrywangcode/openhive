import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PromptReviewPanel } from "./prompt-review-panel";
import type { PromptTestRecord } from "@/types/api";

const tests: PromptTestRecord[] = [
  {
    test_id: "test-1",
    project_id: "proj-1",
    pipeline_id: "pipeline:proj-1",
    run_at: "2026-04-04T10:00:00Z",
    production_prompt: "Summarize recent project activity.",
    shadow_prompt: "Summarize recent project activity and call out blockers.",
    input_sample: ["Input A", "Input B"],
    production_output: ["Prod A", "Prod B"],
    shadow_output: ["Shadow A", "Prod B"],
    diff_count: 1,
    total_count: 2,
    status: "pending",
    created_at: "2026-04-04T10:05:00Z",
  },
  {
    test_id: "test-2",
    project_id: "proj-1",
    pipeline_id: "pipeline:proj-1",
    run_at: "2026-04-03T08:30:00Z",
    production_prompt: "Classify risk.",
    shadow_prompt: "Classify risk with urgency.",
    input_sample: ["Input C"],
    production_output: ["Prod C"],
    shadow_output: ["Prod C"],
    diff_count: 0,
    total_count: 1,
    status: "approved",
    created_at: "2026-04-03T08:45:00Z",
  },
];

describe("PromptReviewPanel", () => {
  it("renders review metrics and pending decision actions", () => {
    render(
      <PromptReviewPanel
        tests={tests}
        selectedTestId="test-1"
        onSelectTest={vi.fn()}
        onApprove={vi.fn()}
        onReject={vi.fn()}
        busy={false}
      />,
    );

    expect(screen.getByText("Prompt decisions")).toBeInTheDocument();
    expect(screen.getByText("Changed outputs")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve and promote" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject candidate" })).toBeInTheDocument();
  });

  it("shows changed samples first and can expand to all samples", async () => {
    const user = userEvent.setup();
    render(
      <PromptReviewPanel
        tests={tests}
        selectedTestId="test-1"
        onSelectTest={vi.fn()}
        onApprove={vi.fn()}
        onReject={vi.fn()}
        busy={false}
      />,
    );

    expect(screen.getByText("Sample 1")).toBeInTheDocument();
    expect(screen.queryByText("Sample 2")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Showing changed only" }));

    expect(screen.getByText("Sample 2")).toBeInTheDocument();
  });

  it("calls onApprove for the selected pending test", async () => {
    const user = userEvent.setup();
    const onApprove = vi.fn();

    render(
      <PromptReviewPanel
        tests={tests}
        selectedTestId="test-1"
        onSelectTest={vi.fn()}
        onApprove={onApprove}
        onReject={vi.fn()}
        busy={false}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Approve and promote" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Approve prompt promotion" })).toBeInTheDocument();

    await user.click(within(dialog).getAllByRole("button", { name: "Approve and promote" })[0]!);
    expect(onApprove).toHaveBeenCalledWith("test-1");
  });

  it("keeps the confirmation open and surfaces approval failures", async () => {
    const user = userEvent.setup();
    const onApprove = vi.fn().mockRejectedValue(new Error("Pipeline config is missing."));

    render(
      <PromptReviewPanel
        tests={tests}
        selectedTestId="test-1"
        onSelectTest={vi.fn()}
        onApprove={onApprove}
        onReject={vi.fn()}
        busy={false}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Approve and promote" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getAllByRole("button", { name: "Approve and promote" })[0]!);

    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Pipeline config is missing.");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("opens a rejection confirmation before calling onReject", async () => {
    const user = userEvent.setup();
    const onReject = vi.fn();

    render(
      <PromptReviewPanel
        tests={tests}
        selectedTestId="test-1"
        onSelectTest={vi.fn()}
        onApprove={vi.fn()}
        onReject={onReject}
        busy={false}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Reject candidate" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("The current production prompt stays in place for this pipeline.")).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(onReject).not.toHaveBeenCalled();
  });
});
