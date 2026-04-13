import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TrendChart, TrendRangeSelector } from "./trend-chart";
import type { MetricsDataPoint } from "@/types/api";

// echarts-for-react renders a canvas — mock it so jsdom doesn't choke
vi.mock("echarts-for-react", () => ({
  default: ({ style }: { style?: React.CSSProperties }) => (
    <div data-testid="echarts" style={style} />
  ),
}));

const sampleData: MetricsDataPoint[] = [
  { date: "2024-01-01", value: 3 },
  { date: "2024-01-02", value: 7 },
  { date: "2024-01-03", value: 2 },
];

describe("TrendChart", () => {
  it("renders the ECharts component when data is present", () => {
    render(<TrendChart data={sampleData} title="Negative Feedback" />);
    expect(screen.getByTestId("echarts")).toBeInTheDocument();
  });

  it("shows empty state when data array is empty", () => {
    render(<TrendChart data={[]} title="Negative Feedback" />);
    expect(screen.getByText("No data available")).toBeInTheDocument();
    expect(screen.queryByTestId("echarts")).not.toBeInTheDocument();
  });

  it("applies custom height to empty state container", () => {
    const { container } = render(<TrendChart data={[]} height={200} />);
    const el = container.firstChild as HTMLElement;
    expect(el.style.height).toBe("200px");
  });
});

describe("TrendRangeSelector", () => {
  it("renders 7D and 30D buttons", () => {
    render(<TrendRangeSelector value={7} onChange={() => {}} />);
    expect(screen.getByText("7D")).toBeInTheDocument();
    expect(screen.getByText("30D")).toBeInTheDocument();
  });

  it("highlights the selected range button", () => {
    render(<TrendRangeSelector value={7} onChange={() => {}} />);
    const active = screen.getByText("7D");
    const inactive = screen.getByText("30D");
    expect(active.className).toContain("bg-[var(--accent-soft)]");
    expect(active.className).toContain("border-[var(--border-strong)]");
    expect(inactive.className).toContain("bg-[var(--surface-panel)]");
  });

  it("calls onChange with correct days when a button is clicked", async () => {
    const onChange = vi.fn();
    render(<TrendRangeSelector value={7} onChange={onChange} />);
    await userEvent.click(screen.getByText("30D"));
    expect(onChange).toHaveBeenCalledWith(30);
  });

  it("calls onChange with 7 when 7D is clicked", async () => {
    const onChange = vi.fn();
    render(<TrendRangeSelector value={30} onChange={onChange} />);
    await userEvent.click(screen.getByText("7D"));
    expect(onChange).toHaveBeenCalledWith(7);
  });
});
