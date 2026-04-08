"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi, ApiError } from "@/lib/api";
import { RunDetailPanel } from "@/components/run-detail";
import { useAuth } from "@/lib/auth-context";
import { useE2eMocks } from "@/lib/e2e-mocks";
import type {
  AddUserRequest,
  AgentRunDetail,
  AgentRunListItem,
  AuthorizedUser,
  InviteCodeInfo,
  QueenMonitorStatus,
  ReissueActivationResponse,
} from "@/types/api";

const EMPTY_RUNS: AgentRunListItem[] = [];

function getSearchParam(param: string): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return new URLSearchParams(window.location.search).get(param);
}

export default function AdminPage() {
  const { user, isLoading } = useAuth();
  const router = useRouter();
  const e2eMocks = useE2eMocks();

  const effectiveUser = e2eMocks ? (e2eMocks.authenticated ? e2eMocks.mockUser : null) : user;
  const effectiveLoading = e2eMocks ? false : isLoading;

  useEffect(() => {
    if (!effectiveLoading && (!effectiveUser || effectiveUser.role !== "admin")) {
      router.replace("/projects");
    }
  }, [effectiveUser, effectiveLoading, router]);

  if (effectiveLoading || !effectiveUser || effectiveUser.role !== "admin") {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="text-gray-500 text-sm">Loading...</div>
      </div>
    );
  }

  return (
    <div
      data-testid="admin-page-container"
      className="mx-auto max-w-7xl space-y-10 px-4 py-8 sm:px-6 lg:px-8"
    >
      <h1 className="text-2xl font-bold text-gray-900">Admin</h1>
      <QueenMonitorSection />
      <UsersSection />
      <InviteCodesSection />
    </div>
  );
}

function FeishuBindingTooltip() {
  return (
    <div className="group relative inline-flex items-center">
      <button
        type="button"
        aria-label="Feishu binding guidance"
        className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-gray-300 text-[11px] font-semibold text-gray-500 transition-colors hover:border-blue-300 hover:text-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500"
      >
        i
      </button>
      <div className="pointer-events-none absolute right-0 top-7 z-10 w-64 rounded-lg border border-slate-200 bg-slate-900 px-3 py-2 text-[11px] leading-5 text-slate-50 opacity-0 shadow-lg transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100">
        Use Feishu binding only as an admin override. Normal onboarding should go through
        Dashboard activation and existing-account binding first.
      </div>
    </div>
  );
}

function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "--";
  return new Date(value).toLocaleString();
}

function formatDuration(durationMs: number | null | undefined): string {
  if (durationMs == null) return "--";
  if (durationMs < 1000) return `${durationMs} ms`;
  return `${(durationMs / 1000).toFixed(1)} s`;
}

function formatRelativeMinutes(targetAt: string | null | undefined): string {
  if (!targetAt) return "--";
  const deltaMs = new Date(targetAt).getTime() - Date.now();
  const deltaMinutes = Math.round(Math.abs(deltaMs) / 60000);
  if (deltaMinutes === 0) return "now";
  return deltaMs >= 0 ? `in ${deltaMinutes}m` : `${deltaMinutes}m ago`;
}

function describeQueenSla(status: QueenMonitorStatus): string {
  if (status.current_status === "healthy") {
    return `On schedule. Next heartbeat ${formatRelativeMinutes(status.next_scheduled_run_at)}.`;
  }
  if (status.current_status === "running") {
    return `Heartbeat currently running. Started ${formatRelativeMinutes(status.last_heartbeat_at)}.`;
  }
  if (status.current_status === "delayed") {
    return `Heartbeat overdue. Expected ${formatRelativeMinutes(status.next_scheduled_run_at)}.`;
  }
  if (status.current_status === "failed") {
    return `Latest heartbeat failed ${formatRelativeMinutes(status.last_finished_at ?? status.last_heartbeat_at)}.`;
  }
  return "No heartbeat has completed yet.";
}

function heartbeatTone(status: AgentRunListItem["status"]): string {
  if (status === "completed") return "bg-emerald-400";
  if (status === "failed") return "bg-red-400";
  return "bg-amber-400";
}

function heartbeatTextTone(status: AgentRunListItem["status"]): string {
  if (status === "completed") return "text-emerald-700";
  if (status === "failed") return "text-red-700";
  return "text-amber-700";
}

function buildHeartbeatTimeline(runs: AgentRunListItem[]) {
  const latestTimestamp = runs.length > 0
    ? Math.max(...runs.map((run) => new Date(run.started_at).getTime()))
    : Date.now();
  const latest = new Date(latestTimestamp);
  latest.setMinutes(0, 0, 0);

  return Array.from({ length: 24 }, (_, index) => {
    const slotEnd = new Date(latest.getTime() - (23 - index) * 60 * 60 * 1000);
    const slotStart = new Date(slotEnd.getTime() - 60 * 60 * 1000);
    const slotRuns = runs.filter((run) => {
      const startedAt = new Date(run.started_at).getTime();
      return startedAt >= slotStart.getTime() && startedAt < slotEnd.getTime();
    });
    const representative = slotRuns[slotRuns.length - 1] ?? null;
    return {
      key: slotStart.toISOString(),
      label: slotStart.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      status: representative?.status ?? "missing",
      count: slotRuns.length,
    };
  });
}

function QueenStatusBadge({ status }: { status: QueenMonitorStatus["current_status"] }) {
  const styles: Record<QueenMonitorStatus["current_status"], string> = {
    healthy: "bg-emerald-100 text-emerald-800",
    running: "bg-blue-100 text-blue-800",
    delayed: "bg-amber-100 text-amber-800",
    failed: "bg-red-100 text-red-800",
    never_run: "bg-slate-200 text-slate-700",
  };

  return (
    <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${styles[status]}`}>
      {status.replace("_", " ")}
    </span>
  );
}

function QueenMonitorSection() {
  const e2eMocks = useE2eMocks();
  const [showRuns, setShowRuns] = useState<boolean>(() => getSearchParam("queenRun") !== null);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(() => getSearchParam("queenRun"));

  const statusQuery = useQuery({
    queryKey: ["admin", "queen", "status"],
    queryFn: () => adminApi.getQueenStatus(),
    enabled: !e2eMocks,
  });
  const runsQuery = useQuery({
    queryKey: ["admin", "queen", "runs"],
    queryFn: () => adminApi.listQueenRuns(12),
    enabled: !e2eMocks,
  });

  const status = e2eMocks ? e2eMocks.mockQueenStatus : statusQuery.data;
  const runs = e2eMocks ? e2eMocks.mockQueenRuns : (runsQuery.data ?? EMPTY_RUNS);
  const resolvedSelectedRunId = selectedRunId ?? (showRuns ? runs[0]?.run_id ?? null : null);
  const runDetailQuery = useQuery({
    queryKey: ["admin", "queen", "run-detail", resolvedSelectedRunId],
    queryFn: () => adminApi.getQueenRun(resolvedSelectedRunId as string),
    enabled: !!resolvedSelectedRunId && !e2eMocks,
  });
  const selectedRun: AgentRunDetail | null = e2eMocks
    ? (resolvedSelectedRunId ? e2eMocks.mockQueenRunDetail : null)
    : (runDetailQuery.data ?? null);
  const timeline = buildHeartbeatTimeline(runs);
  const failedRuns = runs.filter((run) => run.status === "failed").length;
  const nonCompletedRuns = runs.filter((run) => run.status !== "completed").length;
  const recentWindowSize = Math.min(12, runs.length || 12);
  const failedOfLastTwelve = status?.failed_runs_last_12 ?? 0;
  const consecutiveHealthyRuns = status?.consecutive_healthy_runs ?? 0;
  const lastNonHealthyAt = status?.last_non_healthy_at ?? null;
  const lastFailedAt = status?.last_failed_at ?? null;
  const lastDelayedByMinutes = status?.last_delayed_by_minutes ?? null;
  const missedRunsLast24h = status?.missed_runs_last_24h ?? 0;

  return (
    <section className="rounded-2xl border border-slate-200 bg-[linear-gradient(135deg,#f8fafc_0%,#eef6ff_45%,#fff7ed_100%)] p-6 shadow-sm">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="space-y-2">
          <div className="inline-flex rounded-full border border-slate-300 bg-white/80 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-600">
            Platform Monitor
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-xl font-semibold text-slate-900">Queen Monitor</h2>
            {status && <QueenStatusBadge status={status.current_status} />}
          </div>
          <p className="max-w-3xl text-sm leading-6 text-slate-600">
            This panel answers whether Queen is still running her hourly platform heartbeat and
            whether the latest sweep detected or acted on any anomalies.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => setShowRuns((current) => !current)}
            className="inline-flex rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
          >
            {showRuns ? "Hide recent runs" : "Show recent runs"}
          </button>
          <Link
            href="/audit?scope=platform&agent=queen%3A__platform__"
            className="inline-flex rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm font-medium text-amber-900 transition-colors hover:bg-amber-100"
          >
            Open platform audit
          </Link>
        </div>
      </div>

      {!status ? (
        statusQuery.isPending ? (
          <div className="mt-6 text-sm text-slate-500">Loading Queen status...</div>
        ) : (
          <div className="mt-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {statusQuery.error instanceof ApiError
              ? statusQuery.error.message
              : "Failed to load Queen monitor status."}
          </div>
        )
      ) : (
        <>
          <div className="mt-6 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <MetricCard label="Last heartbeat" value={formatTimestamp(status.last_heartbeat_at)} />
            <MetricCard label="Next scheduled run" value={formatTimestamp(status.next_scheduled_run_at)} />
            <MetricCard label="Last duration" value={formatDuration(status.last_duration_ms)} />
            <MetricCard label="Latest trace" value={status.latest_trace_id ?? "--"} mono />
            <MetricCard label="Active agents loaded" value={String(status.active_agent_count)} />
            <MetricCard label="Silent agents now" value={String(status.silent_agent_count)} />
            <MetricCard label="Silent Keepers now" value={String(status.silent_keeper_count)} />
            <MetricCard label="Restart actions this window" value={String(status.restart_actions_in_latest_window)} />
          </div>

          <div className="mt-5 rounded-xl border border-slate-200 bg-white/85 p-4">
            <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
              <div>
                <div className="text-sm font-medium text-slate-900">Heartbeat SLA</div>
                <div className="mt-1 text-sm text-slate-600">
                  {describeQueenSla(status)}
                </div>
              </div>
              <div className="text-sm text-slate-500">
                Pool residency: {status.loaded_in_pool ? "loaded" : "not loaded"}
              </div>
            </div>
            <div className="mt-4 grid gap-3 md:grid-cols-3">
              <SlaPill
                label="Last success"
                value={formatRelativeMinutes(status.last_success_at)}
                tone="emerald"
              />
              <SlaPill
                label="Latest anomaly window"
                value={`${status.anomalies_in_latest_window} event(s)`}
                tone={status.anomalies_in_latest_window > 0 ? "amber" : "slate"}
              />
              <SlaPill
                label="Next run"
                value={formatRelativeMinutes(status.next_scheduled_run_at)}
                tone={status.current_status === "delayed" ? "red" : "blue"}
              />
            </div>
            <div className="mt-3 grid gap-3 md:grid-cols-3">
              <SlaPill
                label="Failed of last 12"
                value={`${failedOfLastTwelve} / ${recentWindowSize}`}
                tone={failedOfLastTwelve > 0 ? "red" : "slate"}
              />
              <SlaPill
                label="Consecutive healthy"
                value={`${consecutiveHealthyRuns} run(s)`}
                tone={consecutiveHealthyRuns >= 3 ? "emerald" : "amber"}
              />
              <SlaPill
                label="Last non-healthy"
                value={lastNonHealthyAt ? formatRelativeMinutes(lastNonHealthyAt) : "none"}
                tone={lastNonHealthyAt ? "amber" : "emerald"}
              />
            </div>
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              <SlaPill
                label="Last delayed by"
                value={lastDelayedByMinutes != null ? `${lastDelayedByMinutes} minute(s)` : "not delayed"}
                tone={lastDelayedByMinutes && lastDelayedByMinutes > 0 ? "red" : "emerald"}
              />
              <SlaPill
                label="Last failed at"
                value={lastFailedAt ? formatRelativeMinutes(lastFailedAt) : "none"}
                tone={lastFailedAt ? "red" : "emerald"}
              />
            </div>
            <div className="mt-3 grid gap-3 md:grid-cols-1">
              <SlaPill
                label="Missed runs in 24h"
                value={`${missedRunsLast24h}`}
                tone={missedRunsLast24h > 0 ? "amber" : "emerald"}
              />
            </div>
            {status.latest_error_message && (
              <div className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                {status.latest_error_message}
              </div>
            )}
          </div>

          <div className="mt-5 rounded-xl border border-slate-200 bg-white/90 p-4">
            <div className="flex flex-col gap-1 md:flex-row md:items-center md:justify-between">
              <div>
                <div className="text-sm font-medium text-slate-900">Recent heartbeat outcomes</div>
                <div className="mt-1 text-sm text-slate-600">
                  A compact view of the latest scheduled Queen runs.
                </div>
              </div>
              <div className="text-sm text-slate-500">
                {runs.length > 0 ? `${runs.length} recorded run(s)` : "No recent runs"}
              </div>
            </div>
            {runs.length > 0 ? (
              <div className="mt-4">
                <div className="grid grid-cols-6 gap-2 md:grid-cols-12 xl:grid-cols-24">
                  {timeline.map((slot) => (
                    <div
                      key={slot.key}
                      className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-2"
                      title={`${slot.label} · ${slot.status}${slot.count ? ` · ${slot.count} run(s)` : ""}`}
                    >
                      <div
                        className={`h-1.5 rounded-full ${
                          slot.status === "completed"
                            ? "bg-emerald-400"
                            : slot.status === "failed"
                              ? "bg-red-400"
                              : slot.status === "missing"
                                ? "bg-slate-200"
                                : "bg-amber-400"
                        }`}
                      />
                      <div className="mt-2 text-[11px] font-semibold text-slate-700">{slot.label}</div>
                      <div className="mt-1 text-[10px] text-slate-500">
                        {slot.status === "missing" ? "no run" : slot.status}
                      </div>
                    </div>
                  ))}
                </div>
                <div className="mt-4 flex flex-wrap items-center gap-4 text-xs text-slate-600">
                  <span className="font-medium text-slate-700">24h heartbeat view</span>
                  <span>failed: <strong className="text-red-700">{failedRuns}</strong></span>
                  <span>non-completed: <strong className="text-amber-700">{nonCompletedRuns}</strong></span>
                  <span>completed: <strong className="text-emerald-700">{runs.length - nonCompletedRuns}</strong></span>
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  {runs.map((run) => (
                    <div key={run.run_id} className="min-w-[112px] rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
                      <div className={`h-1.5 rounded-full ${heartbeatTone(run.status)}`} />
                      <div className="mt-2 text-xs font-semibold text-slate-700">
                        {new Date(run.started_at).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </div>
                      <div className={`mt-1 text-[11px] ${heartbeatTextTone(run.status)}`}>{run.status}</div>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div className="mt-4 text-sm text-slate-500">No heartbeat outcomes recorded yet.</div>
            )}
          </div>
        </>
      )}

      {showRuns && (
        <div className="mt-6 rounded-xl border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-4 py-3">
            <h3 className="text-sm font-semibold text-slate-900">Recent Queen heartbeat runs</h3>
          </div>
          {runsQuery.isPending && !e2eMocks ? (
            <div className="px-4 py-4 text-sm text-slate-500">Loading recent Queen runs...</div>
          ) : runs.length === 0 ? (
            <div className="px-4 py-4 text-sm text-slate-500">No Queen runs recorded yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-4 py-3 text-left font-medium">Started</th>
                    <th className="px-4 py-3 text-left font-medium">Status</th>
                    <th className="px-4 py-3 text-left font-medium">Duration</th>
                    <th className="px-4 py-3 text-left font-medium">LLM</th>
                    <th className="px-4 py-3 text-left font-medium">Tools</th>
                    <th className="px-4 py-3 text-left font-medium">Trace</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {runs.map((run) => (
                    <QueenRunRow key={run.run_id} run={run} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {showRuns && resolvedSelectedRunId && (
        <div className="mt-6">
          <RunDetailPanel
            run={selectedRun}
            selectedRunId={resolvedSelectedRunId}
            onSelectRun={setSelectedRunId}
            runIds={runs.map((run) => run.run_id)}
          />
        </div>
      )}
    </section>
  );
}

function MetricCard(
  { label, value, mono = false }: { label: string; value: string; mono?: boolean },
) {
  return (
    <div className="rounded-xl border border-white/70 bg-white/80 p-4 shadow-sm shadow-slate-200/50">
      <div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-2 text-base font-semibold text-slate-900 ${mono ? "font-mono text-sm" : ""}`}>
        {value}
      </div>
    </div>
  );
}

function SlaPill(
  { label, value, tone }: { label: string; value: string; tone: "emerald" | "amber" | "red" | "blue" | "slate" },
) {
  const toneClasses = {
    emerald: "border-emerald-200 bg-emerald-50 text-emerald-900",
    amber: "border-amber-200 bg-amber-50 text-amber-900",
    red: "border-red-200 bg-red-50 text-red-900",
    blue: "border-blue-200 bg-blue-50 text-blue-900",
    slate: "border-slate-200 bg-slate-50 text-slate-900",
  };

  return (
    <div className={`rounded-xl border px-3 py-3 ${toneClasses[tone]}`}>
      <div className="text-[11px] uppercase tracking-wide opacity-70">{label}</div>
      <div className="mt-1 text-sm font-semibold">{value}</div>
    </div>
  );
}

function QueenRunRow({ run }: { run: AgentRunListItem }) {
  return (
    <tr>
      <td className="px-4 py-3 text-slate-700">{formatTimestamp(run.started_at)}</td>
      <td className="px-4 py-3">
        <span className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
          {run.status}
        </span>
      </td>
      <td className="px-4 py-3 text-slate-700">{formatDuration(run.duration_ms)}</td>
      <td className="px-4 py-3 text-slate-700">{run.llm_calls}</td>
      <td className="px-4 py-3 text-slate-700">{run.tool_calls}</td>
      <td className="px-4 py-3 font-mono text-xs text-slate-600">{run.trace_id ?? "--"}</td>
    </tr>
  );
}

// ============================================================================
// Users Section
// ============================================================================

function UsersSection() {
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [formData, setFormData] = useState<AddUserRequest>({
    username: "",
    password: "",
    role: "pm",
    activation_mode: "pending_activation",
  });
  const [formError, setFormError] = useState<string | null>(null);
  const [activationNotice, setActivationNotice] = useState<{
    user: AuthorizedUser;
    activation_url: string | null;
    context: "created" | "reissued";
  } | null>(null);
  const [copiedActivationUsername, setCopiedActivationUsername] = useState<string | null>(null);
  const [activationCopyError, setActivationCopyError] = useState(false);
  const [resetTarget, setResetTarget] = useState<AuthorizedUser | null>(null);
  const [bindingTarget, setBindingTarget] = useState<AuthorizedUser | null>(null);

  const usersQuery = useQuery({
    queryKey: ["admin", "users"],
    queryFn: () => adminApi.listUsers(),
    enabled: !e2eMocks,
  });
  const users = e2eMocks ? e2eMocks.mockAdminUsers : (usersQuery.data ?? []);
  const isPending = e2eMocks ? false : usersQuery.isPending;
  const error = e2eMocks ? null : usersQuery.error;

  const addUser = useMutation({
    mutationFn: (data: AddUserRequest) => adminApi.addUser(data),
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      setActivationNotice({
        user: result.user,
        activation_url: result.activation_url ?? null,
        context: "created",
      });
      setFormData({
        username: "",
        password: "",
        role: "pm",
        activation_mode: "pending_activation",
      });
      setCopiedActivationUsername(null);
      setActivationCopyError(false);
      setFormError(null);
    },
    onError: (err) => {
      setActivationNotice(null);
      setCopiedActivationUsername(null);
      setActivationCopyError(false);
      setFormError(err instanceof ApiError ? err.message : "Failed to add user");
    },
  });

  const reissueActivation = useMutation({
    mutationFn: (username: string) => adminApi.reissueActivation(username),
    onSuccess: async (result: ReissueActivationResponse) => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      setActivationNotice({
        user: result.user,
        activation_url: result.activation_url ?? null,
        context: "reissued",
      });
      setCopiedActivationUsername(null);
      setActivationCopyError(false);
      setFormError(null);
    },
    onError: (err) => {
      setFormError(err instanceof ApiError ? err.message : "Failed to reissue activation");
    },
  });

  const copyActivationLink = async () => {
    if (!activationNotice?.activation_url) return;
    try {
      await navigator.clipboard.writeText(activationNotice.activation_url);
      setCopiedActivationUsername(activationNotice.user.username);
      setActivationCopyError(false);
    } catch {
      setCopiedActivationUsername(null);
      setActivationCopyError(true);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.username.trim()) return;
    if (formData.activation_mode === "active" && !formData.password?.trim()) return;
    addUser.mutate({
      ...formData,
      username: formData.username.trim(),
      password: formData.password?.trim() || undefined,
      role: "pm",
    });
  };

  return (
    <section>
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Authorized Users</h2>
      <p className="mb-4 text-sm text-gray-500">
        New PM users should usually start as pending activation so they finish account setup in the
        Dashboard with the same flow used after GatewayBot invite admission.
      </p>

      {/* Add user form */}
      <form
        onSubmit={handleSubmit}
        className="mb-6 space-y-4 rounded-lg border bg-gray-50 p-4"
      >
        <div className="flex flex-col gap-3 md:flex-row">
          <input
            type="text"
            placeholder="Username"
            value={formData.username}
            onChange={(e) =>
              setFormData((prev) => ({ ...prev, username: e.target.value }))
            }
            className="flex-1 rounded border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          {formData.activation_mode === "active" && (
            <input
              type="password"
              placeholder="Temporary Password"
              value={formData.password ?? ""}
              onChange={(e) =>
                setFormData((prev) => ({ ...prev, password: e.target.value }))
              }
              className="flex-1 rounded border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          )}
          <button
            type="submit"
            disabled={addUser.isPending}
            className="px-4 py-2 bg-blue-600 text-white text-sm rounded hover:bg-blue-700 disabled:opacity-60 transition-colors"
          >
            {addUser.isPending ? "Adding..." : "Add User"}
          </button>
        </div>

        <div className="flex flex-col gap-2 text-sm text-gray-700">
          <label className="inline-flex items-center gap-2">
            <input
              type="radio"
              name="activation-mode"
              checked={formData.activation_mode === "pending_activation"}
              onChange={() =>
                setFormData((prev) => ({
                  ...prev,
                  activation_mode: "pending_activation",
                  password: "",
                }))
              }
            />
            <span>Require dashboard activation (recommended)</span>
          </label>
          <label className="inline-flex items-center gap-2">
            <input
              type="radio"
              name="activation-mode"
              checked={formData.activation_mode === "active"}
              onChange={() =>
                setFormData((prev) => ({ ...prev, activation_mode: "active" }))
              }
            />
            <span>Set an immediate password now</span>
          </label>
        </div>

        <p className="text-xs text-gray-500">
          Pending activation keeps first-time setup consistent with the GatewayBot invite flow and
          sends the user through the Dashboard activation page.
        </p>
      </form>

      {formError && (
        <div className="mb-4 px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
          {formError}
        </div>
      )}

      {activationNotice && (
        <div className="mb-4 rounded border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <p className="font-medium">
            User `{activationNotice.user.username}`{" "}
            {activationNotice.context === "created" ? "created" : "updated"} as{" "}
            {activationNotice.user.status === "pending_activation" ? "pending activation" : "active"}.
          </p>
          {activationNotice.activation_url ? (
            <>
              <p className="mt-1">
                Share this activation link with the user so they can finish setup in the Dashboard.
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => void copyActivationLink()}
                  className={`inline-flex rounded-md border px-3 py-2 text-sm font-medium transition-colors ${
                    copiedActivationUsername === activationNotice.user.username
                      ? "border-emerald-300 bg-white text-emerald-700"
                      : "border-emerald-300 bg-white text-emerald-900 hover:bg-emerald-100"
                  }`}
                >
                  {copiedActivationUsername === activationNotice.user.username ? "Copied" : "Copy Link"}
                </button>
                <span className="text-xs text-emerald-800">
                  Send this link to the user so they can complete account setup.
                </span>
              </div>
              <p className="mt-2 break-all font-mono text-xs text-emerald-800">
                {activationNotice.activation_url}
              </p>
              {activationCopyError && (
                <p className="mt-2 text-xs text-red-700">
                  Failed to copy. Please copy the activation link manually.
                </p>
              )}
            </>
          ) : (
            <p className="mt-1">
              This account can sign in immediately with the password you set.
            </p>
          )}
        </div>
      )}

      {/* Users table */}
      {isPending ? (
        <div className="text-gray-500 text-sm">Loading users...</div>
      ) : error ? (
        <div className="text-red-600 text-sm">
          Failed to load users. Admin access required.
        </div>
      ) : users.length === 0 ? (
        <div className="text-gray-500 text-sm">No authorized users.</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm bg-white border rounded-lg overflow-hidden">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Username</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Role</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Status</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Activation</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Feishu ID</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Invited by</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Added</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {users.map((user) => (
                <tr key={user.username} className="hover:bg-gray-50">
                  <td className="px-4 py-3 font-mono text-xs">{user.username}</td>
                  <td className="px-4 py-3">
                    <RoleBadge role={user.role} />
                  </td>
                  <td className="px-4 py-3">
                    <UserStatusBadge status={user.status ?? "active"} />
                  </td>
                  <td className="px-4 py-3 text-xs text-gray-600">
                    {user.status === "pending_activation" && user.activation_expires_at ? (
                      <>
                        <div>Expires</div>
                        <div className="font-mono text-[11px] text-gray-500">
                          {new Date(user.activation_expires_at).toLocaleString()}
                        </div>
                      </>
                    ) : (
                      <span className="text-gray-400">--</span>
                    )}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-gray-600">
                    {user.feishu_user_id ?? <span className="text-gray-400">--</span>}
                  </td>
                  <td className="px-4 py-3 text-gray-600 font-mono text-xs">
                    {user.invited_by ?? <span className="text-gray-400">--</span>}
                  </td>
                  <td className="px-4 py-3 text-gray-500">
                    {new Date(user.created_at).toLocaleDateString()}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap items-center gap-3">
                      <button
                        onClick={() => setBindingTarget(user)}
                        className="text-xs text-blue-600 hover:text-blue-800 hover:underline"
                      >
                        {user.feishu_user_id ? "Edit Feishu ID" : "Bind Feishu ID"}
                      </button>
                      <FeishuBindingTooltip />
                      <button
                        onClick={() => setResetTarget(user)}
                        className="text-xs text-amber-600 hover:text-amber-800 hover:underline"
                      >
                        Reset Password
                      </button>
                      {user.status === "pending_activation" && (
                        <button
                          onClick={() => reissueActivation.mutate(user.username)}
                          disabled={reissueActivation.isPending}
                          className="text-xs text-emerald-700 hover:text-emerald-900 hover:underline disabled:opacity-50"
                        >
                          {reissueActivation.isPending ? "Reissuing..." : "Reissue Activation"}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {bindingTarget && (
            <FeishuBindingModal
              user={bindingTarget}
              onClose={() => setBindingTarget(null)}
            />
          )}

          {resetTarget && (
            <ResetPasswordModal
              user={resetTarget}
              onClose={() => setResetTarget(null)}
            />
          )}
        </div>
      )}
    </section>
  );
}

function UserStatusBadge({ status }: { status: "pending_activation" | "active" | "disabled" }) {
  const styles: Record<string, string> = {
    pending_activation: "bg-amber-100 text-amber-800",
    active: "bg-emerald-100 text-emerald-800",
    disabled: "bg-slate-200 text-slate-700",
  };
  const labels: Record<string, string> = {
    pending_activation: "Pending activation",
    active: "Active",
    disabled: "Disabled",
  };
  return (
    <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${styles[status] ?? styles.active}`}>
      {labels[status] ?? status}
    </span>
  );
}

// ============================================================================
// Invite Codes Section
// ============================================================================

function InviteCodesSection() {
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [expiresHours, setExpiresHours] = useState(72);
  const [createError, setCreateError] = useState<string | null>(null);
  const [createdCode, setCreatedCode] = useState<InviteCodeInfo | null>(null);
  const [copiedCommandCode, setCopiedCommandCode] = useState<string | null>(null);
  const [copyErrorCode, setCopyErrorCode] = useState<string | null>(null);

  const codesQuery = useQuery({
    queryKey: ["admin", "invite-codes"],
    queryFn: () => adminApi.listInviteCodes(),
    enabled: !e2eMocks,
  });
  const codes = e2eMocks ? e2eMocks.mockInviteCodes : (codesQuery.data ?? []);
  const isPending = e2eMocks ? false : codesQuery.isPending;
  const error = e2eMocks ? null : codesQuery.error;

  const createCode = useMutation({
    mutationFn: () => adminApi.createInviteCode({ expires_in_hours: expiresHours }),
    onSuccess: (code) => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "invite-codes"] });
      setCreatedCode(code);
      setCopiedCommandCode(null);
      setCopyErrorCode(null);
      setCreateError(null);
    },
    onError: (err) => {
      setCreatedCode(null);
      setCopiedCommandCode(null);
      setCopyErrorCode(null);
      setCreateError(
        err instanceof ApiError ? err.message : "Failed to create invite code",
      );
    },
  });

  const copyInviteCommand = async (code: string) => {
    const inviteCommand = `invite code ${code}`;
    try {
      await navigator.clipboard.writeText(inviteCommand);
      setCopiedCommandCode(code);
      setCopyErrorCode(null);
    } catch {
      setCopiedCommandCode(null);
      setCopyErrorCode(code);
    }
  };

  return (
    <section>
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Invite Codes</h2>
      <p className="mb-4 text-sm text-gray-500">
        Invite codes are for platform admission through GatewayBot. Generate a code, then send the
        full command to the user so they can paste it into a private chat with GatewayBot. They
        are not the same as project Keeper pairing codes.
      </p>

      {/* Generate form */}
      <div className="flex gap-3 mb-6 p-4 bg-gray-50 rounded-lg border">
        <select
          value={expiresHours}
          onChange={(e) => setExpiresHours(Number(e.target.value))}
          className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value={24}>24 hours</option>
          <option value={72}>72 hours</option>
          <option value={168}>7 days</option>
        </select>
        <button
          onClick={() => createCode.mutate()}
          disabled={createCode.isPending}
          className="px-4 py-2 bg-blue-600 text-white text-sm rounded hover:bg-blue-700 disabled:opacity-60 transition-colors"
        >
          {createCode.isPending ? "Generating..." : "Generate Code"}
        </button>
      </div>

      {createError && (
        <div className="mb-4 px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
          {createError}
        </div>
      )}

      {createdCode && (
        <div className="mb-6 rounded-md border border-blue-200 bg-blue-50/70 p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0 flex-1">
              <div className="text-xs uppercase tracking-wide text-gray-500">Send This Exact Message</div>
              <div className="mt-1 rounded-md bg-gray-900 px-3 py-2 font-mono text-xl font-semibold text-white">
                {`invite code ${createdCode.code}`}
              </div>
              <div className="mt-2 text-sm text-gray-600">
                Send it to the user and ask them to paste it into a private chat with GatewayBot in
                Feishu exactly as shown.
              </div>
              <div className="mt-1 text-xs text-gray-500">
                After GatewayBot verifies the invite code, the user receives an activation link to
                finish Dashboard account setup.
              </div>
              <div className="mt-1 text-xs text-gray-500">
                Do not send this to Keeper. Invite codes are for GatewayBot platform admission, not
                project pairing.
              </div>
            </div>
            <button
              type="button"
              onClick={() => void copyInviteCommand(createdCode.code)}
              className={`inline-flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm font-medium transition-colors ${
                copiedCommandCode === createdCode.code
                  ? "border-emerald-300 bg-emerald-50 text-emerald-700"
                  : "border-gray-300 bg-white text-gray-700 hover:bg-gray-50"
              }`}
            >
              {copiedCommandCode === createdCode.code ? "Copied" : "Copy Command"}
            </button>
          </div>
          <div className="mt-3 text-sm text-gray-600">
            {copiedCommandCode === createdCode.code && "Invite command copied."}
            {copyErrorCode === createdCode.code && "Failed to copy. Please copy the full command manually."}
          </div>
          <div className="mt-3 text-xs uppercase tracking-wide text-gray-500">Raw One-Time Code</div>
          <div className="mt-1 font-mono text-lg font-semibold tracking-widest text-gray-900">
            {createdCode.code}
          </div>
          <div className="mt-2 text-sm text-gray-600">
            Expires at {new Date(createdCode.expires_at).toLocaleString()}
          </div>
        </div>
      )}

      {/* Codes table */}
      {isPending ? (
        <div className="text-gray-500 text-sm">Loading codes...</div>
      ) : error ? (
        <div className="text-red-600 text-sm">Failed to load invite codes.</div>
      ) : codes.length === 0 ? (
        <div className="text-gray-500 text-sm">No invite codes yet.</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm bg-white border rounded-lg overflow-hidden">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Code</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Status</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Expires</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Used by</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {codes.map((code) => (
                <tr key={code.code} className="hover:bg-gray-50">
                  <td className="px-4 py-3 font-mono font-bold tracking-wider">
                    {code.code}
                  </td>
                  <td className="px-4 py-3">
                    <InviteStatusBadge status={code.status} />
                  </td>
                  <td className="px-4 py-3 text-gray-600">
                    {new Date(code.expires_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-gray-600">
                    {code.used_by ?? <span className="text-gray-400">--</span>}
                  </td>
                  <td className="px-4 py-3">
                    {code.status === "active" ? (
                      <div className="space-y-1">
                        <button
                          type="button"
                          onClick={() => void copyInviteCommand(code.code)}
                          className={`inline-flex rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                            copiedCommandCode === code.code
                              ? "border-emerald-300 bg-emerald-50 text-emerald-700"
                              : "border-gray-300 bg-white text-gray-700 hover:bg-gray-50"
                          }`}
                        >
                          {copiedCommandCode === code.code ? "Copied" : "Copy Command"}
                        </button>
                        <div className="text-[11px] text-gray-500">
                          Share with the user to send to GatewayBot.
                        </div>
                        {copyErrorCode === code.code && (
                          <div className="text-[11px] text-red-600">
                            Failed to copy. Please copy the full command manually.
                          </div>
                        )}
                      </div>
                    ) : (
                      <span className="text-gray-400 text-xs">--</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

// ============================================================================
// Small components
// ============================================================================

function RoleBadge({ role }: { role: "pm" | "admin" }) {
  return (
    <span
      className={`px-2 py-0.5 rounded text-xs font-medium ${
        role === "admin"
          ? "bg-purple-100 text-purple-800"
          : "bg-blue-100 text-blue-800"
      }`}
    >
      {role.toUpperCase()}
    </span>
  );
}

function InviteStatusBadge({ status }: { status: "active" | "used" | "expired" }) {
  const colors = {
    active: "bg-green-100 text-green-800",
    used: "bg-gray-100 text-gray-600",
    expired: "bg-red-100 text-red-700",
  };
  return (
    <span className={`px-2 py-0.5 rounded text-xs font-medium ${colors[status]}`}>
      {status}
    </span>
  );
}

function FeishuBindingModal({
  user,
  onClose,
}: {
  user: AuthorizedUser;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [feishuUserId, setFeishuUserId] = useState(user.feishu_user_id ?? "");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  const updateBinding = useMutation({
    mutationFn: () =>
      adminApi.updateFeishuBinding(user.username, {
        feishu_user_id: feishuUserId.trim() || null,
      }),
    onSuccess: async () => {
      setSuccess(true);
      setError("");
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "Failed to update Feishu binding");
    },
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    updateBinding.mutate();
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 px-4">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-md p-6">
        <h2 className="text-base font-semibold text-gray-900 mb-1">Bind Feishu User</h2>
        <p className="text-sm text-gray-500 mb-4">
          Update the Feishu user ID for{" "}
          <span className="font-mono font-medium">{user.username}</span>.
        </p>
        <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          Use this only as an admin override when the normal activation flow cannot complete the
          binding. Preferred default: let the user finish activation and use the existing-account
          option when appropriate.
        </div>

        {success && (
          <div className="mb-4 px-3 py-2 bg-green-50 text-green-700 text-sm rounded border border-green-200">
            Feishu binding updated.
          </div>
        )}
        {error && (
          <div className="mb-4 px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3">
          <input
            type="text"
            placeholder="ou_xxxxxxxxxxxxx"
            value={feishuUserId}
            onChange={(e) => setFeishuUserId(e.target.value)}
            autoFocus
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          <p className="text-xs text-gray-500">
            Leave empty to clear the binding. Manual binding changes the external Feishu identity
            linked to this platform account, but it does not replace the normal activation flow.
          </p>
          <div className="flex gap-3 pt-1">
            <button
              type="submit"
              disabled={updateBinding.isPending}
              className="flex-1 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white text-sm font-medium py-2 rounded-md transition-colors"
            >
              {updateBinding.isPending ? "Saving..." : "Save Binding"}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm text-gray-600 border border-gray-300 rounded-md hover:bg-gray-50 transition-colors"
            >
              Cancel
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ============================================================================
// Reset Password Modal
// ============================================================================

function ResetPasswordModal({
  user,
  onClose,
}: {
  user: AuthorizedUser;
  onClose: () => void;
}) {
  const [newPassword, setNewPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  const reset = useMutation({
    mutationFn: () =>
      adminApi.resetPassword(user.username, { new_password: newPassword }),
    onSuccess: () => setSuccess(true),
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "Failed to reset password");
    },
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (newPassword.length < 8) {
      setError("Password must be at least 8 characters");
      return;
    }
    if (newPassword !== confirm) {
      setError("Passwords do not match");
      return;
    }
    reset.mutate();
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 px-4">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-sm p-6">
        <h2 className="text-base font-semibold text-gray-900 mb-1">Reset Password</h2>
        <p className="text-sm text-gray-500 mb-4">
          Set a new password for{" "}
          <span className="font-mono font-medium">{user.username}</span>
        </p>

        {success ? (
          <div className="mb-4 px-3 py-2 bg-green-50 text-green-700 text-sm rounded border border-green-200">
            Password reset successfully. Share the new password with the user through your secure channel.
          </div>
        ) : (
          <>
            {error && (
              <div className="mb-4 px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
                {error}
              </div>
            )}
            <form onSubmit={handleSubmit} className="space-y-3">
              <input
                type="password"
                placeholder="New password (min 8 chars)"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
                autoFocus
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
              <input
                type="password"
                placeholder="Confirm new password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                required
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
              <div className="flex gap-3 pt-1">
                <button
                  type="submit"
                  disabled={reset.isPending}
                  className="flex-1 bg-amber-600 hover:bg-amber-700 disabled:bg-amber-400 text-white text-sm font-medium py-2 rounded-md transition-colors"
                >
                  {reset.isPending ? "Resetting..." : "Reset Password"}
                </button>
                <button
                  type="button"
                  onClick={onClose}
                  className="px-4 py-2 text-sm text-gray-600 border border-gray-300 rounded-md hover:bg-gray-50 transition-colors"
                >
                  Cancel
                </button>
              </div>
            </form>
          </>
        )}

        {success && (
          <button
            onClick={onClose}
            className="w-full mt-3 px-4 py-2 text-sm text-gray-700 border border-gray-300 rounded-md hover:bg-gray-50 transition-colors"
          >
            Close
          </button>
        )}
      </div>
    </div>
  );
}
