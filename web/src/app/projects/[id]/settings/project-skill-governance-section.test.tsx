import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import { ProjectSkillAssignmentsSection } from "./project-skill-governance-section";
import type { ProjectInstalledSkillContentInfo } from "@/types/api";

const {
  projectsApi,
  useAuth,
} = vi.hoisted(() => {
  let installedContent: ProjectInstalledSkillContentInfo = {
    target_agent_id: "keeper:proj-001",
    target_agent_role: "keeper" as const,
    group_id: null,
    skill_name: "project-planner",
    template_name: "project-planner",
    version: "2.0.0",
    source: "project-local" as const,
    local_path: "agents/keeper__proj-001/skills/project-planner",
    local_state: "clean" as const,
    skill_markdown: "---\nname: project-planner\nversion: 2.0.0\n---\n",
    script_content: 'import sys\nsys.stdout.write("ready\\n")\n',
  };

  return {
    useAuth: vi.fn(() => ({ user: { role: "admin" } })),
    projectsApi: {
      getSkillPolicy: vi.fn(async () => ({
        install_grants: {
          pm: {
            keeper: { allow_any: false, allow_override: false, allowed_skills: [] },
            scout: { allow_any: false, allow_override: false, allowed_skills: [] },
          },
          admin: {
            keeper: { allow_any: true, allow_override: true, allowed_skills: [] },
            scout: { allow_any: true, allow_override: true, allowed_skills: [] },
          },
          system: {
            keeper: { allow_any: true, allow_override: true, allowed_skills: [] },
            scout: { allow_any: true, allow_override: true, allowed_skills: [] },
          },
        },
      })),
      getSkillCatalog: vi.fn(async (_projectId: string, targetAgentRole: "keeper" | "scout") => ({
        actor_role: "admin" as const,
        target_agent_role: targetAgentRole,
        items: [],
        total: 0,
      })),
      installSkill: vi.fn(),
      upgradeSkill: vi.fn(),
      removeSkill: vi.fn(),
      getInstalledSkillContent: vi.fn(async () => installedContent),
      updateInstalledSkillContent: vi.fn(async (_projectId: string, _skillName: string, payload: { skill_markdown: string; script_content: string; target_agent_id: string }) => {
        installedContent = {
          ...installedContent,
          target_agent_id: payload.target_agent_id,
          skill_markdown: payload.skill_markdown,
          script_content: payload.script_content,
          local_state: "dirty",
        };
        return installedContent;
      }),
    },
  };
});

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    status: number;

    constructor(status: number, message: string) {
      super(message);
      this.status = status;
    }
  },
  projectsApi,
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth,
}));

describe("ProjectSkillAssignmentsSection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuth.mockReturnValue({ user: { role: "admin" } });
  });

  it("loads and saves installed local copy content for the selected target agent", async () => {
    renderWithProviders(
      <ProjectSkillAssignmentsSection
        projectId="proj-001"
        project={{
          project_id: "proj-001",
          project_name: "Project 1",
          status: "active",
          pm_user_id: "admin",
          created_at: "2026-04-21T00:00:00Z",
          keeper_installed_skills: ["project-planner"],
          keeper_skill_assignments: [
            {
              name: "project-planner",
              template_name: "project-planner",
              version: "2.0.0",
              source: "project-local",
              local_path: "agents/keeper__proj-001/skills/project-planner",
              local_state: "clean",
              install_mode: "override",
            },
          ],
          keeper_extension_assignments: [],
          agents: [
            {
              agent_id: "keeper:proj-001",
              agent_type: "keeper",
              status: "active",
              last_active: null,
              error_message: null,
            },
          ],
          scouts: [],
          recent_changes: [],
        }}
      />,
    );

    const markdownField = await screen.findByLabelText("SKILL.md");
    const scriptField = await screen.findByLabelText("scripts/run.py");
    expect(markdownField).toHaveValue("---\nname: project-planner\nversion: 2.0.0\n---\n");
    expect(scriptField).toHaveValue('import sys\nsys.stdout.write("ready\\n")\n');

    await userEvent.clear(scriptField);
    await userEvent.type(scriptField, 'import sys\nsys.stdout.write("edited local copy")');
    await userEvent.click(screen.getByRole("button", { name: "Save local copy" }));

    await waitFor(() => {
      expect(projectsApi.updateInstalledSkillContent).toHaveBeenCalledWith(
        "proj-001",
        "project-planner",
        {
          target_agent_id: "keeper:proj-001",
          skill_markdown: "---\nname: project-planner\nversion: 2.0.0\n---\n",
          script_content: 'import sys\nsys.stdout.write("edited local copy")',
        },
      );
    });
  });

  it("keeps project assignments available to PMs without exposing governance controls", async () => {
    useAuth.mockReturnValue({ user: { role: "pm" } });

    renderWithProviders(
      <ProjectSkillAssignmentsSection
        projectId="proj-001"
        project={{
          project_id: "proj-001",
          project_name: "Project 1",
          status: "active",
          pm_user_id: "pm-user",
          created_at: "2026-04-21T00:00:00Z",
          keeper_installed_skills: [],
          keeper_skill_assignments: [],
          keeper_extension_assignments: [],
          agents: [
            {
              agent_id: "keeper:proj-001",
              agent_type: "keeper",
              status: "active",
              last_active: null,
              error_message: null,
            },
          ],
          scouts: [],
          recent_changes: [],
        }}
      />,
    );

    expect(await screen.findByRole("heading", { name: "Skill assignments" })).toBeInTheDocument();
    expect(screen.getAllByText("PM").length).toBeGreaterThan(0);
    expect(screen.queryByRole("link", { name: "Open skill governance" })).not.toBeInTheDocument();
    expect(screen.queryByText("Grant matrix")).not.toBeInTheDocument();
  });
});

function renderWithProviders(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <DashboardLanguageProvider>
        {ui}
      </DashboardLanguageProvider>
    </QueryClientProvider>,
  );
}
