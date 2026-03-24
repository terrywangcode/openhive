"use client";

import ReactECharts from "echarts-for-react";
import type { MetricsDataPoint } from "@/types/api";

interface TrendChartProps {
  data: MetricsDataPoint[];
  title?: string;
  color?: string;
  height?: number;
}

export function TrendChart({
  data,
  title = "Trend",
  color = "#ef4444",
  height = 300,
}: TrendChartProps) {
  const dates = data.map((p) => p.date);
  const values = data.map((p) => p.value);

  const option = {
    title: {
      text: title,
      textStyle: { fontSize: 14, fontWeight: 600, color: "#374151" },
    },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "cross" },
      formatter: (params: unknown[]) => {
        const p = params[0] as { name: string; value: number };
        return `${p.name}<br/>${p.value}`;
      },
    },
    grid: { left: 40, right: 20, top: 50, bottom: 40 },
    xAxis: {
      type: "category",
      data: dates,
      axisLabel: {
        fontSize: 11,
        color: "#6b7280",
        formatter: (val: string) => val.slice(5), // show MM-DD
      },
    },
    yAxis: {
      type: "value",
      minInterval: 1,
      axisLabel: { fontSize: 11, color: "#6b7280" },
    },
    series: [
      {
        type: "line",
        data: values,
        smooth: true,
        symbol: "circle",
        symbolSize: 4,
        lineStyle: { color, width: 2 },
        itemStyle: { color },
        areaStyle: {
          color: {
            type: "linear",
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: color + "33" },
              { offset: 1, color: color + "00" },
            ],
          },
        },
      },
    ],
  };

  if (data.length === 0) {
    return (
      <div
        className="flex items-center justify-center text-gray-400 text-sm bg-gray-50 rounded-lg border"
        style={{ height }}
      >
        No data available
      </div>
    );
  }

  return (
    <ReactECharts
      option={option}
      style={{ height }}
      opts={{ renderer: "svg" }}
    />
  );
}

interface RangeSelectorProps {
  value: number;
  onChange: (days: number) => void;
}

export function TrendRangeSelector({ value, onChange }: RangeSelectorProps) {
  const options = [
    { label: "7D", days: 7 },
    { label: "30D", days: 30 },
  ];

  return (
    <div className="flex gap-1">
      {options.map(({ label, days }) => (
        <button
          key={days}
          onClick={() => onChange(days)}
          className={`px-3 py-1 text-xs rounded font-medium transition-colors ${
            value === days
              ? "bg-blue-600 text-white"
              : "bg-gray-100 text-gray-600 hover:bg-gray-200"
          }`}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
