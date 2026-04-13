"use client";

import { useState } from "react";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { TextField } from "@/components/ui/text-field";
import { buildOverrideOptions, buildProfileOptions, formatAiSourceLabel, summarizeProfile } from "@/lib/ai-settings";
import { ApiError, channelsApi, projectsApi, scoutsApi } from "@/lib/api";
import type {
  ChannelInfo,
  CreateScoutRequest,
  EffectiveAgentAISettings,
  ProjectAISettingsResponse,
  ScoutInfo,
  UpdateScoutRequest,
} from "@/types/api";

const FORM_TEXTAREA_CLASS =
  "w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3.5 py-2.5 text-sm text-[var(--text-primary)] transition outline-none hover:border-[var(--border-strong)] focus:border-[var(--border-strong)] focus:bg-[#fbfbf9] focus:shadow-[0_0_0_3px_rgba(17,23,20,0.04)]";

const DANGER_GHOST_BUTTON_CLASS =
  "text-[var(--danger-primary)] hover:border-[color:color-mix(in_srgb,var(--danger-primary)_18%,white_82%)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger-primary)]";

export default function ProjectSettingsPage() {
  const params = useParams();
  const projectId = params.id as string;

  const { data: channels, isPending: channelsPending, error: channelsError } = useQuery({
    queryKey: ["project-channels", projectId],
    queryFn: () => channelsApi.list(projectId),
  });

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    enabled: !!channels,
  });

  if (channelsPending || projectPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">Loading settings...</div>
      </div>
    );
  }

  if (channelsError || projectError || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">Failed to load project settings.</div>
      </div>
    );
  }

  const scouts = project?.scouts ?? [];

  return (
    <ProjectWorkspaceShell
      project={project}
      projectId={projectId}
      title={project.project_name}
      subtitle="Manage project channels, Keeper handoff, Scout routing, and AI settings from one place."
    >
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Project Settings</h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Keep channel setup, Keeper handoff, Scout routing, and AI policy aligned for this project.
        </p>
      </div>

      <ProjectSetupStatus
        projectId={projectId}
        channels={channels ?? []}
        scouts={scouts}
      />

      <ProjectAiSettingsSection projectId={projectId} scouts={scouts} />

      <div className="grid gap-6 xl:grid-cols-[1.05fr_0.95fr]">
        <ChannelsSection projectId={projectId} channels={channels ?? []} scouts={scouts} />
        <ScoutsSection projectId={projectId} channels={channels ?? []} scouts={scouts} />
      </div>
    </ProjectWorkspaceShell>
  );
}

function ProjectSetupStatus({
  projectId,
  channels,
  scouts,
}: {
  projectId: string;
  channels: ChannelInfo[];
  scouts: ScoutInfo[];
}) {
  const hasChannels = channels.length > 0;
  const hasKeeperChannel = channels.some((channel) => channel.is_keeper);
  const nextStepHref = hasKeeperChannel
    ? `/projects/${projectId}#keeper-pairing`
    : `/projects/${projectId}`;

  return (
    <Surface tone="tint" className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Setup progress</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Finish channel setup here, then return to the project page to complete Keeper pairing.
          </p>
        </div>
        <ActionLink
          href={nextStepHref}
          variant="accent"
          className="min-w-[11.75rem] justify-center"
        >
          {hasKeeperChannel ? "Return to Keeper Pairing" : "Return to Project Overview"}
        </ActionLink>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-3">
        <SetupStatusCard
          title="1. Project channel"
          status={hasChannels ? "complete" : "action"}
          description={
            hasChannels
              ? `${channels.length} channel${channels.length === 1 ? "" : "s"} configured for this project.`
              : "Add at least one project channel so Keeper and Scouts can receive traffic."
          }
        />
        <SetupStatusCard
          title="2. Keeper channel"
          status={hasKeeperChannel ? "complete" : "action"}
          description={
            hasKeeperChannel
              ? "A Keeper channel is ready for PM direct messages."
              : "Choose one channel as the Keeper channel before pairing a PM account."
          }
        />
        <SetupStatusCard
          title="3. Next step"
          status={hasKeeperChannel ? "ready" : "upcoming"}
          description={
            hasKeeperChannel
              ? "Go back to the project page and generate a one-time `pair ...` command for Keeper."
              : scouts.length > 0
                ? "Scouts are optional, but Keeper pairing still waits on a Keeper channel."
                : "Scouts are optional. After channel setup, return to the project page for Keeper pairing."
          }
        />
      </div>

      <p className="text-xs text-[var(--text-secondary)]">
        Scouts are optional. The next required handoff after Settings is pairing your PM account with
        this project&apos;s Keeper bot.
      </p>
    </Surface>
  );
}

function SetupStatusCard({
  title,
  description,
  status,
}: {
  title: string;
  description: string;
  status: "complete" | "action" | "ready" | "upcoming";
}) {
  const tones = {
    complete: "border-emerald-200 bg-emerald-50 text-emerald-800",
    action: "border-amber-200 bg-amber-50 text-amber-800",
    ready: "border-blue-200 bg-blue-50 text-blue-800",
    upcoming: "border-slate-200 bg-white text-slate-700",
  };
  const labels = {
    complete: "Complete",
    action: "Action needed",
    ready: "Ready",
    upcoming: "Next",
  };

  return (
    <div className={`rounded-xl border p-4 ${tones[status]}`}>
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-sm font-semibold">{title}</h3>
        <span className="rounded-full border border-current/20 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide">
          {labels[status]}
        </span>
      </div>
      <p className="mt-3 text-sm leading-6 text-current/90">{description}</p>
    </div>
  );
}

function ProjectAiSettingsSection({
  projectId,
  scouts,
}: {
  projectId: string;
  scouts: ScoutInfo[];
}) {
  const queryClient = useQueryClient();
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [draft, setDraft] = useState<ProjectAISettingsResponse["settings"] | null>(null);

  const settingsQuery = useQuery({
    queryKey: ["project-ai-settings", projectId],
    queryFn: () => projectsApi.getAiSettings(projectId),
  });

  const effectiveQueries = useQueries({
    queries: [
      {
        queryKey: ["project-ai-effective", projectId, `keeper:${projectId}`],
        queryFn: () => projectsApi.getEffectiveAgentAiSettings(projectId, `keeper:${projectId}`),
        enabled: !!settingsQuery.data,
      },
      ...scouts.map((scout) => ({
        queryKey: ["project-ai-effective", projectId, scout.agent_id],
        queryFn: () => projectsApi.getEffectiveAgentAiSettings(projectId, scout.agent_id),
        enabled: !!settingsQuery.data,
      })),
    ],
  });

  const settings = settingsQuery.data;
  const form = draft ?? settings?.settings ?? null;

  const saveMutation = useMutation({
    mutationFn: (payload: ProjectAISettingsResponse["settings"]) => projectsApi.updateAiSettings(projectId, payload),
    onSuccess: async (data) => {
      setDraft(data.settings);
      setSaveNotice("Project AI settings saved.");
      await queryClient.invalidateQueries({ queryKey: ["project-ai-settings", projectId] });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["project-ai-effective", projectId, `keeper:${projectId}`] }),
        ...scouts.map((scout) => queryClient.invalidateQueries({ queryKey: ["project-ai-effective", projectId, scout.agent_id] })),
      ]);
    },
  });

  if (!settings || !form) {
    return (
      <Surface className="space-y-3">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Project AI Settings</h2>
        <div className="text-sm text-[var(--text-secondary)]">Loading AI settings...</div>
      </Surface>
    );
  }

  const profileOptions = buildProfileOptions(settings.available_profiles ?? {});
  const roleOverrideOptions = buildOverrideOptions(settings.available_profiles ?? {}, "Inherit project default");
  const effectiveItems = effectiveQueries
    .map((query) => query.data)
    .filter((item): item is EffectiveAgentAISettings => !!item);

  const toggleAllowedProfile = (profileName: string) => {
    setDraft((current) => {
      const base = current ?? form;
      if (!base) {
        return current;
      }
      const hasProfile = base.allowed_profiles?.includes(profileName) ?? false;
      const nextAllowed = hasProfile
        ? (base.allowed_profiles ?? []).filter((name) => name !== profileName)
        : [...(base.allowed_profiles ?? []), profileName];
      const normalizedAllowed = nextAllowed.length > 0 ? nextAllowed : [base.default_profile];
      const nextDefault = normalizedAllowed.includes(base.default_profile)
        ? base.default_profile
        : normalizedAllowed[0] ?? profileName;
      return {
        ...base,
        default_profile: nextDefault,
        allowed_profiles: normalizedAllowed,
      };
    });
  };

  const updateRoleOverride = (role: "keeper" | "scout", value: string) => {
    setDraft((current) => {
      const base = current ?? form;
      if (!base) {
        return current;
      }
      return {
        ...base,
        role_overrides: {
          ...(base.role_overrides ?? {}),
          [role]: value ? { profile: value } : null,
        },
      };
    });
  };

  return (
    <Surface className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Project AI Settings</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Choose which approved AI profiles this project can use, then review the effective runtime source for Keeper and each Scout.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Chip tone="neutral">Allowed profiles: {form.allowed_profiles?.length ?? 0}</Chip>
          <Button variant="secondary" onClick={() => saveMutation.mutate(form)} disabled={saveMutation.isPending}>
            {saveMutation.isPending ? "Saving..." : "Save AI Settings"}
          </Button>
        </div>
      </div>

      {saveNotice ? (
        <div className="rounded-[1rem] border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {saveNotice}
        </div>
      ) : null}
      {saveMutation.error instanceof ApiError ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {saveMutation.error.message}
        </div>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[1fr_1fr]">
        <Surface tone="muted" className="space-y-4">
          <h3 className="text-base font-semibold text-[var(--text-primary)]">Project defaults</h3>
          <div className="grid gap-4 md:grid-cols-2">
            <SelectField
              label="Project default profile"
              options={profileOptions.filter((option) => form.allowed_profiles?.includes(option.value))}
              value={form.default_profile}
              onChange={(event) =>
                setDraft((current) => {
                  const base = current ?? form;
                  return base ? { ...base, default_profile: event.target.value } : current;
                })
              }
              helperText="Used when a role override or group override does not win."
            />
            <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
              <div className="text-sm font-semibold text-[var(--text-primary)]">Platform default</div>
              <p className="mt-1 text-xs text-[var(--text-tertiary)]">
                Platform default: <span className="font-medium text-[var(--text-primary)]">{settings.platform_default_profile}</span>
              </p>
            </div>
            <SelectField
              label="Keeper override"
              options={roleOverrideOptions.filter((option) => !option.value || form.allowed_profiles?.includes(option.value))}
              value={form.role_overrides?.keeper?.profile ?? ""}
              onChange={(event) => updateRoleOverride("keeper", event.target.value)}
              helperText="Use when Keepers need a more capable profile than Scouts."
            />
            <SelectField
              label="Scout override"
              options={roleOverrideOptions.filter((option) => !option.value || form.allowed_profiles?.includes(option.value))}
              value={form.role_overrides?.scout?.profile ?? ""}
              onChange={(event) => updateRoleOverride("scout", event.target.value)}
              helperText="Group-level Scout YAML can still override this for one chat."
            />
          </div>
        </Surface>

        <Surface tone="muted" className="space-y-4">
          <h3 className="text-base font-semibold text-[var(--text-primary)]">Allowed profiles</h3>
          <p className="text-sm text-[var(--text-secondary)]">
            Raw model IDs stay managed centrally. This project only chooses which approved profiles remain available.
          </p>
          <div className="grid gap-3">
            {Object.entries(settings.available_profiles ?? {}).map(([profileName, profile]) => {
              const checked = form.allowed_profiles?.includes(profileName) ?? false;
              return (
                <label
                  key={profileName}
                  className="flex items-start gap-3 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3"
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleAllowedProfile(profileName)}
                    className="mt-1 h-4 w-4 rounded border-[var(--border-strong)]"
                  />
                  <div className="min-w-0">
                    <div className="text-sm font-semibold text-[var(--text-primary)]">{profileName}</div>
                    <div className="mt-1 text-xs text-[var(--text-tertiary)]">{summarizeProfile(profileName, profile)}</div>
                  </div>
                </label>
              );
            })}
          </div>
        </Surface>
      </div>

      <Surface tone="muted" className="space-y-4">
        <div className="flex items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-[var(--text-primary)]">Effective runtime settings</h3>
          <Chip tone="neutral">Source chain visible</Chip>
        </div>
        <div className="grid gap-4 xl:grid-cols-2">
          {effectiveItems.map((item) => (
            <div key={item.agent_id} className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold text-[var(--text-primary)]">{item.role === "keeper" ? "Keeper" : item.agent_id}</div>
                  <div className="mt-1 text-xs text-[var(--text-tertiary)]">
                    Effective profile <span className="font-medium text-[var(--text-primary)]">{item.effective_profile}</span>
                  </div>
                </div>
                <Chip tone="accent">{formatAiSourceLabel(item.effective_source)}</Chip>
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <div className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-2">
                  <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Model</div>
                  <div className="mt-1 text-sm font-medium text-[var(--text-primary)]">{item.llm_config.model}</div>
                </div>
                <div className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-2">
                  <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Provider</div>
                  <div className="mt-1 text-sm font-medium text-[var(--text-primary)]">{item.llm_config.provider ?? "auto"}</div>
                </div>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                {item.source_chain?.map((entry) => (
                  <Chip key={`${item.agent_id}-${entry.layer}`} tone={entry.selected ? "accent" : "neutral"}>
                    {formatAiSourceLabel(entry.layer)}: {entry.profile}
                  </Chip>
                ))}
              </div>
            </div>
          ))}
        </div>
      </Surface>
    </Surface>
  );
}

// ============================================================================
// Channels Section
// ============================================================================

function ChannelsSection({
  projectId,
  channels,
  scouts,
}: {
  projectId: string;
  channels: ChannelInfo[];
  scouts: ScoutInfo[];
}) {
  const [showForm, setShowForm] = useState(channels.length === 0);
  const hasKeeper = channels.some((ch) => ch.is_keeper);

  // Build channel_id → scout names map
  const channelScouts = new Map<string, string[]>();
  for (const ch of channels) channelScouts.set(ch.channel_id, []);
  for (const s of scouts) {
    if (s.channel_id) channelScouts.get(s.channel_id)?.push(s.group_name);
  }

  return (
    <Surface className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Feishu Channels</h2>
        <span className="text-xs text-[var(--text-tertiary)]">{channels.length} configured</span>
      </div>
      <p className="text-sm text-[var(--text-secondary)]">
        Each channel stores one Feishu app credential set. Mark one as the <strong>Keeper channel</strong> for PM direct messages.
        Other channels can route Scout traffic only.
      </p>
      <p className="text-xs text-[var(--text-secondary)]">
        These project bots stay separate from the platform GatewayBot used for onboarding and invite-code admission.
      </p>

      {channels.length > 0 && !hasKeeper && (
        <div className="rounded-[1rem] border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-700">
          ⚠️ No Keeper channel configured. PM cannot message Keeper until one channel is designated.
          Click <strong>Set as Keeper</strong> on the channel you want the PM to use.
        </div>
      )}

      {channels.length > 0 && (
        <div className="divide-y rounded-[1rem] border border-[var(--border-subtle)]">
          {channels.map((ch) => (
            <ChannelRow
              key={ch.channel_id}
              projectId={projectId}
              channel={ch}
              scoutNames={channelScouts.get(ch.channel_id) ?? []}
            />
          ))}
        </div>
      )}

      {showForm ? (
        <AddChannelForm
          projectId={projectId}
          onSuccess={() => setShowForm(false)}
          onCancel={channels.length > 0 ? () => setShowForm(false) : undefined}
        />
      ) : (
        <Button type="button" variant="ghost" size="sm" onClick={() => setShowForm(true)}>
          + Add channel
        </Button>
      )}
    </Surface>
  );
}

function ChannelRow({
  projectId,
  channel,
  scoutNames,
}: {
  projectId: string;
  channel: ChannelInfo;
  scoutNames: string[];
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [newAppId, setNewAppId] = useState(channel.feishu_app_id);
  const [newSecret, setNewSecret] = useState("");
  const [newLabel, setNewLabel] = useState(channel.label ?? "");
  const [error, setError] = useState("");

  const appIdChanged = newAppId.trim() !== channel.feishu_app_id;
  const canSave = newLabel !== (channel.label ?? "") || appIdChanged || newSecret.length > 0;
  const secretRequired = appIdChanged && newSecret.length === 0;

  const update = useMutation({
    mutationFn: () =>
      channelsApi.update(projectId, channel.channel_id, {
        feishu_app_id: appIdChanged ? newAppId.trim() : undefined,
        app_secret: newSecret || undefined,
        label: newLabel || undefined,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project-channels", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      setEditing(false);
      setNewSecret("");
      setError("");
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Update failed"),
  });

  const remove = useMutation({
    mutationFn: () => channelsApi.delete(projectId, channel.channel_id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project-channels", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Delete failed"),
  });

  const setKeeper = useMutation({
    mutationFn: () => channelsApi.setKeeper(projectId, channel.channel_id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project-channels", projectId] });
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to set Keeper channel"),
  });

  if (editing) {
    return (
      <div className="space-y-3 bg-[var(--surface-panel-muted)] px-4 py-4">
        {error ? (
          <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>
        ) : null}
        <div className="grid gap-3 lg:grid-cols-3">
          <TextField
            label="App ID"
            value={newAppId}
            onChange={(event) => setNewAppId(event.target.value)}
            mono
          />
          <TextField
            label={appIdChanged ? "App Secret *" : "App Secret"}
            type="password"
            value={newSecret}
            onChange={(event) => setNewSecret(event.target.value)}
            placeholder={appIdChanged ? "Required when changing App ID" : "••••••••••••••••"}
            autoComplete="off"
            mono
            helperText={appIdChanged ? "Required when changing App ID." : "Leave blank to keep the existing secret."}
          />
          <TextField
            label="Label"
            value={newLabel}
            onChange={(event) => setNewLabel(event.target.value)}
            placeholder="e.g. Collector Bot"
          />
        </div>
        <div className="flex flex-wrap gap-2 pt-1">
          <Button
            size="sm"
            onClick={() => update.mutate()}
            disabled={!canSave || secretRequired || update.isPending}
          >
            {update.isPending ? "Saving..." : "Save"}
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => {
              setEditing(false);
              setNewAppId(channel.feishu_app_id);
              setNewSecret("");
              setNewLabel(channel.label ?? "");
              setError("");
            }}
          >
            Cancel
          </Button>
        </div>
        {secretRequired && (
          <p className="text-xs text-amber-700">App Secret is required when changing App ID.</p>
        )}
      </div>
    );
  }

  return (
    <div className="flex items-start justify-between gap-3 px-4 py-3.5">
      <div className="min-w-0">
        <div className="text-sm font-mono text-[var(--text-primary)]">{channel.feishu_app_id}</div>
        {channel.label ? <div className="text-xs text-[var(--text-tertiary)]">{channel.label}</div> : null}
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {channel.is_keeper ? (
            <span className="inline-flex min-h-7 items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700">
              ✓ Keeper channel
            </span>
          ) : (
            <Button type="button" variant="secondary" size="sm" onClick={() => setKeeper.mutate()} disabled={setKeeper.isPending}>
              {setKeeper.isPending ? "Setting..." : "Set as Keeper"}
            </Button>
          )}
          {scoutNames.map((name) => (
            <span
              key={name}
              className="inline-flex min-h-7 items-center rounded-full border border-sky-200 bg-sky-50 px-2.5 py-1 text-xs font-medium text-sky-700"
            >
              {name}
            </span>
          ))}
        </div>
        {error ? <div className="mt-1 text-xs text-[var(--danger-primary)]">{error}</div> : null}
      </div>
      <div className="mt-0.5 flex shrink-0 flex-wrap gap-2">
        <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(true)}>
          Edit
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => remove.mutate()}
          disabled={remove.isPending}
          className={DANGER_GHOST_BUTTON_CLASS}
        >
          {remove.isPending ? "Deleting..." : "Delete"}
        </Button>
      </div>
    </div>
  );
}

function AddChannelForm({
  projectId,
  onSuccess,
  onCancel,
}: {
  projectId: string;
  onSuccess: () => void;
  onCancel?: () => void;
}) {
  const queryClient = useQueryClient();
  const [appId, setAppId] = useState("");
  const [appSecret, setAppSecret] = useState("");
  const [label, setLabel] = useState("");
  const [error, setError] = useState("");
  const [testResult, setTestResult] = useState<{ valid: boolean; message: string } | null>(null);
  const [testing, setTesting] = useState(false);

  const create = useMutation({
    mutationFn: () =>
      channelsApi.create(projectId, {
        feishu_app_id: appId.trim(),
        app_secret: appSecret,
        label: label.trim() || undefined,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project-channels", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      onSuccess();
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to create channel"),
  });

  async function handleTest() {
    if (!appId.trim() || !appSecret) return;
    setTesting(true);
    setTestResult(null);
    try {
      const result = await channelsApi.test(projectId, { app_id: appId.trim(), app_secret: appSecret });
      setTestResult(result);
    } catch {
      setTestResult({ valid: false, message: "Test request failed. Please try again." });
    } finally {
      setTesting(false);
    }
  }

  const canSave = appId.trim().length > 0 && appSecret.length > 0;

  return (
    <div className="space-y-3 pt-2">
      {error ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>
      ) : null}
      {testResult && (
        <div
          className={`rounded-[1rem] border px-3 py-2 text-sm ${
            testResult.valid
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : "border-rose-200 bg-rose-50 text-rose-700"
          }`}
        >
          {testResult.valid ? "Valid: " : "Failed: "}
          {testResult.message}
        </div>
      )}
      <div className="grid gap-3 lg:grid-cols-3">
        <TextField
          label="App ID"
          value={appId}
          onChange={(event) => setAppId(event.target.value)}
          placeholder="cli_xxxxxxxxxxxxxxxx"
          mono
        />
        <TextField
          label="App Secret"
          type="password"
          value={appSecret}
          onChange={(event) => setAppSecret(event.target.value)}
          placeholder="Enter App Secret"
          autoComplete="off"
          mono
        />
        <TextField
          label="Label"
          value={label}
          onChange={(event) => setLabel(event.target.value)}
          placeholder="Default"
          helperText="Optional, for example Collector Bot."
        />
      </div>
      <div className="flex flex-wrap gap-2 pt-1">
        <Button type="button" variant="secondary" size="sm" onClick={handleTest} disabled={!canSave || testing}>
          {testing ? "Testing..." : "Test Connection"}
        </Button>
        <Button type="button" size="sm" onClick={() => create.mutate()} disabled={!canSave || create.isPending}>
          {create.isPending ? "Adding..." : "Add Channel"}
        </Button>
        {onCancel && (
          <Button type="button" variant="ghost" size="sm" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
      <div className="space-y-1 border-t border-[var(--border-subtle)] pt-3 text-xs text-[var(--text-tertiary)]">
        <p>· App Secret is encrypted before storage and never exposed via the API.</p>
        <p>· Find credentials in <strong>Feishu Open Platform</strong> → App credentials.</p>
      </div>
    </div>
  );
}

// ============================================================================
// Scouts Section
// ============================================================================

function ScoutsSection({
  projectId,
  channels,
  scouts,
}: {
  projectId: string;
  channels: ChannelInfo[];
  scouts: ScoutInfo[];
}) {
  const [showForm, setShowForm] = useState(false);
  const channelLabel = new Map(channels.map((ch) => [ch.channel_id, ch.label ?? ch.feishu_app_id]));

  return (
    <Surface className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Scouts</h2>
        <span className="text-xs text-[var(--text-tertiary)]">{scouts.length} bound</span>
      </div>
      <p className="text-sm text-[var(--text-secondary)]">
        Each Scout monitors one Feishu group. Select which channel (bot) the Scout uses.
      </p>

      {scouts.length > 0 && (
        <div className="divide-y rounded-[1rem] border border-[var(--border-subtle)]">
          {scouts.map((scout) => (
            <ScoutRow
              key={scout.agent_id}
              projectId={projectId}
              scout={scout}
              channels={channels}
              channelLabel={channelLabel}
            />
          ))}
        </div>
      )}

      {channels.length === 0 ? (
        <p className="rounded-[1rem] border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-700">
          Configure a Feishu channel above before adding Scouts.
        </p>
      ) : showForm ? (
        <AddScoutForm
          projectId={projectId}
          channels={channels}
          onSuccess={() => setShowForm(false)}
          onCancel={() => setShowForm(false)}
        />
      ) : (
        <Button type="button" variant="ghost" size="sm" onClick={() => setShowForm(true)}>
          + Add Scout
        </Button>
      )}
    </Surface>
  );
}

function ScoutRow({
  projectId,
  scout,
  channels,
  channelLabel,
}: {
  projectId: string;
  scout: ScoutInfo;
  channels: ChannelInfo[];
  channelLabel: Map<string, string>;
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [chatId, setChatId] = useState(scout.group_id);
  const [groupName, setGroupName] = useState(scout.group_name);
  const [groupType, setGroupType] = useState<"internal" | "client">(scout.group_type);
  const [roleDescription, setRoleDescription] = useState(scout.role_description ?? "");
  const [channelId, setChannelId] = useState(scout.channel_id ?? channels[0]?.channel_id ?? "");
  const [error, setError] = useState("");

  const update = useMutation({
    mutationFn: () => {
      const payload: UpdateScoutRequest = {};
      if (chatId.trim() !== scout.group_id) payload.chat_id = chatId.trim();
      if (groupName.trim() !== scout.group_name) payload.group_name = groupName.trim();
      if (groupType !== scout.group_type) payload.group_type = groupType;
      if (roleDescription.trim() && roleDescription.trim() !== (scout.role_description ?? ""))
        payload.role_description = roleDescription.trim();
      if (channelId !== scout.channel_id) payload.channel_id = channelId;
      return scoutsApi.update(projectId, scout.group_id, payload);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      setEditing(false);
      setError("");
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Update failed"),
  });

  const remove = useMutation({
    mutationFn: () => scoutsApi.delete(projectId, scout.group_id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["project", projectId] }),
    onError: (err) => setError(err instanceof ApiError ? err.message : "Delete failed"),
  });

  const channelDisplay = scout.channel_id
    ? (channelLabel.get(scout.channel_id) ?? scout.channel_id)
    : "—";

  if (editing) {
    return (
      <div className="space-y-3 bg-[var(--surface-panel-muted)] px-4 py-4">
        {error ? (
          <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>
        ) : null}
        <TextField
          label="Group Chat ID"
          value={chatId}
          onChange={(event) => setChatId(event.target.value)}
          placeholder="oc_xxxxxxxxxxxxxxxx"
          mono
        />
        {chatId.trim() !== scout.group_id ? (
          <p className="text-xs text-amber-700">
            Changing this updates the routing key. Make sure it matches the real Feishu group.
          </p>
        ) : null}
        <div className="grid gap-3 lg:grid-cols-2">
          <TextField
            label="Group Name"
            value={groupName}
            onChange={(event) => setGroupName(event.target.value)}
          />
          <SelectField
            label="Channel (Bot)"
            value={channelId}
            onChange={(event) => setChannelId(event.target.value)}
            options={channels.map((channelItem) => ({
              value: channelItem.channel_id,
              label: channelItem.label ?? channelItem.feishu_app_id,
            }))}
          />
        </div>
        <SelectField
          label="Group Type"
          value={groupType}
          onChange={(event) => setGroupType(event.target.value as "internal" | "client")}
          options={[
            { value: "internal", label: "Internal" },
            { value: "client", label: "Client" },
          ]}
        />
        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">
            Role Description
          </span>
          <textarea
            value={roleDescription}
            onChange={(event) => setRoleDescription(event.target.value)}
            rows={2}
            className={FORM_TEXTAREA_CLASS}
          />
          <span className="mt-1.5 block text-xs text-[var(--text-tertiary)]">Leave blank to keep the existing value.</span>
        </label>
        <div className="flex flex-wrap gap-2">
          <Button type="button" size="sm" onClick={() => update.mutate()} disabled={update.isPending}>
            {update.isPending ? "Saving..." : "Save"}
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => {
              setEditing(false);
              setChatId(scout.group_id);
              setGroupName(scout.group_name);
              setGroupType(scout.group_type);
              setRoleDescription(scout.role_description ?? "");
              setChannelId(scout.channel_id ?? channels[0]?.channel_id ?? "");
              setError("");
            }}
          >
            Cancel
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-3 px-4 py-3.5">
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium text-[var(--text-primary)]">{scout.group_name}</span>
          <span className="font-mono text-xs text-[var(--text-tertiary)]">{scout.group_id}</span>
        </div>
        <div className="mt-0.5 flex items-center gap-3 text-xs text-[var(--text-secondary)]">
          <span>Channel: <span className="text-[var(--text-primary)]">{channelDisplay}</span></span>
          <span className="capitalize">{scout.group_type}</span>
        </div>
      </div>
      <div className="flex shrink-0 flex-wrap gap-2">
        {error ? <span className="text-xs text-[var(--danger-primary)]">{error}</span> : null}
        <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(true)}>
          Edit
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => remove.mutate()}
          disabled={remove.isPending}
          className={DANGER_GHOST_BUTTON_CLASS}
        >
          {remove.isPending ? "Deleting..." : "Delete"}
        </Button>
      </div>
    </div>
  );
}

function AddScoutForm({
  projectId,
  channels,
  onSuccess,
  onCancel,
}: {
  projectId: string;
  channels: ChannelInfo[];
  onSuccess: () => void;
  onCancel: () => void;
}) {
  const queryClient = useQueryClient();
  const [chatId, setChatId] = useState("");
  const [groupName, setGroupName] = useState("");
  const [groupType, setGroupType] = useState<"internal" | "client">("internal");
  const [roleDescription, setRoleDescription] = useState("");
  const [channelId, setChannelId] = useState(channels[0]?.channel_id ?? "");
  const [error, setError] = useState("");

  const create = useMutation({
    mutationFn: () =>
      scoutsApi.create(projectId, {
        chat_id: chatId.trim(),
        group_name: groupName.trim(),
        group_type: groupType,
        role_description: roleDescription.trim(),
        channel_id: channelId,
      } satisfies CreateScoutRequest),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      onSuccess();
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to create Scout"),
  });

  const canSave = chatId.trim() && groupName.trim() && roleDescription.trim() && channelId;

  return (
    <div className="space-y-3 pt-2">
      <div className="rounded-[1rem] border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
        Scout security model: a Scout bot only responds inside the specific Feishu group you register here.
        Private DM to a Scout-only bot is ignored, and unregistered groups are ignored even if the bot is invited.
      </div>
      {error ? (
        <div className="rounded-[1rem] border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>
      ) : null}
      <TextField
        label="Group Chat ID *"
        value={chatId}
        onChange={(event) => setChatId(event.target.value)}
        placeholder="oc_xxxxxxxxxxxxxxxx"
        helperText="Get this from Feishu group info or bot events."
        mono
      />
      <TextField
        label="Group Name *"
        value={groupName}
        onChange={(event) => setGroupName(event.target.value)}
        placeholder="e.g. Xiaomi Auto User Feedback Group"
      />
      <div className="grid gap-3 lg:grid-cols-2">
        <SelectField
          label="Group Type"
          value={groupType}
          onChange={(event) => setGroupType(event.target.value as "internal" | "client")}
          options={[
            { value: "internal", label: "Internal (team)" },
            { value: "client", label: "Client" },
          ]}
        />
        <SelectField
          label="Channel (Bot)"
          value={channelId}
          onChange={(event) => setChannelId(event.target.value)}
          options={channels.map((channelItem) => ({
            value: channelItem.channel_id,
            label: channelItem.label ?? channelItem.feishu_app_id,
          }))}
        />
      </div>
      <label className="block">
        <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">Role Description *</span>
        <textarea
          value={roleDescription}
          onChange={(event) => setRoleDescription(event.target.value)}
          rows={3}
          placeholder="Describe what this Scout should do for the registered Feishu group."
          className={FORM_TEXTAREA_CLASS}
        />
      </label>
      <div className="flex flex-wrap gap-2 pt-1">
        <Button type="button" size="sm" onClick={() => create.mutate()} disabled={!canSave || create.isPending}>
          {create.isPending ? "Creating..." : "Create Scout"}
        </Button>
        <Button type="button" variant="secondary" size="sm" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  );
}
