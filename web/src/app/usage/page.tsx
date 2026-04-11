"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { projectsApi } from "@/lib/api";
import { Chip } from "@/components/ui/chip";
import { MetricCard } from "@/components/ui/metric-card";
import { PageHeader } from "@/components/ui/page-header";
import { Surface } from "@/components/ui/surface";
import { Tabs, type TabOption } from "@/components/ui/tabs";

const DAY_OPTIONS = [7, 14, 30] as const;
const DAY_TABS: readonly TabOption<(typeof DAY_OPTIONS)[number]>[] = DAY_OPTIONS.map((day) => ({
  value: day,
  label: `${day}d`,
}));

export default function UsageOverviewPage() {
  const [days, setDays] = useState<(typeof DAY_OPTIONS)[number]>(7);

  const { data: dailyUsage, isPending, error: dailyUsageError } = useQuery({
    queryKey: ["account-token-usage", days],
    queryFn: () => projectsApi.getAccountTokenUsage(days),
  });

  const { data: projectUsage, error: projectUsageError } = useQuery({
    queryKey: ["account-project-token-usage", days],
    queryFn: () => projectsApi.getAccountProjectTokenUsage(days),
  });

  if (isPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">Loading usage…</div>
      </div>
    );
  }

  if (dailyUsageError || projectUsageError) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">Failed to load usage.</div>
      </div>
    );
  }

  const totalInput = (dailyUsage ?? []).reduce((sum, row) => sum + row.input_tokens, 0);
  const totalOutput = (dailyUsage ?? []).reduce((sum, row) => sum + row.output_tokens, 0);
  const modelCount = new Set((dailyUsage ?? []).map((row) => row.model)).size;
  const projectCount = new Set((projectUsage ?? []).map((row) => row.scope_id)).size;

  return (
    <div data-testid="usage-page-container" className="space-y-6">
      <PageHeader
        kicker="Operations"
        title="Usage Overview"
        subtitle="Cross-project token usage for projects you can access."
        actions={<Tabs value={days} options={DAY_TABS} onChange={setDays} ariaLabel="Usage window" />}
      />

      <div className="flex flex-wrap items-center gap-2">
        <Chip tone="accent">Window: {days} days</Chip>
        <Chip tone="neutral">Models observed: {modelCount}</Chip>
        <Chip tone="neutral">Projects tracked: {projectCount}</Chip>
      </div>

      <section className="grid gap-4 md:grid-cols-3">
        <MetricCard label="Input Tokens" value={formatNumber(totalInput)} helper="Inbound model tokens across the selected window." />
        <MetricCard label="Output Tokens" value={formatNumber(totalOutput)} helper="Assistant tokens returned across the same period." tone="accent" />
        <MetricCard label="Total Tokens" value={formatNumber(totalInput + totalOutput)} helper="Combined token footprint for the current account view." />
      </section>

      <section className="grid gap-6 xl:grid-cols-[1.1fr_1fr]">
        <UsageTable
          title="Daily Usage by Model"
          subtitle="Each row aggregates one model on one calendar day."
          columns={[
            { label: "Date", mono: true },
            { label: "Model" },
            { label: "Input", align: "right" },
            { label: "Output", align: "right" },
          ]}
          rows={(dailyUsage ?? []).map((row) => [
            row.date,
            row.model,
            formatNumber(row.input_tokens),
            formatNumber(row.output_tokens),
          ])}
        />

        <UsageTable
          title="Project Breakdown"
          subtitle="Per-project rollups for the same time window."
          columns={[
            { label: "Project", mono: true },
            { label: "Model" },
            { label: "Requests", align: "right" },
            { label: "Cost", align: "right" },
            { label: "Total", align: "right" },
          ]}
          rows={(projectUsage ?? []).map((row) => [
            row.scope_id,
            row.model,
            formatNumber(row.request_count),
            formatCost(row.estimated_cost_usd),
            formatNumber(row.input_tokens + row.output_tokens),
          ])}
          emptyText="No cross-project usage data for this window."
        />
      </section>
    </div>
  );
}

function UsageTable({
  title,
  subtitle,
  columns,
  rows,
  emptyText = "No usage data for this window.",
}: {
  title: string;
  subtitle: string;
  columns: Array<{ label: string; mono?: boolean; align?: "left" | "right" }>;
  rows: string[][];
  emptyText?: string;
}) {
  return (
    <Surface>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-[var(--text-primary)]">{title}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">{subtitle}</p>
        </div>
        <Chip tone="neutral">{rows.length} row{rows.length === 1 ? "" : "s"}</Chip>
      </div>

      {rows.length === 0 ? (
        <div className="mt-6 text-sm text-[var(--text-tertiary)]">{emptyText}</div>
      ) : (
        <div className="mt-5 overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-[var(--border-subtle)] text-[11px] uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              <tr>
                {columns.map((column) => (
                  <th
                    key={column.label}
                    className={column.align === "right" ? "px-3 py-2 text-right font-semibold" : "px-3 py-2 font-semibold"}
                  >
                    {column.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rowIndex) => (
                <tr key={`${title}-${rowIndex}`} className="border-b border-[var(--border-subtle)]/70 last:border-b-0">
                  {row.map((cell, cellIndex) => {
                    const column = columns[cellIndex];
                    return (
                      <td
                        key={`${title}-${rowIndex}-${cellIndex}`}
                        className={[
                          "px-3 py-3 text-[var(--text-secondary)]",
                          column.align === "right" ? "text-right" : "text-left",
                          column.mono ? "font-mono text-xs text-[var(--text-primary)]" : "",
                        ].join(" ")}
                      >
                        {cell}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Surface>
  );
}

function formatNumber(value: number) {
  return new Intl.NumberFormat("en-US").format(value);
}

function formatCost(value: number | null | undefined) {
  if (value == null) {
    return "—";
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(value);
}
