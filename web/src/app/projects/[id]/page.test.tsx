import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import ProjectDetailPage from "./page";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";

const SAMPLE_PROJECT_ID = "sample-operations-review";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: SAMPLE_PROJECT_ID }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => `/projects/${SAMPLE_PROJECT_ID}`,
}));

vi.mock("@/lib/e2e-mocks", () => ({
  useE2eMocks: () => null,
}));

vi.mock("@/lib/sample-workspace-state", () => ({
  useSampleWorkspaceState: () => ({
    sampleWorkspace: {
      project: {
        project_id: SAMPLE_PROJECT_ID,
        project_name: "Sample Operations Review",
      },
      auditEntries: [],
    },
    reviewDecision: "pending",
    setReviewDecision: () => undefined,
  }),
}));

vi.mock("./sample-workspace-sections", () => ({
  SampleProjectOverview: () => <div>Sample workspace overview</div>,
}));

describe("ProjectDetailPage", () => {
  it("renders the sample workspace overview instead of getting stuck on the loading state", async () => {
    renderWithClient(<ProjectDetailPage />);

    expect(await screen.findByText("Sample workspace overview")).toBeInTheDocument();
    expect(screen.queryByText("Loading project...")).not.toBeInTheDocument();
  });
});

function renderWithClient(ui: ReactNode) {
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
