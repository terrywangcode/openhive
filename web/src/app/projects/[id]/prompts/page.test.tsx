import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import PromptTestsPage from "./page";
import type { ProjectDetail, PromptReviewConfig, PromptTestRecord } from "@/types/api";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "proj-123" }),
  usePathname: () => "/projects/proj-123/prompts",
}));

const { projectsApi } = vi.hoisted(() => ({
  projectsApi: {
    get: vi.fn(),
    getPromptReviewConfig: vi.fn(),
    updatePromptCandidate: vi.fn(),
    runPromptShadowTest: vi.fn(),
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

const promptConfig: PromptReviewConfig = {
  project_id: "proj-123",
  pipeline_id: "pipeline:proj-123",
  pipeline_name: "support_triage",
  steps: [
    {
      step_id: "classify",
      prompt: "Current prompt",
      production_prompt: "Current prompt",
      shadow_prompt: "Candidate prompt",
    },
  ],
};

describe("PromptTestsPage", () => {
  beforeEach(() => {
    projectsApi.get.mockReset();
    projectsApi.getPromptReviewConfig.mockReset();
    projectsApi.updatePromptCandidate.mockReset();
    projectsApi.runPromptShadowTest.mockReset();
    projectsApi.listPromptTests.mockReset();
    projectsApi.approvePromptTest.mockReset();
    projectsApi.rejectPromptTest.mockReset();

    projectsApi.get.mockResolvedValue(project);
    projectsApi.getPromptReviewConfig.mockResolvedValue(promptConfig);
    projectsApi.updatePromptCandidate.mockResolvedValue({
      config: {
        ...promptConfig,
        steps: [{ ...promptConfig.steps![0], shadow_prompt: "Candidate prompt v2" }],
      },
      updated_step_id: "classify",
    });
    projectsApi.runPromptShadowTest.mockResolvedValue({
      project_id: "proj-123",
      pipeline_name: "support_triage",
      success: true,
      prompt_tests_created: 1,
      latest_prompt_tests: [promptTest],
      error: null,
    });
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
    expect(screen.getByText("Skill Evolution is unavailable for archived projects")).toBeInTheDocument();
    expect(projectsApi.getPromptReviewConfig).not.toHaveBeenCalled();
    expect(projectsApi.listPromptTests).not.toHaveBeenCalled();
  });

  it("exposes governance and recovery actions from the prompt review page", async () => {
    renderWithClient(<PromptTestsPage />);

    expect(await screen.findByRole("link", { name: "Open runs" })).toHaveAttribute(
      "href",
      "/projects/proj-123/runs",
    );
    expect(screen.getByRole("link", { name: "Open Work Runs" })).toHaveAttribute(
      "href",
      "/projects/proj-123/work-runs",
    );
    expect(screen.getByRole("link", { name: "Open configuration" })).toHaveAttribute(
      "href",
      "/projects/proj-123/settings",
    );
  });

  it("saves a dirty candidate prompt before triggering a shadow run", async () => {
    const user = userEvent.setup();
    renderWithClient(<PromptTestsPage />);

    expect(await screen.findByRole("heading", { name: "Edit candidate and run shadow test" })).toBeInTheDocument();

    const candidateEditor = screen.getByLabelText("Shadow candidate prompt");
    await user.clear(candidateEditor);
    await user.type(candidateEditor, "Candidate prompt v2");
    await user.click(screen.getByRole("button", { name: "Save and run shadow test" }));

    await waitFor(() => {
      expect(projectsApi.updatePromptCandidate).toHaveBeenCalledWith("proj-123", {
        step_id: "classify",
        shadow_prompt: "Candidate prompt v2",
      });
      expect(projectsApi.runPromptShadowTest).toHaveBeenCalledWith("proj-123");
    });
    expect(projectsApi.updatePromptCandidate.mock.invocationCallOrder[0]).toBeLessThan(
      projectsApi.runPromptShadowTest.mock.invocationCallOrder[0],
    );
    expect(await screen.findByText("Shadow run completed. 1 review item(s) created.")).toBeInTheDocument();
  });

  it("runs immediately when the selected candidate is already saved", async () => {
    const user = userEvent.setup();
    renderWithClient(<PromptTestsPage />);

    expect(await screen.findByRole("heading", { name: "Edit candidate and run shadow test" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Run shadow test now" }));

    await waitFor(() => {
      expect(projectsApi.runPromptShadowTest).toHaveBeenCalledWith("proj-123");
    });
    expect(projectsApi.updatePromptCandidate).not.toHaveBeenCalled();
    expect(await screen.findByText("Shadow run completed. 1 review item(s) created.")).toBeInTheDocument();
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
