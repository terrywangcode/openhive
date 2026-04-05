import { describe, expect, it } from "vitest";
import {
  isTerminalDevTaskRuntimeEvent,
  summarizeDevTaskRuntimeEvent,
  type DevTaskRuntimeEvent,
} from "./dev-task-runtime-events";

describe("dev-task runtime event helpers", () => {
  it("summarizes each generated runtime event variant", () => {
    const lifecycleEvent: DevTaskRuntimeEvent = {
      sequence_no: 10,
      event_kind: "lifecycle",
      created_at: "2026-04-04T09:00:00Z",
      payload: {
        status: "running",
        backend: "codex",
        summary: "Sandbox task started.",
        error: null,
        terminal: false,
      },
    };
    const stdoutEvent: DevTaskRuntimeEvent = {
      sequence_no: 1001,
      event_kind: "stdout",
      created_at: "2026-04-04T09:00:01Z",
      payload: {
        line: "Running tests",
        line_no: 1,
      },
    };
    const artifactEvent: DevTaskRuntimeEvent = {
      sequence_no: 3001,
      event_kind: "artifact_ready",
      created_at: "2026-04-04T09:00:02Z",
      payload: {
        artifact_id: "artifact-1",
        kind: "summary",
        path: "/sandbox/tasks/task_1/artifacts/summary.txt",
        size_bytes: 42,
        summary: "Tests passed.",
      },
    };

    expect(summarizeDevTaskRuntimeEvent(lifecycleEvent)).toBe("Sandbox task started.");
    expect(summarizeDevTaskRuntimeEvent(stdoutEvent)).toBe("Running tests");
    expect(summarizeDevTaskRuntimeEvent(artifactEvent)).toBe(
      "summary: /sandbox/tasks/task_1/artifacts/summary.txt",
    );
  });

  it("flags only terminal lifecycle events", () => {
    const terminalEvent: DevTaskRuntimeEvent = {
      sequence_no: 4000,
      event_kind: "lifecycle",
      created_at: "2026-04-04T09:00:03Z",
      payload: {
        status: "completed",
        backend: "codex",
        summary: "Done",
        error: null,
        terminal: true,
      },
    };
    const stderrEvent: DevTaskRuntimeEvent = {
      sequence_no: 2001,
      event_kind: "stderr",
      created_at: "2026-04-04T09:00:04Z",
      payload: {
        line: "warning: flaky assertion",
        line_no: 1,
      },
    };

    expect(isTerminalDevTaskRuntimeEvent(terminalEvent)).toBe(true);
    expect(isTerminalDevTaskRuntimeEvent(stderrEvent)).toBe(false);
  });
});
