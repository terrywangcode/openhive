"use client";

import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { RunDetailPanel } from "@/components/run-detail";
import { ActionLink } from "@/components/ui/action-link";
import { PageHeader } from "@/components/ui/page-header";
import { Surface } from "@/components/ui/surface";
import { projectsApi } from "@/lib/api";
import { formatDashboardDateTime } from "@/lib/dashboard-format";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { getSampleRunDetailById } from "@/lib/sample-workspace";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";

export default function ProjectRunDetailPage() {
  const params = useParams();
  const projectId = params.id as string;
  const runId = params.runId as string;
  const { language, t } = useDashboardLanguage();
  const { sampleWorkspace } = useSampleWorkspaceState(projectId, language);

  const { data: run, isPending, error } = useQuery({
    queryKey: ["project-run", projectId, runId],
    queryFn: () => projectsApi.getRun(projectId, runId),
    enabled: !sampleWorkspace,
  });

  const effectiveRun = sampleWorkspace ? getSampleRunDetailById(runId, sampleWorkspace) : run;

  if (!sampleWorkspace && isPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">{t("projectRuns.detail.loading")}</div>
      </div>
    );
  }

  if (error || !effectiveRun) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">{t("projectRuns.detail.loadFailed")}</div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <ActionLink href={`/projects/${projectId}/runs`} variant="subtle">
        {t("projectRuns.detail.backToRuns")}
      </ActionLink>

      <PageHeader
        kicker={t("projectRuns.detail.pageKicker")}
        title={t("projectRuns.detail.pageTitle")}
        subtitle={`${effectiveRun.agent_id} · ${effectiveRun.started_at ? formatDashboardDateTime(language, effectiveRun.started_at) : effectiveRun.run_id}`}
      />

      <Surface tone="tint" padding="compact" className="shadow-none">
        <p className="text-sm text-[var(--text-secondary)]">
          {sampleWorkspace
            ? t("projectRuns.detail.sampleDescription")
            : t("projectRuns.detail.standardDescription")}
        </p>
      </Surface>

      <RunDetailPanel
        run={effectiveRun}
        selectedRunId={effectiveRun.run_id}
        onSelectRun={() => {}}
        runIds={[effectiveRun.run_id]}
      />
    </div>
  );
}
