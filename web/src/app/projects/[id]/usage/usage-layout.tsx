"use client";

import type { ReactNode } from "react";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardCurrency, formatDashboardNumber } from "@/lib/dashboard-format";
import type { TokenUsageScopeRow } from "@/types/api";

export function ProjectUsageBreakdownGrid({ children }: { children: ReactNode }) {
  return <section className="grid gap-6 2xl:grid-cols-2">{children}</section>;
}

export function UsageScopeCell({ row }: { row: TokenUsageScopeRow }) {
  return (
    <div className="min-w-0">
      <p className="break-words font-mono text-xs text-[var(--text-primary)] [overflow-wrap:anywhere]">
        {row.scope_id}
      </p>
      <p className="mt-1 break-words text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
        {row.model}
      </p>
    </div>
  );
}

export function ProjectUsageScopeMobileList({ rows }: { rows: TokenUsageScopeRow[] }) {
  const { language, t } = useDashboardLanguage();

  return (
    <div className="space-y-3">
      {rows.map((row) => (
        <article
          key={`${row.scope_id}-${row.model}`}
          className="rounded-[1.05rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
        >
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
              {t("projectUsage.scope")}
            </p>
            <UsageScopeCell row={row} />
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            <UsageMetaCard label={t("projectUsage.requests")} value={formatDashboardNumber(language, row.request_count)} />
            <UsageMetaCard label={t("usage.shared.input")} value={formatDashboardNumber(language, row.input_tokens)} />
            <UsageMetaCard label={t("usage.shared.output")} value={formatDashboardNumber(language, row.output_tokens)} />
            <UsageMetaCard label={t("usage.shared.cost")} value={formatDashboardCurrency(language, row.estimated_cost_usd)} />
          </div>
          <div className="mt-2">
            <UsageMetaCard
              label={t("usage.shared.total")}
              value={formatDashboardNumber(language, row.input_tokens + row.output_tokens)}
            />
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
