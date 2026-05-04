"use client";

import type { ReactNode } from "react";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { ActionLink } from "@/components/ui/action-link";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { PageLoader } from "@/components/ui/page-loader";
import { Surface } from "@/components/ui/surface";
import { GovernedChangeReviewPanel } from "@/components/governed-change-review-panel";
import { ProjectReadOnlyBanner } from "@/components/project-read-only-banner";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { formatDashboardDateTime } from "@/lib/dashboard-format";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { projectsApi } from "@/lib/api";
import type { ChangeRecord, OperationalActionProposalRecord } from "@/types/api";

type SeverityTone = "info" | "warning" | "danger";

const SEVERITY_TONES: Record<string, SeverityTone> = {
  low: "info",
  medium: "warning",
  high: "danger",
};

export default function ProjectExceptionsPage() {
  const params = useParams();
  const projectId = params.id as string;
  const queryClient = useQueryClient();
  const { language, t } = useDashboardLanguage();
  const [selectedProposalId, setSelectedProposalId] = useState<string | null>(null);
  const [reviewError, setReviewError] = useState<string | null>(null);

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
  });

  const { data: actionPage, isPending: actionsPending, error: actionsError } = useQuery({
    queryKey: ["operational-actions", projectId],
    queryFn: () => projectsApi.listOperationalActions(projectId, { limit: 100, includeLegacy: true }),
    enabled: !!project,
  });

  const proposals = useMemo(() => actionPage?.items ?? [], [actionPage?.items]);
  const preferredProposalId = proposals[0]?.proposal_id ?? null;
  const effectiveProposalId = proposals.some((item) => item.proposal_id === selectedProposalId)
    ? selectedProposalId
    : preferredProposalId;
  const selectedFromList = proposals.find((item) => item.proposal_id === effectiveProposalId) ?? null;

  const { data: selectedDetail } = useQuery({
    queryKey: ["operational-action", projectId, effectiveProposalId],
    queryFn: () => projectsApi.getOperationalAction(projectId, effectiveProposalId as string),
    enabled: !!effectiveProposalId,
  });
  const selected = selectedDetail ?? selectedFromList;

  const reviewMutation = useMutation({
    mutationFn: ({ proposal, approved }: { proposal: OperationalActionProposalRecord; approved: boolean }) => {
      if (!proposal.change_id) {
        throw new Error("Operational action is not linked to a governed change.");
      }
      return projectsApi.reviewChange(projectId, proposal.change_id, { approved });
    },
    onMutate: () => setReviewError(null),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["operational-actions", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["operational-action", projectId, effectiveProposalId] }),
        queryClient.invalidateQueries({ queryKey: ["project", projectId] }),
      ]);
    },
    onError: (error) => {
      setReviewError(error instanceof Error ? error.message : t("exceptions.panel.decisionFailed"));
    },
  });

  const counts = useMemo(() => ({
    pending: proposals.filter((item) => item.status === "pending").length,
    applied: proposals.filter((item) => item.status === "applied").length,
    failed: proposals.filter((item) => item.status === "failed" || item.status === "retryable").length,
  }), [proposals]);

  if (projectPending || (project && actionsPending)) {
    return <PageLoader title={t("exceptions.page.loadingTitle")} description={t("exceptions.page.loadingDescription")} />;
  }

  if (projectError || actionsError || !project) {
    return (
      <EmptyState
        title={t("exceptions.page.failedTitle")}
        description={t("exceptions.page.failedDescription")}
        tone="danger"
      />
    );
  }

  return (
    <ProjectWorkspaceShell
      project={project}
      projectId={projectId}
      title={project.project_name}
      subtitle={t("exceptions.page.subtitle")}
      actions={<ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">{t("exceptions.page.openAudit")}</ActionLink>}
    >
      {project.status === "archived" ? (
        <ProjectReadOnlyBanner
          projectId={projectId}
          title={t("projectOverview.archivedBanner.title")}
          description={t("projectOverview.archivedBanner.description")}
        />
      ) : null}

      <Surface className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("exceptions.page.title")}</h2>
            <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{t("exceptions.page.description")}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Chip tone="warning">{t("exceptions.page.pendingCount", { count: counts.pending })}</Chip>
            <Chip tone="success">{t("exceptions.page.appliedCount", { count: counts.applied })}</Chip>
            <Chip tone="danger">{t("exceptions.page.failedCount", { count: counts.failed })}</Chip>
          </div>
        </div>

        {proposals.length === 0 ? (
          <EmptyState title={t("exceptions.page.emptyTitle")} description={t("exceptions.page.emptyDescription")} />
        ) : (
          <div className="grid gap-4 xl:grid-cols-[minmax(18rem,0.82fr)_minmax(0,1.18fr)]">
            <div className="space-y-2">
              {proposals.map((proposal) => (
                <button
                  key={proposal.proposal_id}
                  type="button"
                  className={`w-full rounded-[1rem] border px-4 py-3 text-left transition ${proposal.proposal_id === selected?.proposal_id ? "border-[#d7dbd4] bg-white shadow-[0_4px_12px_rgba(20,24,22,0.05)]" : "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] hover:bg-white"}`}
                  onClick={() => setSelectedProposalId(proposal.proposal_id)}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <Chip tone={SEVERITY_TONES[proposal.finding?.severity ?? "medium"] ?? "warning"}>{proposal.finding?.severity ?? "medium"}</Chip>
                    <Chip tone={proposal.status === "pending" ? "warning" : proposal.status === "applied" ? "success" : proposal.status === "failed" ? "danger" : "neutral"}>{proposal.status}</Chip>
                  </div>
                  <p className="mt-2 text-sm font-semibold text-[var(--text-primary)]">{proposal.title}</p>
                  <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{proposal.summary}</p>
                  <p className="mt-2 text-xs text-[var(--text-tertiary)] [overflow-wrap:anywhere]">
                    {stringValue(proposal.finding?.subject?.label) || proposal.action_type} · {formatDashboardDateTime(language, proposal.created_at)}
                  </p>
                </button>
              ))}
            </div>

            {selected ? (
              <OperationalActionInspector
                proposal={selected}
                projectId={projectId}
                archived={project.status === "archived"}
                acting={reviewMutation.isPending}
                actionError={reviewError}
                onApprove={() => reviewMutation.mutate({ proposal: selected, approved: true })}
                onReject={() => reviewMutation.mutate({ proposal: selected, approved: false })}
              />
            ) : (
              <EmptyState title={t("exceptions.panel.noSelectionTitle")} description={t("exceptions.panel.noSelectionDescription")} />
            )}
          </div>
        )}
      </Surface>
    </ProjectWorkspaceShell>
  );
}

function OperationalActionInspector({
  proposal,
  projectId,
  archived,
  acting,
  actionError,
  onApprove,
  onReject,
}: {
  proposal: OperationalActionProposalRecord;
  projectId: string;
  archived: boolean;
  acting: boolean;
  actionError: string | null;
  onApprove: () => void;
  onReject: () => void;
}) {
  const { language, t } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const evidence = proposal.finding?.evidence ?? {};
  const excerpts = Array.isArray(evidence.excerpts) ? evidence.excerpts : [];
  const refs = Array.isArray(evidence.refs) ? evidence.refs : [];
  const auditEvents = proposal.audit_events ?? [];
  const change = proposalToChangeRecord(proposal, projectId);
  const reviewable = !!proposal.change_id && !archived;
  const outcomeMutation = useMutation({
    mutationFn: (status: string) => {
      if (!proposal.latest_execution) {
        throw new Error("No execution is available for outcome recording.");
      }
      return projectsApi.recordOperationalOutcome(projectId, proposal.latest_execution.execution_id, {
        status,
        summary: status === "resolved"
          ? "Manually marked resolved from Action Inbox."
          : "Manually marked escalated from Action Inbox.",
        external_ref: proposal.latest_execution.external_ref ?? undefined,
        metadata: { source_surface: "action_inbox" },
      });
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["operational-actions", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["operational-action", projectId, proposal.proposal_id] }),
      ]);
    },
  });

  return (
    <div className="overflow-hidden rounded-[1.1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)]">
      <div className="space-y-4 px-4 py-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{proposal.action_type}</p>
            <h3 className="mt-2 text-base font-semibold text-[var(--text-primary)]">{proposal.title}</h3>
            <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{proposal.summary}</p>
          </div>
          <Chip tone={proposal.status === "pending" ? "warning" : proposal.status === "applied" ? "success" : proposal.status === "failed" ? "danger" : "neutral"}>{proposal.status}</Chip>
        </div>

        <Panel title={t("exceptions.panel.evidenceTitle")}>
          <p className="text-sm leading-6 text-[var(--text-secondary)]">{stringValue(evidence.why_it_matters) || proposal.finding?.summary}</p>
          <div className="mt-3 space-y-2">
            {excerpts.map((excerpt, index) => (
              <blockquote key={index} className="rounded-[0.85rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-2 text-sm leading-6 text-[var(--text-secondary)]">
                &ldquo;{stringValue(objectValue(excerpt).text)}&rdquo;
                {stringValue(objectValue(excerpt).sender) ? <span className="mt-1 block text-xs text-[var(--text-tertiary)]">{stringValue(objectValue(excerpt).sender)}</span> : null}
              </blockquote>
            ))}
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            {refs.map((ref, index) => <Chip key={index} tone="neutral">{stringValue(objectValue(ref).label) || stringValue(objectValue(ref).ref_id)}</Chip>)}
          </div>
        </Panel>

        <div className="grid gap-3 lg:grid-cols-2">
          <Panel title={t("exceptions.panel.actionTitle")}>
            <KeyValue label="Target" value={actionTargetLabel(proposal)} />
            <KeyValue label="Connector" value={actionConnectorLabel(proposal)} />
            <KeyValue label="Local artifact" value={actionArtifactPath(proposal)} />
            <KeyValue label="Preview" value={actionPreview(proposal)} />
          </Panel>
          <Panel title={t("exceptions.panel.policyTitle")}>
            <KeyValue label="Required role" value={stringValue(proposal.approval_policy?.required_role) || "none"} />
            <KeyValue label="Explanation" value={stringValue(proposal.approval_policy?.explanation) || "Policy decision unavailable."} />
          </Panel>
        </div>

        <Panel title={t("exceptions.panel.executionTitle")}>
          {proposal.latest_execution ? (
            <div className="space-y-2">
              <KeyValue label="Status" value={proposal.latest_execution.status} />
              <KeyValue label="Connector" value={proposal.latest_execution.connector_id} />
              <KeyValue label="External ref" value={externalRefLabel(proposal.latest_execution.external_ref)} />
              <KeyValue label="Affected paths" value={(proposal.latest_execution.affected_paths ?? []).join(", ") || "none"} />
            </div>
          ) : <p className="text-sm text-[var(--text-secondary)]">{t("exceptions.panel.noExecution")}</p>}
        </Panel>

        <Panel title={t("exceptions.panel.outcomeTitle")}>
          {proposal.latest_outcome ? (
            <div className="space-y-2">
              <KeyValue label="Status" value={proposal.latest_outcome.status} />
              <KeyValue label="Summary" value={proposal.latest_outcome.summary ?? ""} />
              <KeyValue label="Sync status" value={proposal.latest_outcome.sync_status ?? ""} />
              <KeyValue label="Sync error" value={proposal.latest_outcome.sync_error ?? ""} />
              <KeyValue label="External ref" value={externalRefLabel(proposal.latest_outcome.external_ref)} />
              <KeyValue label="Observed" value={formatDashboardDateTime(language, proposal.latest_outcome.observed_at)} />
            </div>
          ) : (
            <div className="space-y-3">
              <p className="text-sm text-[var(--text-secondary)]">{t("exceptions.panel.noOutcome")}</p>
              {!archived && proposal.latest_execution ? (
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
                    disabled={outcomeMutation.isPending}
                    onClick={() => outcomeMutation.mutate("resolved")}
                  >
                    {t("exceptions.panel.markResolved")}
                  </button>
                  <button
                    type="button"
                    className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
                    disabled={outcomeMutation.isPending}
                    onClick={() => outcomeMutation.mutate("escalated")}
                  >
                    {t("exceptions.panel.markEscalated")}
                  </button>
                </div>
              ) : null}
              {outcomeMutation.error ? (
                <p className="text-sm text-[var(--danger-primary)]">
                  {outcomeMutation.error instanceof Error ? outcomeMutation.error.message : t("exceptions.panel.outcomeUpdateFailed")}
                </p>
              ) : null}
            </div>
          )}
        </Panel>

        <Panel title={t("exceptions.panel.auditTitle")}>
          {auditEvents.length > 0 ? (
            <div className="space-y-2">
              {auditEvents.map((event) => (
                <div key={event.event_id} className="rounded-[0.85rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-2">
                  <p className="text-sm font-medium text-[var(--text-primary)]">{event.event_type}</p>
                  <p className="mt-1 text-sm text-[var(--text-secondary)]">{event.message}</p>
                  <p className="mt-1 text-xs text-[var(--text-tertiary)]">{formatDashboardDateTime(language, event.created_at)}</p>
                </div>
              ))}
            </div>
          ) : <p className="text-sm text-[var(--text-secondary)]">{t("exceptions.panel.noAudit")}</p>}
        </Panel>
      </div>

      <GovernedChangeReviewPanel
        change={change}
        projectId={projectId}
        acting={acting}
        actionError={actionError}
        onApprove={reviewable ? onApprove : undefined}
        onReject={reviewable ? onReject : undefined}
      />
    </div>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
      <p className="text-xs font-semibold text-[var(--text-primary)]">{title}</p>
      <div className="mt-2">{children}</div>
    </section>
  );
}

function KeyValue({ label, value }: { label: string; value: string }) {
  return (
    <div className="mb-2 last:mb-0">
      <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--text-tertiary)]">{label}</p>
      <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)] [overflow-wrap:anywhere]">{value || "none"}</p>
    </div>
  );
}

function proposalToChangeRecord(proposal: OperationalActionProposalRecord, projectId: string): ChangeRecord {
  return {
    change_id: proposal.change_id ?? proposal.proposal_id,
    project_id: projectId,
    agent_id: `keeper:${projectId}`,
    change_type: "business_action",
    description: proposal.title,
    triggered_by: "keeper",
    status: mapProposalStatus(proposal.status),
    diff_content: null,
    proposal_risk_level: proposal.finding?.severity === "low" || proposal.finding?.severity === "medium" || proposal.finding?.severity === "high" ? proposal.finding.severity : null,
    proposal_auto_apply: false,
    proposal_application_safe: true,
    proposal_metadata: null,
    shadow_test_result: null,
    related_run_id: null,
    related_trace_id: null,
    created_at: proposal.created_at,
    applied_at: proposal.status === "applied" ? proposal.updated_at : null,
  };
}

function mapProposalStatus(status: string): ChangeRecord["status"] {
  if (status === "applied") return "applied";
  if (status === "rejected") return "rejected";
  if (status === "failed" || status === "retryable") return "failed";
  if (status === "approved" || status === "executing") return "approved";
  return "pending";
}

function objectValue(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
}

function stringValue(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function actionTargetLabel(proposal: OperationalActionProposalRecord): string {
  const target = objectValue(proposal.target);
  return stringValue(target.label) || stringValue(target.system) || "Project workspace";
}

function actionConnectorLabel(proposal: OperationalActionProposalRecord): string {
  return proposal.latest_execution?.connector_id
    || stringValue(objectValue(proposal.target).system)
    || "local_record";
}

function actionArtifactPath(proposal: OperationalActionProposalRecord): string {
  const payload = objectValue(proposal.payload);
  const application = objectValue(payload.application);
  return stringValue(application.path) || stringValue(objectValue(proposal.latest_execution?.external_ref).label) || "pending approval";
}

function externalRefLabel(value: unknown): string {
  const ref = objectValue(value);
  const label = stringValue(ref.label);
  const id = stringValue(ref.id) || stringValue(ref.external_id) || stringValue(ref.ref_id);
  const system = stringValue(ref.system);
  if (label && system) {
    return `${label} (${system})`;
  }
  return label || id || system || "none";
}

function actionPreview(proposal: OperationalActionProposalRecord): string {
  const dryRun = objectValue(proposal.latest_execution?.dry_run_result);
  const dryRunPreview = objectValue(dryRun.redacted_payload_preview);
  const previewPath = stringValue(dryRunPreview.path);
  const previewMode = stringValue(dryRunPreview.mode);
  if (previewPath) {
    return previewMode ? `${previewMode} ${previewPath}` : previewPath;
  }
  const payload = objectValue(proposal.payload);
  const application = objectValue(payload.application);
  const path = stringValue(application.path);
  return path ? `record approved action at ${path}` : proposal.summary;
}
