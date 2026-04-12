"use client";

import Link from "next/link";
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
  const [expandedChangeId, setExpandedChangeId] = useState<string | null>(null);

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

  const emptyDescription = useMemo(() => {
    if (platformMode) {
      return "Select filters to review platform-level events such as Queen anomaly detection and Keeper restarts.";
    }
    return "Select a project to view its audit log.";
  }, [platformMode]);

  const toggleExpanded = (changeId: string) => {
    setExpandedChangeId((current) => current === changeId ? null : changeId);
  };

  const handleScopeChange = (nextScope: AuditScope) => {
    setExpandedChangeId(null);
    setScope(nextScope);
    setPage(1);
    if (nextScope === "platform") {
      setProjectId("");
      setTriggeredBy("");
      setAgentId((current) => current || QUEEN_AGENT_ID);
    } else {
      setAgentId("");
    }
  };

  const handleFilterChange = () => {
    setExpandedChangeId(null);
    setPage(1);
  };

  const tableColumns: DataTableColumn<ChangeRecord>[] = [
    {
      key: "event",
      header: "Event",
      width: "w-[34%] min-w-[18rem]",
      renderCell: (change) => (
        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <Chip tone={change.project_id == null ? "accent" : "neutral"}>{CHANGE_TYPE_LABELS[change.change_type]}</Chip>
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
          primary={TRIGGERED_BY_LABELS[change.triggered_by]}
          secondary={change.agent_id}
          secondaryTruncate
          secondaryMono
        />
      ),
    },
    {
      key: "timeline",
      header: "Timeline",
      width: "w-[18%] min-w-[12rem]",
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
      width: "w-[20%] min-w-[12rem]",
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
      align: "right",
      width: "w-[10%] min-w-[11rem]",
      renderCell: (change) => (
        <div className="flex flex-col items-end gap-2" onClick={(event) => event.stopPropagation()}>
          {getQueenRunHref(change) ? (
            <ActionLink href={getQueenRunHref(change) ?? "/admin"} variant="subtle" className="whitespace-nowrap">
              Open Queen run detail
            </ActionLink>
          ) : null}
          {change.diff_content ? (
            <Button
              size="sm"
              variant={expandedChangeId === change.change_id ? "secondary" : "ghost"}
              onClick={() => toggleExpanded(change.change_id)}
            >
              {expandedChangeId === change.change_id ? "Hide diff" : "Show diff"}
            </Button>
          ) : null}
        </div>
      ),
    },
  ];

  const resultSummary = platformMode
    ? "Showing platform-level Queen events and remediation history."
    : "Showing project-scoped changes and reviewable diffs.";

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
              <p className="text-sm font-medium text-[var(--text-primary)]">Filter audit records</p>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Narrow by scope, actor, date, and change type without switching surfaces.
              </p>
            </div>
          )}
          trailing={canQuery && !changesQuery.isPending && !changesQuery.error ? (
            <Chip tone="neutral">{changes.length} row{changes.length === 1 ? "" : "s"} on this page</Chip>
          ) : undefined}
        >
          {!platformMode ? (
            <SelectField
              label="Project"
              options={projectOptions}
              value={projectId}
              onChange={(event) => {
                setProjectId(event.target.value);
                handleFilterChange();
              }}
            />
          ) : null}
          <SelectField
            label="Change type"
            options={changeTypeOptions}
            value={changeType}
            onChange={(event) => {
              setChangeType(event.target.value);
              handleFilterChange();
            }}
          />
          {platformMode ? (
            <SelectField
              label="Agent"
              options={agentOptions}
              value={agentId}
              onChange={(event) => {
                setAgentId(event.target.value);
                handleFilterChange();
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
                handleFilterChange();
              }}
            />
          ) : null}
          <DateFilterField
            label="Date from"
            value={dateFrom}
            onChange={(value) => {
              setDateFrom(value);
              handleFilterChange();
            }}
          />
          <DateFilterField
            label="Date to"
            value={dateTo}
            onChange={(value) => {
              setDateTo(value);
              handleFilterChange();
            }}
          />
        </TableToolbar>

        {!canQuery ? (
          <EmptyState
            title={platformMode ? "Choose platform filters" : "Start with a project"}
            description={emptyDescription}
          />
        ) : changesQuery.isPending ? (
          <div className="py-12 text-center text-sm text-[var(--text-secondary)]">Loading changes...</div>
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
          <>
            <p className="text-sm text-[var(--text-secondary)]">{resultSummary}</p>
            <DataTable
              ariaLabel="Audit records"
              columns={tableColumns}
              rows={changes}
              getRowKey={(change) => change.change_id}
              isRowActive={(change) => expandedChangeId === change.change_id}
              renderExpandedContent={(change) => (
                expandedChangeId === change.change_id && change.diff_content
                  ? <AuditDiffPanel change={change} />
                  : null
              )}
            />
            <TablePagination
              page={page}
              pageSize={PAGE_SIZE}
              total={paginationTotal}
              itemLabel="changes"
              onPageChange={(nextPage) => {
                setExpandedChangeId(null);
                setPage(nextPage);
              }}
            />
          </>
        )}
      </Surface>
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

function AuditDiffPanel({ change }: { change: ChangeRecord }) {
  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-sm font-semibold text-[var(--text-primary)]">Change diff</p>
          <p className="mt-1 text-xs text-[var(--text-secondary)]">
            Review the exact payload that changed before jumping into related run detail.
          </p>
        </div>
        {getQueenRunHref(change) ? (
          <Link
            href={getQueenRunHref(change) ?? "/admin"}
            className="text-sm font-medium text-[var(--text-primary)] underline-offset-4 hover:underline"
          >
            Open Queen run detail
          </Link>
        ) : null}
      </div>
      <pre className="overflow-x-auto rounded-[1.25rem] bg-[var(--text-primary)] p-4 text-xs leading-6 text-white">
        {change.diff_content?.split("\n").map((line, index) => (
          <span key={`${change.change_id}-${index}`} className={`block ${diffLineTone(line)}`}>
            {line || " "}
          </span>
        ))}
      </pre>
    </div>
  );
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
