"use client";

import Link from "next/link";
import { EmptyState } from "@/components/ui/empty-state";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";

export function AccessibleProjectLinks({ projectIds }: { projectIds: string[] }) {
  const { t } = useDashboardLanguage();

  if (projectIds.length === 0) {
    return (
      <EmptyState
        title={t("settings.noWorkspacesTitle")}
        description={t("settings.noWorkspacesDescription")}
        className="mt-3 px-4 py-8"
      />
    );
  }

  return (
    <ul className="mt-3 flex flex-wrap gap-2">
      {projectIds.map((projectId) => (
        <li key={projectId}>
          <Link
            href={`/projects/${encodeURIComponent(projectId)}`}
            className="inline-flex break-all rounded-full border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-3 py-1 text-xs font-medium text-[var(--text-primary)] transition hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)]"
          >
            {projectId}
          </Link>
        </li>
      ))}
    </ul>
  );
}
