"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { projectsApi, ApiError } from "@/lib/api";
import { ChangeDiff } from "@/components/change-diff";
import { Pagination } from "@/components/pagination";
import type { ChangeRecord } from "@/types/api";

const PAGE_SIZE = 20;

const CHANGE_TYPES: ChangeRecord["change_type"][] = [
  "config_update",
  "skill_install",
  "forager_deploy",
  "manual",
];

const TRIGGERED_BY: ChangeRecord["triggered_by"][] = ["keeper", "pm", "system"];

export default function AuditPage() {
  const [projectId, setProjectId] = useState("");
  const [changeType, setChangeType] = useState("");
  const [triggeredBy, setTriggeredBy] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);

  const offset = (page - 1) * PAGE_SIZE;

  const { data: projects } = useQuery({
    queryKey: ["projects"],
    queryFn: () => projectsApi.list(),
  });

  const {
    data: changes,
    isPending,
    error,
  } = useQuery({
    queryKey: ["audit", projectId, changeType, triggeredBy, dateFrom, dateTo, page],
    queryFn: () => {
      if (!projectId) return Promise.resolve([] as ChangeRecord[]);
      return projectsApi.getChanges(
        projectId,
        PAGE_SIZE,
        offset,
        changeType || undefined,
        triggeredBy || undefined,
        dateFrom || undefined,
        dateTo || undefined,
      );
    },
    enabled: !!projectId,
  });

  const handleFilterChange = () => setPage(1);

  return (
    <div
      data-testid="audit-page-container"
      className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8"
    >
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Audit Log</h1>

      {/* Filters */}
      <div className="bg-white border rounded-lg p-4 mb-6 grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
        {/* Project selector */}
        <select
          value={projectId}
          onChange={(e) => { setProjectId(e.target.value); handleFilterChange(); }}
          className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="">Select project…</option>
          {projects?.map((p) => (
            <option key={p.project_id} value={p.project_id}>
              {p.project_name}
            </option>
          ))}
        </select>

        {/* Change type */}
        <select
          value={changeType}
          onChange={(e) => { setChangeType(e.target.value); handleFilterChange(); }}
          className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="">All types</option>
          {CHANGE_TYPES.map((t) => (
            <option key={t} value={t}>
              {t.replace("_", " ")}
            </option>
          ))}
        </select>

        {/* Triggered by */}
        <select
          value={triggeredBy}
          onChange={(e) => { setTriggeredBy(e.target.value); handleFilterChange(); }}
          className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="">All actors</option>
          {TRIGGERED_BY.map((t) => (
            <option key={t} value={t} className="capitalize">
              {t}
            </option>
          ))}
        </select>

        {/* Date from */}
        <input
          type="date"
          value={dateFrom}
          onChange={(e) => { setDateFrom(e.target.value); handleFilterChange(); }}
          className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />

        {/* Date to */}
        <input
          type="date"
          value={dateTo}
          onChange={(e) => { setDateTo(e.target.value); handleFilterChange(); }}
          className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>

      {/* Results */}
      {!projectId ? (
        <div className="text-center py-20 text-gray-400">
          Select a project to view its audit log.
        </div>
      ) : isPending ? (
        <div className="text-center py-12 text-gray-500">Loading changes…</div>
      ) : error ? (
        <div className="text-center py-12 text-red-600">
          {error instanceof ApiError && error.status === 403
            ? "Access denied. You do not have permission to view this project."
            : "Failed to load audit log."}
        </div>
      ) : !changes || changes.length === 0 ? (
        <div className="text-center py-20 text-gray-400">
          No changes found for the selected filters.
        </div>
      ) : (
        <>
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
