import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import AdminPage from "./admin-client-page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";

const { replaceMock, searchParamGetMock } = vi.hoisted(() => ({
  replaceMock: vi.fn(),
  searchParamGetMock: vi.fn(() => null),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock }),
  useSearchParams: () => ({ get: searchParamGetMock }),
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    user: { username: "admin", role: "admin", projects: [] },
    isLoading: false,
    logout: vi.fn(),
  }),
}));

vi.mock("@/lib/e2e-mocks", () => ({
  useE2eMocks: () => null,
}));

describe("Admin overview landing", () => {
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
    expect(screen.getByRole("link", { name: "Open module: Users & Access" })).toHaveAttribute("href", "/admin/access");
    expect(screen.getByRole("link", { name: "Open module: Platform Ops" })).toHaveAttribute("href", "/admin/platform");
    expect(screen.getByRole("link", { name: "Open module: AI Governance" })).toHaveAttribute("href", "/admin/ai");
    expect(screen.getByRole("link", { name: "Open Account" })).toHaveAttribute("href", "/settings");
  });
});
