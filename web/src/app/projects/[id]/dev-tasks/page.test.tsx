import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import ProjectDevTasksPage from "./page";
import { shouldRetryDevTasksQuery } from "./dev-task-query-utils";
import type {
  WorkRunRuntimeEventPage,
  ProjectDetail,
  WorkRunArtifactContent,
  WorkRunArtifactInfo,
  WorkRunInfo,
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
      listWorkRuns: vi.fn(),
      getWorkRun: vi.fn(),
      listWorkRunArtifacts: vi.fn(),
      getWorkRunArtifactContent: vi.fn(),
      listWorkRunRuntimeEvents: vi.fn(),
      reviewWorkRun: vi.fn(),
      cancelWorkRun: vi.fn(),
      resumeWorkRun: vi.fn(),
      requeueWorkRun: vi.fn(),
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

const awaitingTask: WorkRunInfo = {
  work_run_id: "task-2",
  project_id: "proj-123",
  requested_by: "pm-alice",
  requested_via_agent_id: "keeper:proj-123",
  backend: "codex",
  run_kind: "modify_project_asset",
  status: "awaiting_approval",
  review_status: "awaiting_review",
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
  artifact_manifest: {
    patch: {
      changed_files: ["web/src/app/projects/[id]/dev-tasks/page.tsx"],
      artifact_count: 2,
    },
    test_summary: {
      summary: "vitest passes",
    },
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

const runningTask: WorkRunInfo = {
  work_run_id: "task-1",
  project_id: "proj-123",
  requested_by: "pm-alice",
  requested_via_agent_id: "keeper:proj-123",
  backend: "codex",
  run_kind: "analysis",
  status: "running",
  review_status: "not_ready",
  network_mode: "disabled",
  recipe_id: "recipe.tabular_analysis",
  execution_profile_id: "profile.tabular_transform",
  workspace_path: "/sandbox/tasks/task-1/repo",
  target_paths: ["docs/runtime/sandbox.md"],
  prompt: "Summarize the remaining sandbox product gaps.",
  acceptance_criteria: ["Document the missing dashboard surface"],
  execution_intent: {
    runtime_budget_seconds: 3600,
    checkpoint_interval_seconds: 300,
    phase_plan: [
      {
        phase: "plan",
        phase_label: "Plan deck structure",
        progress_percent: 10,
        summary: "Confirm the deck outline and acceptance checks.",
      },
      {
        phase: "validate",
        phase_label: "Validate deliverable",
        progress_percent: 85,
        summary: "Run acceptance checks before handoff.",
      },
    ],
  },
  result_summary: "Collecting evidence.",
  artifact_manifest: {},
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

const artifacts: WorkRunArtifactInfo[] = [
  {
    artifact_id: "summary",
    artifact_kind: "summary",
    path: "/sandbox/tasks/task-2/artifacts/summary.md",
    size_bytes: 42,
    summary: "Task summary",
    metadata: {},
  },
  {
    artifact_id: "patch",
    artifact_kind: "patch",
    path: "/sandbox/tasks/task-2/artifacts/changes.patch",
    size_bytes: 120,
    summary: "Patch preview",
    metadata: {},
  },
];

const summaryArtifact: WorkRunArtifactContent = {
  artifact_id: "summary",
  artifact_kind: "summary",
  encoding: "utf-8",
  content: "Implemented a project review surface and approval controls.",
  size_bytes: 42,
  metadata: {},
};

const patchArtifact: WorkRunArtifactContent = {
  artifact_id: "patch",
  artifact_kind: "patch",
  encoding: "utf-8",
  content: "diff --git a/web/src/components/project-workspace-tabs.tsx b/web/src/components/project-workspace-tabs.tsx",
  size_bytes: 120,
  metadata: {},
};

const reportArtifacts: WorkRunArtifactInfo[] = [
  {
    artifact_id: "summary",
    artifact_kind: "summary",
    path: "/sandbox/tasks/report-run/artifacts/summary.md",
    size_bytes: 64,
    summary: "Report summary",
    metadata: {},
  },
  {
    artifact_id: "report",
    artifact_kind: "report",
    path: "/sandbox/tasks/report-run/artifacts/market-brief.md",
    size_bytes: 256,
    summary: "Market intelligence brief",
    metadata: {},
  },
];

const reportArtifact: WorkRunArtifactContent = {
  artifact_id: "report",
  artifact_kind: "report",
  encoding: "utf-8",
  content: "# Weekly market brief\n\nCompetitor launch summary with citations and next-step recommendations.",
  size_bytes: 256,
  metadata: {},
};

const runtimeEvents: WorkRunRuntimeEventPage = {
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
    projectsApi.listWorkRuns.mockReset();
    projectsApi.getWorkRun.mockReset();
    projectsApi.listWorkRunArtifacts.mockReset();
    projectsApi.getWorkRunArtifactContent.mockReset();
    projectsApi.listWorkRunRuntimeEvents.mockReset();
    projectsApi.reviewWorkRun.mockReset();
    projectsApi.cancelWorkRun.mockReset();
    projectsApi.resumeWorkRun.mockReset();
    projectsApi.requeueWorkRun.mockReset();

    projectsApi.get.mockResolvedValue(project);
    projectsApi.listWorkRuns.mockResolvedValue([awaitingTask, runningTask]);
    projectsApi.getWorkRun.mockResolvedValue(awaitingTask);
    projectsApi.listWorkRunArtifacts.mockResolvedValue(artifacts);
    projectsApi.getWorkRunArtifactContent.mockImplementation((_projectId: string, _taskId: string, artifactId: string) => {
      return Promise.resolve(artifactId === "summary" ? summaryArtifact : patchArtifact);
    });
    projectsApi.listWorkRunRuntimeEvents.mockResolvedValue(runtimeEvents);
    projectsApi.reviewWorkRun.mockResolvedValue({
      ...awaitingTask,
      status: "applied",
    });
    projectsApi.cancelWorkRun.mockResolvedValue({
      ...runningTask,
      status: "cancelled",
      review_status: "cancelled",
      result_summary: "Work Run cancelled by the operator.",
    });
    projectsApi.resumeWorkRun.mockResolvedValue({
      ...runningTask,
      status: "running",
      review_status: "not_ready",
      result_summary: "Resuming Work Run from the latest checkpoint.",
    });
    projectsApi.requeueWorkRun.mockResolvedValue({
      ...runningTask,
      work_run_id: "task-requeued",
      status: "running",
      review_status: "not_ready",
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
    expect(projectsApi.listWorkRuns).not.toHaveBeenCalled();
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
    expect(await screen.findByText("Work Run review")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve run" })).toBeInTheDocument();
    expect(screen.getByText("Patch is waiting for PM review.")).toBeInTheDocument();
    expect(await screen.findByText("Implemented a project review surface and approval controls.")).toBeInTheDocument();
    expect(await screen.findByText(/diff --git a\/web\/src\/components\/project-workspace-tabs\.tsx/i)).toBeInTheDocument();
  });

  it("renders non-code Work Run artifacts when no patch is present", async () => {
    projectsApi.listWorkRuns.mockResolvedValue([
      {
        ...awaitingTask,
        work_run_id: "report-run",
        run_kind: "market_intelligence_report",
        target_paths: [],
        prompt: "Generate a weekly market intelligence brief.",
        artifact_manifest: {},
        result_summary: "Market brief is ready for review.",
        latest_event: {
          ...awaitingTask.latest_event!,
          payload: {
            status: "awaiting_approval",
            summary: "Report artifact is waiting for review.",
          },
        },
      },
    ]);
    projectsApi.getWorkRun.mockResolvedValue({
      ...awaitingTask,
      work_run_id: "report-run",
      run_kind: "market_intelligence_report",
      target_paths: [],
      prompt: "Generate a weekly market intelligence brief.",
      artifact_manifest: {},
      result_summary: "Market brief is ready for review.",
    });
    projectsApi.listWorkRunArtifacts.mockResolvedValue(reportArtifacts);
    projectsApi.getWorkRunArtifactContent.mockImplementation((_projectId: string, _taskId: string, artifactId: string) => {
      return Promise.resolve(artifactId === "summary" ? summaryArtifact : reportArtifact);
    });

    renderWithClient(<ProjectDevTasksPage />);

    expect((await screen.findAllByText("market_intelligence_report")).length).toBeGreaterThan(0);
    expect(screen.getByText("Review artifact")).toBeInTheDocument();
    expect(await screen.findByText(/Weekly market brief/i)).toBeInTheDocument();
    expect(screen.queryByText(/diff --git/)).not.toBeInTheDocument();
  });

  it("renders a friendly preflight blocker for research work runs", async () => {
    const blockedTask: WorkRunInfo = {
      ...runningTask,
      work_run_id: "blocked-research",
      run_kind: "build_presentation",
      status: "failed",
      review_status: "failed",
      recipe_id: "recipe.presentation_authoring",
      execution_intent: {
        requires_research: true,
        artifact_kind: "presentation",
      },
      prompt: "Research OpenClaw thoroughly and create a professional PowerPoint.",
      result_summary: "This Work Run needs research, but no source files or governed research capability are available.",
      latest_event: {
        id: 9,
        event_type: "failed",
        payload: {
          status: "failed",
          summary: "This Work Run needs research, but no source files or governed research capability are available.",
          preflight_decision: "needs_input",
          preflight_reason: "missing_research_source",
          required_user_choices: ["provide_sources", "enable_governed_research", "use_model_background_only"],
        },
        created_at: "2026-04-16T10:03:00Z",
      },
    };
    projectsApi.listWorkRuns.mockResolvedValue([blockedTask]);
    projectsApi.getWorkRun.mockResolvedValue(blockedTask);
    projectsApi.listWorkRunArtifacts.mockResolvedValue([]);
    projectsApi.getWorkRunArtifactContent.mockRejectedValue(new Error("no artifact"));
    projectsApi.listWorkRunRuntimeEvents.mockResolvedValue({ items: [], next_after: 0 });

    renderWithClient(<ProjectDevTasksPage />);

    expect(await screen.findByText("Needs input before running")).toBeInTheDocument();
    expect(screen.getAllByText(/This Work Run needs research/).length).toBeGreaterThan(0);
    expect(screen.getByText("Provide sources")).toBeInTheDocument();
    expect(screen.getByText("Enable governed research")).toBeInTheDocument();
    expect(screen.getByText("Use model background")).toBeInTheDocument();
  });

  it("explains how to recover when the sandbox API is unavailable", async () => {
    projectsApi.listWorkRuns.mockRejectedValue(new MockApiError(503, "Sandbox unavailable: All connection attempts failed"));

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

    await screen.findByText("Work Run review");
    await user.click(screen.getByRole("button", { name: "Reject run" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Reject run" }));

    await waitFor(() => {
      expect(projectsApi.reviewWorkRun).toHaveBeenCalledWith("proj-123", "task-2", {
        action: "reject",
        reviewed_by: "dashboard",
      });
    });
  });

  it("submits a request-changes decision through the Work Run API", async () => {
    const user = userEvent.setup();
    renderWithClient(<ProjectDevTasksPage />);

    await screen.findByText("Work Run review");
    await user.click(screen.getByRole("button", { name: "Request changes" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Request changes" }));

    await waitFor(() => {
      expect(projectsApi.reviewWorkRun).toHaveBeenCalledWith("proj-123", "task-2", {
        action: "request_changes",
        reviewed_by: "dashboard",
      });
    });
  });

  it("cancels a running Work Run through the Work Run API", async () => {
    const user = userEvent.setup();
    const governedRunningTask: WorkRunInfo = {
      ...runningTask,
      network_mode: "allowlisted",
      execution_intent: {
        ...runningTask.execution_intent,
        research_policy: {
          mode: "governed_web_research",
          allowed_domains: ["docs.openclaw.ai"],
          source_material_available: false,
          citation_required: true,
        },
      },
    };
    projectsApi.listWorkRuns.mockResolvedValue([governedRunningTask]);
    projectsApi.getWorkRun.mockResolvedValue(governedRunningTask);
    projectsApi.listWorkRunArtifacts.mockResolvedValue([]);
    projectsApi.getWorkRunArtifactContent.mockRejectedValue(new Error("no artifact"));
    projectsApi.listWorkRunRuntimeEvents.mockResolvedValue({
      items: [
        {
          sequence_no: 20,
          event_kind: "lifecycle",
          created_at: "2026-04-16T09:50:10Z",
          payload: {
            status: "running",
            backend: "codex",
            phase: "workspace_prepared",
            phase_label: "Workspace prepared",
            progress_percent: 15,
            summary: "Sandbox workspace prepared.",
          },
        },
      ],
      next_after: 20,
    });

    renderWithClient(<ProjectDevTasksPage />);

    expect(await screen.findByText("Sandbox workspace prepared.")).toBeInTheDocument();
    expect(screen.getByText("Workspace prepared")).toBeInTheDocument();
    expect(screen.getByText("15%")).toBeInTheDocument();
    expect(screen.getByText("Long-running plan")).toBeInTheDocument();
    expect(screen.getByText("Budget: 1h")).toBeInTheDocument();
    expect(screen.getByText("Checkpoint: every 5m")).toBeInTheDocument();
    expect(screen.getByText("Planned phases")).toBeInTheDocument();
    expect(screen.getByText("Plan deck structure")).toBeInTheDocument();
    expect(screen.getByText("Validate deliverable")).toBeInTheDocument();
    expect(screen.getByText("Research governance")).toBeInTheDocument();
    expect(screen.getByText("Governed web research")).toBeInTheDocument();
    expect(screen.getByText("docs.openclaw.ai")).toBeInTheDocument();
    expect(screen.getByText("Citations required")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel run" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Existing logs, progress events, and partial artifacts remain visible for diagnosis.")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Cancel run" }));

    await waitFor(() => {
      expect(projectsApi.cancelWorkRun).toHaveBeenCalledWith("proj-123", "task-1");
    });
  });

  it("offers requeue for a stale Work Run", async () => {
    const user = userEvent.setup();
    const staleTask: WorkRunInfo = {
      ...runningTask,
      status: "stale",
      review_status: "stale",
      result_summary: "No heartbeat received from the sandbox worker.",
      runtime: {
        ...runningTask.runtime!,
        status: "stale",
      },
    };
    projectsApi.listWorkRuns.mockResolvedValue([staleTask]);
    projectsApi.getWorkRun.mockResolvedValue(staleTask);
    projectsApi.listWorkRunArtifacts.mockResolvedValue([]);
    projectsApi.getWorkRunArtifactContent.mockRejectedValue(new Error("no artifact"));
    projectsApi.listWorkRunRuntimeEvents.mockResolvedValue({ items: [], next_after: 0 });

    renderWithClient(<ProjectDevTasksPage />);

    await screen.findByText("Work Run review");
    expect(screen.getByRole("button", { name: "Resume run" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Requeue run" }));

    await waitFor(() => {
      expect(projectsApi.requeueWorkRun).toHaveBeenCalledWith("proj-123", "task-1");
    });
  });

  it("resumes a stale Work Run in place", async () => {
    const user = userEvent.setup();
    const staleTask: WorkRunInfo = {
      ...runningTask,
      status: "stale",
      review_status: "stale",
      result_summary: "No heartbeat received from the sandbox worker.",
      runtime: {
        ...runningTask.runtime!,
        status: "stale",
      },
    };
    projectsApi.listWorkRuns.mockResolvedValue([staleTask]);
    projectsApi.getWorkRun.mockResolvedValue(staleTask);
    projectsApi.listWorkRunArtifacts.mockResolvedValue([]);
    projectsApi.getWorkRunArtifactContent.mockRejectedValue(new Error("no artifact"));
    projectsApi.listWorkRunRuntimeEvents.mockResolvedValue({ items: [], next_after: 0 });

    renderWithClient(<ProjectDevTasksPage />);

    await screen.findByText("Work Run review");
    await user.click(screen.getByRole("button", { name: "Resume run" }));

    await waitFor(() => {
      expect(projectsApi.resumeWorkRun).toHaveBeenCalledWith("proj-123", "task-1");
    });
    expect(projectsApi.requeueWorkRun).not.toHaveBeenCalled();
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
