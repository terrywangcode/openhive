import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type { ExtensionCatalogRecord, ProjectDetail } from "@/types/api";
import { ProjectExtensionEntitlementSection } from "./project-extension-entitlement-section";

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
      listCatalog: vi.fn(),
      listInstalled: vi.fn(),
      listEntitlements: vi.fn(),
      updateEntitlement: vi.fn(),
      deleteEntitlement: vi.fn(),
      listUsers: vi.fn(),
    },
    MockApiError,
  };
});

vi.mock("@/lib/api", () => ({
  ApiError: MockApiError,
  extensionsApi: {
    listCatalog: apiMocks.listCatalog,
    listInstalled: apiMocks.listInstalled,
    listEntitlements: apiMocks.listEntitlements,
    updateEntitlement: apiMocks.updateEntitlement,
    deleteEntitlement: apiMocks.deleteEntitlement,
  },
  adminApi: {
    listUsers: apiMocks.listUsers,
  },
}));

const catalogExtension: ExtensionCatalogRecord = {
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
  install_ref: "/mock/extensions/builtin/skill-pack-document-reader/extension.yaml",
  docs_url: null,
};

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
      last_active: null,
      error_message: null,
    },
  ],
  scouts: [],
  recent_changes: [],
};

describe("ProjectExtensionEntitlementSection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.listCatalog.mockResolvedValue({
      items: [catalogExtension],
      total: 1,
    });
    apiMocks.listInstalled.mockResolvedValue({
      items: [
        {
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
      ],
    });
    apiMocks.listEntitlements.mockResolvedValue({
      items: [],
      total: 0,
    });
    apiMocks.listUsers.mockResolvedValue([
      {
        username: "pm-user",
        name: "PM User",
        role: "pm",
        status: "active",
        activation_expires_at: null,
        feishu_user_id: null,
        invited_by: "admin",
        created_at: "2025-01-01T00:00:00Z",
      },
    ]);
    apiMocks.updateEntitlement.mockResolvedValue({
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
    });
  });

  it("grants a catalog extension to the project PM with default PM rights", async () => {
    renderWithProviders(
      <ProjectExtensionEntitlementSection projectId="proj-001" project={baseProject} />,
    );

    await screen.findByText("Document Reader Skills");
    expect(screen.getByText("Draft until granted")).toBeInTheDocument();
    expect(screen.getByText("These checked rights are the default grant draft. They are not active until you click Grant extension.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Grant extension" }));

    await waitFor(() => {
      expect(apiMocks.updateEntitlement).toHaveBeenCalledWith(
        "skill_pack.document.reader",
        "pm-user",
        {
          rights: {
            can_assign: true,
            can_edit_local_copy: true,
            can_pin_version: true,
            can_upgrade_version: true,
            can_override_source: false,
            can_promote_shared: false,
          },
        },
      );
    });
  });

  it("loads an existing grant and revokes it from the current grants list", async () => {
    apiMocks.listEntitlements.mockResolvedValue({
      total: 1,
      items: [
        {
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
          updated_at: "2025-06-01T08:30:00Z",
          updated_by: "admin",
        },
      ],
    });
    apiMocks.deleteEntitlement.mockResolvedValue({
      extension_id: "skill_pack.document.reader",
      operator_user_id: "pm-user",
      rights: {},
      created_at: "2025-06-01T08:00:00Z",
      updated_at: "2025-06-01T08:30:00Z",
      updated_by: "admin",
    });

    renderWithProviders(
      <ProjectExtensionEntitlementSection projectId="proj-001" project={baseProject} />,
    );

    expect(await screen.findByText("PM pm-user")).toBeInTheDocument();
    expect(screen.queryByText("Draft until granted")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("checkbox", { name: /Edit local copy/ })).not.toBeChecked();
    });

    await userEvent.click(screen.getByRole("button", { name: "Revoke" }));

    await waitFor(() => {
      expect(apiMocks.deleteEntitlement).toHaveBeenCalledWith(
        "skill_pack.document.reader",
        "pm-user",
      );
    });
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
