import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { WorkRunReviewPanel } from "./dev-task-review-panel";
import type {
  packages__shared__api_types__DevTaskArtifactContent as DevTaskArtifactContent,
  packages__shared__api_types__DevTaskArtifactInfo as DevTaskArtifactInfo,
  packages__shared__api_types__DevTaskInfo as DevTaskInfo,
} from "@/types/api";

const tasks: DevTaskInfo[] = [
  {
    id: "task-002",
    project_id: "proj-001",
    requested_by: "admin",
    requested_via_agent_id: "keeper:proj-001",
    backend: "codex",
    task_type: "modify_project_asset",
    status: "awaiting_approval",
    network_mode: "disabled",
    recipe_id: null,
    execution_profile_id: null,
    workspace_path: "/sandbox/tasks/task-002/repo",
    target_paths: ["web/src/app/projects/[id]/dev-tasks/page.tsx"],
    prompt: "Add a minimal dev-task review and approval surface for the dashboard.",
    acceptance_criteria: [
      "PMs can inspect task status and changed files",
      "PMs can approve or reject from the project workspace",
    ],
    result_summary: "Review surface is ready for PM approval.",
    patch_manifest: {
      patch_path: "/sandbox/tasks/task-002/artifacts/changes.patch",
      changed_files: [
        "web/src/app/projects/[id]/dev-tasks/page.tsx",
      ],
      artifact_count: 2,
    },
    test_summary: {
      summary: "Component tests pass.",
    },
    created_at: "2025-06-01T11:15:00Z",
    started_at: "2025-06-01T11:15:12Z",
    finished_at: "2025-06-01T11:17:44Z",
    latest_event: {
      id: 12,
      event_type: "awaiting_approval",
      payload: {
        status: "awaiting_approval",
        summary: "Patch generated and waiting for PM review.",
      },
      created_at: "2025-06-01T11:17:44Z",
    },
    runtime: {
      backend_run_id: "sandbox-run-002",
      status: "completed",
      execution_class: "sandbox_local",
      workspace_path: "/sandbox/tasks/task-002/repo",
      artifact_root: "/sandbox/tasks/task-002/artifacts",
      log_root: "/sandbox/tasks/task-002/logs",
      started_at: "2025-06-01T11:15:12Z",
      finished_at: "2025-06-01T11:17:44Z",
    },
  },
];

describe("DevTaskReviewPanel", () => {
  it("opens an approval confirmation before calling onApprove", async () => {
    const user = userEvent.setup();
    const onApprove = vi.fn();

    render(
      <WorkRunReviewPanel
        tasks={tasks}
        selectedTaskId="task-002"
        onSelectTask={vi.fn()}
        artifacts={[] satisfies DevTaskArtifactInfo[]}
        summaryArtifact={null as DevTaskArtifactContent | null}
        reviewArtifact={null as DevTaskArtifactContent | null}
        runtimeEvents={[]}
        busy={false}
        onApprove={onApprove}
        onReject={vi.fn()}
        onRequestChanges={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Approve run" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Approve Work Run" })).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Approve run" }));
    expect(onApprove).toHaveBeenCalledWith("task-002");
  });

  it("opens a rejection confirmation and lets PMs cancel safely", async () => {
    const user = userEvent.setup();
    const onReject = vi.fn();

    render(
      <WorkRunReviewPanel
        tasks={tasks}
        selectedTaskId="task-002"
        onSelectTask={vi.fn()}
        artifacts={[] satisfies DevTaskArtifactInfo[]}
        summaryArtifact={null as DevTaskArtifactContent | null}
        reviewArtifact={null as DevTaskArtifactContent | null}
        runtimeEvents={[]}
        busy={false}
        onApprove={vi.fn()}
        onReject={onReject}
        onRequestChanges={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Reject run" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("The Work Run stays unapproved until a later review decision is recorded.")).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(onReject).not.toHaveBeenCalled();
  });

  it("opens a request-changes confirmation before calling onRequestChanges", async () => {
    const user = userEvent.setup();
    const onRequestChanges = vi.fn();

    render(
      <WorkRunReviewPanel
        tasks={tasks}
        selectedTaskId="task-002"
        onSelectTask={vi.fn()}
        artifacts={[] satisfies DevTaskArtifactInfo[]}
        summaryArtifact={null as DevTaskArtifactContent | null}
        reviewArtifact={null as DevTaskArtifactContent | null}
        runtimeEvents={[]}
        busy={false}
        onApprove={vi.fn()}
        onReject={vi.fn()}
        onRequestChanges={onRequestChanges}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Request changes" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Request Work Run changes" })).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Request changes" }));
    expect(onRequestChanges).toHaveBeenCalledWith("task-002");
  });

  it("keeps the confirmation open and shows the API error when approval fails", async () => {
    const user = userEvent.setup();
    const onApprove = vi.fn(async () => {
      throw new Error("Sandbox unavailable: All connection attempts failed");
    });

    render(
      <WorkRunReviewPanel
        tasks={tasks}
        selectedTaskId="task-002"
        onSelectTask={vi.fn()}
        artifacts={[] satisfies DevTaskArtifactInfo[]}
        summaryArtifact={null as DevTaskArtifactContent | null}
        reviewArtifact={null as DevTaskArtifactContent | null}
        runtimeEvents={[]}
        busy={false}
        onApprove={onApprove}
        onReject={vi.fn()}
        onRequestChanges={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Approve run" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Approve run" }));

    await waitFor(() => expect(onApprove).toHaveBeenCalledWith("task-002"));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Sandbox unavailable: All connection attempts failed");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});
