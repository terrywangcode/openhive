"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { Surface } from "@/components/ui/surface";
import { ApiError, channelsApi, projectsApi, scoutsApi } from "@/lib/api";
import type { ChannelInfo, CreateScoutRequest, ScoutInfo, UpdateScoutRequest } from "@/types/api";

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
      title={project.project_name}
      subtitle="Configure Feishu channels, Keeper handoff, and Scout bindings from one shared project settings workspace."
    >
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Project Settings</h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Keep Feishu setup, Keeper handoff, and Scout bindings aligned with the shared workspace controls.
        </p>
      </div>

      <ProjectSetupStatus
        projectId={projectId}
        channels={channels ?? []}
        scouts={scouts}
      />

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
            Finish channel setup here, then return to the project page to pair with Keeper.
          </p>
        </div>
        <Link
          href={nextStepHref}
          className="inline-flex items-center rounded-[0.95rem] bg-[var(--text-primary)] px-4 py-2 text-sm font-medium text-white transition hover:opacity-90"
        >
          {hasKeeperChannel ? "Return to Keeper Pairing" : "Return to Project Overview"}
        </Link>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-3">
        <SetupStatusCard
          title="1. Feishu channel"
          status={hasChannels ? "complete" : "action"}
          description={
            hasChannels
              ? `${channels.length} channel${channels.length === 1 ? "" : "s"} configured for this project.`
              : "Add at least one Feishu App so Keeper and Scouts can receive traffic."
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
                : "Scouts are optional. After channel setup, go back to the project page to pair with Keeper."
          }
        />
      </div>

      <p className="text-xs text-[var(--text-secondary)]">
        Scouts are optional. The critical handoff after Settings is pairing your PM account with the
        project-specific Keeper bot.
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
        Each channel is a Feishu App (app_id + app_secret).
        Designate one as the <strong>Keeper channel</strong> — the PM adds that bot as a contact and sends private messages to talk to Keeper.
        Other channels are Scout-only and only handle group messages.
      </p>
      <p className="text-xs text-[var(--text-secondary)]">
        These are project-level bots. They are separate from the platform GatewayBot used for
        invite-code admission and onboarding guidance.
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
        <button
          type="button"
          onClick={() => setShowForm(true)}
          className="text-sm text-blue-600 hover:text-blue-800"
        >
          + Add channel
        </button>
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
      <div className="px-4 py-3 space-y-2">
        {error && <div className="text-xs text-red-600">{error}</div>}
        <div>
          <label className="block text-xs text-gray-500 mb-0.5">App ID</label>
          <input
            type="text"
            value={newAppId}
            onChange={(e) => setNewAppId(e.target.value)}
            className="w-full px-2 py-1 border rounded text-sm font-mono"
          />
        </div>
        <div>
          <label className="block text-xs text-gray-500 mb-0.5">
            App Secret
            {appIdChanged
              ? <span className="text-red-500 ml-1">*</span>
              : <span className="text-gray-400 ml-1">(leave blank to keep existing)</span>}
          </label>
          <input
            type="password"
            value={newSecret}
            onChange={(e) => setNewSecret(e.target.value)}
            placeholder={appIdChanged ? "Required when changing App ID" : "••••••••••••••••"}
            autoComplete="off"
            className="w-full px-2 py-1 border rounded text-sm font-mono"
          />
        </div>
        <div>
          <label className="block text-xs text-gray-500 mb-0.5">Label</label>
          <input
            type="text"
            value={newLabel}
            onChange={(e) => setNewLabel(e.target.value)}
            placeholder="e.g. Collector Bot"
            className="w-full px-2 py-1 border rounded text-sm"
          />
        </div>
        <div className="flex gap-2 pt-1">
          <button
            type="button"
            onClick={() => update.mutate()}
            disabled={!canSave || secretRequired || update.isPending}
            className="px-3 py-1 bg-blue-600 text-white text-xs rounded disabled:opacity-50"
          >
            {update.isPending ? "Saving…" : "Save"}
          </button>
          <button
            type="button"
            onClick={() => {
              setEditing(false);
              setNewAppId(channel.feishu_app_id);
              setNewSecret("");
              setNewLabel(channel.label ?? "");
              setError("");
            }}
            className="px-3 py-1 text-xs text-gray-600 border rounded"
          >
            Cancel
          </button>
        </div>
        {secretRequired && (
          <p className="text-xs text-amber-600">App Secret is required when changing App ID.</p>
        )}
      </div>
    );
  }

  return (
    <div className="px-4 py-3 flex items-start justify-between gap-3">
      <div className="min-w-0">
        <div className="text-sm font-mono text-gray-800">{channel.feishu_app_id}</div>
        {channel.label && <div className="text-xs text-gray-400">{channel.label}</div>}
        {/* Role + Scout tags */}
        <div className="flex flex-wrap gap-1 mt-1.5">
          {channel.is_keeper ? (
            <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-xs bg-green-100 text-green-700 font-medium">
              ✓ Keeper channel
            </span>
          ) : (
            <button
              type="button"
              onClick={() => setKeeper.mutate()}
              disabled={setKeeper.isPending}
              className="inline-flex items-center px-1.5 py-0.5 rounded text-xs border border-gray-300 text-gray-500 hover:border-green-400 hover:text-green-700 disabled:opacity-50 transition-colors"
            >
              {setKeeper.isPending ? "Setting…" : "Set as Keeper"}
            </button>
          )}
          {scoutNames.map((name) => (
            <span key={name} className="inline-flex items-center px-1.5 py-0.5 rounded text-xs bg-blue-50 text-blue-700">
              {name}
            </span>
          ))}
        </div>
        {error && <div className="text-xs text-red-600 mt-0.5">{error}</div>}
      </div>
      <div className="flex gap-2 shrink-0 mt-0.5">
        <button type="button" onClick={() => setEditing(true)} className="text-xs text-gray-500 hover:text-gray-800">Edit</button>
        <button
          type="button"
          onClick={() => remove.mutate()}
          disabled={remove.isPending}
          className="text-xs text-red-500 hover:text-red-700 disabled:opacity-50"
        >
          {remove.isPending ? "…" : "Delete"}
        </button>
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
      {error && <div className="px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">{error}</div>}
      {testResult && (
        <div className={`px-3 py-2 text-sm rounded border ${testResult.valid ? "bg-green-50 text-green-700 border-green-200" : "bg-red-50 text-red-700 border-red-200"}`}>
          {testResult.valid ? "✓ " : "✗ "}{testResult.message}
        </div>
      )}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">App ID</label>
        <input type="text" value={appId} onChange={(e) => setAppId(e.target.value)} placeholder="cli_xxxxxxxxxxxxxxxx"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500" />
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">App Secret</label>
        <input type="password" value={appSecret} onChange={(e) => setAppSecret(e.target.value)} placeholder="Enter App Secret" autoComplete="off"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500" />
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Label <span className="ml-1 text-xs text-gray-400 font-normal">(optional, e.g. Collector Bot)</span>
        </label>
        <input type="text" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Default"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
      </div>
      <div className="flex gap-3 pt-1">
        <button type="button" onClick={handleTest} disabled={!canSave || testing}
          className="px-4 py-2 border border-gray-300 text-sm text-gray-700 rounded-md hover:bg-gray-50 disabled:opacity-50">
          {testing ? "Testing…" : "Test Connection"}
        </button>
        <button type="button" onClick={() => create.mutate()} disabled={!canSave || create.isPending}
          className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white text-sm font-medium rounded-md">
          {create.isPending ? "Adding…" : "Add Channel"}
        </button>
        {onCancel && (
          <button type="button" onClick={onCancel} className="px-4 py-2 text-sm text-gray-500 hover:text-gray-800">Cancel</button>
        )}
      </div>
      <div className="pt-3 border-t border-gray-100 text-xs text-gray-400 space-y-1">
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
        <p className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded px-3 py-2">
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
        <button type="button" onClick={() => setShowForm(true)} className="text-sm text-blue-600 hover:text-blue-800">
          + Add Scout
        </button>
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
      <div className="px-4 py-3 space-y-2 bg-gray-50">
        {error && <div className="text-xs text-red-600">{error}</div>}
        <div>
          <label className="block text-xs text-gray-500 mb-0.5">Group Chat ID</label>
          <input type="text" value={chatId} onChange={(e) => setChatId(e.target.value)}
            placeholder="oc_xxxxxxxxxxxxxxxx"
            className="w-full px-2 py-1 border rounded text-sm font-mono" />
          {chatId.trim() !== scout.group_id && (
            <p className="text-xs text-amber-600 mt-0.5">
              Changing this updates the routing key — make sure it matches the real Feishu group.
            </p>
          )}
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="block text-xs text-gray-500 mb-0.5">Group Name</label>
            <input type="text" value={groupName} onChange={(e) => setGroupName(e.target.value)}
              className="w-full px-2 py-1 border rounded text-sm" />
          </div>
          <div>
            <label className="block text-xs text-gray-500 mb-0.5">Channel (Bot)</label>
            <select value={channelId} onChange={(e) => setChannelId(e.target.value)}
              className="w-full px-2 py-1 border rounded text-sm">
              {channels.map((ch) => (
                <option key={ch.channel_id} value={ch.channel_id}>
                  {ch.label ?? ch.feishu_app_id}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="block text-xs text-gray-500 mb-0.5">Group Type</label>
            <select value={groupType} onChange={(e) => setGroupType(e.target.value as "internal" | "client")}
              className="w-full px-2 py-1 border rounded text-sm">
              <option value="internal">Internal</option>
              <option value="client">Client</option>
            </select>
          </div>
        </div>
        <div>
          <label className="block text-xs text-gray-500 mb-0.5">
            Role Description
            <span className="ml-1 text-gray-400">(leave blank to keep existing)</span>
          </label>
          <textarea value={roleDescription} onChange={(e) => setRoleDescription(e.target.value)} rows={2}
            className="w-full px-2 py-1 border rounded text-sm" />
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={() => update.mutate()} disabled={update.isPending}
            className="px-3 py-1 bg-blue-600 text-white text-xs rounded disabled:opacity-50">
            {update.isPending ? "Saving…" : "Save"}
          </button>
          <button type="button" onClick={() => { setEditing(false); setChatId(scout.group_id); setError(""); }}
            className="px-3 py-1 text-xs text-gray-600 border rounded">
            Cancel
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="px-4 py-3 flex items-center gap-3">
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium text-gray-800">{scout.group_name}</span>
          <span className="text-xs text-gray-400 font-mono">{scout.group_id}</span>
        </div>
        <div className="flex items-center gap-3 mt-0.5 text-xs text-gray-500">
          <span>Channel: <span className="text-gray-700">{channelDisplay}</span></span>
          <span className="capitalize">{scout.group_type}</span>
        </div>
      </div>
      <div className="flex gap-2 shrink-0">
        {error && <span className="text-xs text-red-600">{error}</span>}
        <button type="button" onClick={() => setEditing(true)} className="text-xs text-gray-500 hover:text-gray-800">Edit</button>
        <button type="button" onClick={() => remove.mutate()} disabled={remove.isPending}
          className="text-xs text-red-500 hover:text-red-700 disabled:opacity-50">
          {remove.isPending ? "…" : "Delete"}
        </button>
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
      <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
        Scout security model: a Scout bot only responds inside the specific Feishu group you register here.
        Private DM to a Scout-only bot is ignored, and unregistered groups are ignored even if the bot is invited.
      </div>
      {error && <div className="px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">{error}</div>}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Group Chat ID <span className="text-red-500">*</span>
        </label>
        <input type="text" value={chatId} onChange={(e) => setChatId(e.target.value)} placeholder="oc_xxxxxxxxxxxxxxxx"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500" />
        <p className="text-xs text-gray-400 mt-1">Get this from Feishu group info or bot events.</p>
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Group Name <span className="text-red-500">*</span>
        </label>
        <input type="text" value={groupName} onChange={(e) => setGroupName(e.target.value)} placeholder="e.g. 小米汽车用户反馈群"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Group Type</label>
          <select value={groupType} onChange={(e) => setGroupType(e.target.value as "internal" | "client")}
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500">
            <option value="internal">Internal (team)</option>
            <option value="client">Client</option>
          </select>
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Channel (Bot)</label>
          <select value={channelId} onChange={(e) => setChannelId(e.target.value)}
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500">
            {channels.map((ch) => (
              <option key={ch.channel_id} value={ch.channel_id}>{ch.label ?? ch.feishu_app_id}</option>
            ))}
          </select>
        </div>
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Role Description <span className="text-red-500">*</span>
        </label>
        <textarea value={roleDescription} onChange={(e) => setRoleDescription(e.target.value)} rows={3}
          placeholder="e.g. 你是小米汽车用户群的助手，负责收集用户反馈并回答常见问题。"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
      </div>
      <div className="flex gap-3 pt-1">
        <button type="button" onClick={() => create.mutate()} disabled={!canSave || create.isPending}
          className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white text-sm font-medium rounded-md">
          {create.isPending ? "Creating…" : "Create Scout"}
        </button>
        <button type="button" onClick={onCancel}
          className="px-4 py-2 text-sm text-gray-500 hover:text-gray-800 border border-gray-300 rounded-md">
          Cancel
        </button>
      </div>
    </div>
  );
}
