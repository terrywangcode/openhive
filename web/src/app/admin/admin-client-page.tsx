"use client";

import { type ReactNode, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RunDetailPanel } from "@/components/run-detail";
import { ActionLink } from "@/components/ui/action-link";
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
import { IconButton } from "@/components/ui/icon-button";
import { buildOverrideOptions, buildProfileOptions, summarizeProfile } from "@/lib/ai-settings";
import { adminApi, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useE2eMocks } from "@/lib/e2e-mocks";
import type {
  AIModelCatalogEntry,
  AIProviderCatalogUpdateRequest,
  AIProviderEntry,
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
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [isRefreshing, setIsRefreshing] = useState(false);
  const usersQuery = useQuery({
    queryKey: ["admin", "users"],
    queryFn: () => adminApi.listUsers(),
    enabled: !e2eMocks,
  });
  const inviteCodesQuery = useQuery({
    queryKey: ["admin", "invite-codes"],
    queryFn: () => adminApi.listInviteCodes(),
    enabled: !e2eMocks,
  });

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

  const handleRefresh = async () => {
    setIsRefreshing(true);
    try {
      await queryClient.invalidateQueries({ queryKey: ["admin"] });
    } finally {
      setIsRefreshing(false);
    }
  };

  const overviewUsers = e2eMocks ? e2eMocks.mockAdminUsers : (usersQuery.data ?? []);
  const overviewInviteCodes = e2eMocks ? e2eMocks.mockInviteCodes : (inviteCodesQuery.data ?? []);
  const pendingActivationCount = overviewUsers.filter((account) => account.status === "pending_activation").length;
  const activeInviteCodeCount = overviewInviteCodes.filter((code) => code.status === "active").length;

  return (
    <div data-testid="admin-page-container" className="space-y-6">
      <PageHeader
        kicker="Admin"
        title="Admin"
        subtitle="Queen monitoring, platform AI governance, user activation, and GatewayBot admission stay together in one admin surface."
        actions={(
          <>
            <ActionLink href="/audit?scope=platform" variant="subtle" className="px-3">
              Platform audit
            </ActionLink>
            <Button size="sm" onClick={() => void handleRefresh()} disabled={isRefreshing}>
              {isRefreshing ? "Refreshing..." : "Refresh"}
            </Button>
          </>
        )}
      />

      <Surface tone="tint" className="space-y-5">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            Admin overview
          </p>
          <h2 className="mt-1 text-base font-semibold text-[var(--text-primary)]">Platform controls</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Queen monitoring, admission controls, and user activation stay together in one compact admin surface.
          </p>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          <AdminStatCard
            label="Authorized users"
            value={`${overviewUsers.length} account(s)`}
            tone="neutral"
          />
          <AdminStatCard
            label="Pending activation"
            value={`${pendingActivationCount} user(s)`}
            tone={pendingActivationCount > 0 ? "warning" : "success"}
          />
          <AdminStatCard
            label="Active invite codes"
            value={`${activeInviteCodeCount} code(s)`}
            tone={activeInviteCodeCount > 0 ? "info" : "neutral"}
          />
        </div>
      </Surface>

      <QueenMonitorSection />
      <InviteCodesSection />
      <UsersSection />
      <PlatformAiSettingsSection />
      <ProviderCatalogSection />
    </div>
  );
}

function QueenMonitorSection() {
  const searchParams = useSearchParams();
  const e2eMocks = useE2eMocks();
  const queenRunParam = searchParams.get("queenRun");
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
  const resolvedSelectedRunId = selectedRunId ?? queenRunParam;

  const runDetailQuery = useQuery({
    queryKey: ["admin", "queen", "run-detail", resolvedSelectedRunId],
    queryFn: () => adminApi.getQueenRun(resolvedSelectedRunId as string),
    enabled: !!resolvedSelectedRunId && !e2eMocks,
  });

  const selectedRun: AgentRunDetail | null = e2eMocks
    ? (resolvedSelectedRunId ? e2eMocks.mockQueenRunDetail : null)
    : (runDetailQuery.data ?? null);

  const recentWindowSize = Math.min(12, runs.length || 12);
  const failedOfLastTwelve = status?.failed_runs_last_12 ?? 0;
  const consecutiveHealthyRuns = status?.consecutive_healthy_runs ?? 0;
  const missedRunsLast24h = status?.missed_runs_last_24h ?? 0;

  const runColumns = useMemo<DataTableColumn<AgentRunListItem>[]>(() => [
    {
      key: "started",
      header: "Started",
      width: "w-[24%] min-w-[9.5rem]",
      renderCell: (run) => <DataCellText primary={formatTimestamp(run.started_at)} secondary={run.run_id} secondaryMono />,
    },
    {
      key: "status",
      header: "Status",
      width: "w-[14%] min-w-[7rem]",
      renderCell: (run) => <StatusBadge label={run.status} tone={runStatusTone(run.status)} />,
    },
    {
      key: "duration",
      header: "Duration",
      width: "w-[12%] min-w-[6rem]",
      renderCell: (run) => <DataCellText primary={formatDuration(run.duration_ms)} />,
    },
    {
      key: "usage",
      header: "Usage",
      width: "w-[18%] min-w-[8rem]",
      renderCell: (run) => <DataCellText primary={`${run.llm_calls} LLM`} secondary={`${run.tool_calls} tool`} />,
    },
    {
      key: "trace",
      header: "Trace",
      width: "w-[32%] min-w-[9rem]",
      renderCell: (run) => (
        <p className="break-all font-mono text-xs leading-5 text-[var(--text-primary)]">
          {run.trace_id ?? "--"}
        </p>
      ),
    },
  ], []);

  return (
    <section className="space-y-6">
      <Surface tone="tint" padding="compact" className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              Platform monitor
            </p>
            <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">Queen Monitor</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Admins verify Queen heartbeat health, recent runs, and linked platform audit events from this page.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {status ? <QueenStatusBadge status={status.current_status} /> : null}
            <ActionLink
              href="/audit?scope=platform&agent=queen%3A__platform__"
              variant="subtle"
              className="px-3"
            >
              Open platform audit
            </ActionLink>
          </div>
        </div>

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
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <MetricCard
                label="Last heartbeat"
                value={formatTimestamp(status.last_heartbeat_at)}
                helper="Latest observed heartbeat"
              />
              <MetricCard
                label="Next scheduled run"
                value={formatTimestamp(status.next_scheduled_run_at)}
                helper={status.current_status === "delayed" ? "Monitor is delayed" : "Scheduler is on time"}
                tone={status.current_status === "delayed" ? "warning" : "default"}
              />
              <MetricCard
                label="Latest anomaly window"
                value={`${status.anomalies_in_latest_window} event(s)`}
                helper={`${failedOfLastTwelve} of ${recentWindowSize} recent runs failed`}
                tone={status.anomalies_in_latest_window > 0 || failedOfLastTwelve > 0 ? "warning" : "default"}
              />
              <MetricCard
                label="Latest trace"
                value={status.latest_trace_id ?? "--"}
                helper={`Last duration ${formatDuration(status.last_duration_ms)}`}
                mono
              />
            </div>

            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
              <AdminStatCard
                label="Pool residency"
                value={status.loaded_in_pool ? "loaded" : "not loaded"}
                tone={status.loaded_in_pool ? "success" : "warning"}
              />
              <AdminStatCard
                label="Last success"
                value={formatRelativeMinutes(status.last_success_at)}
                tone="success"
              />
              <AdminStatCard
                label="Consecutive healthy"
                value={`${consecutiveHealthyRuns} run(s)`}
                tone={consecutiveHealthyRuns >= 3 ? "success" : "warning"}
              />
              <AdminStatCard
                label="Silent Keepers"
                value={`${status.silent_keeper_count}`}
                tone={status.silent_keeper_count > 0 ? "warning" : "success"}
              />
              <AdminStatCard
                label="Missed runs in 24h"
                value={`${missedRunsLast24h}`}
                tone={missedRunsLast24h > 0 ? "warning" : "success"}
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Chip tone="neutral">{describeQueenSla(status)}</Chip>
              <Chip tone="neutral">{runs.length} recent run{runs.length === 1 ? "" : "s"}</Chip>
            </div>

            {status.latest_error_message ? <Notice tone="danger">{status.latest_error_message}</Notice> : null}
          </>
        )}
      </Surface>

      <Surface padding="compact" className="space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              Recent heartbeat runs
            </p>
            <h3 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">Queen runs</h3>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">Select a run to open the shared detail panel.</p>
          </div>
          <Chip tone="neutral">{runs.length} recent run{runs.length === 1 ? "" : "s"}</Chip>
        </div>
        {runsQuery.isPending && !e2eMocks ? (
          <div className="py-8 text-sm text-[var(--text-secondary)]">Loading recent Queen runs...</div>
        ) : runs.length === 0 ? (
          <EmptyState title="No Queen runs recorded yet" description="Queen run history will appear here once the monitor completes its first heartbeat." />
        ) : (
          <>
            <div className="md:hidden">
              <QueenRunsMobileList
                runs={runs}
                activeRunId={resolvedSelectedRunId}
                onSelectRun={setSelectedRunId}
              />
            </div>
            <div className="hidden md:block">
              <DataTable
                ariaLabel="Recent Queen heartbeat runs"
                columns={runColumns}
                rows={runs}
                getRowKey={(run) => run.run_id}
                onRowClick={(run) => setSelectedRunId(run.run_id)}
                isRowActive={(run) => run.run_id === resolvedSelectedRunId}
                density="compact"
              />
            </div>
          </>
        )}
      </Surface>

      {resolvedSelectedRunId ? (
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
  const [isExpanded, setIsExpanded] = useState(false);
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
  const approvedModelCount = models.filter((model) => (model.enabled ?? true) && (model.provider_enabled ?? true)).length;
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
  const shouldShowDetails = isExpanded || saveNotice != null || saveMutation.error instanceof ApiError;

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
      <Surface padding="compact" className="space-y-5">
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
              <Chip tone="neutral">Models approved: {approvedModelCount}</Chip>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setIsExpanded((current) => !current)}
              >
                {shouldShowDetails ? "Hide details" : "Manage AI settings"}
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
            <div className="grid gap-3 md:grid-cols-3">
              <AdminStatCard
                label="Default profile"
                value={form.default_profile}
                tone="info"
              />
              <AdminStatCard
                label="Catalog profiles"
                value={`${Object.keys(profileMap).length}`}
                tone="neutral"
              />
              <AdminStatCard
                label="Approved models"
                value={`${approvedModelCount}`}
                tone="neutral"
              />
            </div>

            {!shouldShowDetails ? (
              <Surface tone="muted" padding="compact" className="space-y-3">
                <p className="text-sm text-[var(--text-secondary)]">
                  Platform defaults are quiet by default so the Admin page keeps the same compact operational rhythm as the prototype. Expand this section when you need to edit inherited profiles, approved models, or runtime envelopes.
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <Chip tone="accent">Default profile: {form.default_profile}</Chip>
                  {Object.entries(profileMap).slice(0, 3).map(([profileName, profile]) => (
                    <Chip key={profileName} tone="neutral">
                      {profileName}: {profile.model}
                    </Chip>
                  ))}
                </div>
              </Surface>
            ) : null}

            {shouldShowDetails ? (
              <>
            {saveNotice ? <Notice tone="success">{saveNotice}</Notice> : null}
            {saveMutation.error instanceof ApiError ? <Notice tone="danger">{saveMutation.error.message}</Notice> : null}

            <div className="grid gap-4 md:grid-cols-[1.2fr_0.8fr]">
              <Surface tone="muted" padding="compact" className="space-y-4">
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

              <Surface tone="muted" padding="compact" className="space-y-4">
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

            <Surface tone="muted" padding="compact" className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-base font-semibold text-[var(--text-primary)]">Profile bindings</h3>
                  <p className="text-sm text-[var(--text-secondary)]">
                    Each named profile maps to one approved model and its runtime envelope. PMs reference these names instead of raw model ids.
                  </p>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={handleSave}
                  disabled={!form || saveMutation.isPending}
                >
                  {saveMutation.isPending ? "Saving..." : "Save AI Settings"}
                </Button>
              </div>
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
            ) : null}
          </>
        )}
      </Surface>
    </section>
  );
}

function ProviderCatalogSection() {
  const e2eMocks = useE2eMocks();
  const queryClient = useQueryClient();
  const [isExpanded, setIsExpanded] = useState(false);
  const [draftProviders, setDraftProviders] = useState<AIProviderEntry[] | null>(null);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [secretDrafts, setSecretDrafts] = useState<Record<string, string>>({});
  const [secretNotices, setSecretNotices] = useState<Record<string, { tone: "success" | "danger"; message: string }>>({});
  const [activeSecretProviderId, setActiveSecretProviderId] = useState<string | null>(null);

  const providersQuery = useQuery({
    queryKey: ["admin", "ai-providers"],
    queryFn: () => adminApi.getAiProviders(),
    enabled: !e2eMocks,
  });
  const settingsQuery = useQuery({
    queryKey: ["admin", "ai-settings"],
    queryFn: () => adminApi.getAiSettings(),
    enabled: !e2eMocks,
  });

  const sourceProviders = e2eMocks ? e2eMocks.mockAiProviders : (providersQuery.data?.providers ?? []);
  const settings = e2eMocks ? e2eMocks.mockPlatformAiSettings : settingsQuery.data;
  const providerLoadError = providersQuery.error ?? settingsQuery.error;
  const providers = draftProviders ?? sourceProviders;
  const warningEntries = buildProviderUsageWarnings(providers, settings ?? null);
  const enabledProviderCount = providers.filter((provider) => provider.enabled ?? true).length;
  const totalModelCount = providers.reduce((count, provider) => count + (provider.models ?? []).length, 0);
  const enabledModelCount = providers.reduce(
    (count, provider) => count + (provider.models ?? []).filter((model) => model.enabled ?? true).length,
    0,
  );
  const readySecretCount = providers.filter((provider) => isSecretBindingReady(provider.secret_binding_status)).length;
  const isDirty = draftProviders !== null && !providerCatalogEquals(draftProviders, sourceProviders);
  const shouldShowDetails = isExpanded || isDirty || saveNotice != null || warningEntries.length > 0;

  const saveMutation = useMutation({
    mutationFn: (data: AIProviderCatalogUpdateRequest) => adminApi.updateAiProviders(data),
    onSuccess: async (data) => {
      setDraftProviders(data.providers ?? []);
      setSaveNotice("Provider catalog saved.");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["admin", "ai-providers"] }),
        queryClient.invalidateQueries({ queryKey: ["admin", "ai-models"] }),
      ]);
    },
  });

  const updateProvider = (
    providerId: string,
    updater: (provider: AIProviderEntry) => AIProviderEntry,
  ) => {
    setDraftProviders((current) => {
      const base = current ?? sourceProviders;
      return base.map((provider) => (provider.provider_id === providerId ? updater(provider) : provider));
    });
    setSaveNotice(null);
  };

  const syncSecretResponse = (updatedProvider: AIProviderEntry) => {
    queryClient.setQueryData(
      ["admin", "ai-providers"],
      (current: { providers?: AIProviderEntry[] } | undefined) => ({
        providers: mergeProviderSecretState(current?.providers ?? sourceProviders, updatedProvider),
      }),
    );
    setDraftProviders((current) => current ? mergeProviderSecretState(current, updatedProvider) : current);
  };

  const setSecretMutation = useMutation({
    mutationFn: ({ providerId, secret }: { providerId: string; secret: string }) => adminApi.setAiProviderSecret(providerId, { secret }),
    onMutate: ({ providerId }) => {
      setActiveSecretProviderId(providerId);
      setSecretNotices((current) => {
        const next = { ...current };
        delete next[providerId];
        return next;
      });
    },
    onSuccess: (provider) => {
      syncSecretResponse(provider);
      setSecretDrafts((current) => ({ ...current, [provider.provider_id]: "" }));
      setSecretNotices((current) => ({
        ...current,
        [provider.provider_id]: {
          tone: "success",
          message: "Gateway-managed secret stored with masked reads only.",
        },
      }));
    },
    onError: (error, variables) => {
      setSecretNotices((current) => ({
        ...current,
        [variables.providerId]: {
          tone: "danger",
          message: error instanceof ApiError ? error.message : "Failed to store the provider secret.",
        },
      }));
    },
    onSettled: () => {
      setActiveSecretProviderId(null);
    },
  });

  const clearSecretMutation = useMutation({
    mutationFn: (providerId: string) => adminApi.clearAiProviderSecret(providerId),
    onMutate: (providerId) => {
      setActiveSecretProviderId(providerId);
      setSecretNotices((current) => {
        const next = { ...current };
        delete next[providerId];
        return next;
      });
    },
    onSuccess: (provider) => {
      syncSecretResponse(provider);
      setSecretDrafts((current) => ({ ...current, [provider.provider_id]: "" }));
      setSecretNotices((current) => ({
        ...current,
        [provider.provider_id]: {
          tone: "success",
          message: "Gateway-managed secret cleared. The provider now falls back to env or runtime binding.",
        },
      }));
    },
    onError: (error, providerId) => {
      setSecretNotices((current) => ({
        ...current,
        [providerId]: {
          tone: "danger",
          message: error instanceof ApiError ? error.message : "Failed to clear the provider secret.",
        },
      }));
    },
    onSettled: () => {
      setActiveSecretProviderId(null);
    },
  });

  const handleSave = () => {
    setSaveNotice(null);
    saveMutation.mutate(buildProviderCatalogUpdateRequest(providers));
  };

  return (
    <section className="space-y-6">
      <Surface padding="compact" className="space-y-5">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Provider management</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Review provider availability, endpoint overrides, and approved-model posture next to platform profiles without exposing raw secrets.
              </p>
            </div>
          )}
          trailing={(
            <div className="flex flex-wrap items-center gap-2">
              <Chip tone="neutral">Providers online: {enabledProviderCount}/{providers.length}</Chip>
              <Chip tone="neutral">Models approved: {enabledModelCount}/{totalModelCount}</Chip>
              <Button
                variant={isDirty ? "primary" : "secondary"}
                size="sm"
                onClick={handleSave}
                disabled={!shouldShowDetails || !isDirty || saveMutation.isPending}
              >
                {saveMutation.isPending ? "Saving..." : "Save providers"}
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setIsExpanded((current) => !current)}
              >
                {shouldShowDetails ? "Hide details" : "Manage providers"}
              </Button>
            </div>
          )}
        />

        {!settings || providersQuery.isPending || settingsQuery.isPending ? (
          providersQuery.isPending || settingsQuery.isPending ? (
            <div className="py-12 text-center text-sm text-[var(--text-secondary)]">Loading provider catalog...</div>
          ) : (
            <EmptyState
              title="Failed to load provider catalog"
              description={providerLoadError instanceof ApiError ? providerLoadError.message : "Check the admin provider catalog API."}
              tone="danger"
            />
          )
        ) : (
          <>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <AdminStatCard label="Providers enabled" value={`${enabledProviderCount}/${providers.length}`} tone="info" />
              <AdminStatCard label="Approved models" value={`${enabledModelCount}/${totalModelCount}`} tone="neutral" />
              <AdminStatCard label="Ready secret bindings" value={`${readySecretCount}/${providers.length}`} tone={readySecretCount === providers.length ? "success" : "warning"} />
              <AdminStatCard label="Active profiles" value={`${Object.keys(settings.profiles ?? {}).length}`} tone="neutral" />
            </div>

            {!shouldShowDetails ? (
              <Surface tone="muted" padding="compact" className="space-y-3">
                <p className="text-sm text-[var(--text-secondary)]">
                  Keep provider controls collapsed until you need to inspect endpoint posture, approved-model availability, or secret readiness. Project workspaces still inherit profile names only.
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  {providers.slice(0, 4).map((provider) => (
                    <Chip key={provider.provider_id} tone={provider.enabled ? "accent" : "neutral"}>
                      {provider.display_name}: {(provider.models ?? []).filter((model) => model.enabled ?? true).length} approved
                    </Chip>
                  ))}
                </div>
              </Surface>
            ) : null}

            {shouldShowDetails ? (
              <>
                {saveNotice ? <Notice tone="success">{saveNotice}</Notice> : null}
                {saveMutation.error instanceof ApiError ? <Notice tone="danger">{saveMutation.error.message}</Notice> : null}
                {warningEntries.length > 0 ? (
                  <Notice tone="warning">
                    <div className="space-y-2">
                      <p className="font-medium">Active platform profiles still reference provider entries that this draft disables.</p>
                      <div className="space-y-1 text-sm">
                        {warningEntries.map((warning) => (
                          <p key={warning.providerId}>
                            {formatProviderWarning(warning)}
                          </p>
                        ))}
                      </div>
                    </div>
                  </Notice>
                ) : null}

                <div className="grid gap-4 xl:grid-cols-2">
                  {providers.map((provider) => {
                    const providerWarning = warningEntries.find((entry) => entry.providerId === provider.provider_id) ?? null;
                    const enabledModels = (provider.models ?? []).filter((model) => model.enabled ?? true).length;
                    const providerSecretNotice = secretNotices[provider.provider_id] ?? null;
                    const secretDraft = secretDrafts[provider.provider_id] ?? "";
                    const providerSupportsManagedSecret = canManageProviderSecret(provider);
                    const isSecretMutationPending = activeSecretProviderId === provider.provider_id
                      && (setSecretMutation.isPending || clearSecretMutation.isPending);

                    return (
                      <Surface
                        key={provider.provider_id}
                        tone="muted"
                        padding="compact"
                        className="space-y-4"
                        data-testid={`provider-card-${provider.provider_id}`}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <h3 className="text-base font-semibold text-[var(--text-primary)]">{provider.display_name}</h3>
                              <Chip tone="neutral">{provider.provider_id}</Chip>
                              <StatusBadge
                                label={provider.enabled ? "enabled" : "disabled"}
                                tone={provider.enabled ? "success" : "warning"}
                              />
                            </div>
                            <p className="mt-1 text-sm text-[var(--text-secondary)]">
                              {provider.adapter_type} adapter with {enabledModels}/{(provider.models ?? []).length} approved model
                              {(provider.models ?? []).length === 1 ? "" : "s"}.
                            </p>
                          </div>
                          <div className="flex flex-wrap items-center gap-2">
                            <Chip tone="neutral">{describeEndpointMode(provider)}</Chip>
                            <StatusBadge
                              label={provider.secret_binding_status.replace(/_/g, " ")}
                              tone={secretBindingTone(provider.secret_binding_status)}
                            />
                          </div>
                        </div>

                        {providerWarning ? (
                          <Notice tone="warning">{formatProviderWarning(providerWarning)}</Notice>
                        ) : null}
                        {providerSecretNotice ? (
                          <Notice tone={providerSecretNotice.tone}>{providerSecretNotice.message}</Notice>
                        ) : null}

                        <div className="grid gap-4 md:grid-cols-2">
                          <SelectField
                            label={`${provider.display_name} status`}
                            controlSize="sm"
                            value={provider.enabled ? "enabled" : "disabled"}
                            options={[
                              { value: "enabled", label: "Enabled" },
                              { value: "disabled", label: "Disabled" },
                            ]}
                            onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                              ...current,
                              enabled: event.target.value === "enabled",
                            }))}
                            helperText="Disabling a provider keeps profiles intact but blocks their backing models."
                          />
                          <TextField
                            label={`${provider.display_name} display name`}
                            controlSize="sm"
                            value={provider.display_name}
                            onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                              ...current,
                              display_name: event.target.value,
                            }))}
                            placeholder="Provider display name"
                          />
                          <TextField
                            label={`${provider.display_name} base URL override`}
                            controlSize="sm"
                            value={provider.base_url_override ?? ""}
                            onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                              ...current,
                              base_url_override: event.target.value.trim() ? event.target.value : null,
                            }))}
                            placeholder="Use provider default endpoint"
                            helperText="Leave empty to use each model's default endpoint."
                            mono
                          />
                          <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
                            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
                              Secret binding
                            </p>
                            <div className="mt-3 flex flex-wrap items-center gap-2">
                              <Chip tone="neutral">Mode: {provider.secret_binding_mode.replace(/_/g, " ")}</Chip>
                              <Chip tone="neutral">Checked: {formatTimestamp(provider.secret_last_checked_at)}</Chip>
                              <Chip tone="neutral">Rotated: {formatTimestamp(provider.secret_last_rotated_at)}</Chip>
                              <Chip tone="neutral">By: {provider.secret_last_rotated_by ?? "--"}</Chip>
                              {provider.secret_masked_value ? <Chip tone="neutral">Stored key: {provider.secret_masked_value}</Chip> : null}
                            </div>
                            <p className="mt-2 text-sm text-[var(--text-secondary)]">
                              Status-first UI keeps secret posture visible here. Secret values stay write-only and never render in the dashboard.
                            </p>
                            {providerSupportsManagedSecret ? (
                              <div className="mt-4 space-y-3">
                                <TextField
                                  label={`${provider.display_name} gateway-managed API key`}
                                  controlSize="sm"
                                  type="password"
                                  value={secretDraft}
                                  onChange={(event) => setSecretDrafts((current) => ({
                                    ...current,
                                    [provider.provider_id]: event.target.value,
                                  }))}
                                  placeholder="Paste a new API key to encrypt at rest"
                                  helperText="Saving stores the key inside the gateway with masked reads only. Clearing removes the stored key and falls back to env binding."
                                  mono
                                />
                                <div className="flex flex-wrap gap-2">
                                  <Button
                                    variant="secondary"
                                    size="sm"
                                    onClick={() => setSecretMutation.mutate({
                                      providerId: provider.provider_id,
                                      secret: secretDraft,
                                    })}
                                    disabled={!secretDraft.trim() || isSecretMutationPending}
                                  >
                                    {isSecretMutationPending && setSecretMutation.isPending ? "Saving..." : "Save secret"}
                                  </Button>
                                  <Button
                                    variant="secondary"
                                    size="sm"
                                    onClick={() => clearSecretMutation.mutate(provider.provider_id)}
                                    disabled={!provider.secret_masked_value || isSecretMutationPending}
                                  >
                                    {isSecretMutationPending && clearSecretMutation.isPending ? "Clearing..." : "Clear managed secret"}
                                  </Button>
                                </div>
                              </div>
                            ) : (
                              <p className="mt-4 text-sm text-[var(--text-secondary)]">
                                This provider runs without a gateway-managed API key. Keep the binding in runtime mode and manage endpoint reachability separately.
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="space-y-3">
                          <div className="flex flex-wrap items-center justify-between gap-3">
                            <div>
                              <h4 className="text-sm font-semibold text-[var(--text-primary)]">Approved models</h4>
                              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                                Model-level availability stays separate from profile naming so operators can retire entries without changing PM-facing profile names immediately.
                              </p>
                            </div>
                            <Chip tone="neutral">{enabledModels}/{(provider.models ?? []).length} enabled</Chip>
                          </div>

                          {(provider.models ?? []).length === 0 ? (
                            <EmptyState
                              title="No built-in models"
                              description="This provider has no built-in models in the current catalog snapshot."
                            />
                          ) : (
                            <div className="space-y-3">
                              {(provider.models ?? []).map((model) => {
                                const modelWarning = providerWarning?.disabledModels.find((entry) => entry.modelId === model.model_id) ?? null;
                                return (
                                  <div
                                    key={model.model_id}
                                    className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
                                  >
                                    <div className="flex flex-wrap items-start justify-between gap-3">
                                      <div>
                                        <div className="text-sm font-semibold text-[var(--text-primary)]">
                                          {model.display_name || model.model_id}
                                        </div>
                                        <div className="mt-1 break-all font-mono text-xs text-[var(--text-tertiary)]">
                                          {model.model_id}
                                        </div>
                                      </div>
                                      <StatusBadge
                                        label={model.enabled ? "approved" : "disabled"}
                                        tone={model.enabled ? "success" : "warning"}
                                      />
                                    </div>

                                    {modelWarning ? (
                                      <p className="mt-3 text-sm text-amber-900">
                                        Active profile{modelWarning.profiles.length === 1 ? "" : "s"} {modelWarning.profiles.join(", ")} still reference this model.
                                      </p>
                                    ) : null}

                                    <div className="mt-4 grid gap-3 md:grid-cols-[0.75fr_1.25fr]">
                                      <SelectField
                                        label={`${model.model_id} status`}
                                        controlSize="sm"
                                        value={model.enabled ? "enabled" : "disabled"}
                                        options={[
                                          { value: "enabled", label: "Enabled" },
                                          { value: "disabled", label: "Disabled" },
                                        ]}
                                        onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                                          ...current,
                                          models: (current.models ?? []).map((currentModel) => (
                                            currentModel.model_id === model.model_id
                                              ? { ...currentModel, enabled: event.target.value === "enabled" }
                                              : currentModel
                                          )),
                                        }))}
                                      />
                                      <TextField
                                        label={`${model.model_id} display name`}
                                        controlSize="sm"
                                        value={model.display_name ?? ""}
                                        onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                                          ...current,
                                          models: (current.models ?? []).map((currentModel) => (
                                            currentModel.model_id === model.model_id
                                              ? { ...currentModel, display_name: event.target.value.trim() ? event.target.value : null }
                                              : currentModel
                                          )),
                                        }))}
                                        placeholder="Use model id in selectors"
                                      />
                                    </div>

                                    <div className="mt-4 flex flex-wrap items-center gap-2">
                                      <Chip tone="neutral">Context: {formatNumericValue(model.context_window)}</Chip>
                                      <Chip tone="neutral">Max output: {formatNumericValue(model.max_output)}</Chip>
                                      <Chip tone="neutral">{provider.base_url_override ? "Uses provider override" : `Endpoint: ${model.base_url ?? "default"}`}</Chip>
                                    </div>
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      </Surface>
                    );
                  })}
                </div>
              </>
            ) : null}
          </>
        )}
      </Surface>
    </section>
  );
}

function UsersSection() {
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [showCreateUserForm, setShowCreateUserForm] = useState(false);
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
  const visibleActivationNotice = activationNotice;

  const addUser = useMutation({
    mutationFn: (data: AddUserRequest) => adminApi.addUser(data),
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      setActivationNotice({
        user: result.user,
        activation_url: result.activation_url ?? null,
        context: "created",
      });
      setShowCreateUserForm(true);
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
      setShowCreateUserForm(true);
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
      width: "w-[14%] min-w-[7rem]",
      renderCell: (user) => <DataCellText primary={user.username} primaryMono />,
    },
    {
      key: "role",
      header: "Role",
      width: "w-[10%] min-w-[6rem]",
      renderCell: (user) => <RoleBadge role={user.role} />,
    },
    {
      key: "status",
      header: "Status",
      width: "w-[14%] min-w-[7rem]",
      renderCell: (user) => <UserStatusBadge status={user.status ?? "active"} />,
    },
    {
      key: "activation",
      header: "Activation",
      width: "w-[16%] min-w-[9rem]",
      renderCell: (user) => user.status === "pending_activation" && user.activation_expires_at
        ? <DataCellText primary="Expires" secondary={formatTimestamp(user.activation_expires_at)} secondaryMono />
        : <DataCellText primary="--" />,
    },
    {
      key: "identity",
      header: "Feishu / Invited by",
      width: "w-[18%] min-w-[9rem]",
      renderCell: (user) => (
        <div className="min-w-0">
          <p className="break-all font-mono text-xs leading-5 text-[var(--text-primary)]">
            {user.feishu_user_id ?? "--"}
          </p>
          <p className="mt-1 break-all font-mono text-[11px] leading-5 text-[var(--text-secondary)]">
            {user.invited_by ?? "--"}
          </p>
        </div>
      ),
    },
    {
      key: "added",
      header: "Added",
      width: "w-[10%] min-w-[6.5rem]",
      renderCell: (user) => <DataCellText primary={formatDateOnly(user.created_at)} />,
    },
    {
      key: "actions",
      header: "Actions",
      width: "w-[18%] min-w-[10.5rem]",
      renderCell: (user) => (
        <div className="flex max-w-[11rem] flex-wrap items-center justify-end gap-2">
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
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                Authorized Users
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">Activation and Feishu binding</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                New PM users should usually start as pending activation so they finish account setup in the Dashboard with the same flow used after GatewayBot invite admission.
              </p>
            </div>
          )}
          trailing={(
            <div className="flex flex-wrap items-center gap-2">
              {users.length > 0 ? <Chip tone="neutral">{users.length} user{users.length === 1 ? "" : "s"}</Chip> : null}
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setShowCreateUserForm((current) => !current)}
              >
                {showCreateUserForm ? "Hide form" : "Add user"}
              </Button>
            </div>
          )}
        />

        {showCreateUserForm ? (
          <Surface tone="tint" padding="compact" className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-base font-semibold text-[var(--text-primary)]">Create authorized user</h3>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  Keep first-time setup aligned with Dashboard activation unless you intentionally need an immediate password.
                </p>
              </div>
              <Chip tone="neutral">PM access only</Chip>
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
              <Button type="submit" size="sm" disabled={addUser.isPending} className="w-full lg:w-auto">
                {addUser.isPending ? "Adding..." : "Add User"}
              </Button>
              </div>
            </form>
          </Surface>
        ) : null}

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
                  <Button type="button" size="sm" variant="secondary" onClick={() => void copyActivationLink()}>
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

        <Surface padding="compact" className="space-y-4">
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
            <>
              <div className="md:hidden">
                <UsersMobileList
                  users={users}
                  onBind={(user) => setBindingTarget(user)}
                  onReset={(user) => setResetTarget(user)}
                  onReissue={(username) => reissueActivation.mutate(username)}
                  reissuingUsername={reissueActivation.isPending ? reissueActivation.variables ?? null : null}
                />
              </div>
              <div className="hidden md:block">
                <DataTable
                  ariaLabel="Authorized users"
                  columns={userColumns}
                  rows={users}
                  getRowKey={(user) => user.username}
                  density="compact"
                />
              </div>
            </>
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
      width: "w-[18%] min-w-[8rem]",
      renderCell: (code) => <DataCellText primary={code.code} primaryMono />,
    },
    {
      key: "status",
      header: "Status",
      width: "w-[14%] min-w-[6.5rem]",
      renderCell: (code) => <InviteStatusBadge status={code.status} />,
    },
    {
      key: "expires",
      header: "Expires",
      width: "w-[24%] min-w-[9.5rem]",
      renderCell: (code) => <DataCellText primary={formatTimestamp(code.expires_at)} />,
    },
    {
      key: "usedBy",
      header: "Used by",
      width: "w-[18%] min-w-[7.5rem]",
      renderCell: (code) => (
        <p className="break-all font-mono text-xs leading-5 text-[var(--text-primary)]">
          {code.used_by ?? "--"}
        </p>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      width: "w-[26%] min-w-[9.5rem]",
      renderCell: (code) => code.status === "active" ? (
        <div className="max-w-[11rem] space-y-2 text-right">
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
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                Invite Codes
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">GatewayBot admission</h2>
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
            <Button type="button" size="sm" onClick={() => createCode.mutate()} disabled={createCode.isPending}>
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
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => void copyInviteCommand(createdCode.code, setCopiedCommandCode, setCopyErrorCode)}
              >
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
          <>
            <div className="md:hidden">
              <InviteCodesMobileList
                codes={codes}
                copiedCommandCode={copiedCommandCode}
                copyErrorCode={copyErrorCode}
                onCopy={(codeValue) => void copyInviteCommand(codeValue, setCopiedCommandCode, setCopyErrorCode)}
              />
            </div>
            <div className="hidden md:block">
              <DataTable ariaLabel="Invite codes" columns={inviteColumns} rows={codes} getRowKey={(code) => code.code} />
            </div>
          </>
        )}
      </Surface>
    </section>
  );
}

export function QueenRunsMobileList({
  runs,
  activeRunId,
  onSelectRun,
}: {
  runs: AgentRunListItem[];
  activeRunId: string | null;
  onSelectRun: (runId: string) => void;
}) {
  return (
    <div className="space-y-3">
      {runs.map((run) => {
        const isActive = run.run_id === activeRunId;

        return (
          <article
            key={run.run_id}
            className={`overflow-hidden rounded-[1.1rem] border ${
              isActive
                ? "border-[var(--border-strong)] bg-[var(--surface-panel-tint)]"
                : "border-[var(--border-subtle)] bg-[var(--surface-panel)]"
            }`}
          >
            <button
              type="button"
              onClick={() => onSelectRun(run.run_id)}
              className="flex w-full cursor-pointer flex-col gap-4 px-4 py-4 text-left"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                    Queen run
                  </p>
                  <p className="mt-1 text-sm font-medium text-[var(--text-primary)]">
                    {formatTimestamp(run.started_at)}
                  </p>
                </div>
                <StatusBadge label={run.status} tone={runStatusTone(run.status)} className="shrink-0" />
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                <MobileMetaCard label="Duration" value={formatDuration(run.duration_ms)} />
                <MobileMetaCard label="Usage" value={`${run.llm_calls} LLM · ${run.tool_calls} tool`} />
              </div>
              <div className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3">
                <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
                  Trace
                </p>
                <p className="mt-2 break-all font-mono text-xs leading-5 text-[var(--text-primary)]">
                  {run.trace_id ?? "--"}
                </p>
              </div>
              <div className="flex justify-end">
                <span className="inline-flex rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-1.5 text-[11px] font-medium text-[var(--text-secondary)]">
                  {isActive ? "Selected run" : "Open details"}
                </span>
              </div>
            </button>
          </article>
        );
      })}
    </div>
  );
}

export function UsersMobileList({
  users,
  onBind,
  onReset,
  onReissue,
  reissuingUsername,
}: {
  users: AuthorizedUser[];
  onBind: (user: AuthorizedUser) => void;
  onReset: (user: AuthorizedUser) => void;
  onReissue: (username: string) => void;
  reissuingUsername: string | null;
}) {
  return (
    <div className="space-y-3">
      {users.map((user) => (
        <article
          key={user.username}
          className="overflow-hidden rounded-[1.1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                Authorized user
              </p>
              <h3 className="mt-1 break-all font-mono text-sm font-semibold text-[var(--text-primary)]">
                {user.username}
              </h3>
            </div>
            <RoleBadge role={user.role} />
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <UserStatusBadge status={user.status ?? "active"} />
            <Chip tone="neutral">Added {formatDateOnly(user.created_at)}</Chip>
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            <MobileMetaCard label="Feishu" value={user.feishu_user_id ?? "--"} mono />
            <MobileMetaCard label="Invited by" value={user.invited_by ?? "--"} mono />
            {user.status === "pending_activation" && user.activation_expires_at ? (
              <MobileMetaCard
                label="Activation"
                value={`Expires ${formatTimestamp(user.activation_expires_at)}`}
                className="sm:col-span-2"
              />
            ) : null}
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            <Button variant="secondary" size="sm" className="w-full justify-center" onClick={() => onBind(user)}>
              {user.feishu_user_id ? "Edit Feishu ID" : "Bind Feishu ID"}
            </Button>
            <Button variant="secondary" size="sm" className="w-full justify-center" onClick={() => onReset(user)}>
              Reset Password
            </Button>
            {user.status === "pending_activation" ? (
              <Button
                variant="secondary"
                size="sm"
                className="w-full justify-center sm:col-span-2"
                onClick={() => onReissue(user.username)}
              >
                {reissuingUsername === user.username ? "Reissuing..." : "Reissue Activation"}
              </Button>
            ) : null}
          </div>
        </article>
      ))}
    </div>
  );
}

export function InviteCodesMobileList({
  codes,
  copiedCommandCode,
  copyErrorCode,
  onCopy,
}: {
  codes: InviteCodeInfo[];
  copiedCommandCode: string | null;
  copyErrorCode: string | null;
  onCopy: (code: string) => void;
}) {
  return (
    <div className="space-y-3">
      {codes.map((code) => (
        <article
          key={code.code}
          className="overflow-hidden rounded-[1.1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                Invite code
              </p>
              <p className="mt-1 break-all font-mono text-sm font-semibold text-[var(--text-primary)]">
                {code.code}
              </p>
            </div>
            <InviteStatusBadge status={code.status} />
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            <MobileMetaCard label="Expires" value={formatTimestamp(code.expires_at)} />
            <MobileMetaCard label="Used by" value={code.used_by ?? "--"} mono />
          </div>
          {code.status === "active" ? (
            <div className="mt-4 space-y-2">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                className="w-full justify-center"
                onClick={() => onCopy(code.code)}
              >
                {copiedCommandCode === code.code ? "Copied" : "Copy Command"}
              </Button>
              <p className="text-[11px] text-[var(--text-secondary)]">Share with the user to send to GatewayBot.</p>
              {copyErrorCode === code.code ? (
                <p className="text-[11px] text-rose-700">Failed to copy. Please copy the full command manually.</p>
              ) : null}
            </div>
          ) : null}
        </article>
      ))}
    </div>
  );
}

function MobileMetaCard({
  label,
  value,
  mono = false,
  className,
}: {
  label: string;
  value: string;
  mono?: boolean;
  className?: string;
}) {
  return (
    <div className={`rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3 ${className ?? ""}`}>
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">{label}</p>
      <p
        className={`mt-2 text-sm leading-5 text-[var(--text-primary)] ${
          mono ? "break-all font-mono text-xs" : "[overflow-wrap:anywhere]"
        }`}
      >
        {value}
      </p>
    </div>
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
      <IconButton aria-label="Feishu binding guidance" icon={<span className="text-[13px] font-semibold">i</span>} />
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
  return models.map((model) => {
    const label = model.display_name ? `${model.display_name} - ${model.provider}` : `${model.model_id} - ${model.provider}`;
    const availability = (model.enabled ?? true) && (model.provider_enabled ?? true) ? "" : " (disabled)";
    return {
      value: model.model_id,
      label: `${label}${availability}`,
    };
  });
}

function Notice({
  children,
  tone,
}: {
  children: ReactNode;
  tone: "success" | "warning" | "danger";
}) {
  const classes = {
    success: "border-emerald-200 bg-emerald-50 text-emerald-900",
    warning: "border-amber-200 bg-amber-50 text-amber-900",
    danger: "border-rose-200 bg-rose-50 text-rose-800",
  };

  return <div className={`rounded-[1rem] border px-4 py-3 text-sm ${classes[tone]}`}>{children}</div>;
}

type ProviderModelUsageWarning = {
  modelId: string;
  modelDisplayName: string;
  profiles: string[];
};

type ProviderUsageWarning = {
  providerId: string;
  providerDisplayName: string;
  disabledProviderProfiles: string[];
  disabledModels: ProviderModelUsageWarning[];
};

export function buildProviderCatalogUpdateRequest(providers: AIProviderEntry[]): AIProviderCatalogUpdateRequest {
  return {
    providers: providers.map((provider) => ({
      provider_id: provider.provider_id,
      enabled: provider.enabled ?? true,
      display_name: provider.display_name,
      base_url_override: provider.base_url_override ?? null,
      models: (provider.models ?? []).map((model) => ({
        model_id: model.model_id,
        enabled: model.enabled ?? true,
        display_name: model.display_name ?? null,
      })),
    })),
  };
}

export function buildProviderUsageWarnings(
  providers: AIProviderEntry[],
  settings: PlatformAISettings_Output | null,
): ProviderUsageWarning[] {
  if (!settings) {
    return [];
  }

  const providerByModelId = new Map<string, string>();
  for (const provider of providers) {
    for (const model of provider.models ?? []) {
      providerByModelId.set(model.model_id, provider.provider_id);
    }
  }

  return providers
    .map((provider) => {
      const disabledProviderProfiles: string[] = [];
      const disabledModels = new Map<string, ProviderModelUsageWarning>();
      const profileEntries = Object.entries(settings.profiles ?? {});

      for (const [profileName, profile] of profileEntries) {
        const boundProviderId = profile.provider ?? providerByModelId.get(profile.model);
        if (boundProviderId !== provider.provider_id) {
          continue;
        }

        if (!(provider.enabled ?? true)) {
          disabledProviderProfiles.push(profileName);
        }

        const boundModel = (provider.models ?? []).find((model) => model.model_id === profile.model);
        if (boundModel && !(boundModel.enabled ?? true)) {
          const entry = disabledModels.get(boundModel.model_id) ?? {
            modelId: boundModel.model_id,
            modelDisplayName: boundModel.display_name ?? boundModel.model_id,
            profiles: [],
          };
          entry.profiles.push(profileName);
          disabledModels.set(boundModel.model_id, entry);
        }
      }

      return {
        providerId: provider.provider_id,
        providerDisplayName: provider.display_name,
        disabledProviderProfiles,
        disabledModels: Array.from(disabledModels.values()).sort((left, right) => left.modelId.localeCompare(right.modelId)),
      } satisfies ProviderUsageWarning;
    })
    .filter((warning) => warning.disabledProviderProfiles.length > 0 || warning.disabledModels.length > 0);
}

function providerCatalogEquals(left: AIProviderEntry[], right: AIProviderEntry[]): boolean {
  return JSON.stringify(buildProviderCatalogUpdateRequest(left)) === JSON.stringify(buildProviderCatalogUpdateRequest(right));
}

function mergeProviderSecretState(
  providers: AIProviderEntry[],
  updatedProvider: AIProviderEntry,
): AIProviderEntry[] {
  return providers.map((provider) => (
    provider.provider_id === updatedProvider.provider_id
      ? {
        ...provider,
        secret_binding_mode: updatedProvider.secret_binding_mode,
        secret_binding_status: updatedProvider.secret_binding_status,
        secret_masked_value: updatedProvider.secret_masked_value ?? null,
        secret_last_checked_at: updatedProvider.secret_last_checked_at ?? null,
        secret_last_rotated_at: updatedProvider.secret_last_rotated_at ?? null,
        secret_last_rotated_by: updatedProvider.secret_last_rotated_by ?? null,
      }
      : provider
  ));
}

function formatProviderWarning(warning: ProviderUsageWarning): string {
  const messages: string[] = [];
  if (warning.disabledProviderProfiles.length > 0) {
    messages.push(
      `${warning.providerDisplayName} is still used by profile${warning.disabledProviderProfiles.length === 1 ? "" : "s"} ${warning.disabledProviderProfiles.join(", ")}`,
    );
  }
  for (const modelWarning of warning.disabledModels) {
    messages.push(
      `${modelWarning.modelDisplayName} is still referenced by profile${modelWarning.profiles.length === 1 ? "" : "s"} ${modelWarning.profiles.join(", ")}`,
    );
  }
  return messages.join(". ");
}

function describeEndpointMode(provider: AIProviderEntry): string {
  return provider.base_url_override ? "Custom endpoint override" : "Uses model defaults";
}

function canManageProviderSecret(provider: AIProviderEntry): boolean {
  return provider.provider_id !== "ollama";
}

function formatNumericValue(value: number | null | undefined): string {
  if (value == null) {
    return "--";
  }
  return value.toLocaleString();
}

function isSecretBindingReady(status: string): boolean {
  return status === "bound" || status === "configured" || status === "ready" || status === "healthy";
}

function secretBindingTone(status: string): "success" | "warning" | "danger" | "neutral" {
  if (status === "bound" || status === "configured" || status === "ready" || status === "healthy") {
    return "success";
  }
  if (status === "missing" || status === "failed" || status === "error") {
    return "danger";
  }
  if (status === "unknown" || status === "unchecked" || status === "pending") {
    return "warning";
  }
  return "neutral";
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
