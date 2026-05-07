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
import type {
  ChangeRecord,
  ConnectorDescriptorRecord,
  ConnectorTargetBindingRecord,
  OperationalActionProposalRecord,
} from "@/types/api";

type SeverityTone = "info" | "warning" | "danger";

const SEVERITY_TONES: Record<string, SeverityTone> = {
  low: "info",
  medium: "warning",
  high: "danger",
};

export default function ProjectActionInboxPage() {
  const params = useParams();
  const projectId = params.id as string;
  const queryClient = useQueryClient();
  const { language, t } = useDashboardLanguage();
  const [selectedProposalId, setSelectedProposalId] = useState<string | null>(null);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [filters, setFilters] = useState<ActionInboxFilters>({
    pack: "",
    entity: "",
    source: "",
    severity: "",
    status: "",
    outcome: "",
  });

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
  const filterOptions = useMemo(() => buildFilterOptions(proposals), [proposals]);
  const filteredProposals = useMemo(
    () => proposals.filter((proposal) => proposalMatchesFilters(proposal, filters)),
    [filters, proposals],
  );
  const hasActiveFilters = Object.values(filters).some(Boolean);
  const preferredProposalId = filteredProposals[0]?.proposal_id ?? null;
  const effectiveProposalId = filteredProposals.some((item) => item.proposal_id === selectedProposalId)
    ? selectedProposalId
    : preferredProposalId;
  const selectedFromList = filteredProposals.find((item) => item.proposal_id === effectiveProposalId) ?? null;

  const { data: selectedDetail } = useQuery({
    queryKey: ["operational-action", projectId, effectiveProposalId],
    queryFn: () => projectsApi.getOperationalAction(projectId, effectiveProposalId as string),
    enabled: !!effectiveProposalId,
  });
  const selected = selectedDetail ?? selectedFromList;

  const reviewMutation = useMutation({
    mutationFn: ({
      proposal,
      approved,
      targetBindingId,
    }: {
      proposal: OperationalActionProposalRecord;
      approved: boolean;
      targetBindingId?: string;
    }) => {
      if (!proposal.change_id) {
        throw new Error("Operational action is not linked to a governed change.");
      }
      return projectsApi.reviewChange(projectId, proposal.change_id, {
        approved,
        ...(targetBindingId ? { target_binding_id: targetBindingId } : {}),
      });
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
          <div className="space-y-4">
            <ActionInboxFiltersPanel
              filters={filters}
              options={filterOptions}
              resultCount={filteredProposals.length}
              onChange={setFilters}
              onClear={() => setFilters({ pack: "", entity: "", source: "", severity: "", status: "", outcome: "" })}
            />
            <div className="grid gap-4 xl:grid-cols-[minmax(18rem,0.82fr)_minmax(0,1.18fr)]">
              <div className="space-y-2">
                {filteredProposals.length === 0 ? (
                  <EmptyState
                    title={t("exceptions.filters.emptyTitle")}
                    description={t("exceptions.filters.emptyDescription")}
                  />
                ) : filteredProposals.map((proposal) => (
                  <button
                    key={proposal.proposal_id}
                    type="button"
                    className={`w-full rounded-[1rem] border px-4 py-3 text-left transition ${proposal.proposal_id === selected?.proposal_id ? "border-[#d7dbd4] bg-white shadow-[0_4px_12px_rgba(20,24,22,0.05)]" : "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] hover:bg-white"}`}
                    onClick={() => setSelectedProposalId(proposal.proposal_id)}
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <Chip tone={SEVERITY_TONES[proposal.finding?.severity ?? "medium"] ?? "warning"}>{proposal.finding?.severity ?? "medium"}</Chip>
                      <Chip tone={proposal.status === "pending" ? "warning" : proposal.status === "applied" ? "success" : proposal.status === "failed" ? "danger" : "neutral"}>{proposal.status}</Chip>
                      {proposal.latest_outcome ? <Chip tone="info">{proposal.latest_outcome.status}</Chip> : null}
                    </div>
                    <p className="mt-2 text-sm font-semibold text-[var(--text-primary)]">{proposal.title}</p>
                    <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{proposal.summary}</p>
                    <p className="mt-2 text-xs text-[var(--text-tertiary)] [overflow-wrap:anywhere]">
                      {stringValue(proposal.finding?.subject?.label) || proposal.action_type} · {formatDashboardDateTime(language, proposal.created_at)}
                    </p>
                    <p className="mt-1 text-xs text-[var(--text-tertiary)] [overflow-wrap:anywhere]">
                      {packLabel(proposal) || t("exceptions.filters.unassignedPack")} · {sourceLabels(proposal).join(", ") || t("exceptions.filters.unassignedSource")}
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
                  onApprove={(targetBindingId) => reviewMutation.mutate({
                    proposal: selected,
                    approved: true,
                    targetBindingId,
                  })}
                  onReject={() => reviewMutation.mutate({ proposal: selected, approved: false })}
                />
              ) : (
                <EmptyState
                  title={hasActiveFilters ? t("exceptions.filters.emptyTitle") : t("exceptions.panel.noSelectionTitle")}
                  description={hasActiveFilters ? t("exceptions.filters.emptyDescription") : t("exceptions.panel.noSelectionDescription")}
                />
              )}
            </div>
          </div>
        )}
      </Surface>
    </ProjectWorkspaceShell>
  );
}

type ActionInboxFilters = {
  pack: string;
  entity: string;
  source: string;
  severity: string;
  status: string;
  outcome: string;
};

type ActionInboxFilterOptions = {
  packs: string[];
  entities: string[];
  sources: string[];
  severities: string[];
  statuses: string[];
  outcomes: string[];
};

function ActionInboxFiltersPanel({
  filters,
  options,
  resultCount,
  onChange,
  onClear,
}: {
  filters: ActionInboxFilters;
  options: ActionInboxFilterOptions;
  resultCount: number;
  onChange: (filters: ActionInboxFilters) => void;
  onClear: () => void;
}) {
  const { t } = useDashboardLanguage();

  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">{t("exceptions.filters.title")}</p>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">{t("exceptions.filters.resultCount", { count: resultCount })}</p>
        </div>
        <button
          type="button"
          className="rounded-full border border-[var(--border-subtle)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition hover:bg-[var(--surface-panel-muted)] disabled:cursor-not-allowed disabled:opacity-50"
          disabled={!Object.values(filters).some(Boolean)}
          onClick={onClear}
        >
          {t("exceptions.filters.clear")}
        </button>
      </div>
      <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        <FilterSelect
          label={t("exceptions.filters.pack")}
          value={filters.pack}
          options={options.packs}
          emptyLabel={t("exceptions.filters.allPacks")}
          onChange={(pack) => onChange({ ...filters, pack })}
        />
        <FilterSelect
          label={t("exceptions.filters.entity")}
          value={filters.entity}
          options={options.entities}
          emptyLabel={t("exceptions.filters.allEntities")}
          onChange={(entity) => onChange({ ...filters, entity })}
        />
        <FilterSelect
          label={t("exceptions.filters.source")}
          value={filters.source}
          options={options.sources}
          emptyLabel={t("exceptions.filters.allSources")}
          onChange={(source) => onChange({ ...filters, source })}
        />
        <FilterSelect
          label={t("exceptions.filters.severity")}
          value={filters.severity}
          options={options.severities}
          emptyLabel={t("exceptions.filters.allSeverities")}
          onChange={(severity) => onChange({ ...filters, severity })}
        />
        <FilterSelect
          label={t("exceptions.filters.status")}
          value={filters.status}
          options={options.statuses}
          emptyLabel={t("exceptions.filters.allStatuses")}
          onChange={(status) => onChange({ ...filters, status })}
        />
        <FilterSelect
          label={t("exceptions.filters.outcome")}
          value={filters.outcome}
          options={options.outcomes}
          emptyLabel={t("exceptions.filters.allOutcomes")}
          onChange={(outcome) => onChange({ ...filters, outcome })}
        />
      </div>
    </div>
  );
}

function FilterSelect({
  label,
  value,
  options,
  emptyLabel,
  onChange,
}: {
  label: string;
  value: string;
  options: string[];
  emptyLabel: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block">
      <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--text-tertiary)]">{label}</span>
      <select
        value={value}
        className="mt-1 w-full rounded-[0.75rem] border border-[var(--border-subtle)] bg-white px-3 py-2 text-sm text-[var(--text-primary)] outline-none transition focus:border-[var(--accent-primary)]"
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">{emptyLabel}</option>
        {options.map((option) => (
          <option key={option} value={option}>{option}</option>
        ))}
      </select>
    </label>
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
  onApprove: (targetBindingId?: string) => void;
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
  const targetBindingRequired = requiresTargetBinding(proposal);
  const canCreateWorkRun = !archived && proposal.status === "applied" && proposal.action_type.startsWith("start_work_run");
  const { data: connectorSettings } = useQuery({
    queryKey: ["project-connectors", projectId],
    queryFn: () => projectsApi.getConnectors(projectId),
    enabled: targetBindingRequired && reviewable,
  });
  const connectorDescriptors = connectorSettings?.connectors ?? [];
  const compatibleTargetBindings = (connectorSettings?.target_bindings ?? []).filter((binding) => (
    isCompatibleTargetBinding(proposal, binding, connectorDescriptors)
  ));
  const [selectedTargetBindingId, setSelectedTargetBindingId] = useState<string>("");
  const effectiveTargetBindingId = selectedTargetBindingId || compatibleTargetBindings[0]?.binding_id || "";
  const targetBindingReviewableStatus = proposal.status === "pending" || proposal.status === "failed";
  const canApproveWithTargetBinding = reviewable
    && targetBindingRequired
    && targetBindingReviewableStatus
    && !!effectiveTargetBindingId;
  const canRetryExecution = !archived
    && !!proposal.latest_execution
    && (proposal.latest_execution.status === "failed" || proposal.latest_execution.status === "retryable");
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
  const syncOutcomeMutation = useMutation({
    mutationFn: () => {
      if (!proposal.latest_execution) {
        throw new Error("No execution is available for outcome sync.");
      }
      return projectsApi.syncOperationalOutcome(projectId, proposal.latest_execution.execution_id);
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["operational-actions", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["operational-action", projectId, proposal.proposal_id] }),
      ]);
    },
  });
  const retryExecutionMutation = useMutation({
    mutationFn: () => {
      if (!proposal.latest_execution) {
        throw new Error("No execution is available for retry.");
      }
      return projectsApi.retryOperationalExecution(projectId, proposal.latest_execution.execution_id, {
        comment: "Retried from Action Inbox.",
      });
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["operational-actions", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["operational-action", projectId, proposal.proposal_id] }),
        queryClient.invalidateQueries({ queryKey: ["project", projectId] }),
      ]);
    },
  });
  const workRunMutation = useMutation({
    mutationFn: async () => {
      const intent = await projectsApi.getOperationalActionWorkRunIntent(projectId, proposal.proposal_id);
      return projectsApi.createWorkRun(projectId, intent.work_run_request);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["work-runs", projectId] });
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
            {proposal.action_type.startsWith("start_work_run") ? (
              <div className="mt-3 space-y-2">
                <button
                  type="button"
                  className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
                  disabled={!canCreateWorkRun || workRunMutation.isPending}
                  onClick={() => workRunMutation.mutate()}
                >
                  {workRunMutation.isPending
                    ? t("exceptions.panel.startWorkRunPending")
                    : t("exceptions.panel.startWorkRun")}
                </button>
                {!canCreateWorkRun ? (
                  <p className="text-xs leading-5 text-[var(--text-tertiary)]">{t("exceptions.panel.startWorkRunDisabled")}</p>
                ) : null}
                {workRunMutation.data ? (
                  <p className="text-xs leading-5 text-[var(--success-primary)]">
                    {t("exceptions.panel.startWorkRunSuccess", { id: workRunMutation.data.work_run_id })}
                  </p>
                ) : null}
                {workRunMutation.error ? (
                  <p className="text-xs leading-5 text-[var(--danger-primary)]">
                    {workRunMutation.error instanceof Error
                      ? workRunMutation.error.message
                      : t("exceptions.panel.startWorkRunFailed")}
                  </p>
                ) : null}
              </div>
            ) : null}
            {targetBindingRequired ? (
              <div className="mt-3 space-y-2">
                <label className="block text-xs font-semibold uppercase tracking-[0.14em] text-[var(--text-tertiary)]" htmlFor={`target-binding-${proposal.proposal_id}`}>
                  {t("exceptions.panel.targetBindingLabel")}
                </label>
                <select
                  id={`target-binding-${proposal.proposal_id}`}
                  className="w-full rounded-[0.85rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-2 text-sm text-[var(--text-primary)]"
                  value={effectiveTargetBindingId}
                  disabled={compatibleTargetBindings.length === 0 || acting}
                  onChange={(event) => setSelectedTargetBindingId(event.target.value)}
                >
                  {compatibleTargetBindings.length === 0 ? (
                    <option value="">{t("exceptions.panel.noCompatibleTargetBindings")}</option>
                  ) : null}
                  {compatibleTargetBindings.map((binding) => (
                    <option key={binding.binding_id} value={binding.binding_id}>
                      {binding.display_name} · {binding.connector_id} · {binding.target_type} · {binding.credential_attached ? t("exceptions.panel.credentialAttached") : t("exceptions.panel.noCredential")}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
                  disabled={!canApproveWithTargetBinding || acting}
                  onClick={() => {
                    if (effectiveTargetBindingId) {
                      onApprove(effectiveTargetBindingId);
                    }
                  }}
                >
                  {t("exceptions.panel.approveWithTargetBinding")}
                </button>
                {!canApproveWithTargetBinding ? (
                  <p className="text-xs leading-5 text-[var(--text-tertiary)]">{t("exceptions.panel.approveWithTargetBindingDisabled")}</p>
                ) : null}
              </div>
            ) : null}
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
              <KeyValue label="Attempt count" value={String(proposal.latest_execution.attempt_count ?? 0)} />
              <KeyValue label="Target binding" value={executionTargetBindingLabel(proposal)} />
              <KeyValue label="External ref" value={externalRefLabel(proposal.latest_execution.external_ref)} />
              <KeyValue label="Affected paths" value={(proposal.latest_execution.affected_paths ?? []).join(", ") || "none"} />
              <KeyValue label="Error detail" value={safeExecutionErrorDetail(proposal.latest_execution.error_detail)} />
              {canRetryExecution ? (
                <div className="mt-3 space-y-2">
                  <button
                    type="button"
                    className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
                    disabled={retryExecutionMutation.isPending}
                    onClick={() => retryExecutionMutation.mutate()}
                  >
                    {retryExecutionMutation.isPending
                      ? t("exceptions.panel.retryExecutionPending")
                      : t("exceptions.panel.retryExecution")}
                  </button>
                  {retryExecutionMutation.data ? (
                    <p className="text-xs leading-5 text-[var(--success-primary)]">
                      {t("exceptions.panel.retryExecutionSuccess", { status: retryExecutionMutation.data.result_status })}
                    </p>
                  ) : null}
                  {retryExecutionMutation.error ? (
                    <p className="text-xs leading-5 text-[var(--danger-primary)]">
                      {retryExecutionMutation.error instanceof Error
                        ? retryExecutionMutation.error.message
                        : t("exceptions.panel.retryExecutionFailed")}
                    </p>
                  ) : null}
                </div>
              ) : null}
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
          {!archived && proposal.latest_execution ? (
            <div className="mt-3 space-y-2">
              <button
                type="button"
                className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
                disabled={syncOutcomeMutation.isPending}
                onClick={() => syncOutcomeMutation.mutate()}
              >
                {syncOutcomeMutation.isPending
                  ? t("exceptions.panel.syncOutcomePending")
                  : t("exceptions.panel.syncOutcome")}
              </button>
              {syncOutcomeMutation.data ? (
                <p className="text-xs leading-5 text-[var(--success-primary)]">
                  {t("exceptions.panel.syncOutcomeSuccess", { status: syncOutcomeMutation.data.status })}
                </p>
              ) : null}
              {syncOutcomeMutation.error ? (
                <p className="text-xs leading-5 text-[var(--danger-primary)]">
                  {syncOutcomeMutation.error instanceof Error
                    ? syncOutcomeMutation.error.message
                    : t("exceptions.panel.syncOutcomeFailed")}
                </p>
              ) : null}
            </div>
          ) : null}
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
        onApprove={reviewable && !targetBindingRequired ? () => onApprove() : undefined}
        onReject={reviewable ? onReject : undefined}
      />
    </div>
  );
}

function requiresTargetBinding(proposal: OperationalActionProposalRecord): boolean {
  return proposal.payload?.requires_target_binding === true;
}

function isCompatibleTargetBinding(
  proposal: OperationalActionProposalRecord,
  binding: ConnectorTargetBindingRecord,
  connectors: ConnectorDescriptorRecord[],
): boolean {
  if (!binding.enabled) {
    return false;
  }
  const descriptor = connectors.find((item) => item.connector_id === binding.connector_id);
  if (!descriptor || !(descriptor.capabilities ?? []).includes(binding.capability_id)) {
    return false;
  }
  if ((descriptor.credential_classes ?? []).length > 0 && !binding.credential_attached) {
    return false;
  }
  const payload = objectValue(proposal.payload);
  const connectorId = stringValue(payload.connector_id);
  if (connectorId && binding.connector_id !== connectorId) {
    return false;
  }
  const actionHints = targetBindingActionHints(proposal);
  if (actionHints.length === 0) {
    return true;
  }
  const allowedActions = binding.allowed_actions ?? [];
  return actionHints.some((action) => allowedActions.includes(action));
}

function targetBindingActionHints(proposal: OperationalActionProposalRecord): string[] {
  const payload = objectValue(proposal.payload);
  const hints = [
    stringValue(payload.connector_action),
    stringValue(payload.allowed_action),
    stringValue(payload.required_action),
    proposal.action_type,
  ];
  return Array.from(new Set(hints.filter(Boolean)));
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

function executionTargetBindingLabel(proposal: OperationalActionProposalRecord): string {
  const result = objectValue(proposal.latest_execution?.result);
  const resultBinding = stringValue(result.target_binding_id);
  if (resultBinding) {
    return resultBinding;
  }
  const dryRun = objectValue(proposal.latest_execution?.dry_run_result);
  const preview = objectValue(dryRun.redacted_payload_preview);
  return stringValue(preview.target_binding_id);
}

function safeExecutionErrorDetail(value: unknown): string {
  const text = stringValue(value);
  if (!text) {
    return "";
  }
  return looksSecretLike(text) ? "[redacted]" : text;
}

function looksSecretLike(value: string): boolean {
  const lowered = value.toLowerCase();
  return ["secret", "token", "apikey", "api_key", "sk_live", "sk-"].some((marker) => lowered.includes(marker));
}

function buildFilterOptions(proposals: OperationalActionProposalRecord[]): ActionInboxFilterOptions {
  return {
    packs: sortedUnique(proposals.map(packLabel)),
    entities: sortedUnique(proposals.map(entityLabel)),
    sources: sortedUnique(proposals.flatMap(sourceLabels)),
    severities: sortedUnique(proposals.map((proposal) => proposal.finding?.severity ?? "")),
    statuses: sortedUnique(proposals.map((proposal) => proposal.status)),
    outcomes: sortedUnique(proposals.map((proposal) => proposal.latest_outcome?.status ?? "")),
  };
}

function proposalMatchesFilters(proposal: OperationalActionProposalRecord, filters: ActionInboxFilters): boolean {
  if (filters.pack && packLabel(proposal) !== filters.pack) return false;
  if (filters.entity && entityLabel(proposal) !== filters.entity) return false;
  if (filters.source && !sourceLabels(proposal).includes(filters.source)) return false;
  if (filters.severity && proposal.finding?.severity !== filters.severity) return false;
  if (filters.status && proposal.status !== filters.status) return false;
  if (filters.outcome && proposal.latest_outcome?.status !== filters.outcome) return false;
  return true;
}

function packLabel(proposal: OperationalActionProposalRecord): string {
  return stringValue(proposal.finding?.source_pack_id)
    || stringValue(objectValue(proposal.payload).operational_pack_id)
    || stringValue(objectValue(proposal.payload).demo_pack_id);
}

function entityLabel(proposal: OperationalActionProposalRecord): string {
  const subject = objectValue(proposal.finding?.subject);
  return stringValue(subject.label);
}

function sourceLabels(proposal: OperationalActionProposalRecord): string[] {
  const evidence = objectValue(proposal.finding?.evidence);
  const refs = Array.isArray(evidence.refs) ? evidence.refs : [];
  return sortedUnique(
    refs
      .map((ref) => objectValue(ref))
      .map((ref) => stringValue(ref.label) || stringValue(ref.ref_id) || stringValue(ref.ref_type)),
  );
}

function sortedUnique(values: string[]): string[] {
  return [...new Set(values.map((value) => value.trim()).filter(Boolean))].sort((left, right) => (
    left.localeCompare(right)
  ));
}
