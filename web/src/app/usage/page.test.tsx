import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import UsageOverviewPage from "./page";
import { UsageDailyMobileList, UsageProjectMobileList } from "./usage-mobile-lists";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type { TokenUsageDayRow, TokenUsageScopeRow } from "@/types/api";

vi.mock("@/components/trend-chart", () => ({
  TrendChart: () => <div>Trend chart</div>,
}));

const { projectsApi } = vi.hoisted(() => ({
  projectsApi: {
    getAccountTokenUsage: vi.fn(),
    getAccountProjectTokenUsage: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
  projectsApi,
}));

function makeDailyRow(index: number): TokenUsageDayRow {
  const day = String(index + 1).padStart(2, "0");
  return {
    date: `2026-04-${day}`,
    model: "qwen3-max",
    input_tokens: 1_000 + index,
    output_tokens: 100 + index,
  };
}

function makeProjectRow(index: number): TokenUsageScopeRow {
  return {
    scope_id: `project-${String(index + 1).padStart(2, "0")}`,
    model: "qwen3-max",
    request_count: 10 + index,
    input_tokens: 1_000 + index,
    output_tokens: 100 + index,
    estimated_cost_usd: 1.25 + index,
  };
}

const mobileDailyRows: TokenUsageDayRow[] = [
  {
    date: "2026-04-10",
    model: "gpt-5.4",
    input_tokens: 1234,
    output_tokens: 456,
  },
];

const mobileProjectRows: TokenUsageScopeRow[] = [
  {
    scope_id: "project-very-long-identifier",
    model: "gpt-5.4-mini",
    request_count: 19,
    input_tokens: 2345,
    output_tokens: 789,
    estimated_cost_usd: 12.5,
  },
];

describe("UsageOverviewPage", () => {
  beforeEach(() => {
    projectsApi.getAccountTokenUsage.mockReset();
    projectsApi.getAccountProjectTokenUsage.mockReset();
    projectsApi.getAccountTokenUsage.mockImplementation(async (days: number) =>
      Array.from({ length: days === 7 ? 7 : 12 }, (_, index) => makeDailyRow(index)),
    );
    projectsApi.getAccountProjectTokenUsage.mockImplementation(async (days: number) =>
      Array.from({ length: days === 7 ? 7 : 12 }, (_, index) => makeProjectRow(index)),
    );
  });

  it("paginates both daily and project usage tables", async () => {
    const user = userEvent.setup();

    renderWithClient(<UsageOverviewPage />);

    expect((await screen.findAllByText("2026-04-01")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("2026-04-10").length).toBeGreaterThan(0);
    expect(screen.queryByText("2026-04-11")).not.toBeInTheDocument();
    expect(screen.getAllByText("project-10").length).toBeGreaterThan(0);
    expect(screen.queryByText("project-11")).not.toBeInTheDocument();
    expect(screen.getAllByText("1-10 of 12 rows")).toHaveLength(2);
    expect(screen.getAllByText("1-10 of 12 projects")).toHaveLength(2);

    const nextButtons = screen.getAllByRole("button", { name: "Next page" });
    await user.click(nextButtons[0]);

    expect((await screen.findAllByText("2026-04-11")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("2026-04-12").length).toBeGreaterThan(0);
    expect(screen.queryByText("2026-04-10")).not.toBeInTheDocument();
    expect(screen.getAllByText("11-12 of 12 rows")).toHaveLength(2);

    await user.click(screen.getAllByRole("button", { name: "Next page" }).at(-1)!);

    expect((await screen.findAllByText("project-11")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("project-12").length).toBeGreaterThan(0);
    expect(screen.queryByText("project-10")).not.toBeInTheDocument();
    expect(screen.getAllByText("11-12 of 12 projects")).toHaveLength(2);
  });

  it("resets pagination when the usage window changes", async () => {
    const user = userEvent.setup();

    renderWithClient(<UsageOverviewPage />);

    await screen.findAllByText("2026-04-01");
    await user.click(screen.getAllByRole("button", { name: "Next page" })[0]);
    expect((await screen.findAllByText("2026-04-11")).length).toBeGreaterThan(0);

    await user.click(screen.getByRole("tab", { name: "7d" }));

    expect((await screen.findAllByText("2026-04-01")).length).toBeGreaterThan(0);
    expect(screen.queryByText("2026-04-11")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Next page" })).not.toBeInTheDocument();
  });
});

describe("UsageDailyMobileList", () => {
  it("renders compact mobile cards with summary usage stats", () => {
    render(<UsageDailyMobileList rows={mobileDailyRows} />);

    expect(screen.getByText("Day")).toBeInTheDocument();
    expect(screen.getByText("gpt-5.4")).toBeInTheDocument();
    expect(screen.getByText("1,234")).toBeInTheDocument();
    expect(screen.getByText("456")).toBeInTheDocument();
    expect(screen.getByText("1,690")).toBeInTheDocument();
  });
});

describe("UsageProjectMobileList", () => {
  it("renders wrapped project identifiers and project-level summary stats", () => {
    render(<UsageProjectMobileList rows={mobileProjectRows} />);

    const projectId = screen.getByText(mobileProjectRows[0]!.scope_id);
    expect(projectId).toHaveClass("break-all");
    expect(projectId).toHaveClass("font-mono");

    expect(screen.getByText("Requests")).toBeInTheDocument();
    expect(screen.getByText("19")).toBeInTheDocument();
    expect(screen.getByText("$12.50")).toBeInTheDocument();
    expect(screen.getByText("3,134")).toBeInTheDocument();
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
