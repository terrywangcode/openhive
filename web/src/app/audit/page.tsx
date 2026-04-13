"use client";

import { Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { adminApi, ApiError, projectsApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useE2eMocks } from "@/lib/e2e-mocks";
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
import type { ChangeRecord } from "@/types/api";

const PAGE_SIZE = 20;
const QUEEN_AGENT_ID = "queen:__platform__";

type AuditScope = "project" | "platform";

const CHANGE_TYPES: ChangeRecord["change_type"][] = [
  "config_update",
  "skill_install",
  "forager_deploy",
  "manual",
];

const TRIGGERED_BY: ChangeRecord["triggered_by"][] = ["keeper", "pm", "system", "validator"];

const SCOPE_TABS: readonly TabOption<AuditScope>[] = [
  { value: "project", label: "Project scope" },
  { value: "platform", label: "Platform scope" },
];

const CHANGE_TYPE_LABELS: Record<ChangeRecord["change_type"], string> = {
  config_update: "Config update",
  prompt_update: "Prompt update",
  skill_update: "Skill update",
  skill_install: "Skill install",
  forager_deploy: "Forager deploy",
  manual: "Manual",
};

const TRIGGERED_BY_LABELS: Record<ChangeRecord["triggered_by"], string> = {
  keeper: "Keeper",
  pm: "PM",
  system: "System",
  validator: "Validator",
};

const STATUS_TONES: Record<ChangeRecord["status"], "success" | "warning" | "danger" | "neutral" | "info"> = {
  pending: "warning",
  approved: "info",
  rejected: "danger",
  applied: "success",
  failed: "danger",
  suppressed: "neutral",
};

export default function AuditPage() {
  return (
    <Suspense
      fallback={(
        <PageLoader
          title="Loading audit records"
          description="Preparing change history, filters, and the inspector panel for the selected scope."
        />
      )}
    >
      <AuditPageContent />
    </Suspense>
  );
}

function AuditPageContent() {
  const searchParams = useSearchParams();
  const scopeParam = searchParams.get("scope");
  const projectIdParam = searchParams.get("projectId");
  const agentParam = searchParams.get("agent");

  return (
    <AuditPageStateful
      key={`${scopeParam ?? ""}:${projectIdParam ?? ""}:${agentParam ?? ""}`}
      scopeParam={scopeParam}
      projectIdParam={projectIdParam}
      agentParam={agentParam}
    />
  );
}

function AuditPageStateful({
  scopeParam,
  projectIdParam,
  agentParam,
}: {
  scopeParam: string | null;
  projectIdParam: string | null;
  agentParam: string | null;
}) {
  const e2eMocks = useE2eMocks();
  const { user } = useAuth();
  const effectiveUser = e2eMocks ? (e2eMocks.authenticated ? e2eMocks.mockUser : null) : user;
  const isAdmin = effectiveUser?.role === "admin";

  const [scope, setScope] = useState<AuditScope>(() => (
    scopeParam === "platform" ? "platform" : "project"
  ));
  const [projectId, setProjectId] = useState(() => projectIdParam ?? "");
  const [changeType, setChangeType] = useState("");
  const [agentId, setAgentId] = useState(() => (
    agentParam === QUEEN_AGENT_ID ? QUEEN_AGENT_ID : ""
  ));
  const [triggeredBy, setTriggeredBy] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const [selectedChangeId, setSelectedChangeId] = useState<string | null>(null);

  const offset = (page - 1) * PAGE_SIZE;

  const { data: projects } = useQuery({
    queryKey: ["projects"],
    queryFn: () => projectsApi.list(),
  });

  const platformMode = scope === "platform" && isAdmin;
  const effectiveProjectId = useMemo(() => {
    if (scope !== "project") {
      return "";
    }
    if (projectId) {
      return projectId;
    }
    if (!projects || projects.length === 0) {
      return "";
    }
    if (projectIdParam && projects.some((project) => project.project_id === projectIdParam)) {
      return projectIdParam;
    }
    return projects[0]?.project_id ?? "";
  }, [projectId, projectIdParam, projects, scope]);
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
        return Promise.resolve([] as ChangeRecord[]);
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
    enabled: canQuery,
  });

  const changes = changesQuery.data ?? [];
  const selectedChange = changes.find((change) => change.change_id === selectedChangeId) ?? changes[0] ?? null;
  const activeChangeId = selectedChange?.change_id ?? null;
  const paginationTotal = changes.length < PAGE_SIZE ? offset + changes.length : offset + PAGE_SIZE + 1;

  const projectOptions = useMemo<SelectOption[]>(() => [
    { value: "", label: "Select project..." },
    ...(projects ?? []).map((project) => ({
      value: project.project_id,
      label: project.project_name,
    })),
  ], [projects]);

  const changeTypeOptions = useMemo<SelectOption[]>(() => [
    { value: "", label: "All types" },
    ...CHANGE_TYPES.map((type) => ({
      value: type,
      label: CHANGE_TYPE_LABELS[type],
    })),
  ], []);

  const actorOptions = useMemo<SelectOption[]>(() => [
    { value: "", label: "All actors" },
    ...TRIGGERED_BY.map((actor) => ({
      value: actor,
      label: TRIGGERED_BY_LABELS[actor],
    })),
  ], []);

  const agentOptions = useMemo<SelectOption[]>(() => [
    { value: "", label: "All agents" },
    { value: QUEEN_AGENT_ID, label: "Queen" },
  ], []);

  const tableColumns = useMemo<DataTableColumn<ChangeRecord>[]>(
    () => [
      {
        key: "event",
        header: "Event",
        width: "w-[31%] min-w-[11.5rem]",
        renderCell: (change) => (
          <div className="min-w-0 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <Chip tone={change.project_id == null ? "accent" : "neutral"}>
                {CHANGE_TYPE_LABELS[change.change_type]}
              </Chip>
              <StatusBadge label={change.status} tone={STATUS_TONES[change.status]} />
            </div>
            <div className="min-w-0">
              <p className="text-sm font-medium leading-5 text-[var(--text-primary)] [overflow-wrap:anywhere]">
                {change.description || "No description"}
              </p>
              <p className="mt-1 text-xs text-[var(--text-secondary)] [overflow-wrap:anywhere]">
                {change.project_id ? `Project ${change.project_id}` : "Platform scope"}
              </p>
            </div>
          </div>
        ),
      },
      {
        key: "actor",
        header: "Actor",
        width: "w-[14%] min-w-[7.5rem]",
        renderCell: (change) => (
          <div className="min-w-0">
            <p className="text-sm font-medium text-[var(--text-primary)] [overflow-wrap:anywhere]">
              {getActorLabel(change)}
            </p>
            <p className="mt-1 break-all font-mono text-[11px] leading-5 text-[var(--text-secondary)]">
              {change.agent_id}
            </p>
          </div>
        ),
      },
      {
        key: "timeline",
        header: "Timeline",
        width: "w-[17%] min-w-[8.5rem]",
        renderCell: (change) => (
          <DataCellText
            primary={formatDateTime(change.created_at)}
            secondary={change.applied_at ? `Applied ${formatDateTime(change.applied_at)}` : "Awaiting apply timestamp"}
          />
        ),
      },
      {
        key: "trace",
        header: "Run / Trace",
        width: "w-[17%] min-w-[8rem]",
        renderCell: (change) => (
          <div className="min-w-0">
            <p className="break-all font-mono text-[11px] font-medium leading-5 text-[var(--text-primary)]">
              {change.related_run_id ?? "No linked run"}
            </p>
            <p className="mt-1 break-all font-mono text-[11px] leading-5 text-[var(--text-secondary)]">
              {change.related_trace_id ?? "No trace attached"}
            </p>
          </div>
        ),
      },
      {
        key: "actions",
        header: "Actions",
        width: "w-[6%] min-w-[5.75rem]",
        renderCell: (change) => (
          <div className="flex justify-end" onClick={(event) => event.stopPropagation()}>
            {getQueenRunHref(change) ? (
              <ActionLink href={getQueenRunHref(change) ?? "/admin"} variant="subtle" className="px-2.5 text-[0.78rem] whitespace-nowrap">
                Open run
              </ActionLink>
            ) : (
              <Button
                variant={activeChangeId === change.change_id ? "primary" : "secondary"}
                size="sm"
                className="min-w-[5.6rem]"
                onClick={() => setSelectedChangeId(change.change_id)}
              >
                {activeChangeId === change.change_id ? "Selected" : "Inspect"}
              </Button>
            )}
          </div>
        ),
      },
    ],
    [activeChangeId],
  );

  const emptyDescription = platformMode
    ? "Select filters to review platform-level events such as Queen anomaly detection and Keeper restarts."
    : "Select a project to view its audit log.";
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

  const hasActiveFilters = Boolean(effectiveProjectId || changeType || agentId || triggeredBy || dateFrom || dateTo);
  const resultSummary = platformMode
    ? "Showing platform-level Queen events and remediation history. Select a row to inspect its exact payload and linked run."
    : "Showing project-scoped changes and reviewable diffs. Select a row to inspect the change details."
  ;

  return (
    <div data-testid="audit-page-container" className="space-y-6">
      <PageHeader
        kicker="Audit"
        title="Audit Log"
        subtitle="Review project changes and platform-level events from one dedicated governance surface."
        actions={isAdmin ? <Tabs value={scope} options={SCOPE_TABS} onChange={handleScopeChange} ariaLabel="Audit scope" /> : undefined}
      />

      <Surface tone="tint" padding="compact" className="space-y-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            Audit review
          </p>
          <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">Change records</h2>
          <p className="mt-1 max-w-3xl text-sm text-[var(--text-secondary)]">
            Review project and platform change records with the same field structure used by the
            audit API.
          </p>
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          <AuditMiniStat label="Scope" value={platformMode ? "Platform scope" : "Project scope"} />
          <AuditMiniStat label="Records" value={String(changes.length)} />
          <AuditMiniStat label="Review needed" value={String(reviewNeededCount)} />
        </div>

        <div className="space-y-3">
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
            {!platformMode ? (
              <SelectField
                label="Project"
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
              label="Change type"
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
                label="Agent"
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
                label="Triggered by"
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
              label="Date from"
              value={dateFrom}
              onChange={(value) => {
                setDateFrom(value);
                resetPageAndSelection();
              }}
            />
            <DateFilterField
              label="Date to"
              value={dateTo}
              onChange={(value) => {
                setDateTo(value);
                resetPageAndSelection();
              }}
            />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-xs font-medium text-[var(--text-tertiary)]">Newest first</span>
            <div className="flex items-center gap-2">
              {canQuery && !changesQuery.isPending && !changesQuery.error ? (
                <Chip tone="neutral">{changes.length} row{changes.length === 1 ? "" : "s"} on this page</Chip>
              ) : null}
              <Button variant="secondary" size="sm" disabled={!hasActiveFilters} onClick={clearFilters}>
                Clear filters
              </Button>
            </div>
          </div>
        </div>
      </Surface>

      <DashboardErrorBoundary
        title="Audit surface unavailable"
        description="An audit widget failed while rendering. Try again to recover the history view."
        resetKey={`${scope}:${effectiveProjectId}:${changeType}:${agentId}:${triggeredBy}:${dateFrom}:${dateTo}:${page}`}
      >
        {!canQuery ? (
          <EmptyState
            title={platformMode ? "Choose platform filters" : "Start with a project"}
            description={emptyDescription}
          />
        ) : changesQuery.isPending ? (
          <PageLoader
            title="Loading audit records"
            description="Preparing change history, filters, and the inspector panel for the selected scope."
          />
        ) : changesQuery.error ? (
          <EmptyState
            title="Failed to load audit log"
            description={changesQuery.error instanceof ApiError && changesQuery.error.status === 403
              ? "Access denied. Admin access is required for platform events."
              : "The audit service could not load records for the selected filters."}
            tone="danger"
          />
        ) : changes.length === 0 ? (
          <EmptyState
            title="No matching changes"
            description="No changes found for the selected filters. Try widening the date range or clearing one of the filters."
          />
        ) : (
          <section className="space-y-4">
            <div className="grid gap-6 xl:grid-cols-[minmax(0,1.4fr)_minmax(18rem,0.6fr)] 2xl:grid-cols-[minmax(0,1.34fr)_minmax(19rem,0.66fr)]">
              <Surface className="min-w-0 space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold text-[var(--text-primary)]">Audit records</h2>
                    <p className="mt-1 text-sm text-[var(--text-secondary)]">
                      {resultSummary}
                    </p>
                  </div>
                  <Chip tone="neutral">Inspector ready</Chip>
                </div>
                <AuditMobileRecordList
                  changes={changes}
                  activeChangeId={activeChangeId}
                  onSelect={(change) => setSelectedChangeId(change.change_id)}
                />
                <div className="hidden md:block">
                  <DataTable
                    ariaLabel="Audit records"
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
                  total={paginationTotal}
                  itemLabel="changes"
                  onPageChange={(nextPage) => {
                    setSelectedChangeId(null);
                    setPage(nextPage);
                  }}
                />
              </Surface>

              <AuditInspectorPanel change={selectedChange} />
            </div>
          </section>
        )}
      </DashboardErrorBoundary>
    </div>
  );
}

export function AuditMobileRecordList({
  changes,
  activeChangeId,
  onSelect,
}: {
  changes: ChangeRecord[];
  activeChangeId: string | null;
  onSelect: (change: ChangeRecord) => void;
}) {
  return (
    <div className="space-y-3 md:hidden">
      {changes.map((change) => {
        const isActive = activeChangeId === change.change_id;

        return (
          <article
            key={change.change_id}
            className={`overflow-hidden rounded-[1rem] border ${
              isActive
                ? "border-[var(--border-strong)] bg-[var(--surface-panel-tint)]"
                : "border-[var(--border-subtle)] bg-[var(--surface-panel)]"
            }`}
          >
            <button
              type="button"
              onClick={() => onSelect(change)}
              className="flex w-full cursor-pointer flex-col gap-3 px-4 py-4 text-left"
            >
              <div className="flex flex-wrap items-center gap-2">
                <Chip tone={change.project_id == null ? "accent" : "neutral"}>
                  {CHANGE_TYPE_LABELS[change.change_type]}
                </Chip>
                <StatusBadge label={change.status} tone={STATUS_TONES[change.status]} />
              </div>
              <div className="space-y-2">
                <h3 className="text-sm font-semibold leading-5 text-[var(--text-primary)] [overflow-wrap:anywhere]">
                  {change.description || "No description"}
                </h3>
                <div className="grid gap-2 text-xs text-[var(--text-secondary)]">
                  <p>{change.project_id ? `Project ${change.project_id}` : "Platform scope"}</p>
                  <p>{getActorLabel(change)}</p>
                  <p className="break-all font-mono">{change.agent_id}</p>
                  <p>{formatDateTime(change.created_at)}</p>
                </div>
              </div>
            </button>
            {getQueenRunHref(change) ? (
              <div className="border-t border-[var(--border-subtle)] px-4 py-3">
                <ActionLink
                  href={getQueenRunHref(change) ?? "/admin"}
                  variant="subtle"
                  className="px-2.5 text-[0.78rem]"
                >
                  Open run
                </ActionLink>
              </div>
            ) : null}
          </article>
        );
      })}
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

export function AuditInspectorPanel({ change }: { change: ChangeRecord | null }) {
  if (!change) {
    return (
      <Surface className="min-w-0 space-y-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            Selected event
          </p>
          <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">Inspector</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Select a row to inspect its metadata, linked run, and exact diff payload.
          </p>
        </div>
        <EmptyState
          title="No row selected"
          description="Choose an audit record from the table to inspect its details here."
        />
      </Surface>
    );
  }

  const descriptionCopy = getInspectorDescriptionCopy(change.description);

  return (
    <Surface className="min-w-0 space-y-5">
      <div className="space-y-3">
        <div className="flex items-start justify-between gap-3">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            Selected event
          </p>
          <StatusBadge label={change.status} tone={STATUS_TONES[change.status]} className="shrink-0" />
        </div>
        <div className="min-w-0 w-full">
          <div className="w-full max-w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-2.5">
            <h2 className="max-w-full text-[0.82rem] font-medium leading-[1.42] tracking-[-0.01em] text-[var(--text-primary)] [overflow-wrap:anywhere] sm:text-[0.9rem] xl:text-[0.95rem]">
              {descriptionCopy.headline}
            </h2>
            {descriptionCopy.details ? (
              <p className="mt-2 text-[0.74rem] leading-5 text-[var(--text-secondary)] whitespace-pre-wrap [overflow-wrap:anywhere] sm:text-xs">
                {descriptionCopy.details}
              </p>
            ) : null}
          </div>
          <p className="mt-1 max-w-prose text-sm text-[var(--text-secondary)]">
            Escalation, metadata, and next actions.
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Chip tone={change.project_id == null ? "accent" : "neutral"}>{CHANGE_TYPE_LABELS[change.change_type]}</Chip>
        <Chip tone="neutral">{getActorLabel(change)}</Chip>
        <Chip tone="neutral">{change.project_id ? `Project ${change.project_id}` : "Platform scope"}</Chip>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <InspectorField label="Scope" value={change.project_id ?? "Platform scope"} />
        <InspectorField label="Change type" value={CHANGE_TYPE_LABELS[change.change_type]} />
        <InspectorField label="Triggered by" value={getActorLabel(change)} />
        <InspectorField label="Agent ID" value={change.agent_id} mono />
        <InspectorField label="Time" value={formatRelativeTime(change.created_at)} />
        <InspectorField label="Change ID" value={change.change_id} mono />
      </div>

      <div className="space-y-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            Next action
          </p>
          <h3 className="mt-1 text-base font-semibold text-[var(--text-primary)]">Review in context</h3>
        </div>
        <div className="grid gap-3">
          <ActionCard
            badge="Review"
            title={getQueenRunHref(change) ? "Open change detail" : "Open related project"}
            description={getQueenRunHref(change)
              ? "Inspect the diff payload, approvals, and linked Queen run details."
              : "Jump back to the related project workspace and continue the operational review."}
            href={getPrimaryActionHref(change)}
          />
          <ActionCard
            badge={change.related_trace_id ? "Trace" : "Audit"}
            title="Trace linked activity"
            description="Follow this event into runs, traces, or project settings with the same shared dashboard flow."
            href={getSecondaryActionHref(change)}
          />
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Diff payload</h3>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Review the exact payload that changed before jumping into the related trace.
            </p>
          </div>
          {change.diff_content ? (
            <Chip tone="neutral">{change.diff_content.split("\n").length} lines</Chip>
          ) : null}
        </div>
        {change.diff_content ? (
          <div className="overflow-hidden rounded-[1.25rem] border border-[color:rgba(255,255,255,0.08)] bg-[var(--text-primary)]">
            <div className="border-b border-[color:rgba(255,255,255,0.08)] px-3 py-2 text-[11px] font-medium tracking-[0.04em] text-slate-300 sm:px-4">
              Wrapped on small screens. Scroll remains available for longer payloads.
            </div>
            <pre className="max-h-[24rem] overflow-auto p-3 text-[11px] leading-5 text-white sm:p-4 sm:text-xs sm:leading-6">
              {change.diff_content.split("\n").map((line, index) => (
                <span
                  key={`${change.change_id}-${index}`}
                  className={`block whitespace-pre-wrap break-words md:whitespace-pre ${diffLineTone(line)}`}
                >
                  {line || " "}
                </span>
              ))}
            </pre>
          </div>
        ) : (
          <EmptyState
            title="No diff payload"
            description="This change does not include a diff blob, but the metadata above still captures when and why it happened."
          />
        )}
      </div>
    </Surface>
  );
}

function ActionCard({
  badge,
  title,
  description,
  href,
}: {
  badge: string;
  title: string;
  description: string;
  href: string;
}) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <span className="inline-flex rounded-full bg-[var(--surface-panel)] px-2.5 py-1 text-[11px] font-semibold text-[var(--text-secondary)]">
        {badge}
      </span>
      <h4 className="mt-3 text-sm font-semibold text-[var(--text-primary)]">{title}</h4>
      <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
      <div className="mt-3">
        <ActionLink href={href} variant="subtle">
          Open
        </ActionLink>
      </div>
    </div>
  );
}

export function InspectorField({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="min-w-0 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</p>
      <p
        className={`mt-2 text-sm text-[var(--text-primary)] ${
          mono
            ? "break-all whitespace-normal font-mono text-xs leading-5"
            : "font-medium [overflow-wrap:anywhere]"
        }`}
      >
        {value}
      </p>
    </div>
  );
}

function getActorLabel(change: ChangeRecord) {
  return change.agent_id === QUEEN_AGENT_ID ? "Queen" : TRIGGERED_BY_LABELS[change.triggered_by];
}

function diffLineTone(line: string) {
  if (line.startsWith("+")) {
    return "text-emerald-300";
  }
  if (line.startsWith("-")) {
    return "text-rose-300";
  }
  if (line.startsWith("@@")) {
    return "text-sky-300";
  }
  return "text-slate-200";
}

function formatDateTime(value: string) {
  return new Date(value).toLocaleString();
}

function getQueenRunHref(change: ChangeRecord) {
  return change.agent_id === QUEEN_AGENT_ID && change.related_run_id
    ? `/admin?queenRun=${encodeURIComponent(change.related_run_id)}`
    : null;
}

function getPrimaryActionHref(change: ChangeRecord) {
  return getQueenRunHref(change) ?? (change.project_id ? `/projects/${encodeURIComponent(change.project_id)}` : "/audit");
}

function getSecondaryActionHref(change: ChangeRecord) {
  if (change.project_id) {
    return `/projects/${encodeURIComponent(change.project_id)}`;
  }
  return getQueenRunHref(change) ?? "/admin";
}

function formatRelativeTime(value: string) {
  const deltaMs = Date.now() - new Date(value).getTime();
  const deltaMinutes = Math.max(1, Math.round(deltaMs / 60000));

  if (deltaMinutes < 60) {
    return `${deltaMinutes} min ago`;
  }

  const deltaHours = Math.round(deltaMinutes / 60);
  if (deltaHours < 24) {
    return `${deltaHours} h ago`;
  }

  const deltaDays = Math.round(deltaHours / 24);
  return `${deltaDays} d ago`;
}

function getInspectorDescriptionCopy(description: string | null) {
  const fallback = "No description";
  const value = description?.trim();

  if (!value) {
    return { headline: fallback, details: "" };
  }

  const lines = value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

  if (lines.length > 1) {
    return {
      headline: lines[0] ?? fallback,
      details: lines.slice(1).join("\n"),
    };
  }

  const breakpoint = findInspectorDescriptionBreakpoint(value);
  if (breakpoint === -1) {
    return { headline: value, details: "" };
  }

  return {
    headline: value.slice(0, breakpoint).trim(),
    details: value.slice(breakpoint).trim(),
  };
}

function findInspectorDescriptionBreakpoint(value: string) {
  if (value.length < 72) {
    return -1;
  }

  const preferredMarkers = [": ", ". ", "; ", " Allowed:", " Details:", " cwd:", " exit_code:"];
  for (const marker of preferredMarkers) {
    const index = value.indexOf(marker);
    if (index >= 18 && index <= 120) {
      return marker.startsWith(" ") ? index : index + marker.length;
    }
  }

  const commaIndex = value.indexOf(", ");
  if (commaIndex >= 32 && commaIndex <= 110) {
    return commaIndex + 2;
  }

  return -1;
}
