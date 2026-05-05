import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ProjectRunDetailPage from "./page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type { AgentRunDetail, ProjectDetail } from "@/types/api";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "proj-123", runId: "run-1" }),
  usePathname: () => "/projects/proj-123/runs/run-1",
}));

const { projectsApi } = vi.hoisted(() => ({
  projectsApi: {
    get: vi.fn(),
    getRun: vi.fn(),
    resumeRunApproval: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
  projectsApi,
}));

vi.mock("@/lib/sample-workspace-state", () => ({
  useSampleWorkspaceState: () => ({ sampleWorkspace: null }),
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

const run: AgentRunDetail = {
  run_id: "run-1",
  trace_id: "trace-1",
  project_id: "proj-123",
  agent_id: "keeper:proj-123",
  role: "keeper",
  invocation_source: "human",
  sender_name: "Alice",
  status: "completed",
  llm_calls: 2,
  tool_calls: 1,
  total_input_tokens: 100,
  total_output_tokens: 50,
  duration_ms: 1200,
  started_at: "2026-04-16T10:10:00Z",
  finished_at: "2026-04-16T10:10:01Z",
  error_message: null,
  events: [
    {
      sequence_no: 1,
      category: "run",
      event_type: "run_started",
      payload: { sender: "Alice" },
      created_at: "2026-04-16T10:10:00Z",
    },
  ],
  spans: [
    {
      span_id: "root",
      parent_span_id: null,
      operation: "agent.run",
      status: "ok",
      start_time: "2026-04-16T10:10:00Z",
      duration_ms: 1200,
      attributes: {},
    },
  ],
};

describe("ProjectRunDetailPage", () => {
  beforeEach(() => {
    projectsApi.get.mockReset();
    projectsApi.getRun.mockReset();
    projectsApi.resumeRunApproval.mockReset();
    projectsApi.get.mockResolvedValue(project);
    projectsApi.getRun.mockResolvedValue(run);
    projectsApi.resumeRunApproval.mockResolvedValue({
      run_id: "run-1",
      project_id: "proj-123",
      agent_id: "keeper:proj-123",
      status: "resumed",
      reply: "continued",
      message: "continued",
    });
  });

  it("keeps project console navigation visible on the run inspector page", async () => {
    renderWithClient(<ProjectRunDetailPage />);

    expect(await screen.findByRole("link", { name: "Back to Runs" })).toHaveAttribute(
      "href",
      "/projects/proj-123/runs",
    );
    expect(screen.getAllByRole("link", { name: "Monitoring" }).some((link) => link.getAttribute("href") === "/projects/proj-123/usage")).toBe(true);
    expect(
      screen.getAllByRole("link", { name: "Audit" })
        .some((link) => link.getAttribute("href") === "/audit?scope=project&projectId=proj-123"),
    ).toBe(true);
    expect(screen.getByText("Run Inspector")).toBeInTheDocument();
    expect(screen.getAllByText("run-1").length).toBeGreaterThan(0);
  });

  it("relays approval decisions from the run inspector through the project API", async () => {
    const user = userEvent.setup();
    projectsApi.getRun.mockResolvedValue({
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
          },
          created_at: "2026-04-16T10:10:01Z",
        },
      ],
    });
    renderWithClient(<ProjectRunDetailPage />);

    await user.click(await screen.findByRole("button", { name: "Approve and Resume" }));

    expect(projectsApi.resumeRunApproval).toHaveBeenCalledWith("proj-123", "run-1", expect.objectContaining({
      approval_request_id: "approval-123",
      tool_use_id: "toolu-123",
      status: "approved",
    }));
  });
});

function renderWithClient(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <DashboardLanguageProvider>{ui}</DashboardLanguageProvider>
    </QueryClientProvider>,
  );
}
