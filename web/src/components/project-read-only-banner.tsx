"use client";

import type { ReactNode } from "react";
import { ActionLink } from "@/components/ui/action-link";
import { Chip } from "@/components/ui/chip";
import { Surface } from "@/components/ui/surface";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";

export function ProjectReadOnlyBanner({
  title,
  description,
  projectId,
  actions,
}: {
  title: string;
  description: string;
  projectId: string;
  actions?: ReactNode;
}) {
  const { t } = useDashboardLanguage();
  const defaultActions = (
    <>
      <ActionLink href="/projects" variant="subtle">
        {t("projectOverview.page.backToProjects")}
      </ActionLink>
      <ActionLink
        href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`}
        variant="accent"
      >
        {t("projectOverview.reviewQueue.detail.openAudit")}
      </ActionLink>
    </>
  );

  return (
    <Surface tone="tint" className="space-y-4 border-slate-200 bg-slate-50 shadow-none">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-3xl space-y-2">
          <Chip tone="neutral">{t("projectCommon.projectStatus.archived")}</Chip>
          <div>
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
            <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">{actions ?? defaultActions}</div>
      </div>
    </Surface>
  );
}
