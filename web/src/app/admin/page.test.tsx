import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdminPage, { AdminAccessPage, AdminSkillGovernancePage } from "./admin-client-page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";

const { searchParamGetMock, currentUserMock, adminApi, projectsApi } = vi.hoisted(() => ({
  searchParamGetMock: vi.fn(() => null),
  currentUserMock: vi.fn(() => ({ username: "admin", role: "admin", projects: [] as string[] })),
  adminApi: {
    listUsers: vi.fn(),
    listInviteCodes: vi.fn(),
    getSkillUserPolicy: vi.fn(),
    updateSkillUserPolicy: vi.fn(),
  },
  projectsApi: {
    list: vi.fn(),
    get: vi.fn(),
    getSkillPolicy: vi.fn(),
    updateSkillPolicy: vi.fn(),
    getSkillCatalog: vi.fn(),
  },
}));

vi.mock("next/navigation", () => ({
  useSearchParams: () => ({ get: searchParamGetMock }),
}));

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    status: number;

    constructor(status: number, message: string) {
      super(message);
      this.status = status;
    }
  },
  adminApi,
  projectsApi,
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    user: currentUserMock(),
    isLoading: false,
    logout: vi.fn(),
  }),
}));

vi.mock("@/lib/e2e-mocks", () => ({
  useE2eMocks: () => null,
}));

describe("Admin overview landing", () => {
  beforeEach(() => {
    searchParamGetMock.mockReset();
    searchParamGetMock.mockReturnValue(null);
    currentUserMock.mockReset();
    currentUserMock.mockReturnValue({ username: "admin", role: "admin", projects: [] });
    adminApi.listUsers.mockReset();
    adminApi.listInviteCodes.mockReset();
    adminApi.getSkillUserPolicy.mockReset();
    adminApi.updateSkillUserPolicy.mockReset();
    projectsApi.list.mockReset();
    projectsApi.get.mockReset();
    projectsApi.getSkillPolicy.mockReset();
    projectsApi.updateSkillPolicy.mockReset();
    projectsApi.getSkillCatalog.mockReset();
  });

  it("renders focused module entry cards instead of the legacy long admin surface", () => {
    render(
      <DashboardLanguageProvider>
        <AdminPage />
      </DashboardLanguageProvider>,
    );

    expect(screen.getByTestId("admin-overview-page")).toBeInTheDocument();
    expect(screen.getByText("Platform administration")).toBeInTheDocument();
    expect(screen.getByText("Users & Access")).toBeInTheDocument();
    expect(screen.getByText("Platform Ops")).toBeInTheDocument();
    expect(screen.getByText("AI Governance")).toBeInTheDocument();
    expect(screen.getByText("Skill Governance")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open module: Users & Access" })).toHaveAttribute("href", "/admin/access");
    expect(screen.getByRole("link", { name: "Open module: Platform Ops" })).toHaveAttribute("href", "/admin/platform");
    expect(screen.getByRole("link", { name: "Open module: AI Governance" })).toHaveAttribute("href", "/admin/ai");
    expect(screen.getByRole("link", { name: "Open module: Skill Governance" })).toHaveAttribute("href", "/admin/skill-governance");
    expect(screen.getByRole("link", { name: "Open Account" })).toHaveAttribute("href", "/settings");
  });

  it("shows a truthful forbidden state for non-admin access routes without firing protected queries", () => {
    currentUserMock.mockReturnValue({ username: "pm-user", role: "pm", projects: ["proj-001"] });

    render(
      <DashboardLanguageProvider>
        <AdminAccessPage />
      </DashboardLanguageProvider>,
    );

    expect(screen.getByTestId("admin-access-page")).toBeInTheDocument();
    expect(screen.getByText("Admin access required")).toBeInTheDocument();
    expect(screen.getByText("Current role")).toBeInTheDocument();
    expect(screen.getByText("Required role")).toBeInTheDocument();
    expect(adminApi.listUsers).not.toHaveBeenCalled();
    expect(adminApi.listInviteCodes).not.toHaveBeenCalled();
  });

  it("renders skill governance as PM user authorization instead of project policy management", async () => {
    adminApi.listUsers.mockResolvedValue([
      {
        username: "ou_pm1",
        role: "pm",
        status: "active",
        name: null,
        feishu_user_id: null,
        external_identity_provider: null,
        external_user_id: null,
        activation_expires_at: null,
        created_at: "2026-01-01T00:00:00Z",
      },
      {
        username: "alice-market-intel",
        role: "pm",
        status: "active",
        name: "Alice Market Intelligence",
        feishu_user_id: "ou_alice",
        external_identity_provider: null,
        external_user_id: null,
        activation_expires_at: null,
        created_at: "2026-01-01T00:00:00Z",
      },
      {
        username: "ou_admin",
        role: "admin",
        status: "active",
        name: null,
        feishu_user_id: null,
        external_identity_provider: null,
        external_user_id: null,
        activation_expires_at: null,
        created_at: "2026-01-01T00:00:00Z",
      },
    ]);
    adminApi.getSkillUserPolicy.mockResolvedValue({
      operator_user_id: "ou_pm1",
      install_grants: {
        keeper: { allow_any: false, allow_override: false, allowed_skills: ["project-planner"] },
        scout: { allow_any: true, allow_override: false, allowed_skills: [] },
      },
      catalog: {
        keeper: [
          {
            skill_name: "project-planner",
            version: "2.1.0",
            description: "Plan project work",
            source: "builtin",
          },
        ],
        scout: [],
      },
    });

    renderWithProviders(<AdminSkillGovernancePage />);

    expect(await screen.findByText("Choose the PM account to authorize")).toBeInTheDocument();
    expect(await screen.findByText("PM skill grants")).toBeInTheDocument();
    expect(screen.getByRole("searchbox", { name: "Search PM users" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /ou_pm1/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByLabelText("Project policy")).not.toBeInTheDocument();
    expect(projectsApi.list).not.toHaveBeenCalled();
    expect(projectsApi.getSkillPolicy).not.toHaveBeenCalled();

    await userEvent.type(screen.getByRole("searchbox", { name: "Search PM users" }), "ali");
    expect(screen.queryByRole("button", { name: /ou_pm1/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /alice-market-intel/ }));
    await waitFor(() => {
      expect(adminApi.getSkillUserPolicy).toHaveBeenCalledWith("alice-market-intel");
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
