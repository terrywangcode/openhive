"use client";

import type { TokenUsageDayRow, TokenUsageScopeRow } from "@/types/api";

export function UsageDailyMobileList({ rows }: { rows: TokenUsageDayRow[] }) {
  return (
    <div className="space-y-3">
      {rows.map((row) => (
        <article
          key={getUsageRowKey(row)}
          className="rounded-[1.05rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
                Day
              </p>
              <p className="mt-1 text-sm font-semibold text-[var(--text-primary)]">{row.date}</p>
            </div>
            <span className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-2.5 py-1 text-xs font-medium text-[var(--text-secondary)]">
              {row.model}
            </span>
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-3">
            <UsageMetaCard label="Input" value={formatNumber(row.input_tokens)} />
            <UsageMetaCard label="Output" value={formatNumber(row.output_tokens)} />
            <UsageMetaCard label="Total" value={formatNumber(row.input_tokens + row.output_tokens)} />
          </div>
        </article>
      ))}
    </div>
  );
}

export function UsageProjectMobileList({ rows }: { rows: TokenUsageScopeRow[] }) {
  return (
    <div className="space-y-3">
      {rows.map((row) => (
        <article
          key={getUsageRowKey(row)}
          className="rounded-[1.05rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
        >
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
              Project
            </p>
            <p className="mt-1 break-all font-mono text-xs font-semibold leading-5 text-[var(--text-primary)]">
              {row.scope_id}
            </p>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-2.5 py-1 text-xs font-medium text-[var(--text-secondary)]">
              {row.model}
            </span>
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-3">
            <UsageMetaCard label="Requests" value={formatNumber(row.request_count)} />
            <UsageMetaCard label="Cost" value={formatCost(row.estimated_cost_usd)} />
            <UsageMetaCard label="Total" value={formatNumber(row.input_tokens + row.output_tokens)} />
          </div>
        </article>
      ))}
    </div>
  );
}

function UsageMetaCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
        {label}
      </p>
      <p className="mt-2 text-sm font-medium text-[var(--text-primary)] [overflow-wrap:anywhere]">{value}</p>
    </div>
  );
}

function getUsageRowKey(row: TokenUsageDayRow | TokenUsageScopeRow) {
  if ("date" in row) {
    return `${row.date}-${row.model}`;
  }
  return `${row.scope_id}-${row.model}`;
}

function formatNumber(value: number) {
  return new Intl.NumberFormat("en-US").format(value);
}

function formatCost(value: number | null | undefined) {
  if (value == null) {
    return "-";
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(value);
}
