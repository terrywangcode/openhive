import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import type { CSSProperties } from "react";
import { TrendChart } from "./trend-chart";
import type { MetricsDataPoint } from "@/types/api";

// echarts-for-react renders a canvas — mock it so jsdom doesn't choke
vi.mock("echarts-for-react", () => ({
  default: ({ option, style }: { option: unknown; style?: CSSProperties }) => (
    <div data-option={JSON.stringify(option)} data-testid="echarts" style={style} />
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

  it("passes title, dates, and values into the chart option", () => {
    render(<TrendChart data={sampleData} title="Negative Feedback" />);

    const chart = screen.getByTestId("echarts");
    const option = JSON.parse(chart.getAttribute("data-option") ?? "{}") as {
      title?: { text?: string };
      xAxis?: { data?: string[] };
      series?: Array<{ data?: number[] }>;
    };

    expect(option.title?.text).toBe("Negative Feedback");
    expect(option.xAxis?.data).toEqual(["2024-01-01", "2024-01-02", "2024-01-03"]);
    expect(option.series?.[0]?.data).toEqual([3, 7, 2]);
  });

  it("still renders a chart shell when data array is empty", () => {
    render(<TrendChart data={[]} title="Negative Feedback" />);

    const chart = screen.getByTestId("echarts");
    const option = JSON.parse(chart.getAttribute("data-option") ?? "{}") as {
      xAxis?: { data?: string[] };
      series?: Array<{ data?: number[] }>;
    };

    expect(chart).toBeInTheDocument();
    expect(option.xAxis?.data).toEqual([]);
    expect(option.series?.[0]?.data).toEqual([]);
  });

  it("applies the requested height to the chart container", () => {
    render(<TrendChart data={[]} height={200} />);
    expect(screen.getByTestId("echarts")).toHaveStyle({ height: "200px" });
  });
});
