import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import PromptTestsPage from "./page";
import type { ProjectDetail, PromptTestRecord } from "@/types/api";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "proj-123" }),
  usePathname: () => "/projects/proj-123/prompts",
}));

const { projectsApi } = vi.hoisted(() => ({
  projectsApi: {
    get: vi.fn(),
    listPromptTests: vi.fn(),
    approvePromptTest: vi.fn(),
    rejectPromptTest: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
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

const promptTest: PromptTestRecord = {
  test_id: "test-1",
  project_id: "proj-123",
  pipeline_id: "support_triage",
  run_at: "2026-04-16T10:10:00Z",
  production_prompt: "Current prompt",
  shadow_prompt: "Candidate prompt",
  input_sample: ["Escalate this billing issue"],
  production_output: ["Billing issue routed to support"],
  shadow_output: ["Billing issue routed to billing specialist"],
  diff_count: 1,
  total_count: 1,
  status: "pending",
  created_at: "2026-04-16T10:09:00Z",
};

describe("PromptTestsPage", () => {
  beforeEach(() => {
    projectsApi.get.mockReset();
    projectsApi.listPromptTests.mockReset();
    projectsApi.approvePromptTest.mockReset();
    projectsApi.rejectPromptTest.mockReset();

    projectsApi.get.mockResolvedValue(project);
    projectsApi.listPromptTests.mockResolvedValue([promptTest]);
    projectsApi.approvePromptTest.mockResolvedValue(promptTest);
    projectsApi.rejectPromptTest.mockResolvedValue({ ...promptTest, status: "rejected" });
  });



  it("shows an archived inspection state without loading prompt tests", async () => {
    projectsApi.get.mockResolvedValue({
      ...project,
      status: "archived",
    });

    renderWithClient(<PromptTestsPage />);

    expect(await screen.findByRole("heading", { name: "Archived project inspection only" })).toBeInTheDocument();
    expect(screen.getByText("Prompt review is unavailable for archived projects")).toBeInTheDocument();
    expect(projectsApi.listPromptTests).not.toHaveBeenCalled();
  });

  it("exposes governance and recovery actions from the prompt review page", async () => {
    renderWithClient(<PromptTestsPage />);

    expect(await screen.findByRole("link", { name: "Open runs" })).toHaveAttribute(
      "href",
      "/projects/proj-123/runs",
    );
    expect(screen.getByRole("link", { name: "Open dev tasks" })).toHaveAttribute(
      "href",
      "/projects/proj-123/dev-tasks",
    );
    expect(screen.getByRole("link", { name: "Open configuration" })).toHaveAttribute(
      "href",
      "/projects/proj-123/settings",
    );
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
      {ui}
    </QueryClientProvider>,
  );
}
