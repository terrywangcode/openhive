import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type { ProjectDetail } from "@/types/api";
import { ProjectExtensionOperationsSection } from "./project-extension-operations-section";

const { apiMocks, MockApiError } = vi.hoisted(() => {
  class MockApiError extends Error {
    status: number;

    constructor(status: number, message: string) {
      super(message);
      this.status = status;
    }
  }

  return {
    apiMocks: {
      listProjectUsable: vi.fn(),
      assign: vi.fn(),
      updateAssignmentVersion: vi.fn(),
      unassign: vi.fn(),
      getInstalledSkillContent: vi.fn(),
      updateInstalledSkillContent: vi.fn(),
    },
    MockApiError,
  };
});

vi.mock("@/lib/api", () => ({
  ApiError: MockApiError,
  extensionsApi: {
    listProjectUsable: apiMocks.listProjectUsable,
    assign: apiMocks.assign,
    updateAssignmentVersion: apiMocks.updateAssignmentVersion,
    unassign: apiMocks.unassign,
  },
  projectsApi: {
    getInstalledSkillContent: apiMocks.getInstalledSkillContent,
    updateInstalledSkillContent: apiMocks.updateInstalledSkillContent,
  },
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    user: {
      username: "pm-user",
      role: "pm",
      projects: ["proj-001"],
    },
    isLoading: false,
    logout: vi.fn(),
  }),
}));

const baseProject: ProjectDetail = {
  project_id: "proj-001",
  project_name: "Project Atlas",
  status: "active",
  pm_user_id: "pm-user",
  created_at: "2025-01-01T00:00:00Z",
  keeper_installed_skills: [],
  keeper_skill_assignments: [],
  keeper_extension_assignments: [],
  agents: [
    {
      agent_id: "keeper:proj-001",
      agent_type: "keeper",
      status: "active",
      last_active: "2025-06-01T12:00:00Z",
      error_message: null,
    },
  ],
  scouts: [
    {
      agent_id: "scout:proj-001:grp1",
      group_id: "oc_grp1",
      group_name: "Customer Group A",
      group_type: "client",
      status: "active",
      installed_skills: ["document-reader-pdf"],
      installed_skill_assignments: [
        {
          name: "document-reader-pdf",
          template_name: "document-reader-pdf",
          version: "0.9.0",
          source: "builtin",
          local_path: "agents/scout__proj-001__oc_grp1/skills/document-reader-pdf",
          local_state: "clean",
          install_mode: "catalog",
          managed_by_extensions: ["skill_pack.document.reader"],
        },
      ],
      extension_assignments: [
        {
          project_id: "proj-001",
          extension_id: "skill_pack.document.reader",
          version: "0.9.0",
          assignment_type: "agent",
          agent_id: "scout:proj-001:grp1",
          enabled: true,
          assigned_at: "2025-06-01T08:30:00Z",
          assigned_by: "pm-user",
        },
      ],
      channel_id: "ch-001",
      role_description: "Track document questions in the group.",
      created_at: "2025-01-15T00:00:00Z",
    },
  ],
  recent_changes: [],
};

describe("ProjectExtensionOperationsSection", () => {
  beforeEach(() => {
    apiMocks.listProjectUsable.mockReset();
    apiMocks.assign.mockReset();
    apiMocks.updateAssignmentVersion.mockReset();
    apiMocks.unassign.mockReset();
    apiMocks.getInstalledSkillContent.mockReset();
    apiMocks.updateInstalledSkillContent.mockReset();
  });

  it("renders an entitlement-aware empty state when no extensions are entitled", async () => {
    apiMocks.listProjectUsable.mockResolvedValue({
      project_id: "proj-001",
      items: [],
      total: 0,
    });

    renderWithProviders(
      <ProjectExtensionOperationsSection projectId="proj-001" project={baseProject} />,
    );

    expect(await screen.findByText("No extensions are entitled for this PM yet.")).toBeInTheDocument();
    expect(screen.getByText("Ask an admin to grant this PM extension access and install the extension before assigning it here.")).toBeInTheDocument();
  });

  it("shows extension-managed local copies and disables edit when the right is revoked", async () => {
    apiMocks.listProjectUsable.mockResolvedValue({
      project_id: "proj-001",
      total: 1,
      items: [
        {
          catalog: {
            extension_id: "skill_pack.document.reader",
            extension_type: "skill_pack",
            version: "0.9.0",
            publisher: "openhive",
            display_name: "Document Reader Skills",
            description: "Read-only document skills.",
            source_type: "built_in",
            source_id: "builtin",
            trust_tier: "first_party",
            review_status: "first_party",
            runtime: "builtin",
            supported_channel_providers: ["feishu"],
            capabilities_provided: [],
            capabilities_required: [],
            install_ref: "/mock/skill-pack-document-reader/extension.yaml",
            docs_url: null,
          },
          installed: {
            extension_id: "skill_pack.document.reader",
            version: "0.9.0",
            installed_from_source_id: "builtin",
            installed_from_source_type: "built_in",
            install_state: "installed",
            enabled: true,
            installed_at: "2025-06-01T08:00:00Z",
            installed_by: "admin",
            local_runtime_ref: null,
            error: null,
          },
          entitlement: {
            extension_id: "skill_pack.document.reader",
            operator_user_id: "pm-user",
            rights: {
              can_assign: true,
              can_edit_local_copy: false,
              can_pin_version: true,
              can_upgrade_version: true,
              can_override_source: false,
              can_promote_shared: false,
            },
            created_at: "2025-06-01T08:00:00Z",
            updated_at: "2025-06-01T08:00:00Z",
            updated_by: "admin",
          },
          assignments: baseProject.scouts[0]?.extension_assignments ?? [],
        },
      ],
    });

    renderWithProviders(
      <ProjectExtensionOperationsSection projectId="proj-001" project={baseProject} />,
    );

    await waitFor(() => {
      expect(screen.getByText("Document Reader Skills")).toBeInTheDocument();
    });

    await userEvent.selectOptions(screen.getByLabelText("Target agent"), "scout:proj-001:grp1");

    expect(screen.getByText("Project-local copies")).toBeInTheDocument();
    expect(screen.getByText("Local copy edits revoked")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit local copy" })).toBeDisabled();
  });

  it("updates an assigned extension to the installed version from extension context", async () => {
    apiMocks.listProjectUsable.mockResolvedValue({
      project_id: "proj-001",
      total: 1,
      items: [
        {
          catalog: {
            extension_id: "skill_pack.document.reader",
            extension_type: "skill_pack",
            version: "1.2.0",
            publisher: "openhive",
            display_name: "Document Reader Skills",
            description: "Read-only document skills.",
            source_type: "built_in",
            source_id: "builtin",
            trust_tier: "first_party",
            review_status: "first_party",
            runtime: "builtin",
            supported_channel_providers: ["feishu"],
            capabilities_provided: [],
            capabilities_required: [],
            install_ref: "/mock/skill-pack-document-reader/extension.yaml",
            docs_url: null,
          },
          installed: {
            extension_id: "skill_pack.document.reader",
            version: "1.2.0",
            installed_from_source_id: "builtin",
            installed_from_source_type: "built_in",
            install_state: "installed",
            enabled: true,
            installed_at: "2025-06-01T08:00:00Z",
            installed_by: "admin",
            local_runtime_ref: null,
            error: null,
          },
          entitlement: {
            extension_id: "skill_pack.document.reader",
            operator_user_id: "pm-user",
            rights: {
              can_assign: true,
              can_edit_local_copy: true,
              can_pin_version: true,
              can_upgrade_version: true,
              can_override_source: false,
              can_promote_shared: false,
            },
            created_at: "2025-06-01T08:00:00Z",
            updated_at: "2025-06-01T08:00:00Z",
            updated_by: "admin",
          },
          assignments: [
            {
              project_id: "proj-001",
              extension_id: "skill_pack.document.reader",
              version: "0.9.0",
              assignment_type: "agent",
              agent_id: "scout:proj-001:grp1",
              enabled: true,
              assigned_at: "2025-06-01T08:30:00Z",
              assigned_by: "pm-user",
            },
          ],
        },
      ],
    });
    apiMocks.updateAssignmentVersion.mockResolvedValue({
      project_id: "proj-001",
      extension_id: "skill_pack.document.reader",
      assignment_type: "agent",
      agent_id: "scout:proj-001:grp1",
      target_agent_id: "scout:proj-001:grp1",
      target_agent_role: "scout",
      group_id: "oc_grp1",
      previous_version: "0.9.0",
      version: "1.2.0",
      installed_version: "1.2.0",
      status: "updated",
      message: "updated",
      affected_local_copies: [],
      supported_conflict_actions: [],
    });

    renderWithProviders(
      <ProjectExtensionOperationsSection projectId="proj-001" project={baseProject} />,
    );

    await waitFor(() => {
      expect(screen.getByText("Document Reader Skills")).toBeInTheDocument();
    });
    await userEvent.selectOptions(screen.getByLabelText("Target agent"), "scout:proj-001:grp1");
    await userEvent.click(screen.getByRole("button", { name: "Update to installed version" }));

    await waitFor(() => {
      expect(apiMocks.updateAssignmentVersion).toHaveBeenCalledWith({
        project_id: "proj-001",
        extension_id: "skill_pack.document.reader",
        target_version: "1.2.0",
        assignment_type: "agent",
        agent_id: "scout:proj-001:grp1",
      });
    });
    expect(screen.getByText("Extension version updated for the selected target.")).toBeInTheDocument();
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
      <DashboardLanguageProvider>{ui}</DashboardLanguageProvider>
    </QueryClientProvider>,
  );
}
