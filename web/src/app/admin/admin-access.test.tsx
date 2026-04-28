import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import AdminPage from "./admin-client-page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import { useAuth } from "@/lib/auth-context";
import { adminApi } from "@/lib/api";

vi.mock("next/navigation", () => ({
  useSearchParams: () => ({
    get: () => null,
  }),
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/lib/e2e-mocks", () => ({
  useE2eMocks: () => null,
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    adminApi: {
      ...actual.adminApi,
      listUsers: vi.fn(),
      listInviteCodes: vi.fn(),
    },
  };
});

const mockedUseAuth = vi.mocked(useAuth);
const mockedAdminApi = vi.mocked(adminApi);

function renderAdminPage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <DashboardLanguageProvider>
        <AdminPage />
      </DashboardLanguageProvider>
    </QueryClientProvider>,
  );
}

describe("AdminPage access state", () => {
  beforeEach(() => {
    mockedUseAuth.mockReset();
    mockedAdminApi.listUsers.mockReset();
    mockedAdminApi.listInviteCodes.mockReset();
  });

  it("renders a forbidden state for authenticated non-admin users without firing admin queries", () => {
    mockedUseAuth.mockReturnValue({
      user: {
        username: "pm_viewer",
        role: "pm",
        projects: ["proj-001"],
      },
      isLoading: false,
      logout: vi.fn().mockResolvedValue(undefined),
    });

    renderAdminPage();

    expect(screen.getByRole("heading", { name: "Admin access required" })).toBeInTheDocument();
    expect(screen.getByText("Current role")).toBeInTheDocument();
    expect(screen.getByText("Required role")).toBeInTheDocument();
    expect(screen.getByText("PM")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open Projects" })).toHaveAttribute("href", "/projects");
    expect(screen.getByRole("link", { name: "Open Account" })).toHaveAttribute("href", "/settings");
    expect(mockedAdminApi.listUsers).not.toHaveBeenCalled();
    expect(mockedAdminApi.listInviteCodes).not.toHaveBeenCalled();
  });
});
