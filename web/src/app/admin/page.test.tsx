import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdminPage, { AdminAccessPage } from "./admin-client-page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";

const { searchParamGetMock, currentUserMock, adminApi, projectsApi } = vi.hoisted(() => ({
  searchParamGetMock: vi.fn(() => null),
  currentUserMock: vi.fn(() => ({ username: "admin", role: "admin", projects: [] as string[] })),
  adminApi: {
    listUsers: vi.fn(),
    listInviteCodes: vi.fn(),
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
});
