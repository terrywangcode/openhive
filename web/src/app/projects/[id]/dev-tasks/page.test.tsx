import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import ProjectDevTasksPage from "./page";
import { shouldRetryDevTasksQuery } from "./dev-task-query-utils";
import type {
  DevTaskRuntimeEventPage,
  ProjectDetail,
  packages__shared__api_types__DevTaskArtifactContent as DevTaskArtifactContent,
  packages__shared__api_types__DevTaskArtifactInfo as DevTaskArtifactInfo,
  packages__shared__api_types__DevTaskInfo as DevTaskInfo,
} from "@/types/api";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "proj-123" }),
  usePathname: () => "/projects/proj-123/dev-tasks",
}));

const { MockApiError, projectsApi } = vi.hoisted(() => {
  class MockApiError extends Error {
    constructor(
      public readonly status: number,
      message: string,
      public readonly detail?: unknown,
    ) {
      super(message);
      this.name = "ApiError";
    }
  }

  return {
    MockApiError,
    projectsApi: {
      get: vi.fn(),
      listDevTasks: vi.fn(),
      getDevTask: vi.fn(),
      listDevTaskArtifacts: vi.fn(),
      getDevTaskArtifactContent: vi.fn(),
      listDevTaskRuntimeEvents: vi.fn(),
      approveDevTask: vi.fn(),
    },
  };
});

vi.mock("@/lib/api", () => ({
  ApiError: MockApiError,
  projectsApi,
}));

const project: ProjectDetail = {
  project_id: "proj-123",
  project_name: "Sandbox Rollout",
  status: "active",
  pm_user_id: "pm-alice",
  created_at: "2026-04-16T10:00:00Z",
  agents: [
    {
      agent_id: "keeper:proj-123",
      agent_type: "keeper",
      status: "active",
      last_active: "2026-04-16T10:15:00Z",
      error_message: null,
    },
  ],
  scouts: [],
  recent_changes: [],
};

const awaitingTask: DevTaskInfo = {
  id: "task-2",
  project_id: "proj-123",
  requested_by: "pm-alice",
  requested_via_agent_id: "keeper:proj-123",
  backend: "codex",
  task_type: "modify_project_asset",
  status: "awaiting_approval",
  network_mode: "disabled",
  recipe_id: null,
  execution_profile_id: null,
  workspace_path: "/sandbox/tasks/task-2/repo",
  target_paths: ["web/src/app/projects/[id]/dev-tasks/page.tsx"],
  prompt: "Add a minimal dashboard review and approval page for sandbox dev tasks.",
  acceptance_criteria: [
    "PMs can inspect the patch evidence",
    "PMs can approve or reject from the project page",
  ],
  result_summary: "Ready to apply the patch.",
  patch_manifest: {
    changed_files: ["web/src/app/projects/[id]/dev-tasks/page.tsx"],
    artifact_count: 2,
  },
  test_summary: {
    summary: "vitest passes",
  },
  created_at: "2026-04-16T10:00:00Z",
  started_at: "2026-04-16T10:00:05Z",
  finished_at: "2026-04-16T10:02:00Z",
  latest_event: {
    id: 7,
    event_type: "awaiting_approval",
    payload: {
      status: "awaiting_approval",
      summary: "Patch is waiting for PM review.",
    },
    created_at: "2026-04-16T10:02:00Z",
  },
  runtime: {
    backend_run_id: "sandbox-run-2",
    status: "completed",
    execution_class: "sandbox_local",
    workspace_path: "/sandbox/tasks/task-2/repo",
    artifact_root: "/sandbox/tasks/task-2/artifacts",
    log_root: "/sandbox/tasks/task-2/logs",
    started_at: "2026-04-16T10:00:05Z",
    finished_at: "2026-04-16T10:02:00Z",
  },
};

const runningTask: DevTaskInfo = {
  id: "task-1",
  project_id: "proj-123",
  requested_by: "pm-alice",
  requested_via_agent_id: "keeper:proj-123",
  backend: "codex",
  task_type: "analysis",
  status: "running",
  network_mode: "disabled",
  recipe_id: "recipe.tabular_analysis",
  execution_profile_id: "profile.tabular_transform",
  workspace_path: "/sandbox/tasks/task-1/repo",
  target_paths: ["docs/runtime/sandbox.md"],
  prompt: "Summarize the remaining sandbox product gaps.",
  acceptance_criteria: ["Document the missing dashboard surface"],
  result_summary: "Collecting evidence.",
  patch_manifest: null,
  test_summary: null,
  created_at: "2026-04-16T09:50:00Z",
  started_at: "2026-04-16T09:50:10Z",
  finished_at: null,
  latest_event: {
    id: 3,
    event_type: "running",
    payload: {
      status: "running",
      summary: "Still collecting context.",
    },
    created_at: "2026-04-16T09:51:00Z",
  },
  runtime: {
    backend_run_id: "sandbox-run-1",
    status: "running",
    execution_class: "sandbox_local",
    workspace_path: "/sandbox/tasks/task-1/repo",
    artifact_root: "/sandbox/tasks/task-1/artifacts",
    log_root: "/sandbox/tasks/task-1/logs",
    started_at: "2026-04-16T09:50:10Z",
    finished_at: null,
  },
};

const artifacts: DevTaskArtifactInfo[] = [
  {
    artifact_id: "summary",
    kind: "summary",
    path: "/sandbox/tasks/task-2/artifacts/summary.md",
    size_bytes: 42,
    summary: "Task summary",
    metadata: {},
  },
  {
    artifact_id: "patch",
    kind: "patch",
    path: "/sandbox/tasks/task-2/artifacts/changes.patch",
    size_bytes: 120,
    summary: "Patch preview",
    metadata: {},
  },
];

const summaryArtifact: DevTaskArtifactContent = {
  artifact_id: "summary",
  kind: "summary",
  encoding: "utf-8",
  content: "Implemented a project review surface and approval controls.",
  size_bytes: 42,
  metadata: {},
};

const patchArtifact: DevTaskArtifactContent = {
  artifact_id: "patch",
  kind: "patch",
  encoding: "utf-8",
  content: "diff --git a/web/src/components/project-workspace-tabs.tsx b/web/src/components/project-workspace-tabs.tsx",
  size_bytes: 120,
  metadata: {},
};

const runtimeEvents: DevTaskRuntimeEventPage = {
  items: [
    {
      sequence_no: 1,
      event_kind: "artifact_ready",
      created_at: "2026-04-16T10:01:30Z",
      payload: {
        artifact_id: "patch",
        kind: "patch",
        path: "/sandbox/tasks/task-2/artifacts/changes.patch",
        size_bytes: 120,
        summary: "Patch preview ready.",
      },
    },
  ],
  next_after: 1,
};

describe("ProjectDevTasksPage", () => {
  beforeEach(() => {
    projectsApi.get.mockReset();
    projectsApi.listDevTasks.mockReset();
    projectsApi.getDevTask.mockReset();
    projectsApi.listDevTaskArtifacts.mockReset();
    projectsApi.getDevTaskArtifactContent.mockReset();
    projectsApi.listDevTaskRuntimeEvents.mockReset();
    projectsApi.approveDevTask.mockReset();

    projectsApi.get.mockResolvedValue(project);
    projectsApi.listDevTasks.mockResolvedValue([awaitingTask, runningTask]);
    projectsApi.getDevTask.mockResolvedValue(awaitingTask);
    projectsApi.listDevTaskArtifacts.mockResolvedValue(artifacts);
    projectsApi.getDevTaskArtifactContent.mockImplementation((_projectId: string, _taskId: string, artifactId: string) => {
      return Promise.resolve(artifactId === "summary" ? summaryArtifact : patchArtifact);
    });
    projectsApi.listDevTaskRuntimeEvents.mockResolvedValue(runtimeEvents);
    projectsApi.approveDevTask.mockResolvedValue({
      ...awaitingTask,
      status: "applied",
    });
  });



  it("shows an archived inspection state without loading approval queues", async () => {
    projectsApi.get.mockResolvedValue({
      ...project,
      status: "archived",
    });

    renderWithClient(<ProjectDevTasksPage />);

    expect(await screen.findByRole("heading", { name: "Archived project inspection only" })).toBeInTheDocument();
    expect(screen.getByText("Work Run approvals are unavailable for archived projects")).toBeInTheDocument();
    expect(projectsApi.listDevTasks).not.toHaveBeenCalled();
  });

  it("renders the selected awaiting-approval task with evidence previews", async () => {
    renderWithClient(<ProjectDevTasksPage />);

    expect(await screen.findByRole("heading", { name: "Work Runs" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open Skill Evolution" })).toHaveAttribute(
      "href",
      "/projects/proj-123/skill-evolution",
    );
    expect(screen.getByRole("link", { name: "Open runs" })).toHaveAttribute(
      "href",
      "/projects/proj-123/runs",
    );
    expect(await screen.findByText("Dev task review")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve patch" })).toBeInTheDocument();
    expect(screen.getByText("Patch is waiting for PM review.")).toBeInTheDocument();
    expect(await screen.findByText("Implemented a project review surface and approval controls.")).toBeInTheDocument();
    expect(await screen.findByText(/diff --git a\/web\/src\/components\/project-workspace-tabs\.tsx/i)).toBeInTheDocument();
  });

  it("explains how to recover when the sandbox API is unavailable", async () => {
    projectsApi.listDevTasks.mockRejectedValue(new MockApiError(503, "Sandbox unavailable: All connection attempts failed"));

    renderWithClient(<ProjectDevTasksPage />);

    expect(await screen.findByRole("heading", { name: "Sandbox API is offline" })).toBeInTheDocument();
    expect(screen.getByText("make run-sandbox")).toBeInTheDocument();
    expect(screen.getByText("make run-sandbox-container")).toBeInTheDocument();
    expect(screen.getByText("curl http://localhost:8091/healthz")).toBeInTheDocument();
    expect(screen.getByText(/Sandbox unavailable: All connection attempts failed/)).toBeInTheDocument();
  });

  it("does not automatically retry sandbox-unavailable list failures", () => {
    expect(
      shouldRetryDevTasksQuery(
        0,
        new MockApiError(503, "Sandbox unavailable: All connection attempts failed"),
      ),
    ).toBe(false);
    expect(shouldRetryDevTasksQuery(0, new Error("temporary gateway failure"))).toBe(true);
    expect(shouldRetryDevTasksQuery(1, new Error("temporary gateway failure"))).toBe(false);
  });

  it("submits a rejection decision through the project API", async () => {
    const user = userEvent.setup();
    renderWithClient(<ProjectDevTasksPage />);

    await screen.findByText("Dev task review");
    await user.click(screen.getByRole("button", { name: "Reject patch" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Reject patch" }));

    await waitFor(() => {
      expect(projectsApi.approveDevTask).toHaveBeenCalledWith("proj-123", "task-2", {
        approved: false,
        approved_by: "dashboard",
      });
    });
  });
});

function renderWithClient(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
      mutations: {
        retry: false,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      {ui}
    </QueryClientProvider>,
  );
}
