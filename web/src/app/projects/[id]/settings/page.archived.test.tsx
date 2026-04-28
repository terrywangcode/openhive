import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ProjectSettingsPage from "./page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import { useAuth } from "@/lib/auth-context";
import type { ProjectDetail } from "@/types/api";

const reactQueryMocks = vi.hoisted(() => ({
  useMutation: vi.fn(),
  useQueries: vi.fn(),
  useQuery: vi.fn(),
  useQueryClient: vi.fn(),
}));

const apiMocks = vi.hoisted(() => ({
  getProject: vi.fn(),
  listChannels: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "proj-archived" }),
  usePathname: () => "/projects/proj-archived/settings",
}));

vi.mock("@tanstack/react-query", () => ({
  useMutation: reactQueryMocks.useMutation,
  useQueries: reactQueryMocks.useQueries,
  useQuery: reactQueryMocks.useQuery,
  useQueryClient: reactQueryMocks.useQueryClient,
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  ApiError: class MockApiError extends Error {
    status = 500;
  },
  channelsApi: {
    list: apiMocks.listChannels,
  },
  projectsApi: {
    get: apiMocks.getProject,
  },
  scoutsApi: {},
}));

const mockedUseAuth = vi.mocked(useAuth);

const archivedProject: ProjectDetail = {
  project_id: "proj-archived",
  project_name: "Archived Atlas",
  status: "archived",
  pm_user_id: "pm-user",
  created_at: "2026-04-01T00:00:00Z",
  keeper_installed_skills: [],
  keeper_skill_assignments: [],
  keeper_extension_assignments: [],
  agents: [],
  scouts: [],
  recent_changes: [],
};

describe("ProjectSettingsPage archived mode", () => {
  beforeEach(() => {
    reactQueryMocks.useMutation.mockReset();
    reactQueryMocks.useQueries.mockReset();
    reactQueryMocks.useQuery.mockReset();
    reactQueryMocks.useQueryClient.mockReset();
    apiMocks.getProject.mockReset();
    apiMocks.listChannels.mockReset();
    mockedUseAuth.mockReset();

    reactQueryMocks.useMutation.mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
    });
    reactQueryMocks.useQueries.mockReturnValue([]);
    reactQueryMocks.useQueryClient.mockReturnValue({
      invalidateQueries: vi.fn(),
      setQueryData: vi.fn(),
    });
    mockedUseAuth.mockReturnValue({
      user: { username: "admin", role: "admin", projects: ["proj-archived"] },
      isLoading: false,
      logout: vi.fn(),
    });
    apiMocks.getProject.mockResolvedValue(archivedProject);

    reactQueryMocks.useQuery.mockImplementation(({ queryKey, enabled = true }: { queryKey: unknown[]; enabled?: boolean }) => {
      if (!enabled) {
        return { data: undefined, isPending: false, error: null };
      }
      if (queryKey[0] === "project") {
        return { data: archivedProject, isPending: false, error: null };
      }
      throw new Error(`Unexpected enabled query: ${JSON.stringify(queryKey)}`);
    });
  });

  it("renders archived read-only sections without invoking live configuration queries", () => {
    render(
      <DashboardLanguageProvider>
        <ProjectSettingsPage />
      </DashboardLanguageProvider>,
    );

    expect(screen.getByRole("heading", { name: "Archived configuration is read-only" })).toBeInTheDocument();
    expect(screen.getByText(/project ai settings are no longer editable here/i)).toBeInTheDocument();
    expect(screen.getByText(/channel credentials and keeper routing are no longer editable/i)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Open overview" })[0]).toHaveAttribute("href", "/projects/proj-archived");
    expect(screen.getAllByRole("link", { name: "Open audit" })[0]).toHaveAttribute(
      "href",
      "/audit?scope=project&projectId=proj-archived",
    );
    expect(apiMocks.listChannels).not.toHaveBeenCalled();
  });
});
