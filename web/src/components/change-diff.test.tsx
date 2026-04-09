import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ChangeDiff } from "./change-diff";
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

describe("ChangeDiff", () => {
  it("renders description and change_type badge", () => {
    render(<ChangeDiff change={baseChange} />);
    expect(screen.getByText("Update prompt template")).toBeInTheDocument();
    expect(screen.getByText("config update")).toBeInTheDocument();
  });

  it("renders triggered_by and status", () => {
    render(<ChangeDiff change={baseChange} />);
    expect(screen.getByText(/Keeper/)).toBeInTheDocument();
    expect(screen.getByText("applied")).toBeInTheDocument();
  });

  it("renders validator-triggered changes", () => {
    render(<ChangeDiff change={{ ...baseChange, triggered_by: "validator" }} />);
    expect(screen.getByText(/Validator/)).toBeInTheDocument();
  });

  it("renders suppressed statuses", () => {
    render(<ChangeDiff change={{ ...baseChange, status: "suppressed" }} />);
    expect(screen.getByText("suppressed")).toBeInTheDocument();
  });

  it("shows diff toggle when diff_content is present", () => {
    render(<ChangeDiff change={baseChange} />);
    expect(screen.getByText(/show diff/)).toBeInTheDocument();
  });

  it("expands diff on click", async () => {
    render(<ChangeDiff change={baseChange} />);
    const toggle = screen.getByRole("button");
    await userEvent.click(toggle);
    expect(screen.getByText(/hide diff/)).toBeInTheDocument();
    expect(screen.getByText("+new line")).toBeInTheDocument();
  });

  it("collapses diff on second click", async () => {
    render(<ChangeDiff change={baseChange} />);
    const toggle = screen.getByRole("button");
    await userEvent.click(toggle);
    await userEvent.click(toggle);
    expect(screen.getByText(/show diff/)).toBeInTheDocument();
    expect(screen.queryByText("+new line")).not.toBeInTheDocument();
  });

  it("shows no diff toggle when diff_content is null", () => {
    const noDoc: ChangeRecord = { ...baseChange, diff_content: null };
    render(<ChangeDiff change={noDoc} />);
    expect(screen.queryByText(/show diff/)).not.toBeInTheDocument();
  });

  it("shows applied_at timestamp when present", () => {
    const withApplied: ChangeRecord = {
      ...baseChange,
      applied_at: "2026-03-01T11:00:00Z",
    };
    render(<ChangeDiff change={withApplied} />);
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
    render(<ChangeDiff change={queenChange} />);
    const link = screen.getByRole("link", { name: "Open Queen run detail" });
    expect(link).toHaveAttribute("href", "/admin?queenRun=queen-run-1");
  });
});
