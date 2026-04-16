"use client";

import { formatDashboardNumber } from "@/lib/dashboard-format";
import type { DashboardLanguageCode } from "@/lib/dashboard-language";
import ReactECharts from "echarts-for-react";
import type { MetricsDataPoint } from "@/types/api";

interface TrendChartProps {
  data: MetricsDataPoint[];
  title?: string;
  color?: string;
  height?: number;
  language?: DashboardLanguageCode;
}

export function TrendChart({
  data,
  title = "Trend",
  color = "#141816",
  height = 300,
  language = "en",
}: TrendChartProps) {
  const dates = data.map((p) => p.date);
  const values = data.map((p) => p.value);
  const areaStart = "rgba(15, 107, 75, 0.20)";
  const areaEnd = "rgba(15, 107, 75, 0.02)";
  const gridLineColor = "#e4e9e4";
  const axisLineColor = "#e6e7e3";
  const pointFill = "#ffffff";

  const option = {
    title: {
      text: title,
      textStyle: { fontSize: 13, fontWeight: 600, color: "#202320" },
      top: 0,
      left: 2,
    },
    tooltip: {
      trigger: "axis",
      backgroundColor: "#ffffff",
      borderColor: "#d7d9d3",
      borderWidth: 1,
      padding: [12, 14],
      textStyle: { color: "#202320", fontSize: 12, fontWeight: 500 },
      extraCssText: "border-radius:14px;box-shadow:0 12px 30px rgba(20,24,22,0.08);",
      axisPointer: {
        type: "line",
        lineStyle: { color: "#c7cbc3", width: 1.5, type: "dashed" },
      },
      formatter: (params: unknown[]) => {
        const p = params[0] as { name: string; value: number };
        return `${p.name}<br/><span style="font-size:13px;font-weight:600">${formatDashboardNumber(language, p.value)}</span>`;
      },
    },
    grid: {
      left: 8,
      right: 14,
      top: title ? 38 : 12,
      bottom: 10,
      containLabel: true,
    },
    xAxis: {
      type: "category",
      data: dates,
      boundaryGap: false,
      axisLine: {
        lineStyle: { color: axisLineColor },
      },
      axisTick: { show: false },
      splitLine: { show: false },
      axisLabel: {
        fontSize: 11,
        color: "#8a9088",
        formatter: (val: string, index: number) =>
          index === 0 || index === dates.length - 1 ? formatShortDateLabel(val) : "",
      },
    },
    yAxis: {
      type: "value",
      minInterval: 1,
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: {
        lineStyle: { color: gridLineColor },
      },
      axisLabel: { show: false },
    },
    series: [
      {
        type: "line",
        data: values,
        smooth: false,
        symbol: "circle",
        symbolSize: data.length <= 1 ? 9 : 8,
        lineStyle: {
          color,
          width: 2,
        },
        itemStyle: {
          color,
          borderColor: pointFill,
          borderWidth: 2,
        },
        areaStyle: {
          color: {
            type: "linear",
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: areaStart },
              { offset: 1, color: areaEnd },
            ],
          },
        },
      },
    ],
  };

  return <ReactECharts option={option} style={{ height }} opts={{ renderer: "svg" }} />;
}

function formatShortDateLabel(value: string) {
  const date = new Date(value);
  return `${date.getMonth() + 1}/${date.getDate()}`;
}
