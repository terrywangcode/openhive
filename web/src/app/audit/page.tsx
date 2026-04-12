"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { adminApi, ApiError, projectsApi } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useE2eMocks } from "@/lib/e2e-mocks";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { SelectField, type SelectOption } from "@/components/ui/select-field";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import { TablePagination } from "@/components/ui/table-pagination";
import { TableToolbar } from "@/components/ui/table-toolbar";
import { Tabs, type TabOption } from "@/components/ui/tabs";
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
  { value: "project", label: "Project events" },
  { value: "platform", label: "Platform events" },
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

function getSearchParam(param: string): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return new URLSearchParams(window.location.search).get(param);
}

export default function AuditPage() {
  const e2eMocks = useE2eMocks();
  const { user } = useAuth();
  const effectiveUser = e2eMocks ? (e2eMocks.authenticated ? e2eMocks.mockUser : null) : user;
  const isAdmin = effectiveUser?.role === "admin";

  const [scope, setScope] = useState<AuditScope>(() => (
    getSearchParam("scope") === "platform" ? "platform" : "project"
  ));
  const [projectId, setProjectId] = useState("");
  const [changeType, setChangeType] = useState("");
  const [agentId, setAgentId] = useState(() => (
    getSearchParam("agent") === QUEEN_AGENT_ID ? QUEEN_AGENT_ID : ""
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
  const canQuery = platformMode || !!projectId;

  const changesQuery = useQuery({
    queryKey: [
      "audit",
      scope,
      projectId,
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
      if (!projectId) {
        return Promise.resolve([] as ChangeRecord[]);
      }
      return projectsApi.getChanges(
        projectId,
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
        width: "w-[36%] min-w-[18rem]",
        renderCell: (change) => (
          <div className="min-w-0 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <Chip tone={change.project_id == null ? "accent" : "neutral"}>
                {CHANGE_TYPE_LABELS[change.change_type]}
              </Chip>
              <StatusBadge label={change.status} tone={STATUS_TONES[change.status]} />
            </div>
            <DataCellText
              primary={change.description || "No description"}
              secondary={change.project_id ? `Project ${change.project_id}` : "Platform scope"}
              primaryTruncate
              secondaryTruncate
            />
          </div>
        ),
      },
      {
        key: "actor",
        header: "Actor",
        width: "w-[18%] min-w-[11rem]",
        renderCell: (change) => (
          <DataCellText
            primary={getActorLabel(change)}
            secondary={change.agent_id}
            secondaryTruncate
            secondaryMono
          />
        ),
      },
      {
        key: "timeline",
        header: "Timeline",
        width: "w-[20%] min-w-[12rem]",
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
        width: "w-[18%] min-w-[12rem]",
        renderCell: (change) => (
          <DataCellText
            primary={change.related_run_id ?? "No linked run"}
            secondary={change.related_trace_id ?? "No trace attached"}
            primaryTruncate
            secondaryTruncate
            primaryMono
            secondaryMono
          />
        ),
      },
      {
        key: "actions",
        header: "Actions",
        width: "w-[8%] min-w-[8rem]",
        renderCell: (change) => (
          <div className="flex justify-end" onClick={(event) => event.stopPropagation()}>
            {getQueenRunHref(change) ? (
              <ActionLink href={getQueenRunHref(change) ?? "/admin"} variant="subtle" className="whitespace-nowrap">
                Open Queen run detail
              </ActionLink>
            ) : (
              <span className="text-xs text-[var(--text-tertiary)]">Select row</span>
            )}
          </div>
        ),
      },
    ],
    [],
  );

  const emptyDescription = platformMode
    ? "Select filters to review platform-level events such as Queen anomaly detection and Keeper restarts."
    : "Select a project to view its audit log.";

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

  const hasActiveFilters = Boolean(projectId || changeType || agentId || triggeredBy || dateFrom || dateTo);
  const resultSummary = platformMode
    ? "Showing platform-level Queen events and remediation history. Select a row to inspect its exact payload and linked run."
    : "Showing project-scoped changes and reviewable diffs. Select a row to inspect the change details."
  ;

  return (
    <div data-testid="audit-page-container" className="space-y-6">
      <PageHeader
        kicker="Operations"
        title="Audit Log"
        subtitle="Review project changes and, for admins, platform-level Queen events in one shared operational view."
        actions={isAdmin ? <Tabs value={scope} options={SCOPE_TABS} onChange={handleScopeChange} ariaLabel="Audit scope" /> : undefined}
      />

      <Surface className="space-y-5">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Filter audit records</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Narrow by scope, actor, date, and change type without switching surfaces.
              </p>
            </div>
          )}
          trailing={(
            <>
              {canQuery && !changesQuery.isPending && !changesQuery.error ? (
                <Chip tone="neutral">{changes.length} row{changes.length === 1 ? "" : "s"} on this page</Chip>
              ) : null}
              <Button variant="secondary" disabled={!hasActiveFilters} onClick={clearFilters}>
                Clear filters
              </Button>
            </>
          )}
        >
          {!platformMode ? (
            <SelectField
              label="Project"
              options={projectOptions}
              value={projectId}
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
              onChange={(event) => {
                setAgentId(event.target.value);
                resetPageAndSelection();
              }}
            />
          ) : null}
          {!platformMode ? (
            <SelectField
              label="Triggered by"
              options={actorOptions}
              value={triggeredBy}
              onChange={(event) => {
                setTriggeredBy(event.target.value);
                resetPageAndSelection();
              }}
            />
          ) : null}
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
        </TableToolbar>
      </Surface>

      {!canQuery ? (
        <EmptyState
          title={platformMode ? "Choose platform filters" : "Start with a project"}
          description={emptyDescription}
        />
      ) : changesQuery.isPending ? (
        <Surface>
          <div className="py-12 text-center text-sm text-[var(--text-secondary)]">Loading changes...</div>
        </Surface>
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
          <p className="text-sm text-[var(--text-secondary)]">{resultSummary}</p>
          <div className="grid gap-6 xl:grid-cols-[minmax(0,1.2fr)_minmax(20rem,0.8fr)]">
            <Surface className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold text-[var(--text-primary)]">Audit records</h2>
                  <p className="mt-1 text-sm text-[var(--text-secondary)]">
                    Dense operational rows with a normalized active selection state.
                  </p>
                </div>
                <Chip tone="neutral">Inspector ready</Chip>
              </div>
              <DataTable
                ariaLabel="Audit records"
                columns={tableColumns}
                rows={changes}
                getRowKey={(change) => change.change_id}
                onRowClick={(change) => setSelectedChangeId(change.change_id)}
                isRowActive={(change) => activeChangeId === change.change_id}
              />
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
      <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">{label}</span>
      <input
        type="date"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="w-full rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2.5 text-sm text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
      />
    </label>
  );
}

function AuditInspectorPanel({ change }: { change: ChangeRecord | null }) {
  if (!change) {
    return (
      <Surface className="space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Inspector</h2>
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

  return (
    <Surface className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Inspector</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Selected change details, normalized onto one compact review surface.
          </p>
        </div>
        <StatusBadge label={change.status} tone={STATUS_TONES[change.status]} />
      </div>

      <div className="flex flex-wrap gap-2">
        <Chip tone={change.project_id == null ? "accent" : "neutral"}>{CHANGE_TYPE_LABELS[change.change_type]}</Chip>
        <Chip tone="neutral">{getActorLabel(change)}</Chip>
        <Chip tone="neutral">{change.project_id ? `Project ${change.project_id}` : "Platform scope"}</Chip>
      </div>

      <div className="space-y-2">
        <h3 className="text-base font-semibold text-[var(--text-primary)]">{change.description || "No description"}</h3>
        <p className="text-sm text-[var(--text-secondary)]">
          Created {formatDateTime(change.created_at)}
          {change.applied_at ? ` · Applied ${formatDateTime(change.applied_at)}` : " · Awaiting apply timestamp"}
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <InspectorField label="Agent" value={change.agent_id} mono />
        <InspectorField label="Change ID" value={change.change_id} mono />
        <InspectorField label="Run ID" value={change.related_run_id ?? "No linked run"} mono />
        <InspectorField label="Trace ID" value={change.related_trace_id ?? "No trace attached"} mono />
      </div>

      {getQueenRunHref(change) ? (
        <ActionLink href={getQueenRunHref(change) ?? "/admin"} variant="accent">
          Open Queen run detail
        </ActionLink>
      ) : null}

      <div className="space-y-3">
        <div>
          <h3 className="text-sm font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Diff payload</h3>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Review the exact payload that changed before jumping into the related trace.
          </p>
        </div>
        {change.diff_content ? (
          <pre className="overflow-x-auto rounded-[1.25rem] bg-[var(--text-primary)] p-4 text-xs leading-6 text-white">
            {change.diff_content.split("\n").map((line, index) => (
              <span key={`${change.change_id}-${index}`} className={`block ${diffLineTone(line)}`}>
                {line || " "}
              </span>
            ))}
          </pre>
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

function InspectorField({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</p>
      <p className={`mt-2 text-sm text-[var(--text-primary)] ${mono ? "font-mono text-xs" : "font-medium"}`}>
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
