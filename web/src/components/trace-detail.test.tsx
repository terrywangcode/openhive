import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TraceDetailPanel } from "./trace-detail";
import type { TraceDetail } from "@/types/api";

const trace: TraceDetail = {
  trace_id: "trace-1",
  project_id: "proj-1",
  spans: [
    {
      span_id: "root",
      parent_span_id: null,
      operation: "agent.run",
      status: "ok",
      start_time: "2026-04-01T08:00:00Z",
      duration_ms: 1000,
      attributes: { sender: "Alice" },
    },
    {
      span_id: "child",
      parent_span_id: "root",
      operation: "llm.chat",
      status: "ok",
      start_time: "2026-04-01T08:00:01Z",
      duration_ms: 420,
      attributes: { model: "claude-sonnet-4-6" },
    },
  ],
};

describe("TraceDetailPanel", () => {
  it("renders trace ids and spans", () => {
    render(
      <TraceDetailPanel
        trace={trace}
        selectedTraceId="trace-1"
        onSelectTrace={vi.fn()}
        traceIds={["trace-1"]}
      />,
    );

    expect(screen.getAllByText("trace-1")).toHaveLength(2);
    expect(screen.getByText("agent.run")).toBeInTheDocument();
    expect(screen.getByText("llm.chat")).toBeInTheDocument();
  });

  it("calls onSelectTrace when another trace is clicked", async () => {
    const user = userEvent.setup();
    const onSelectTrace = vi.fn();
    render(
      <TraceDetailPanel
        trace={null}
        selectedTraceId={null}
        onSelectTrace={onSelectTrace}
        traceIds={["trace-1", "trace-2"]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "trace-2" }));
    expect(onSelectTrace).toHaveBeenCalledWith("trace-2");
  });
});
