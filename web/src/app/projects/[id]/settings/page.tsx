"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ApiError, channelsApi, scoutsApi } from "@/lib/api";
import type { ChannelInfo, CreateScoutRequest } from "@/types/api";

export default function ProjectSettingsPage() {
  const params = useParams();
  const projectId = params.id as string;

  const { data: channels, isPending } = useQuery({
    queryKey: ["project-channels", projectId],
    queryFn: () => channelsApi.list(projectId),
  });

  if (isPending) {
    return (
      <div className="max-w-2xl mx-auto px-4 sm:px-6 py-8">
        <div className="text-gray-500 text-sm">Loading…</div>
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      {/* Breadcrumb */}
      <div>
        <Link href={`/projects/${projectId}`} className="text-sm text-gray-500 hover:text-gray-700">
          ← Back to Project
        </Link>
        <h1 className="text-2xl font-bold text-gray-900 mt-2">Project Settings</h1>
      </div>

      <ChannelsSection projectId={projectId} channels={channels ?? []} />
      <ScoutsSection projectId={projectId} channels={channels ?? []} />
    </div>
  );
}

// ============================================================================
// Channels Section
// ============================================================================

function ChannelsSection({
  projectId,
  channels,
}: {
  projectId: string;
  channels: ChannelInfo[];
}) {
  const [showForm, setShowForm] = useState(channels.length === 0);

  return (
    <section className="bg-white border border-gray-200 rounded-lg p-6">
      <div className="flex items-center justify-between mb-1">
        <h2 className="text-base font-semibold text-gray-900">Feishu Channels</h2>
        <span className="text-xs text-gray-400">{channels.length} configured</span>
      </div>
      <p className="text-sm text-gray-500 mb-4">
        Each channel is a Feishu App. One bot can serve multiple groups; add a second channel
        when a group needs two bots with different roles.
      </p>

      {channels.length > 0 && (
        <div className="mb-4 divide-y border rounded-md">
          {channels.map((ch) => (
            <ChannelRow key={ch.channel_id} projectId={projectId} channel={ch} />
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
    </section>
  );
}

function ChannelRow({ projectId, channel }: { projectId: string; channel: ChannelInfo }) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [newSecret, setNewSecret] = useState("");
  const [newLabel, setNewLabel] = useState(channel.label ?? "");
  const [error, setError] = useState("");

  const update = useMutation({
    mutationFn: () =>
      channelsApi.update(projectId, channel.channel_id, {
        app_secret: newSecret,
        label: newLabel || undefined,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project-channels", projectId] });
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
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Delete failed"),
  });

  if (editing) {
    return (
      <div className="px-4 py-3 space-y-2">
        {error && <div className="text-xs text-red-600">{error}</div>}
        <div className="text-xs font-mono text-gray-500">{channel.feishu_app_id}</div>
        <input
          type="text"
          value={newLabel}
          onChange={(e) => setNewLabel(e.target.value)}
          placeholder="Label (e.g. 采集Bot)"
          className="w-full px-2 py-1 border rounded text-sm"
        />
        <input
          type="password"
          value={newSecret}
          onChange={(e) => setNewSecret(e.target.value)}
          placeholder="New App Secret"
          autoComplete="off"
          className="w-full px-2 py-1 border rounded text-sm font-mono"
        />
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => update.mutate()}
            disabled={!newSecret || update.isPending}
            className="px-3 py-1 bg-blue-600 text-white text-xs rounded disabled:opacity-50"
          >
            {update.isPending ? "Saving…" : "Save"}
          </button>
          <button
            type="button"
            onClick={() => { setEditing(false); setError(""); }}
            className="px-3 py-1 text-xs text-gray-600 border rounded"
          >
            Cancel
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="px-4 py-3 flex items-center justify-between gap-3">
      <div>
        <div className="text-sm font-mono text-gray-800">{channel.feishu_app_id}</div>
        {channel.label && <div className="text-xs text-gray-400">{channel.label}</div>}
        {error && <div className="text-xs text-red-600 mt-0.5">{error}</div>}
      </div>
      <div className="flex gap-2 shrink-0">
        <button
          type="button"
          onClick={() => setEditing(true)}
          className="text-xs text-gray-500 hover:text-gray-800"
        >
          Edit
        </button>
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
    onError: (err) =>
      setError(err instanceof ApiError ? err.message : "Failed to create channel"),
  });

  async function handleTest() {
    if (!appId.trim() || !appSecret) return;
    setTesting(true);
    setTestResult(null);
    try {
      const result = await channelsApi.test(projectId, {
        app_id: appId.trim(),
        app_secret: appSecret,
      });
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
      {error && (
        <div className="px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
          {error}
        </div>
      )}
      {testResult && (
        <div
          className={`px-3 py-2 text-sm rounded border ${
            testResult.valid
              ? "bg-green-50 text-green-700 border-green-200"
              : "bg-red-50 text-red-700 border-red-200"
          }`}
        >
          {testResult.valid ? "✓ " : "✗ "}
          {testResult.message}
        </div>
      )}

      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">App ID</label>
        <input
          type="text"
          value={appId}
          onChange={(e) => setAppId(e.target.value)}
          placeholder="cli_xxxxxxxxxxxxxxxx"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">App Secret</label>
        <input
          type="password"
          value={appSecret}
          onChange={(e) => setAppSecret(e.target.value)}
          placeholder="Enter App Secret"
          autoComplete="off"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Label
          <span className="ml-1 text-xs text-gray-400 font-normal">(optional, e.g. 采集Bot)</span>
        </label>
        <input
          type="text"
          value={label}
          onChange={(e) => setLabel(e.target.value)}
          placeholder="Default"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>

      <div className="flex gap-3 pt-1">
        <button
          type="button"
          onClick={handleTest}
          disabled={!canSave || testing}
          className="px-4 py-2 border border-gray-300 text-sm text-gray-700 rounded-md hover:bg-gray-50 disabled:opacity-50"
        >
          {testing ? "Testing…" : "Test Connection"}
        </button>
        <button
          type="button"
          onClick={() => create.mutate()}
          disabled={!canSave || create.isPending}
          className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white text-sm font-medium rounded-md"
        >
          {create.isPending ? "Adding…" : "Add Channel"}
        </button>
        {onCancel && (
          <button
            type="button"
            onClick={onCancel}
            className="px-4 py-2 text-sm text-gray-500 hover:text-gray-800"
          >
            Cancel
          </button>
        )}
      </div>

      <div className="pt-3 border-t border-gray-100 text-xs text-gray-400 space-y-1">
        <p>· App Secret is encrypted before storage and never exposed via the API.</p>
        <p>· Find App ID and App Secret in <strong>Feishu Open Platform</strong> → App credentials.</p>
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
}: {
  projectId: string;
  channels: ChannelInfo[];
}) {
  const [showForm, setShowForm] = useState(false);

  const { data: project } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => import("@/lib/api").then((m) => m.projectsApi.get(projectId)),
  });

  const scouts = project?.scouts ?? [];

  return (
    <section className="bg-white border border-gray-200 rounded-lg p-6">
      <div className="flex items-center justify-between mb-1">
        <h2 className="text-base font-semibold text-gray-900">Scouts</h2>
        <span className="text-xs text-gray-400">{scouts.length} bound</span>
      </div>
      <p className="text-sm text-gray-500 mb-4">
        A Scout is a bot in a Feishu group. Add the bot to the group first, then bind it here with
        the group's chat_id.
      </p>

      {scouts.length > 0 && (
        <div className="mb-4 overflow-x-auto">
          <table className="w-full text-sm border rounded-md overflow-hidden">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left px-3 py-2 font-medium text-gray-700">Group</th>
                <th className="text-left px-3 py-2 font-medium text-gray-700">Chat ID</th>
                <th className="text-left px-3 py-2 font-medium text-gray-700">Type</th>
                <th className="text-left px-3 py-2 font-medium text-gray-700">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {scouts.map((scout) => (
                <tr key={scout.agent_id} className="hover:bg-gray-50">
                  <td className="px-3 py-2 font-medium">{scout.group_name}</td>
                  <td className="px-3 py-2 font-mono text-xs text-gray-500">{scout.group_id}</td>
                  <td className="px-3 py-2 text-gray-600 capitalize">{scout.group_type}</td>
                  <td className="px-3 py-2 text-green-600 text-xs">{scout.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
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
        <button
          type="button"
          onClick={() => setShowForm(true)}
          className="text-sm text-blue-600 hover:text-blue-800"
        >
          + Add Scout
        </button>
      )}
    </section>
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
    onError: (err) =>
      setError(err instanceof ApiError ? err.message : "Failed to create Scout"),
  });

  const canSave = chatId.trim() && groupName.trim() && roleDescription.trim() && channelId;

  return (
    <div className="space-y-3 pt-2">
      {error && (
        <div className="px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
          {error}
        </div>
      )}

      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Group Chat ID <span className="text-red-500">*</span>
        </label>
        <input
          type="text"
          value={chatId}
          onChange={(e) => setChatId(e.target.value)}
          placeholder="oc_xxxxxxxxxxxxxxxx"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <p className="text-xs text-gray-400 mt-1">Feishu group chat_id. Get it from the Feishu group info or bot events.</p>
      </div>

      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Group Name <span className="text-red-500">*</span>
        </label>
        <input
          type="text"
          value={groupName}
          onChange={(e) => setGroupName(e.target.value)}
          placeholder="e.g. 小米汽车用户反馈群"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Group Type</label>
          <select
            value={groupType}
            onChange={(e) => setGroupType(e.target.value as "internal" | "client")}
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="internal">Internal (team)</option>
            <option value="client">Client</option>
          </select>
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Channel (Bot)</label>
          <select
            value={channelId}
            onChange={(e) => setChannelId(e.target.value)}
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {channels.map((ch) => (
              <option key={ch.channel_id} value={ch.channel_id}>
                {ch.label ?? ch.feishu_app_id}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Role Description <span className="text-red-500">*</span>
        </label>
        <textarea
          value={roleDescription}
          onChange={(e) => setRoleDescription(e.target.value)}
          rows={3}
          placeholder="e.g. 你是小米汽车用户群的助手，负责收集用户反馈并回答常见问题。"
          className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>

      <div className="flex gap-3 pt-1">
        <button
          type="button"
          onClick={() => create.mutate()}
          disabled={!canSave || create.isPending}
          className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white text-sm font-medium rounded-md"
        >
          {create.isPending ? "Creating…" : "Create Scout"}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="px-4 py-2 text-sm text-gray-500 hover:text-gray-800 border border-gray-300 rounded-md"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}
