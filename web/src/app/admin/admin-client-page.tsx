"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RunDetailPanel } from "@/components/run-detail";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { MetricCard } from "@/components/ui/metric-card";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { SelectField } from "@/components/ui/select-field";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import { TableToolbar } from "@/components/ui/table-toolbar";
import { Tabs, type TabOption } from "@/components/ui/tabs";
import { TextField } from "@/components/ui/text-field";
import { Tooltip } from "@/components/ui/tooltip";
import { buildOverrideOptions, buildProfileOptions, summarizeProfile } from "@/lib/ai-settings";
import { adminApi, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useE2eMocks } from "@/lib/e2e-mocks";
import type {
  AIModelCatalogEntry,
  AddUserRequest,
  AgentRunDetail,
  AgentRunListItem,
  AuthorizedUser,
  InviteCodeInfo,
  PlatformAISettings_Output,
  QueenMonitorStatus,
  ReissueActivationResponse,
} from "@/types/api";

const EMPTY_RUNS: AgentRunListItem[] = [];
type ActivationMode = NonNullable<AddUserRequest["activation_mode"]>;

const ACTIVATION_MODE_TABS: readonly TabOption<ActivationMode>[] = [
  { value: "pending_activation", label: "Require activation" },
  { value: "active", label: "Set password now" },
];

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
  }, [effectiveLoading, effectiveUser, router]);

  if (effectiveLoading || !effectiveUser || effectiveUser.role !== "admin") {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">Loading...</div>
      </div>
    );
  }

  return (
    <div data-testid="admin-page-container" className="space-y-6">
      <PageHeader
        kicker="Platform control"
        title="Admin"
        subtitle="Manage Queen monitoring, authorized users, and GatewayBot admission from one normalized dashboard surface."
        actions={<Chip tone="accent">Admin only</Chip>}
      />

      <Surface tone="tint" padding="compact" className="flex flex-wrap items-center gap-3 sm:gap-4">
        <Chip tone="neutral">Operator: {effectiveUser.username}</Chip>
        <Chip tone="neutral">Role: {effectiveUser.role}</Chip>
        <Chip tone="neutral">GatewayBot admission and account activation stay centralized here.</Chip>
      </Surface>

      <QueenMonitorSection />
      <PlatformAiSettingsSection />
      <UsersSection />
      <InviteCodesSection />
    </div>
  );
}

function QueenMonitorSection() {
  const searchParams = useSearchParams();
  const e2eMocks = useE2eMocks();
  const queenRunParam = searchParams.get("queenRun");
  const [manualShowRuns, setManualShowRuns] = useState(false);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);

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
  const showRuns = manualShowRuns || !!queenRunParam;
  const resolvedSelectedRunId = selectedRunId ?? queenRunParam ?? (showRuns ? runs[0]?.run_id ?? null : null);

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

  const runColumns = useMemo<DataTableColumn<AgentRunListItem>[]>(() => [
    {
      key: "started",
      header: "Started",
      width: "w-[24%] min-w-[11rem]",
      renderCell: (run) => <DataCellText primary={formatTimestamp(run.started_at)} secondary={run.run_id} secondaryMono />,
    },
    {
      key: "status",
      header: "Status",
      width: "w-[16%] min-w-[8rem]",
      renderCell: (run) => <StatusBadge label={run.status} tone={runStatusTone(run.status)} />,
    },
    {
      key: "duration",
      header: "Duration",
      width: "w-[14%] min-w-[7rem]",
      renderCell: (run) => <DataCellText primary={formatDuration(run.duration_ms)} />,
    },
    {
      key: "usage",
      header: "Usage",
      width: "w-[20%] min-w-[10rem]",
      renderCell: (run) => <DataCellText primary={`${run.llm_calls} LLM`} secondary={`${run.tool_calls} tool`} />,
    },
    {
      key: "trace",
      header: "Trace",
      width: "w-[26%] min-w-[12rem]",
      renderCell: (run) => <DataCellText primary={run.trace_id ?? "--"} primaryMono primaryTruncate />,
    },
  ], []);

  return (
    <section className="space-y-6">
      <Surface className="space-y-6">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Queen Monitor</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                This panel answers whether Queen is still running her hourly platform heartbeat and whether the latest sweep detected or acted on any anomalies.
              </p>
            </div>
          )}
          trailing={(
            <>
              {status ? <QueenStatusBadge status={status.current_status} /> : null}
              <Button variant="secondary" onClick={() => setManualShowRuns((current) => !current)}>
                {showRuns ? "Hide recent runs" : "Show recent runs"}
              </Button>
              <a
                href="/audit?scope=platform&agent=queen%3A__platform__"
                className="inline-flex items-center gap-2 rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-1.5 text-sm font-medium text-[var(--text-secondary)] transition hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
              >
                <span>Open platform audit</span>
              </a>
            </>
          )}
        />

        {!status ? (
          statusQuery.isPending ? (
            <div className="py-12 text-center text-sm text-[var(--text-secondary)]">Loading Queen status...</div>
          ) : (
            <EmptyState
              title="Failed to load Queen Monitor"
              description={statusQuery.error instanceof ApiError ? statusQuery.error.message : "Failed to load Queen monitor status."}
              tone="danger"
            />
          )
        ) : (
          <>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              <MetricCard label="Last heartbeat" value={formatTimestamp(status.last_heartbeat_at)} helper="Latest observed Queen heartbeat." />
              <MetricCard label="Next scheduled run" value={formatTimestamp(status.next_scheduled_run_at)} helper="Planned scheduler invocation." />
              <MetricCard label="Last duration" value={formatDuration(status.last_duration_ms)} helper="Elapsed time for the latest run." />
              <MetricCard label="Latest trace" value={status.latest_trace_id ?? "--"} helper="Most recent Queen trace id." mono />
              <MetricCard label="Active agents loaded" value={String(status.active_agent_count)} helper="Agents currently resident in the pool." />
              <MetricCard label="Silent agents now" value={String(status.silent_agent_count)} helper="Agents currently flagged as silent." tone={status.silent_agent_count > 0 ? "warning" : "default"} />
              <MetricCard label="Silent Keepers now" value={String(status.silent_keeper_count)} helper="Keepers currently flagged as silent." tone={status.silent_keeper_count > 0 ? "warning" : "default"} />
              <MetricCard label="Restart actions this window" value={String(status.restart_actions_in_latest_window)} helper="Remediations performed in the latest sweep." tone={status.restart_actions_in_latest_window > 0 ? "accent" : "default"} />
            </div>

            <Surface tone="muted" className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-base font-semibold text-[var(--text-primary)]">Heartbeat SLA</h3>
                  <p className="mt-1 text-sm text-[var(--text-secondary)]">{describeQueenSla(status)}</p>
                </div>
                <Chip tone="neutral">Pool residency: {status.loaded_in_pool ? "loaded" : "not loaded"}</Chip>
              </div>

              <div className="grid gap-3 md:grid-cols-3">
                <AdminStatCard label="Last success" value={formatRelativeMinutes(status.last_success_at)} tone="success" />
                <AdminStatCard label="Latest anomaly window" value={`${status.anomalies_in_latest_window} event(s)`} tone={status.anomalies_in_latest_window > 0 ? "warning" : "neutral"} />
                <AdminStatCard label="Next run" value={formatRelativeMinutes(status.next_scheduled_run_at)} tone={status.current_status === "delayed" ? "danger" : "info"} />
              </div>

              <div className="grid gap-3 md:grid-cols-3">
                <AdminStatCard label="Failed of last 12" value={`${failedOfLastTwelve} / ${recentWindowSize}`} tone={failedOfLastTwelve > 0 ? "danger" : "neutral"} />
                <AdminStatCard label="Consecutive healthy" value={`${consecutiveHealthyRuns} run(s)`} tone={consecutiveHealthyRuns >= 3 ? "success" : "warning"} />
                <AdminStatCard label="Last non-healthy" value={lastNonHealthyAt ? formatRelativeMinutes(lastNonHealthyAt) : "none"} tone={lastNonHealthyAt ? "warning" : "success"} />
              </div>

              <div className="grid gap-3 md:grid-cols-2">
                <AdminStatCard label="Last delayed by" value={lastDelayedByMinutes != null ? `${lastDelayedByMinutes} minute(s)` : "not delayed"} tone={lastDelayedByMinutes && lastDelayedByMinutes > 0 ? "danger" : "success"} />
                <AdminStatCard label="Last failed at" value={lastFailedAt ? formatRelativeMinutes(lastFailedAt) : "none"} tone={lastFailedAt ? "danger" : "success"} />
              </div>

              <div className="grid gap-3">
                <AdminStatCard label="Missed runs in 24h" value={`${missedRunsLast24h}`} tone={missedRunsLast24h > 0 ? "warning" : "success"} />
              </div>

              {status.latest_error_message ? (
                <Notice tone="danger">{status.latest_error_message}</Notice>
              ) : null}
            </Surface>

            <Surface tone="muted" className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-base font-semibold text-[var(--text-primary)]">Recent heartbeat outcomes</h3>
                  <p className="mt-1 text-sm text-[var(--text-secondary)]">A compact view of the latest scheduled Queen runs.</p>
                </div>
                <Chip tone="neutral">{runs.length > 0 ? `${runs.length} recorded run(s)` : "No recent runs"}</Chip>
              </div>

              {runs.length > 0 ? (
                <>
                  <div className="grid grid-cols-6 gap-2 md:grid-cols-12 xl:grid-cols-24">
                    {timeline.map((slot) => (
                      <div key={slot.key} className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-2 py-2">
                        <div className={`h-1.5 rounded-full ${heartbeatTone(slot.status)}`} />
                        <div className="mt-2 text-[11px] font-semibold text-[var(--text-primary)]">{slot.label}</div>
                        <div className="mt-1 text-[10px] text-[var(--text-secondary)]">
                          {slot.status === "missing" ? "no run" : slot.status}
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="flex flex-wrap items-center gap-4 text-xs text-[var(--text-secondary)]">
                    <span className="font-medium text-[var(--text-primary)]">24h heartbeat view</span>
                    <span>failed: <strong className="text-rose-700">{failedRuns}</strong></span>
                    <span>non-completed: <strong className="text-amber-700">{nonCompletedRuns}</strong></span>
                    <span>completed: <strong className="text-emerald-700">{runs.length - nonCompletedRuns}</strong></span>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {runs.map((run) => (
                      <div key={run.run_id} className="min-w-[112px] rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2">
                        <div className={`h-1.5 rounded-full ${heartbeatTone(run.status)}`} />
                        <div className="mt-2 text-xs font-semibold text-[var(--text-primary)]">
                          {new Date(run.started_at).toLocaleTimeString([], {
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </div>
                        <div className={`mt-1 text-[11px] ${heartbeatTextTone(run.status)}`}>{run.status}</div>
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <EmptyState title="No heartbeat outcomes recorded yet" description="Recent Queen run outcomes will appear here as the scheduler records them." />
              )}
            </Surface>
          </>
        )}
      </Surface>

      {showRuns ? (
        <Surface className="space-y-5">
          <div>
            <h3 className="text-lg font-semibold text-[var(--text-primary)]">Recent Queen heartbeat runs</h3>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">Select a run to open the shared detail panel.</p>
          </div>
          {runsQuery.isPending && !e2eMocks ? (
            <div className="py-8 text-sm text-[var(--text-secondary)]">Loading recent Queen runs...</div>
          ) : runs.length === 0 ? (
            <EmptyState title="No Queen runs recorded yet" description="Queen run history will appear here once the monitor completes its first heartbeat." />
          ) : (
            <DataTable
              ariaLabel="Recent Queen heartbeat runs"
              columns={runColumns}
              rows={runs}
              getRowKey={(run) => run.run_id}
              onRowClick={(run) => setSelectedRunId(run.run_id)}
              isRowActive={(run) => run.run_id === resolvedSelectedRunId}
            />
          )}
        </Surface>
      ) : null}

      {showRuns && resolvedSelectedRunId ? (
        <RunDetailPanel
          run={selectedRun}
          selectedRunId={resolvedSelectedRunId}
          onSelectRun={setSelectedRunId}
          runIds={runs.map((run) => run.run_id)}
        />
      ) : null}
    </section>
  );
}

function PlatformAiSettingsSection() {
  const e2eMocks = useE2eMocks();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<PlatformAISettings_Output | null>(null);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);

  const settingsQuery = useQuery({
    queryKey: ["admin", "ai-settings"],
    queryFn: () => adminApi.getAiSettings(),
    enabled: !e2eMocks,
  });
  const modelsQuery = useQuery({
    queryKey: ["admin", "ai-models"],
    queryFn: () => adminApi.getAiModels(),
    enabled: !e2eMocks,
  });

  const settings = e2eMocks ? e2eMocks.mockPlatformAiSettings : settingsQuery.data;
  const models = e2eMocks ? e2eMocks.mockAiModels : (modelsQuery.data ?? []);
  const form = draft ?? settings ?? null;

  const saveMutation = useMutation({
    mutationFn: (data: PlatformAISettings_Output) => adminApi.updateAiSettings(data),
    onSuccess: async (data) => {
      setDraft(data);
      setSaveNotice("Platform AI settings saved.");
      await queryClient.invalidateQueries({ queryKey: ["admin", "ai-settings"] });
    },
  });

  const profileMap = form?.profiles ?? {};
  const profileOptions = buildProfileOptions(profileMap);
  const roleOverrideOptions = buildOverrideOptions(profileMap, "Use platform default");
  const modelOptions = buildModelOptions(models);

  const updateRoleDefault = (role: keyof NonNullable<PlatformAISettings_Output["role_defaults"]>, value: string) => {
    setDraft((current) => {
      const base = current ?? form;
      if (!base) {
        return current;
      }
      return {
        ...base,
        role_defaults: {
          ...(base.role_defaults ?? {}),
          [role]: value ? { profile: value } : null,
        },
      };
    });
  };

  const updateProfile = (
    profileName: string,
    field: keyof NonNullable<PlatformAISettings_Output["profiles"]>[string],
    value: string | number | null,
  ) => {
    setDraft((current) => {
      const base = current ?? form;
      if (!base?.profiles?.[profileName]) {
        return current;
      }
      return {
        ...base,
        profiles: {
          ...base.profiles,
          [profileName]: {
            ...base.profiles[profileName],
            [field]: value,
          },
        },
      };
    });
  };

  const handleSave = () => {
    if (!form) {
      return;
    }
    setSaveNotice(null);
    saveMutation.mutate(form);
  };

  return (
    <section className="space-y-6">
      <Surface className="space-y-6">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Platform AI Settings</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Manage the shared AI profile catalog and the platform-level defaults that project workspaces inherit from.
              </p>
            </div>
          )}
          trailing={(
            <div className="flex flex-wrap items-center gap-2">
              <Chip tone="neutral">Profiles: {Object.keys(profileMap).length}</Chip>
              <Chip tone="neutral">Models approved: {models.length}</Chip>
              <Button
                variant="secondary"
                onClick={handleSave}
                disabled={!form || saveMutation.isPending}
              >
                {saveMutation.isPending ? "Saving..." : "Save AI Settings"}
              </Button>
            </div>
          )}
        />

        {!form ? (
          settingsQuery.isPending || modelsQuery.isPending ? (
            <div className="py-12 text-center text-sm text-[var(--text-secondary)]">Loading platform AI settings...</div>
          ) : (
            <EmptyState
              title="Failed to load platform AI settings"
              description={settingsQuery.error instanceof ApiError ? settingsQuery.error.message : "Check the admin AI settings API."}
              tone="danger"
            />
          )
        ) : (
          <>
            {saveNotice ? <Notice tone="success">{saveNotice}</Notice> : null}
            {saveMutation.error instanceof ApiError ? <Notice tone="danger">{saveMutation.error.message}</Notice> : null}

            <div className="grid gap-4 md:grid-cols-[1.2fr_0.8fr]">
              <Surface tone="muted" className="space-y-4">
                <h3 className="text-base font-semibold text-[var(--text-primary)]">Inheritance defaults</h3>
                <div className="grid gap-4 md:grid-cols-2">
                  <SelectField
                    label="Platform default profile"
                    options={profileOptions}
                    value={form.default_profile}
                    onChange={(event) =>
                      setDraft((current) => {
                        const base = current ?? form;
                        return base ? { ...base, default_profile: event.target.value } : current;
                      })
                    }
                    helperText="Used when no role, project, group, or agent override wins."
                  />
                  <SelectField
                    label="Keeper role default"
                    options={roleOverrideOptions}
                    value={form.role_defaults?.keeper?.profile ?? ""}
                    onChange={(event) => updateRoleDefault("keeper", event.target.value)}
                    helperText="Applied before project-level Keeper overrides."
                  />
                  <SelectField
                    label="Scout role default"
                    options={roleOverrideOptions}
                    value={form.role_defaults?.scout?.profile ?? ""}
                    onChange={(event) => updateRoleDefault("scout", event.target.value)}
                    helperText="Applied before project-level Scout overrides."
                  />
                  <SelectField
                    label="Queen role default"
                    options={roleOverrideOptions}
                    value={form.role_defaults?.queen?.profile ?? ""}
                    onChange={(event) => updateRoleDefault("queen", event.target.value)}
                    helperText="Reserved for the platform monitor agent."
                  />
                </div>
              </Surface>

              <Surface tone="muted" className="space-y-4">
                <h3 className="text-base font-semibold text-[var(--text-primary)]">Catalog status</h3>
                <div className="space-y-3">
                  {Object.entries(profileMap).map(([profileName, profile]) => (
                    <div key={profileName} className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
                      <div className="flex items-center justify-between gap-3">
                        <div>
                          <div className="text-sm font-semibold text-[var(--text-primary)]">{profileName}</div>
                          <div className="mt-1 text-xs text-[var(--text-tertiary)]">{summarizeProfile(profileName, profile)}</div>
                        </div>
                        <Chip tone={form.default_profile === profileName ? "accent" : "neutral"}>
                          {form.default_profile === profileName ? "Default" : profile.model}
                        </Chip>
                      </div>
                    </div>
                  ))}
                </div>
              </Surface>
            </div>

            <Surface tone="muted" className="space-y-4">
              <h3 className="text-base font-semibold text-[var(--text-primary)]">Profile bindings</h3>
              <p className="text-sm text-[var(--text-secondary)]">
                Each named profile maps to one approved model and its runtime envelope. PMs reference these names instead of raw model ids.
              </p>
              <div className="grid gap-4 xl:grid-cols-3">
                {Object.entries(profileMap).map(([profileName, profile]) => (
                  <div key={profileName} className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
                    <div className="mb-4 flex items-center justify-between gap-2">
                      <div className="text-sm font-semibold text-[var(--text-primary)]">{profileName}</div>
                      <Chip tone="neutral">{profile.provider ?? "auto"}</Chip>
                    </div>
                    <div className="space-y-3">
                      <SelectField
                        label="Backing model"
                        options={modelOptions}
                        value={profile.model}
                        onChange={(event) => updateProfile(profileName, "model", event.target.value)}
                      />
                      <div className="grid gap-3 sm:grid-cols-2">
                        <TextField
                          label="Max tokens"
                          type="number"
                          min={1}
                          value={String(profile.max_tokens)}
                          onChange={(event) => updateProfile(profileName, "max_tokens", Number(event.target.value))}
                        />
                        <TextField
                          label="Temperature"
                          type="number"
                          min={0}
                          max={2}
                          step="0.1"
                          value={String(profile.temperature)}
                          onChange={(event) => updateProfile(profileName, "temperature", Number(event.target.value))}
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </Surface>
          </>
        )}
      </Surface>
    </section>
  );
}

function UsersSection() {
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [formData, setFormData] = useState<AddUserRequest & { activation_mode: ActivationMode }>({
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
  const visibleActivationNotice = activationNotice ?? (
    e2eMocks
      ? (() => {
          const pendingUser = users.find((user) => user.status === "pending_activation");
          if (!pendingUser) {
            return null;
          }
          return {
            user: pendingUser,
            activation_url: "http://127.0.0.1:3000/activate?token=mock-admin-activation",
            context: "reissued" as const,
          };
        })()
      : null
  );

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
    onError: (result) => {
      setActivationNotice(null);
      setCopiedActivationUsername(null);
      setActivationCopyError(false);
      setFormError(result instanceof ApiError ? result.message : "Failed to add user");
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
    onError: (result) => {
      setFormError(result instanceof ApiError ? result.message : "Failed to reissue activation");
    },
  });

  const userColumns: DataTableColumn<AuthorizedUser>[] = [
    {
      key: "username",
      header: "Username",
      width: "w-[16%] min-w-[8rem]",
      renderCell: (user) => <DataCellText primary={user.username} primaryMono />,
    },
    {
      key: "role",
      header: "Role",
      width: "w-[12%] min-w-[7rem]",
      renderCell: (user) => <RoleBadge role={user.role} />,
    },
    {
      key: "status",
      header: "Status",
      width: "w-[16%] min-w-[8rem]",
      renderCell: (user) => <UserStatusBadge status={user.status ?? "active"} />,
    },
    {
      key: "activation",
      header: "Activation",
      width: "w-[18%] min-w-[11rem]",
      renderCell: (user) => user.status === "pending_activation" && user.activation_expires_at
        ? <DataCellText primary="Expires" secondary={formatTimestamp(user.activation_expires_at)} secondaryMono />
        : <DataCellText primary="--" />,
    },
    {
      key: "identity",
      header: "Feishu / Invited by",
      width: "w-[18%] min-w-[12rem]",
      renderCell: (user) => (
        <DataCellText
          primary={user.feishu_user_id ?? "--"}
          secondary={user.invited_by ?? "--"}
          primaryMono
          secondaryMono
          primaryTruncate
          secondaryTruncate
        />
      ),
    },
    {
      key: "added",
      header: "Added",
      width: "w-[10%] min-w-[7rem]",
      renderCell: (user) => <DataCellText primary={formatDateOnly(user.created_at)} />,
    },
    {
      key: "actions",
      header: "Actions",
      width: "w-[10%] min-w-[14rem]",
      renderCell: (user) => (
        <div className="flex flex-wrap items-center justify-end gap-2">
          <Button variant="ghost" size="sm" onClick={() => setBindingTarget(user)}>
            {user.feishu_user_id ? "Edit Feishu ID" : "Bind Feishu ID"}
          </Button>
          {user.status === "pending_activation" ? <FeishuBindingTooltip /> : null}
          <Button variant="ghost" size="sm" onClick={() => setResetTarget(user)}>
            Reset Password
          </Button>
          {user.status === "pending_activation" ? (
            <Button
              variant="ghost"
              size="sm"
              disabled={reissueActivation.isPending}
              onClick={() => reissueActivation.mutate(user.username)}
            >
              {reissueActivation.isPending ? "Reissuing..." : "Reissue Activation"}
            </Button>
          ) : null}
        </div>
      ),
    },
  ];

  const copyActivationLink = async () => {
    if (!visibleActivationNotice?.activation_url) {
      return;
    }

    try {
      await navigator.clipboard.writeText(visibleActivationNotice.activation_url);
      setCopiedActivationUsername(visibleActivationNotice.user.username);
      setActivationCopyError(false);
    } catch {
      setCopiedActivationUsername(null);
      setActivationCopyError(true);
    }
  };

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!formData.username.trim()) {
      return;
    }
    if (formData.activation_mode === "active" && !formData.password?.trim()) {
      return;
    }

    addUser.mutate({
      ...formData,
      username: formData.username.trim(),
      password: formData.password?.trim() || undefined,
      role: "pm",
    });
  };

  return (
    <section className="space-y-6">
      <Surface className="space-y-5">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Authorized Users</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                New PM users should usually start as pending activation so they finish account setup in the Dashboard with the same flow used after GatewayBot invite admission.
              </p>
            </div>
          )}
          trailing={users.length > 0 ? <Chip tone="neutral">{users.length} user{users.length === 1 ? "" : "s"}</Chip> : undefined}
        />

        <Surface tone="tint" className="space-y-5">
          <div>
            <h3 className="text-base font-semibold text-[var(--text-primary)]">Create authorized user</h3>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Keep first-time setup aligned with Dashboard activation unless you intentionally need an immediate password.
            </p>
          </div>

          <Tabs
            value={formData.activation_mode}
            options={ACTIVATION_MODE_TABS}
            onChange={(value) => setFormData((current) => ({ ...current, activation_mode: value, password: value === "active" ? current.password : "" }))}
            ariaLabel="User activation mode"
          />

          <form onSubmit={handleSubmit} className="grid gap-4 lg:grid-cols-[1fr_1fr_auto]">
            <TextField
              label="Username"
              value={formData.username}
              onChange={(event) => setFormData((current) => ({ ...current, username: event.target.value }))}
              placeholder="viewer"
              autoComplete="off"
              required
            />
            {formData.activation_mode === "active" ? (
              <TextField
                label="Temporary password"
                type="password"
                value={formData.password ?? ""}
                onChange={(event) => setFormData((current) => ({ ...current, password: event.target.value }))}
                placeholder="At least 8 characters"
                required
              />
            ) : (
              <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3 text-sm text-[var(--text-secondary)]">
                <p className="font-medium text-[var(--text-primary)]">Recommended flow</p>
                <p className="mt-2">
                  Pending activation keeps first-time setup consistent with the GatewayBot invite flow and sends the user through the Dashboard activation page.
                </p>
              </div>
            )}
            <div className="flex items-end">
              <Button type="submit" disabled={addUser.isPending} className="w-full lg:w-auto">
                {addUser.isPending ? "Adding..." : "Add User"}
              </Button>
            </div>
          </form>
        </Surface>

        {formError ? <Notice tone="danger">{formError}</Notice> : null}

        {visibleActivationNotice ? (
          <Surface tone="tint" className="space-y-4">
            <div>
              <p className="text-sm font-medium text-[var(--text-primary)]">
                User `{visibleActivationNotice.user.username}` {visibleActivationNotice.context === "created" ? "created" : "updated"} as {visibleActivationNotice.user.status === "pending_activation" ? "pending activation" : "active"}.
              </p>
              {visibleActivationNotice.activation_url ? (
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  Share this activation link with the user so they can finish setup in the Dashboard.
                </p>
              ) : (
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  This account can sign in immediately with the password you set.
                </p>
              )}
            </div>

            {visibleActivationNotice.activation_url ? (
              <>
                <div className="flex flex-wrap items-center gap-3">
                  <Button type="button" variant="secondary" onClick={() => void copyActivationLink()}>
                    {copiedActivationUsername === visibleActivationNotice.user.username ? "Copied" : "Copy Link"}
                  </Button>
                  <span className="text-xs text-[var(--text-secondary)]">
                    Send this link to the user so they can complete account setup.
                  </span>
                </div>
                <p className="break-all rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3 font-mono text-xs text-[var(--text-primary)]">
                  {visibleActivationNotice.activation_url}
                </p>
                {activationCopyError ? <Notice tone="danger">Failed to copy. Please copy the activation link manually.</Notice> : null}
              </>
            ) : null}
          </Surface>
        ) : null}

        <Surface className="space-y-5">
          <p className="text-sm text-[var(--text-secondary)]">
            Pending users can receive a fresh activation link from the Admin page if the original one expires or gets lost.
          </p>

          {isPending ? (
            <div className="py-8 text-sm text-[var(--text-secondary)]">Loading users...</div>
          ) : error ? (
            <EmptyState title="Failed to load users" description="Admin access is required to review authorized users." tone="danger" />
          ) : users.length === 0 ? (
            <EmptyState title="No authorized users" description="Create the first PM or admin account from the normalized management controls above." />
          ) : (
            <DataTable
              ariaLabel="Authorized users"
              columns={userColumns}
              rows={users}
              getRowKey={(user) => user.username}
            />
          )}
        </Surface>
      </Surface>

      {bindingTarget ? <FeishuBindingModal user={bindingTarget} onClose={() => setBindingTarget(null)} /> : null}
      {resetTarget ? <ResetPasswordModal user={resetTarget} onClose={() => setResetTarget(null)} /> : null}
    </section>
  );
}

function InviteCodesSection() {
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [expiresHours, setExpiresHours] = useState("72");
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
    mutationFn: () => adminApi.createInviteCode({ expires_in_hours: Number(expiresHours) }),
    onSuccess: (code) => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "invite-codes"] });
      setCreatedCode(code);
      setCopiedCommandCode(null);
      setCopyErrorCode(null);
      setCreateError(null);
    },
    onError: (result) => {
      setCreatedCode(null);
      setCopiedCommandCode(null);
      setCopyErrorCode(null);
      setCreateError(result instanceof ApiError ? result.message : "Failed to create invite code");
    },
  });

  const inviteColumns = useMemo<DataTableColumn<InviteCodeInfo>[]>(() => [
    {
      key: "code",
      header: "Code",
      width: "w-[20%] min-w-[9rem]",
      renderCell: (code) => <DataCellText primary={code.code} primaryMono />,
    },
    {
      key: "status",
      header: "Status",
      width: "w-[14%] min-w-[7rem]",
      renderCell: (code) => <InviteStatusBadge status={code.status} />,
    },
    {
      key: "expires",
      header: "Expires",
      width: "w-[26%] min-w-[12rem]",
      renderCell: (code) => <DataCellText primary={formatTimestamp(code.expires_at)} />,
    },
    {
      key: "usedBy",
      header: "Used by",
      width: "w-[20%] min-w-[9rem]",
      renderCell: (code) => <DataCellText primary={code.used_by ?? "--"} primaryMono />,
    },
    {
      key: "actions",
      header: "Actions",
      width: "w-[20%] min-w-[12rem]",
      renderCell: (code) => code.status === "active" ? (
        <div className="space-y-2 text-right">
          <Button type="button" variant="secondary" size="sm" onClick={() => void copyInviteCommand(code.code, setCopiedCommandCode, setCopyErrorCode)}>
            {copiedCommandCode === code.code ? "Copied" : "Copy Command"}
          </Button>
          <div className="text-[11px] text-[var(--text-secondary)]">Share with the user to send to GatewayBot.</div>
          {copyErrorCode === code.code ? <div className="text-[11px] text-rose-700">Failed to copy. Please copy the full command manually.</div> : null}
        </div>
      ) : (
        <DataCellText primary="--" />
      ),
    },
  ], [copiedCommandCode, copyErrorCode]);

  return (
    <section>
      <Surface className="space-y-5">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Invite Codes</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Invite codes are for platform admission through GatewayBot. Generate a code, then send the full command to the user so they can paste it into a private chat with GatewayBot. They are not the same as project Keeper pairing codes.
              </p>
            </div>
          )}
          trailing={codes.length > 0 ? <Chip tone="neutral">{codes.length} code{codes.length === 1 ? "" : "s"}</Chip> : undefined}
        />

        <Surface tone="tint" className="grid gap-4 md:grid-cols-[18rem_auto] md:items-end">
          <SelectField
            label="Invite code expiry"
            value={expiresHours}
            onChange={(event) => setExpiresHours(event.target.value)}
            options={[
              { value: "24", label: "24 hours" },
              { value: "72", label: "72 hours" },
              { value: "168", label: "7 days" },
            ]}
          />
          <div className="flex justify-start md:justify-end">
            <Button type="button" onClick={() => createCode.mutate()} disabled={createCode.isPending}>
              {createCode.isPending ? "Generating..." : "Generate Code"}
            </Button>
          </div>
        </Surface>

        {createError ? <Notice tone="danger">{createError}</Notice> : null}

        {createdCode ? (
          <Surface tone="tint" className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Send This Exact Message</p>
                <div className="mt-2 rounded-[1rem] bg-[var(--text-primary)] px-4 py-3 font-mono text-lg font-semibold text-white">
                  {`invite code ${createdCode.code}`}
                </div>
                <p className="mt-3 text-sm text-[var(--text-secondary)]">
                  Send it to the user and ask them to paste it into a private chat with GatewayBot in Feishu exactly as shown.
                </p>
                <p className="mt-1 text-xs text-[var(--text-tertiary)]">
                  After GatewayBot verifies the invite code, the user receives an activation link to finish Dashboard account setup.
                </p>
                <p className="mt-1 text-xs text-[var(--text-tertiary)]">
                  Do not send this to Keeper. Invite codes are for GatewayBot platform admission, not project pairing.
                </p>
              </div>
              <Button type="button" variant="secondary" onClick={() => void copyInviteCommand(createdCode.code, setCopiedCommandCode, setCopyErrorCode)}>
                {copiedCommandCode === createdCode.code ? "Copied" : "Copy Command"}
              </Button>
            </div>
            <div className="text-sm text-[var(--text-secondary)]">
              {copiedCommandCode === createdCode.code ? "Invite command copied." : null}
              {copyErrorCode === createdCode.code ? "Failed to copy. Please copy the full command manually." : null}
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Raw One-Time Code</p>
              <p className="mt-2 font-mono text-lg font-semibold tracking-[0.18em] text-[var(--text-primary)]">{createdCode.code}</p>
              <p className="mt-2 text-sm text-[var(--text-secondary)]">Expires at {formatTimestamp(createdCode.expires_at)}</p>
            </div>
          </Surface>
        ) : null}

        {isPending ? (
          <div className="py-8 text-sm text-[var(--text-secondary)]">Loading codes...</div>
        ) : error ? (
          <EmptyState title="Failed to load invite codes" description="Invite code status could not be loaded." tone="danger" />
        ) : codes.length === 0 ? (
          <EmptyState title="No invite codes yet" description="Generate the first GatewayBot admission code from the controls above." />
        ) : (
          <DataTable ariaLabel="Invite codes" columns={inviteColumns} rows={codes} getRowKey={(code) => code.code} />
        )}
      </Surface>
    </section>
  );
}

function RoleBadge({ role }: { role: "pm" | "admin" }) {
  return <Chip tone={role === "admin" ? "accent" : "neutral"}>{role.toUpperCase()}</Chip>;
}

function QueenStatusBadge({ status }: { status: QueenMonitorStatus["current_status"] }) {
  return <StatusBadge label={status.replace("_", " ")} tone={queenStatusTone(status)} />;
}

function UserStatusBadge({ status }: { status: "pending_activation" | "active" | "disabled" }) {
  return <StatusBadge label={USER_STATUS_LABELS[status]} tone={USER_STATUS_TONES[status]} />;
}

function InviteStatusBadge({ status }: { status: "active" | "used" | "expired" }) {
  return <StatusBadge label={status} tone={INVITE_STATUS_TONES[status]} />;
}

function FeishuBindingTooltip() {
  return (
    <Tooltip content="Use Feishu binding only as an admin override. Normal onboarding should go through Dashboard activation and existing-account binding first.">
      <button
        type="button"
        aria-label="Feishu binding guidance"
        className="inline-flex h-9 w-9 items-center justify-center rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] text-sm font-semibold text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
      >
        i
      </button>
    </Tooltip>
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
    mutationFn: async () => {
      return adminApi.updateFeishuBinding(user.username, {
        feishu_user_id: feishuUserId.trim() || null,
      });
    },
    onSuccess: async () => {
      setSuccess(true);
      setError("");
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
    },
    onError: (result) => {
      setError(result instanceof ApiError ? result.message : "Failed to update Feishu binding");
    },
  });

  return (
    <Modal
      open
      title="Bind Feishu User"
      description={`Update the Feishu user ID for ${user.username}.`}
      onClose={onClose}
      footer={(
        <>
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="button" onClick={() => updateBinding.mutate()} disabled={updateBinding.isPending}>
            {updateBinding.isPending ? "Saving..." : "Save Binding"}
          </Button>
        </>
      )}
    >
      <div className="space-y-4">
        <Notice tone="warning">Use this only as an admin override when the normal activation flow cannot complete the binding.</Notice>
        {success ? <Notice tone="success">Feishu binding updated.</Notice> : null}
        {error ? <Notice tone="danger">{error}</Notice> : null}
        <TextField
          label="Feishu user id"
          value={feishuUserId}
          onChange={(event) => setFeishuUserId(event.target.value)}
          placeholder="ou_xxxxxxxxxxxxx"
          autoFocus
          mono
        />
        <p className="text-xs text-[var(--text-secondary)]">
          Leave empty to clear the binding. Manual binding changes the external Feishu identity linked to this platform account, but it does not replace the normal activation flow.
        </p>
      </div>
    </Modal>
  );
}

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
    mutationFn: async () => {
      return adminApi.resetPassword(user.username, { new_password: newPassword });
    },
    onSuccess: () => setSuccess(true),
    onError: (result) => {
      setError(result instanceof ApiError ? result.message : "Failed to reset password");
    },
  });

  const handleSubmit = () => {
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
  };

  return (
    <Modal
      open
      title="Reset Password"
      description={`Set a new password for ${user.username}.`}
      onClose={onClose}
      footer={success ? <Button type="button" variant="secondary" onClick={onClose}>Close</Button> : (
        <>
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="button" onClick={handleSubmit} disabled={reset.isPending}>
            {reset.isPending ? "Resetting..." : "Reset Password"}
          </Button>
        </>
      )}
    >
      <div className="space-y-4">
        {success ? (
          <Notice tone="success">Password reset successfully. Share the new password with the user through your secure channel.</Notice>
        ) : (
          <>
            {error ? <Notice tone="danger">{error}</Notice> : null}
            <TextField
              label="New password"
              type="password"
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
              placeholder="New password (min 8 chars)"
              autoFocus
            />
            <TextField
              label="Confirm new password"
              type="password"
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
              placeholder="Confirm new password"
            />
          </>
        )}
      </div>
    </Modal>
  );
}

function AdminStatCard({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: "success" | "warning" | "danger" | "info" | "neutral";
}) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
      <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</div>
      <div className="mt-2 flex items-center gap-2">
        <span className={`h-2 w-2 rounded-full ${STAT_DOT_TONES[tone]}`} />
        <span className="text-sm font-semibold text-[var(--text-primary)]">{value}</span>
      </div>
    </div>
  );
}

function buildModelOptions(models: AIModelCatalogEntry[]) {
  return models.map((model) => ({
    value: model.model_id,
    label: `${model.model_id} - ${model.provider}`,
  }));
}

function Notice({
  children,
  tone,
}: {
  children: string;
  tone: "success" | "warning" | "danger";
}) {
  const classes = {
    success: "border-emerald-200 bg-emerald-50 text-emerald-900",
    warning: "border-amber-200 bg-amber-50 text-amber-900",
    danger: "border-rose-200 bg-rose-50 text-rose-800",
  };

  return <div className={`rounded-[1rem] border px-4 py-3 text-sm ${classes[tone]}`}>{children}</div>;
}

const USER_STATUS_LABELS = {
  pending_activation: "Pending activation",
  active: "Active",
  disabled: "Disabled",
} as const;

const USER_STATUS_TONES = {
  pending_activation: "warning",
  active: "success",
  disabled: "neutral",
} as const;

const INVITE_STATUS_TONES = {
  active: "success",
  used: "neutral",
  expired: "danger",
} as const;

const STAT_DOT_TONES = {
  success: "bg-emerald-500",
  warning: "bg-amber-500",
  danger: "bg-rose-500",
  info: "bg-sky-500",
  neutral: "bg-slate-400",
} as const;

function queenStatusTone(status: QueenMonitorStatus["current_status"]) {
  const tones: Record<QueenMonitorStatus["current_status"], "success" | "info" | "warning" | "danger" | "neutral"> = {
    healthy: "success",
    running: "info",
    delayed: "warning",
    failed: "danger",
    never_run: "neutral",
  };
  return tones[status];
}

function runStatusTone(status: AgentRunListItem["status"]) {
  const tones: Record<AgentRunListItem["status"], "success" | "warning" | "danger"> = {
    completed: "success",
    running: "warning",
    failed: "danger",
  };
  return tones[status];
}

function formatTimestamp(value: string | null | undefined): string {
  if (!value) {
    return "--";
  }
  return new Date(value).toLocaleString();
}

function formatDateOnly(value: string): string {
  return new Date(value).toLocaleDateString();
}

function formatDuration(durationMs: number | null | undefined): string {
  if (durationMs == null) {
    return "--";
  }
  if (durationMs < 1000) {
    return `${durationMs} ms`;
  }
  return `${(durationMs / 1000).toFixed(1)} s`;
}

function formatRelativeMinutes(targetAt: string | null | undefined): string {
  if (!targetAt) {
    return "--";
  }
  const deltaMs = new Date(targetAt).getTime() - Date.now();
  const deltaMinutes = Math.round(Math.abs(deltaMs) / 60000);
  if (deltaMinutes === 0) {
    return "now";
  }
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

function heartbeatTone(status: AgentRunListItem["status"] | "missing"): string {
  if (status === "completed") {
    return "bg-emerald-400";
  }
  if (status === "failed") {
    return "bg-rose-400";
  }
  if (status === "missing") {
    return "bg-slate-200";
  }
  return "bg-amber-400";
}

function heartbeatTextTone(status: AgentRunListItem["status"]): string {
  if (status === "completed") {
    return "text-emerald-700";
  }
  if (status === "failed") {
    return "text-rose-700";
  }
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

async function copyInviteCommand(
  code: string,
  setCopiedCommandCode: (code: string | null) => void,
  setCopyErrorCode: (code: string | null) => void,
) {
  try {
    await navigator.clipboard.writeText(`invite code ${code}`);
    setCopiedCommandCode(code);
    setCopyErrorCode(null);
  } catch {
    setCopiedCommandCode(null);
    setCopyErrorCode(code);
  }
}
