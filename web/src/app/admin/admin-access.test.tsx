import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi, beforeEach } from "vitest";
import AdminPage, { AdminAccessPage } from "./admin-client-page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import { useAuth } from "@/lib/auth-context";
import { adminApi } from "@/lib/api";
import type { AuthorizedUser, InviteCodeInfo } from "@/types/api";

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

function renderAdminAccessPage() {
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
        <AdminAccessPage />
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

  it("paginates the authorized users table and uses generalized identity copy", async () => {
    mockedUseAuth.mockReturnValue({
      user: {
        username: "admin",
        role: "admin",
        projects: [],
      },
      isLoading: false,
      logout: vi.fn().mockResolvedValue(undefined),
    });

    const users: AuthorizedUser[] = Array.from({ length: 12 }, (_, index) => ({
      username: `user-${String(index + 1).padStart(2, "0")}`,
      role: index === 0 ? "admin" : "pm",
      status: index === 10 ? "pending_activation" : "active",
      activation_expires_at: index === 10 ? "2026-04-12T09:00:00Z" : null,
      feishu_user_id: index === 10 ? "external-user-11" : null,
      invited_by: "admin",
      created_at: `2026-04-${String((index % 9) + 1).padStart(2, "0")}T09:00:00Z`,
    }));
    const inviteCodes: InviteCodeInfo[] = [];

    mockedAdminApi.listUsers.mockResolvedValue(users);
    mockedAdminApi.listInviteCodes.mockResolvedValue(inviteCodes);

    renderAdminAccessPage();

    expect(await screen.findByRole("heading", { name: "Activation and external identity" })).toBeInTheDocument();
    expect(await screen.findByRole("cell", { name: "user-01", exact: true })).toBeInTheDocument();
    expect(screen.getByText(/1-10 of 12 users/)).toBeInTheDocument();
    expect(screen.queryByRole("cell", { name: "user-11", exact: true })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Page 2" }));

    expect(await screen.findByText(/11-12 of 12 users/)).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "user-11", exact: true })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Edit external ID" })).not.toHaveLength(0);
    expect(screen.queryByRole("cell", { name: "user-01", exact: true })).not.toBeInTheDocument();
  });
});
