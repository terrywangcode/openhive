import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ProjectsPage from "./projects-client-page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
  }),
  useSearchParams: () => ({
    get: () => null,
  }),
}));

vi.mock("@/lib/e2e-mocks", () => ({
  useE2eMocks: () => ({
    authenticated: true,
    mockUser: { username: "pm_owner", role: "pm" },
    mockProjects: [
      {
        project_id: "proj-001",
        project_name: "Release Sentinel",
        status: "active",
        pm_user_id: "pm_owner",
        keeper_status: "idle",
        scout_count: 0,
        pipeline_status: "stopped",
        today_signal_count: 0,
        pending_signal_count: 0,
        created_at: "2026-04-20T10:00:00.000Z",
      },
    ],
  }),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    templatesApi: {
      ...actual.templatesApi,
      list: vi.fn().mockResolvedValue([]),
    },
  };
});

function renderProjectsPage() {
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
        <ProjectsPage />
      </DashboardLanguageProvider>
    </QueryClientProvider>,
  );
}

describe("ProjectsPage lifecycle scope", () => {
  it("keeps the list honest about active-only visibility and removes unsupported status filters", async () => {
    renderProjectsPage();

    expect(await screen.findByText("Projects currently lists active workspaces only. Paused and archived views are not available here yet.")).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Project status" })).not.toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Keeper status" })).toBeInTheDocument();
  });
});
