import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import PromptTestsPage from "./page";
import type {
  ProjectDetail,
  PromptReviewConfig,
  PromptTestRecord,
  SkillEvolutionCandidate,
} from "@/types/api";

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
    listSkillEvolutionCandidates: vi.fn(),
    reviewSkillEvolutionCandidate: vi.fn(),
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

const skillPatchCandidate: SkillEvolutionCandidate = {
  candidate_id: "candidate-skill",
  project_id: "proj-123",
  agent_id: "keeper:proj-123",
  run_id: "run-001",
  trace_id: "trace-001",
  candidate_type: "installed_skill_patch",
  status: "pending",
  state_classification: "runtime_continuity",
  summary: "Tune the briefing skill fallback instructions.",
  rationale: "The completed run found a repeatable handoff failure and generated a bounded installed-skill patch.",
  evidence_refs: [
    {
      ref_type: "run_event",
      ref_id: "run-001:artifact",
      label: "Work Run evidence",
      excerpt: "Fallback instructions skipped the required citation check.",
    },
  ],
  target_surface: "installed_local_copy",
  confidence: 0.81,
  source_message_count: 2,
  source_tool_result_count: 1,
  review_count: 0,
  last_reviewed_at: null,
  expires_at: "2026-04-25T09:00:00Z",
  expired_at: null,
  detail_payload: {
    payload_type: "installed_skill_patch",
    target_agent_id: "keeper:proj-123",
    skill_name: "briefing-writer",
    local_path: "agents/keeper__proj-123/skills/briefing-writer",
    patch_preview: "{\"files\":[{\"path\":\"SKILL.md\",\"replacements\":[{\"old\":\"skip citations\",\"new\":\"verify citations\"}]}]}",
  },
  detail_payload_ref: null,
  created_at: "2026-04-16T10:15:00Z",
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
    projectsApi.listSkillEvolutionCandidates.mockReset();
    projectsApi.reviewSkillEvolutionCandidate.mockReset();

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
    projectsApi.listSkillEvolutionCandidates.mockResolvedValue([]);
    projectsApi.reviewSkillEvolutionCandidate.mockResolvedValue({
      affected_paths: ["agents/keeper__proj-123/skills/briefing-writer/SKILL.md"],
      candidate_id: "candidate-skill",
      candidate_type: "installed_skill_patch",
      change_id: "42",
      change_status: "applied",
      commit_hash: null,
      message: "Candidate approved and applied.",
      requested_decision: "approve",
      result_status: "applied",
      reviewed_candidate: {
        ...skillPatchCandidate,
        status: "applied",
        review_count: 1,
      },
    });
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
    expect(projectsApi.listSkillEvolutionCandidates).not.toHaveBeenCalled();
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

  it("surfaces installed skill patch candidates in Skill Evolution review", async () => {
    const user = userEvent.setup();
    projectsApi.listSkillEvolutionCandidates.mockResolvedValue([skillPatchCandidate]);

    renderWithClient(<PromptTestsPage />);

    expect(await screen.findByRole("heading", { name: "Actionable review queue" })).toBeInTheDocument();
    expect(screen.getAllByText("Tune the briefing skill fallback instructions.").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Installed skill patch").length).toBeGreaterThan(0);
    expect(screen.getAllByText("briefing-writer").length).toBeGreaterThan(0);
    expect(screen.getByText("Fallback instructions skipped the required citation check.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Approve & apply" }));

    await waitFor(() => {
      expect(projectsApi.reviewSkillEvolutionCandidate).toHaveBeenCalledWith(
        "proj-123",
        "candidate-skill",
        { approved: true },
      );
    });
    expect(await screen.findByText("Candidate approved and applied.")).toBeInTheDocument();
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
