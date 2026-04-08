"use client";

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { adminApi, ApiError, projectsApi } from "@/lib/api";
import { ChangeDiff } from "@/components/change-diff";
import { Pagination } from "@/components/pagination";
import { useAuth } from "@/lib/auth-context";
import { useE2eMocks } from "@/lib/e2e-mocks";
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

const TRIGGERED_BY: ChangeRecord["triggered_by"][] = ["keeper", "pm", "system"];

export default function AuditPage() {
  const e2eMocks = useE2eMocks();
  const { user } = useAuth();
  const effectiveUser = e2eMocks ? (e2eMocks.authenticated ? e2eMocks.mockUser : null) : user;
  const isAdmin = effectiveUser?.role === "admin";

  const [scope, setScope] = useState<AuditScope>("project");
  const [projectId, setProjectId] = useState("");
  const [changeType, setChangeType] = useState("");
  const [agentId, setAgentId] = useState("");
  const [triggeredBy, setTriggeredBy] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);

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
      if (!projectId) return Promise.resolve([] as ChangeRecord[]);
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

  const emptyState = useMemo(() => {
    if (platformMode) {
      return "Select filters to review platform-level events such as Queen anomaly detection and Keeper restarts.";
    }
    return "Select a project to view its audit log.";
  }, [platformMode]);

  const handleScopeChange = (nextScope: AuditScope) => {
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

  const handleFilterChange = () => setPage(1);

  useEffect(() => {
    if (!isAdmin || typeof window === "undefined") {
      return;
    }
    const params = new URLSearchParams(window.location.search);
    if (params.get("scope") === "platform") {
      setScope("platform");
    }
    if (params.get("agent") === QUEEN_AGENT_ID) {
      setAgentId(QUEEN_AGENT_ID);
    }
  }, [isAdmin]);

  return (
    <div
      data-testid="audit-page-container"
      className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8"
    >
      <div className="mb-6 flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Audit Log</h1>
          <p className="mt-2 text-sm text-gray-500">
            Review project changes and, for admins, platform-level Queen events in one place.
          </p>
        </div>
        {isAdmin && (
          <div className="inline-flex rounded-lg border bg-white p-1 shadow-sm">
            <button
              type="button"
              onClick={() => handleScopeChange("project")}
              className={`rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                !platformMode ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              Project events
            </button>
            <button
              type="button"
              onClick={() => handleScopeChange("platform")}
              className={`rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                platformMode ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              Platform events
            </button>
          </div>
        )}
      </div>

      <div className="mb-6 grid grid-cols-2 gap-3 rounded-lg border bg-white p-4 md:grid-cols-3 lg:grid-cols-5 xl:grid-cols-6">
        {!platformMode && (
          <select
            value={projectId}
            onChange={(e) => {
              setProjectId(e.target.value);
              handleFilterChange();
            }}
            className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">Select project…</option>
            {projects?.map((project) => (
              <option key={project.project_id} value={project.project_id}>
                {project.project_name}
              </option>
            ))}
          </select>
        )}

        <select
          value={changeType}
          onChange={(e) => {
            setChangeType(e.target.value);
            handleFilterChange();
          }}
          className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="">All types</option>
          {CHANGE_TYPES.map((type) => (
            <option key={type} value={type}>
              {type.replace("_", " ")}
            </option>
          ))}
        </select>

        {platformMode && (
          <select
            value={agentId}
            onChange={(e) => {
              setAgentId(e.target.value);
              handleFilterChange();
            }}
            className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">All agents</option>
            <option value={QUEEN_AGENT_ID}>Queen</option>
          </select>
        )}

        {!platformMode && (
          <select
            value={triggeredBy}
            onChange={(e) => {
              setTriggeredBy(e.target.value);
              handleFilterChange();
            }}
            className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">All actors</option>
            {TRIGGERED_BY.map((actor) => (
              <option key={actor} value={actor} className="capitalize">
                {actor}
              </option>
            ))}
          </select>
        )}

        <input
          type="date"
          value={dateFrom}
          onChange={(e) => {
            setDateFrom(e.target.value);
            handleFilterChange();
          }}
          className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />

        <input
          type="date"
          value={dateTo}
          onChange={(e) => {
            setDateTo(e.target.value);
            handleFilterChange();
          }}
          className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>

      {!canQuery ? (
        <div className="py-20 text-center text-gray-400">{emptyState}</div>
      ) : changesQuery.isPending ? (
        <div className="py-12 text-center text-gray-500">Loading changes...</div>
      ) : changesQuery.error ? (
        <div className="py-12 text-center text-red-600">
          {changesQuery.error instanceof ApiError && changesQuery.error.status === 403
            ? "Access denied. Admin access is required for platform events."
            : "Failed to load audit log."}
        </div>
      ) : changes.length === 0 ? (
        <div className="py-20 text-center text-gray-400">
          No changes found for the selected filters.
        </div>
      ) : (
        <>
          <div className="mb-3 text-sm text-gray-500">
            {platformMode
              ? "Showing platform-level Queen events and remediation history."
              : "Showing project-scoped changes and reviewable diffs."}
          </div>
          <div className="space-y-2">
            {changes.map((change) => (
              <ChangeDiff key={change.change_id} change={change} />
            ))}
          </div>
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            total={changes.length < PAGE_SIZE ? offset + changes.length : offset + PAGE_SIZE + 1}
            onPageChange={setPage}
          />
        </>
      )}
    </div>
  );
}
