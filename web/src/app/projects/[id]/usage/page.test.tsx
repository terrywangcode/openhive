import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import {
  ProjectUsageBreakdownGrid,
  ProjectUsageScopeMobileList,
  UsageScopeCell,
} from "./usage-layout";
import type { TokenUsageScopeRow } from "@/types/api";

const scopeRow: TokenUsageScopeRow = {
  scope_id: "keeper:xiaomi_auto_sentiment_monitor:very-long-session-identifier-for-wrap-check",
  model: "qwen3-max",
  request_count: 4,
  input_tokens: 13_439,
  output_tokens: 1_240,
  estimated_cost_usd: 3.14,
};

describe("ProjectUsageBreakdownGrid", () => {
  it("keeps breakdown surfaces stacked until very wide screens", () => {
    const { container } = render(
      <ProjectUsageBreakdownGrid>
        <div>Agent Breakdown</div>
        <div>Session Breakdown</div>
      </ProjectUsageBreakdownGrid>,
    );

    expect(container.firstChild).toHaveClass("grid");
    expect(container.firstChild).toHaveClass("gap-6");
    expect(container.firstChild).toHaveClass("2xl:grid-cols-2");
    expect(container.firstChild).not.toHaveClass("xl:grid-cols-2");
  });
});

describe("UsageScopeCell", () => {
  it("wraps long scope identifiers instead of truncating them into a very wide column", () => {
    render(<UsageScopeCell row={scopeRow} />);

    const scopeId = screen.getByText(scopeRow.scope_id);
    const model = screen.getByText(scopeRow.model);

    expect(scopeId).toHaveClass("font-mono");
    expect(scopeId).toHaveClass("break-words");
    expect(scopeId).toHaveClass("[overflow-wrap:anywhere]");
    expect(model).toHaveClass("break-words");
    expect(model).toHaveClass("[overflow-wrap:anywhere]");
  });
});

describe("ProjectUsageScopeMobileList", () => {
  it("renders a stacked mobile fallback so usage breakdown does not rely on horizontal table scrolling", () => {
    render(
      <DashboardLanguageProvider>
        <ProjectUsageScopeMobileList rows={[scopeRow]} />
      </DashboardLanguageProvider>,
    );

    expect(screen.getByText("Scope")).toBeInTheDocument();
    expect(screen.getByText(scopeRow.scope_id)).toBeInTheDocument();
    expect(screen.getByText("Requests")).toBeInTheDocument();
    expect(screen.getByText("4")).toBeInTheDocument();
    expect(screen.getByText("14,679")).toBeInTheDocument();
  });
});
