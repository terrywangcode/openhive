import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RunDetailPanel } from "./run-detail";
import type { AgentRunDetail } from "@/types/api";

const run: AgentRunDetail = {
  run_id: "run-1",
  trace_id: "trace-1",
  project_id: "proj-1",
  agent_id: "keeper:proj-1",
  role: "keeper",
  invocation_source: "human",
  sender_name: "Alice",
  status: "completed",
  llm_calls: 2,
  tool_calls: 1,
  total_input_tokens: 100,
  total_output_tokens: 50,
  duration_ms: 1200,
  started_at: "2026-04-01T08:00:00Z",
  finished_at: "2026-04-01T08:00:01Z",
  error_message: null,
  events: [
    {
      sequence_no: 1,
      category: "run",
      event_type: "run_started",
      payload: { sender: "Alice" },
      created_at: "2026-04-01T08:00:00Z",
    },
  ],
  spans: [
    {
      span_id: "root",
      parent_span_id: null,
      operation: "agent.run",
      status: "ok",
      start_time: "2026-04-01T08:00:00Z",
      duration_ms: 1200,
      attributes: {},
    },
  ],
};

describe("RunDetailPanel", () => {
  it("renders run metrics and events", () => {
    render(
      <RunDetailPanel
        run={run}
        selectedRunId="run-1"
        onSelectRun={vi.fn()}
        runIds={["run-1"]}
      />,
    );

    expect(screen.getAllByText("run-1")).toHaveLength(2);
    expect(screen.getByText("run_started")).toBeInTheDocument();
    expect(screen.getByText("agent.run")).toBeInTheDocument();
    expect(screen.getByText("100")).toBeInTheDocument();
  });

  it("calls onSelectRun when another run is clicked", async () => {
    const user = userEvent.setup();
    const onSelectRun = vi.fn();
    render(
      <RunDetailPanel
        run={null}
        selectedRunId={null}
        onSelectRun={onSelectRun}
        runIds={["run-1", "run-2"]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "run-2" }));
    expect(onSelectRun).toHaveBeenCalledWith("run-2");
  });

  it("surfaces pending runtime approvals without modeling them as chat prompts", async () => {
    const user = userEvent.setup();
    const onResumeApproval = vi.fn();
    render(
      <RunDetailPanel
        run={{
          ...run,
          status: "awaiting_approval",
          events: [
            ...run.events,
            {
              sequence_no: 2,
              category: "approval",
              event_type: "tool_call_requires_approval",
              payload: {
                approval_request_ids: ["approval-123"],
                tool_use_ids: ["toolu-123"],
                approval_count: 1,
              },
              created_at: "2026-04-01T08:00:01Z",
            },
          ],
        }}
        selectedRunId="run-1"
        onSelectRun={vi.fn()}
        runIds={["run-1"]}
        onResumeApproval={onResumeApproval}
      />,
    );

    expect(screen.getByText("Operator approval required")).toBeInTheDocument();
    expect(screen.getByText("approval-123")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reject and Resume" }));
    expect(onResumeApproval).toHaveBeenCalledWith(expect.objectContaining({
      approval_request_id: "approval-123",
      tool_use_id: "toolu-123",
      status: "rejected",
    }));
  });
});
