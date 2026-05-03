"use client";

import { Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi, ApiError, projectsApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { useE2eMocks } from "@/lib/e2e-mocks";
import { getSampleWorkspaceCatalog } from "@/lib/i18n/sample-workspace-catalogs";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { DashboardErrorBoundary } from "@/components/ui/error-boundary";
import { PageHeader } from "@/components/ui/page-header";
import { PageLoader } from "@/components/ui/page-loader";
import { SelectField, type SelectOption } from "@/components/ui/select-field";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import { TablePagination } from "@/components/ui/table-pagination";
import { Tabs, type TabOption } from "@/components/ui/tabs";
import { FIELD_BASE_STYLES, FIELD_LABEL_STYLES, FIELD_SIZE_STYLES } from "@/components/ui/field-styles";
import {
  AuditInspectorPanel,
  AuditMobileRecordList,
  formatDateTime,
  getActorLabel,
  getAuditStatusLabel,
  getChangeTypeLabel,
  getQueenRunHref,
  QUEEN_AGENT_ID,
  STATUS_TONES,
} from "./audit-records";
import { normalizeAuditScope, resolveEffectiveAuditProjectId, type AuditScope } from "./page-state";
import type { ChangeDecisionResult, ChangeRecord } from "@/types/api";

const PAGE_SIZE = 20;

const CHANGE_TYPES: ChangeRecord["change_type"][] = [
  "config_update",
  "prompt_test_review",
  "memory_promotion",
  "skill_install",
  "pipeline_deploy",
  "manual",
  "capability_usage",
  "business_action",
];

const TRIGGERED_BY: ChangeRecord["triggered_by"][] = ["admin", "keeper", "pm", "system", "validator"];

export default function AuditPage() {
  const { t } = useDashboardLanguage();

  return (
    <Suspense
      fallback={(
        <PageLoader
          title={t("audit.page.loadingTitle")}
          description={t("audit.page.loadingDescription")}
        />
      )}
    >
      <AuditPageContent />
    </Suspense>
  );
}

function AuditPageContent() {
  const searchParams = useSearchParams();
  const e2eMocks = useE2eMocks();
  const { user } = useAuth();
  const scopeParam = searchParams.get("scope");
  const projectIdParam = searchParams.get("projectId");
  const changeIdParam = searchParams.get("changeId");
  const agentParam = searchParams.get("agent");
  const effectiveUser = e2eMocks ? (e2eMocks.authenticated ? e2eMocks.mockUser : null) : user;
  const isAdmin = effectiveUser?.role === "admin";

  return (
    <AuditPageStateful
      key={`${scopeParam ?? ""}:${projectIdParam ?? ""}:${changeIdParam ?? ""}:${agentParam ?? ""}:${isAdmin ? "admin" : "nonadmin"}`}
      scopeParam={scopeParam}
      projectIdParam={projectIdParam}
      changeIdParam={changeIdParam}
      agentParam={agentParam}
      isAdmin={isAdmin}
    />
  );
}

function AuditPageStateful({
  scopeParam,
  projectIdParam,
  changeIdParam,
  agentParam,
  isAdmin,
}: {
  scopeParam: string | null;
  projectIdParam: string | null;
  changeIdParam: string | null;
  agentParam: string | null;
  isAdmin: boolean;
}) {
  const { language, t } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const sampleCopy = getSampleWorkspaceCatalog(language);

  const [scope, setScope] = useState<AuditScope>(() => normalizeAuditScope(scopeParam, isAdmin));
  const [projectId, setProjectId] = useState(() => projectIdParam ?? "");
  const [changeType, setChangeType] = useState("");
  const [agentId, setAgentId] = useState(() => (
    agentParam === QUEEN_AGENT_ID ? QUEEN_AGENT_ID : ""
  ));
  const [triggeredBy, setTriggeredBy] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const [selectedChangeId, setSelectedChangeId] = useState<string | null>(changeIdParam);
  const [changeActionTargetId, setChangeActionTargetId] = useState<string | null>(null);
  const [changeActionResult, setChangeActionResult] = useState<ChangeDecisionResult | null>(null);
  const [changeActionError, setChangeActionError] = useState<string | null>(null);

  const offset = (page - 1) * PAGE_SIZE;

  const { data: projects } = useQuery({
    queryKey: ["projects"],
    queryFn: () => projectsApi.list(),
  });

  const platformMode = scope === "platform" && isAdmin;
  const effectiveProjectId = useMemo(() => resolveEffectiveAuditProjectId({
    scope,
    explicitProjectId: projectId,
    projectIdParam,
    projects,
  }), [projectId, projectIdParam, projects, scope]);
  const { sampleWorkspace } = useSampleWorkspaceState(effectiveProjectId, language);
  const canQuery = platformMode || !!effectiveProjectId;

  const changesQuery = useQuery({
    queryKey: [
      "audit",
      scope,
      effectiveProjectId,
      changeType,
      agentId,
      triggeredBy,
      dateFrom,
      dateTo,
      page,
    ],
    queryFn: () => {
      if (platformMode) {
        return adminApi.listPlatformChanges({
          changeType: changeType || undefined,
          agentId: agentId || undefined,
          limit: PAGE_SIZE,
          offset,
          dateFrom: dateFrom || undefined,
          dateTo: dateTo || undefined,
        });
      }
      if (!effectiveProjectId) {
        return Promise.resolve({ items: [], total_count: 0 });
      }
      return projectsApi.getChanges(
        effectiveProjectId,
        PAGE_SIZE,
        offset,
        changeType || undefined,
        agentId || undefined,
        triggeredBy || undefined,
        dateFrom || undefined,
        dateTo || undefined,
      );
    },
    enabled: canQuery && !sampleWorkspace,
  });

  const changesPage = sampleWorkspace
    ? {
        items: sampleWorkspace.auditEntries.slice(offset, offset + PAGE_SIZE),
        total_count: sampleWorkspace.auditEntries.length,
      }
    : changesQuery.data;
  const changes = changesPage?.items ?? [];
  const selectedChange = changes.find((change) => change.change_id === selectedChangeId) ?? changes[0] ?? null;
  const inspectorChange = (
    selectedChange
    && changeActionResult?.reviewed_change.change_id === selectedChange.change_id
      ? changeActionResult.reviewed_change
      : selectedChange
  );
  const inspectorProjectId = inspectorChange?.project_id ?? null;
  const activeChangeId = selectedChange?.change_id ?? null;

  const reviewChangeMutation = useMutation({
    mutationFn: ({ projectId, changeId, approved }: { projectId: string; changeId: string; approved: boolean }) =>
      projectsApi.reviewChange(projectId, changeId, { approved }),
    onSuccess: async (result) => {
      setSelectedChangeId(result.reviewed_change.change_id);
      setChangeActionTargetId(result.reviewed_change.change_id);
      setChangeActionResult(result);
      setChangeActionError(null);
      const reviewedProjectId = result.reviewed_change.project_id;
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["audit"] }),
        reviewedProjectId ? queryClient.invalidateQueries({ queryKey: ["changes", reviewedProjectId] }) : Promise.resolve(),
        reviewedProjectId ? queryClient.invalidateQueries({ queryKey: ["project", reviewedProjectId] }) : Promise.resolve(),
      ]);
    },
    onError: (error, variables) => {
      setChangeActionTargetId(variables.changeId);
      setChangeActionResult(null);
      setChangeActionError(error instanceof Error ? error.message : t("projectCommon.change.review.failed"));
    },
  });

  const scopeTabs = useMemo<readonly TabOption<AuditScope>[]>(() => [
    { value: "project", label: t("audit.page.scope.project") },
    { value: "platform", label: t("audit.page.scope.platform") },
  ], [t]);

  const projectOptions = useMemo<SelectOption[]>(() => [
    { value: "", label: t("audit.page.projectPlaceholder") },
    ...(projects ?? []).map((project) => ({
      value: project.project_id,
      label: project.project_name,
    })),
    ...(sampleWorkspace ? [{ value: sampleWorkspace.project.project_id, label: sampleWorkspace.project.project_name }] : []),
  ], [projects, sampleWorkspace, t]);

  const changeTypeOptions = useMemo<SelectOption[]>(() => [
    { value: "", label: t("audit.page.allTypes") },
    ...CHANGE_TYPES.map((type) => ({
      value: type,
      label: getChangeTypeLabel(language, type),
    })),
  ], [language, t]);

  const actorOptions = useMemo<SelectOption[]>(() => [
    { value: "", label: t("audit.page.allActors") },
    ...TRIGGERED_BY.map((actor) => ({
      value: actor,
      label: getActorLabel({ agent_id: "", triggered_by: actor } as ChangeRecord, language),
    })),
  ], [language, t]);

  const agentOptions = useMemo<SelectOption[]>(() => [
    { value: "", label: t("audit.page.allAgents") },
    { value: QUEEN_AGENT_ID, label: getActorLabel({ agent_id: QUEEN_AGENT_ID, triggered_by: "system" } as ChangeRecord, language) },
  ], [language, t]);

  const tableColumns: DataTableColumn<ChangeRecord>[] = [
    {
      key: "event",
      header: t("audit.page.table.event"),
      width: "w-[31%] min-w-[11.5rem]",
      renderCell: (change) => (
        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <Chip tone={change.project_id == null ? "accent" : "neutral"}>
              {getChangeTypeLabel(language, change.change_type)}
            </Chip>
            <StatusBadge label={getAuditStatusLabel(language, change.status)} tone={STATUS_TONES[change.status]} />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-medium leading-5 text-[var(--text-primary)] [overflow-wrap:anywhere]">
              {change.description || t("audit.records.noDescription")}
            </p>
            <p className="mt-1 text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
              {change.project_id ? t("audit.records.projectScope", { projectId: change.project_id }) : t("audit.records.platformScope")}
            </p>
          </div>
        </div>
      ),
    },
    {
      key: "actor",
      header: t("audit.page.table.actor"),
      width: "w-[14%] min-w-[7.5rem]",
      renderCell: (change) => (
        <div className="min-w-0">
          <p className="text-sm font-medium text-[var(--text-primary)] [overflow-wrap:anywhere]">
            {getActorLabel(change, language)}
          </p>
          <p className="mt-1 break-all font-mono text-[11px] leading-5 text-[var(--text-secondary)]">
            {change.agent_id}
          </p>
        </div>
      ),
    },
    {
      key: "timeline",
      header: t("audit.page.table.timeline"),
      width: "w-[17%] min-w-[8.5rem]",
      renderCell: (change) => (
        <DataCellText
          primary={formatDateTime(change.created_at, language)}
          secondary={change.applied_at
            ? t("audit.page.timelineApplied", { time: formatDateTime(change.applied_at, language) })
            : t("audit.page.timelineAwaiting")}
        />
      ),
    },
    {
      key: "trace",
      header: t("audit.page.table.trace"),
      width: "w-[17%] min-w-[8rem]",
      renderCell: (change) => (
        <div className="min-w-0">
          <p className="break-all font-mono text-[11px] font-medium leading-5 text-[var(--text-primary)]">
            {change.related_run_id ?? t("audit.page.noLinkedRun")}
          </p>
          <p className="mt-1 break-all font-mono text-[11px] leading-5 text-[var(--text-secondary)]">
            {change.related_trace_id ?? t("audit.page.noTraceAttached")}
          </p>
        </div>
      ),
    },
    {
      key: "actions",
      header: t("audit.page.table.actions"),
      width: "w-[6%] min-w-[5.75rem]",
      renderCell: (change) => (
        <div className="flex justify-end" onClick={(event) => event.stopPropagation()}>
          {getQueenRunHref(change) ? (
            <ActionLink href={getQueenRunHref(change) ?? "/admin"} variant="subtle" className="px-2.5 text-[0.78rem] whitespace-nowrap">
              {t("audit.page.openRun")}
            </ActionLink>
          ) : (
            <Button
              variant={activeChangeId === change.change_id ? "primary" : "secondary"}
              size="sm"
              className="min-w-[5.6rem]"
              onClick={() => setSelectedChangeId(change.change_id)}
            >
              {activeChangeId === change.change_id ? t("audit.page.selected") : t("audit.page.inspect")}
            </Button>
          )}
        </div>
      ),
    },
  ];

  const emptyDescription = platformMode
    ? t("audit.page.platformEmptyDescription")
    : t("audit.page.projectEmptyDescription");
  const reviewNeededCount = changes.filter((change) => change.status === "pending").length;

  const handleScopeChange = (nextScope: AuditScope) => {
    setSelectedChangeId(null);
    setScope(nextScope);
    setPage(1);
    if (nextScope === "platform") {
      setProjectId("");
      setTriggeredBy("");
      setAgentId((current) => current || QUEEN_AGENT_ID);
      return;
    }
    setAgentId("");
  };

  const resetPageAndSelection = () => {
    setSelectedChangeId(null);
    setPage(1);
  };

  const clearFilters = () => {
    setProjectId("");
    setChangeType("");
    setAgentId(platformMode ? QUEEN_AGENT_ID : "");
    setTriggeredBy("");
    setDateFrom("");
    setDateTo("");
    setSelectedChangeId(null);
    setPage(1);
  };

  const hasActiveFilters = Boolean(
    effectiveProjectId ||
    changeType ||
    triggeredBy ||
    dateFrom ||
    dateTo ||
    (platformMode ? agentId && agentId !== QUEEN_AGENT_ID : agentId),
  );
  const resultSummary = platformMode
    ? t("audit.page.resultSummaryPlatform")
    : t("audit.page.resultSummaryProject");
  const emptyStateActions = !canQuery ? (
    <>
      <ActionLink href="/projects" variant="accent">
        {t("audit.page.openProjects")}
      </ActionLink>
      {isAdmin ? (
        <Button variant="secondary" onClick={() => handleScopeChange("platform")}>
          {t("audit.page.switchToPlatformScope")}
        </Button>
      ) : null}
    </>
  ) : changesQuery.error ? (
    <Button variant="secondary" onClick={() => void changesQuery.refetch()} disabled={changesQuery.isFetching}>
      {t("audit.page.retry")}
    </Button>
  ) : hasActiveFilters ? (
    <Button variant="secondary" onClick={clearFilters}>
      {t("audit.page.clearFilters")}
    </Button>
  ) : undefined;

  return (
    <div data-testid="audit-page-container" className="space-y-6">
      <PageHeader
        kicker={t("audit.page.kicker")}
        title={t("audit.page.title")}
        subtitle={t("audit.page.subtitle")}
        shellContextVisible
        actions={isAdmin ? <Tabs value={scope} options={scopeTabs} onChange={handleScopeChange} ariaLabel={t("audit.page.scopeAriaLabel")} /> : undefined}
      />

      {sampleWorkspace ? (
        <Surface tone="tint" padding="compact" className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Chip tone="accent">{sampleCopy.ui.sampleBadge}</Chip>
            <Chip tone={sampleWorkspace.review.status === "approved" ? "success" : sampleWorkspace.review.status === "rejected" ? "danger" : "warning"}>
              {sampleWorkspace.review.status === "approved"
                ? sampleCopy.ui.reviewStatusApproved
                : sampleWorkspace.review.status === "rejected"
                  ? sampleCopy.ui.reviewStatusRejected
                  : sampleCopy.ui.reviewStatusPending}
            </Chip>
          </div>
          <p className="text-sm leading-6 text-[var(--text-secondary)]">
            {sampleWorkspace.review.successNotice ?? sampleWorkspace.review.rationale}
          </p>
          <div>
            <ActionLink href={`/projects/${sampleWorkspace.project.project_id}/review`} variant="subtle">
              {sampleCopy.ui.openReview}
            </ActionLink>
          </div>
        </Surface>
      ) : null}

      <Surface tone="tint" padding="compact" className="space-y-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("audit.page.reviewEyebrow")}
          </p>
          <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("audit.page.reviewTitle")}</h2>
          <p className="mt-1 max-w-3xl text-sm text-[var(--text-secondary)]">
            {t("audit.page.reviewDescription")}
          </p>
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          <AuditMiniStat label={t("audit.page.scopeLabel")} value={platformMode ? t("audit.page.scope.platform") : t("audit.page.scope.project")} />
          <AuditMiniStat label={t("audit.page.recordsLabel")} value={String(changes.length)} />
          <AuditMiniStat label={t("audit.page.reviewNeededLabel")} value={String(reviewNeededCount)} />
        </div>

        <div className="space-y-3">
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
            {!platformMode ? (
              <SelectField
                label={t("audit.page.filterProject")}
                options={projectOptions}
                value={effectiveProjectId}
                controlSize="sm"
                onChange={(event) => {
                  setProjectId(event.target.value);
                  resetPageAndSelection();
                }}
              />
            ) : null}
            <SelectField
              label={t("audit.page.filterChangeType")}
              options={changeTypeOptions}
              value={changeType}
              controlSize="sm"
              onChange={(event) => {
                setChangeType(event.target.value);
                resetPageAndSelection();
              }}
            />
            {platformMode ? (
              <SelectField
                label={t("audit.page.filterAgent")}
                options={agentOptions}
                value={agentId}
                controlSize="sm"
                onChange={(event) => {
                  setAgentId(event.target.value);
                  resetPageAndSelection();
                }}
              />
            ) : (
              <SelectField
                label={t("audit.page.filterTriggeredBy")}
                options={actorOptions}
                value={triggeredBy}
                controlSize="sm"
                onChange={(event) => {
                  setTriggeredBy(event.target.value);
                  resetPageAndSelection();
                }}
              />
            )}
            <DateFilterField
              label={t("audit.page.filterDateFrom")}
              value={dateFrom}
              onChange={(value) => {
                setDateFrom(value);
                resetPageAndSelection();
              }}
            />
            <DateFilterField
              label={t("audit.page.filterDateTo")}
              value={dateTo}
              onChange={(value) => {
                setDateTo(value);
                resetPageAndSelection();
              }}
            />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-xs font-medium text-[var(--text-tertiary)]">{t("audit.page.sortNewestFirst")}</span>
            <div className="flex items-center gap-2">
              {canQuery && !changesQuery.isPending && !changesQuery.error ? (
                <Chip tone="neutral">
                  {t("audit.page.rowsOnPage", {
                    count: changes.length,
                    rowLabel: t(changes.length === 1 ? "audit.page.rowSingular" : "audit.page.rowPlural"),
                  })}
                </Chip>
              ) : null}
              <Button variant="secondary" size="sm" disabled={!hasActiveFilters} onClick={clearFilters}>
                {t("audit.page.clearFilters")}
              </Button>
            </div>
          </div>
        </div>
      </Surface>

      <DashboardErrorBoundary
        title={t("audit.page.boundaryTitle")}
        description={t("audit.page.boundaryDescription")}
        resetKey={`${scope}:${effectiveProjectId}:${changeType}:${agentId}:${triggeredBy}:${dateFrom}:${dateTo}:${page}`}
      >
        {!canQuery ? (
          <EmptyState
            title={platformMode ? t("audit.page.choosePlatformFiltersTitle") : t("audit.page.startWithProjectTitle")}
            description={emptyDescription}
            actions={emptyStateActions}
          />
        ) : changesQuery.isPending ? (
          <PageLoader
            title={t("audit.page.loadingTitle")}
            description={t("audit.page.loadingDescription")}
          />
        ) : changesQuery.error ? (
          <EmptyState
            title={t("audit.page.failedTitle")}
            description={changesQuery.error instanceof ApiError && changesQuery.error.status === 403
              ? t("audit.page.failedForbiddenDescription")
              : t("audit.page.failedDescription")}
            tone="danger"
            actions={emptyStateActions}
          />
        ) : changes.length === 0 ? (
          <EmptyState
            title={t("audit.page.noMatchingTitle")}
            description={t("audit.page.noMatchingDescription")}
            actions={emptyStateActions}
          />
        ) : (
          <section className="space-y-4">
            <div className="grid gap-6 xl:grid-cols-[minmax(0,1.4fr)_minmax(18rem,0.6fr)] 2xl:grid-cols-[minmax(0,1.34fr)_minmax(19rem,0.66fr)]">
              <Surface className="min-w-0 space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("audit.page.recordsSectionTitle")}</h2>
                    <p className="mt-1 text-sm text-[var(--text-secondary)]">
                      {resultSummary}
                    </p>
                  </div>
                  <Chip tone="neutral">{t("audit.page.inspectorReady")}</Chip>
                </div>
                <AuditMobileRecordList
                  changes={changes}
                  activeChangeId={activeChangeId}
                  onSelect={(change) => setSelectedChangeId(change.change_id)}
                />
                <div className="hidden md:block">
                  <DataTable
                    ariaLabel={t("audit.page.tableAriaLabel")}
                    columns={tableColumns}
                    rows={changes}
                    getRowKey={(change) => change.change_id}
                    onRowClick={(change) => setSelectedChangeId(change.change_id)}
                    isRowActive={(change) => activeChangeId === change.change_id}
                    density="compact"
                  />
                </div>
                <TablePagination
                  page={page}
                  pageSize={PAGE_SIZE}
                  total={changesPage?.total_count ?? 0}
                  itemLabel={t("audit.page.paginationItemLabel")}
                  onPageChange={(nextPage) => {
                    setSelectedChangeId(null);
                    setPage(nextPage);
                  }}
                />
              </Surface>

              <AuditInspectorPanel
                change={inspectorChange}
                acting={reviewChangeMutation.isPending && changeActionTargetId === inspectorChange?.change_id}
                actionResult={changeActionTargetId === inspectorChange?.change_id ? changeActionResult : null}
                actionError={changeActionTargetId === inspectorChange?.change_id ? changeActionError : null}
                onApprove={(inspectorChange?.status === "pending" || inspectorChange?.status === "failed") && inspectorProjectId
                  ? () => reviewChangeMutation.mutate({
                      projectId: inspectorProjectId,
                      changeId: inspectorChange.change_id,
                      approved: true,
                    })
                  : undefined}
                onReject={(inspectorChange?.status === "pending" || inspectorChange?.status === "failed") && inspectorProjectId
                  ? () => reviewChangeMutation.mutate({
                      projectId: inspectorProjectId,
                      changeId: inspectorChange.change_id,
                      approved: false,
                    })
                  : undefined}
              />
            </div>
          </section>
        )}
      </DashboardErrorBoundary>
    </div>
  );
}

function AuditMiniStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</p>
      <p className="mt-2 text-sm font-semibold text-[var(--text-primary)]">{value}</p>
    </div>
  );
}

function DateFilterField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block">
      <span className={FIELD_LABEL_STYLES}>{label}</span>
      <input
        type="date"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={`${FIELD_BASE_STYLES} ${FIELD_SIZE_STYLES.sm}`}
      />
    </label>
  );
}
