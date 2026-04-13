import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { UsageDailyMobileList, UsageProjectMobileList } from "./usage-mobile-lists";
import type { TokenUsageDayRow, TokenUsageScopeRow } from "@/types/api";

const dailyRows: TokenUsageDayRow[] = [
  {
    date: "2026-04-10",
    model: "gpt-5.4",
    input_tokens: 1234,
    output_tokens: 456,
  },
];

const projectRows: TokenUsageScopeRow[] = [
  {
    scope_id: "project-very-long-identifier",
    model: "gpt-5.4-mini",
    request_count: 19,
    input_tokens: 2345,
    output_tokens: 789,
    estimated_cost_usd: 12.5,
  },
];

describe("UsageDailyMobileList", () => {
  it("renders compact mobile cards with summary usage stats", () => {
    render(<UsageDailyMobileList rows={dailyRows} />);

    expect(screen.getByText("Day")).toBeInTheDocument();
    expect(screen.getByText("gpt-5.4")).toBeInTheDocument();
    expect(screen.getByText("1,234")).toBeInTheDocument();
    expect(screen.getByText("456")).toBeInTheDocument();
    expect(screen.getByText("1,690")).toBeInTheDocument();
  });
});

describe("UsageProjectMobileList", () => {
  it("renders wrapped project identifiers and project-level summary stats", () => {
    render(<UsageProjectMobileList rows={projectRows} />);

    const projectId = screen.getByText(projectRows[0]!.scope_id);
    expect(projectId).toHaveClass("break-all");
    expect(projectId).toHaveClass("font-mono");

    expect(screen.getByText("Requests")).toBeInTheDocument();
    expect(screen.getByText("19")).toBeInTheDocument();
    expect(screen.getByText("$12.50")).toBeInTheDocument();
    expect(screen.getByText("3,134")).toBeInTheDocument();
  });
});
