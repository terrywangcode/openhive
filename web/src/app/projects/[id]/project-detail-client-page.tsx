"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams, useSearchParams } from "next/navigation";
import Link from "next/link";
import { channelsApi, projectsApi } from "@/lib/api";
import { AgentCard } from "@/components/agent-status";
import { TrendChart, TrendRangeSelector } from "@/components/trend-chart";
import { useE2eMocks } from "@/lib/e2e-mocks";
import type { ChangeRecord, FeedbackRecord, KeeperPairingCodeInfo, ScoutInfo } from "@/types/api";

export default function ProjectDetailPage() {
  const params = useParams();
  const searchParams = useSearchParams();
  const projectId = params.id as string;
  const e2eMocks = useE2eMocks();
  const [metricDays, setMetricDays] = useState(7);
  const [pairingCode, setPairingCode] = useState<KeeperPairingCodeInfo | null>(null);
  const [pairingError, setPairingError] = useState<string | null>(null);
  const [pairingCopyState, setPairingCopyState] = useState<"idle" | "copied" | "error">("idle");

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    enabled: !e2eMocks,
    refetchInterval: 30_000,
  });

  const metricsQuery = useQuery({
    queryKey: ["metrics", projectId, metricDays],
    queryFn: () => projectsApi.getMetrics(projectId, "negative_count", metricDays),
    enabled: !e2eMocks && !!projectQuery.data,
  });

  const changesQuery = useQuery({
    queryKey: ["changes", projectId],
    queryFn: () => projectsApi.getChanges(projectId, 10),
    enabled: !e2eMocks && !!projectQuery.data,
  });

  const feedbackQuery = useQuery({
    queryKey: ["feedback", projectId],
    queryFn: () => projectsApi.getFeedback(projectId, "pending", 10),
    enabled: !e2eMocks && !!projectQuery.data,
  });

  const channelsQuery = useQuery({
    queryKey: ["project-channels", projectId],
    queryFn: () => channelsApi.list(projectId),
    enabled: !e2eMocks && !!projectQuery.data,
  });

  const project = e2eMocks ? e2eMocks.mockProjectDetail : projectQuery.data;
  const projectPending = e2eMocks ? false : projectQuery.isPending;
  const projectError = e2eMocks ? null : projectQuery.error;
  const metrics = e2eMocks ? e2eMocks.mockMetrics : metricsQuery.data;
  const changes = e2eMocks ? e2eMocks.mockChanges : changesQuery.data;
  const feedback = e2eMocks ? e2eMocks.mockFeedback : feedbackQuery.data;
  const channels = e2eMocks ? [] : channelsQuery.data;
  const isNewlyCreated = searchParams.get("setup") === "created";
  const hasChannels = Boolean(channels && channels.length > 0);

  const createPairingCode = useMutation({
    mutationFn: () => projectsApi.createKeeperPairingCode(projectId),
    onSuccess: (data) => {
      setPairingCode(data);
      setPairingError(null);
      setPairingCopyState("idle");
    },
    onError: (error) => {
      setPairingError(error instanceof Error ? error.message : "Failed to generate pairing code.");
    },
  });

  if (projectPending) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-gray-500">Loading project…</div>
      </div>
    );
  }

  if (projectError || !project) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-center">
          <div className="text-red-600 mb-2">Project not found or access denied.</div>
          <Link href="/projects" className="text-blue-600 hover:underline text-sm">
            ← Back to Projects
          </Link>
        </div>
      </div>
    );
  }

  const pairingCommand = pairingCode ? `pair ${pairingCode.code}` : "";

  async function copyPairingCommand() {
    if (!pairingCommand) return;
    try {
      await navigator.clipboard.writeText(pairingCommand);
      setPairingCopyState("copied");
      window.setTimeout(() => {
        setPairingCopyState((current) => (current === "copied" ? "idle" : current));
      }, 2000);
    } catch {
      setPairingCopyState("error");
    }
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
      {/* Header */}
      <div>
        <Link href="/projects" className="text-sm text-gray-500 hover:text-gray-700 mb-2 inline-block">
          ← Projects
        </Link>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-gray-900">{project.project_name}</h1>
            <StatusBadge status={project.status} />
          </div>
          <div className="flex items-center gap-2">
            <Link
              href={`/projects/${projectId}/local-chat`}
              className="text-sm text-gray-500 hover:text-gray-700 border border-gray-300 rounded-md px-3 py-1.5 hover:bg-gray-50 transition-colors"
            >
              💬 Local Chat
            </Link>
            <Link
              href={`/projects/${projectId}/usage`}
              className="text-sm text-gray-500 hover:text-gray-700 border border-gray-300 rounded-md px-3 py-1.5 hover:bg-gray-50 transition-colors"
            >
              📊 Usage
            </Link>
            <Link
              href={`/projects/${projectId}/sessions`}
              className="text-sm text-gray-500 hover:text-gray-700 border border-gray-300 rounded-md px-3 py-1.5 hover:bg-gray-50 transition-colors"
            >
              🧵 Sessions
            </Link>
            <Link
              href={`/projects/${projectId}/runs`}
              className="text-sm text-gray-500 hover:text-gray-700 border border-gray-300 rounded-md px-3 py-1.5 hover:bg-gray-50 transition-colors"
            >
              🔎 Runs
            </Link>
            <Link
              href={`/projects/${projectId}/prompts`}
              className="text-sm text-gray-500 hover:text-gray-700 border border-gray-300 rounded-md px-3 py-1.5 hover:bg-gray-50 transition-colors"
            >
              🔬 Prompt Tests
            </Link>
            <Link
              href={`/projects/${projectId}/settings`}
              className="text-sm text-gray-500 hover:text-gray-700 border border-gray-300 rounded-md px-3 py-1.5 hover:bg-gray-50 transition-colors"
            >
              ⚙ Feishu Settings
            </Link>
          </div>
        </div>
      </div>

      {isNewlyCreated && (
        <ProjectCreatedNotice projectId={projectId} />
      )}

      <ProjectSetupChecklist
        projectId={projectId}
        hasChannels={hasChannels}
      />

      {!hasChannels && (
        <ChannelSetupBanner projectId={projectId} />
      )}

      <section id="keeper-pairing" className="rounded-lg border border-blue-200 bg-blue-50/70 p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-gray-900">Keeper Pairing For Feishu</h2>
            <p className="mt-1 text-sm text-gray-600">
              Local Chat already works without pairing. Use this optional step only when you want to talk to the dedicated Keeper Feishu bot.
            </p>
            <p className="mt-1 text-xs text-gray-500">
              This pairs your Feishu account with this project&apos;s Keeper bot. It is different from
              the platform invite code used with GatewayBot.
            </p>
          </div>
          <button
            type="button"
            onClick={() => createPairingCode.mutate()}
            disabled={createPairingCode.isPending}
            className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:bg-blue-300"
          >
            {createPairingCode.isPending ? "Generating..." : "Generate Pairing Code"}
          </button>
        </div>
        {pairingError && (
          <div className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {pairingError}
          </div>
        )}
        {pairingCode && (
          <div className="mt-4 rounded-md border border-blue-200 bg-white px-4 py-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <div className="text-xs uppercase tracking-wide text-gray-500">Send This Exact Message</div>
                <div className="mt-1 rounded-md bg-gray-900 px-3 py-2 font-mono text-xl font-semibold text-white">
                  {pairingCommand}
                </div>
                <div className="mt-2 text-sm text-gray-600">
                  Do not send only the code. Keeper expects the full <span className="font-mono">pair ...</span> command.
                </div>
              </div>
              <button
                type="button"
                onClick={() => void copyPairingCommand()}
                className={`inline-flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm font-medium transition-colors ${
                  pairingCopyState === "copied"
                    ? "border-emerald-300 bg-emerald-50 text-emerald-700"
                    : "border-gray-300 text-gray-700 hover:bg-gray-50"
                }`}
              >
                {pairingCopyState === "copied" ? (
                  <>
                    <svg
                      aria-hidden="true"
                      viewBox="0 0 16 16"
                      className="h-4 w-4 fill-current"
                    >
                      <path d="M6.4 11.7 2.7 8l1.1-1.1 2.6 2.6 5.8-5.8L13.3 5z" />
                    </svg>
                    Copied
                  </>
                ) : (
                  "Copy Command"
                )}
              </button>
            </div>
            <div className="mt-3 text-sm text-gray-600">
              {pairingCopyState === "copied" && "Pairing command copied."}
              {pairingCopyState === "error" && "Failed to copy. Please copy the full command manually."}
            </div>
            <div className="mt-3 text-xs uppercase tracking-wide text-gray-500">Raw One-Time Code</div>
            <div className="mt-1 font-mono text-lg font-semibold tracking-widest text-gray-900">
              {pairingCode.code}
            </div>
            <div className="mt-2 text-sm text-gray-600">
              Expires at {new Date(pairingCode.expires_at).toLocaleString()}
            </div>
          </div>
        )}
      </section>

      {/* Agents */}
      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-3">Agents</h2>
        {project.agents.length === 0 ? (
          <p className="text-gray-500 text-sm">No agents running.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {project.agents.map((agent) => (
              <AgentCard key={agent.agent_id} agent={agent} />
            ))}
          </div>
        )}
      </section>

      {/* Scouts */}
      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-3">Scouts</h2>
        {project.scouts.length === 0 ? (
          <div className="bg-white border rounded-lg p-8 text-center">
            <div className="text-3xl mb-3">🤖</div>
            <p className="text-gray-600 font-medium mb-1">No Scouts yet</p>
            <p className="text-gray-400 text-sm">
              Ask Keeper to create a Scout: &ldquo;Create a Scout for group [chat_id]&rdquo;
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm bg-white border rounded-lg overflow-hidden">
              <thead className="bg-gray-50 border-b">
                <tr>
                  <th className="text-left px-4 py-3 font-medium text-gray-700">Group</th>
                  <th className="text-left px-4 py-3 font-medium text-gray-700">Type</th>
                  <th className="text-left px-4 py-3 font-medium text-gray-700">Status</th>
                  <th className="text-left px-4 py-3 font-medium text-gray-700">Skills</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {project.scouts.map((scout) => (
                  <ScoutRow key={scout.agent_id} scout={scout} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Trend Chart */}
      <section className="bg-white border rounded-lg p-6">
        <div className="flex justify-between items-center mb-4">
          <h2 className="text-lg font-semibold text-gray-900">Negative Trend</h2>
          <TrendRangeSelector value={metricDays} onChange={setMetricDays} />
        </div>
        <TrendChart
          data={metrics?.data_points ?? []}
          title=""
          height={280}
        />
      </section>

      {/* Recent Changes */}
      {changes && changes.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold text-gray-900 mb-3">Recent Changes</h2>
          <div className="bg-white border rounded-lg divide-y">
            {changes.map((change) => (
              <ChangeRow key={change.change_id} change={change} />
            ))}
          </div>
        </section>
      )}

      {/* Pending Feedback */}
      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-3">
          Pending Feedback
          {feedback && feedback.length > 0 && (
            <span className="ml-2 text-sm font-normal text-gray-500">
              ({feedback.length})
            </span>
          )}
        </h2>
        {!feedback || feedback.length === 0 ? (
          <div className="bg-white border rounded-lg p-8 text-center">
            <p className="text-gray-400 text-sm">No pending feedback items.</p>
          </div>
        ) : (
          <div className="bg-white border rounded-lg divide-y">
            {feedback.map((item) => (
              <FeedbackRow key={item.feedback_id} feedback={item} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function ChannelSetupBanner({ projectId }: { projectId: string }) {
  return (
    <div className="flex items-center justify-between gap-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
      <span>
        <strong>Feishu bot access is not configured yet.</strong> That is fine for Local Chat. Add the App ID and App Secret later when you want real external Keeper and Scout traffic.
      </span>
      <Link
        href={`/projects/${projectId}/settings`}
        className="shrink-0 rounded-md bg-amber-600 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-amber-700"
      >
        Open Feishu Settings
      </Link>
    </div>
  );
}

function ProjectCreatedNotice({ projectId }: { projectId: string }) {
  return (
    <section className="rounded-xl border border-emerald-200 bg-emerald-50 p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-emerald-900">Project created</h2>
          <p className="mt-1 text-sm text-emerald-800">
            Start with Local Chat to run the first Keeper plus Scout loop in the dashboard. Feishu can wait until you need external messaging.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href={`/projects/${projectId}/local-chat`}
            className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-emerald-800"
          >
            Open Local Chat
          </Link>
          <Link
            href={`/projects/${projectId}/settings`}
            className="rounded-md border border-emerald-300 bg-white px-4 py-2 text-sm font-medium text-emerald-900 transition-colors hover:bg-emerald-100"
          >
            Configure Feishu Later
          </Link>
        </div>
      </div>
    </section>
  );
}

function ProjectSetupChecklist({
  projectId,
  hasChannels,
}: {
  projectId: string;
  hasChannels: boolean;
}) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Recommended setup order</h2>
          <p className="mt-1 text-sm text-gray-600">
            For public preview, start in Local Chat first. Use Feishu later as an optional baseline integration for real external messaging.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href={`/projects/${projectId}/local-chat`}
            className="rounded-md border border-gray-300 px-3 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50"
          >
            Open Local Chat
          </Link>
          <Link
            href={`/projects/${projectId}/settings`}
            className="rounded-md border border-gray-300 px-3 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50"
          >
            Open Settings
          </Link>
        </div>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-3">
        <SetupStepCard
          step="1"
          title="Open Local Chat"
          description="Send the first dashboard-native message to Keeper without any external IM credentials."
          actionLabel="Open Local Chat"
          href={`/projects/${projectId}/local-chat`}
          tone="active"
        />
        <SetupStepCard
          step="2"
          title="Create a Scout room"
          description="Use Local Chat room actors like Alice, Bob, or Operator to drive one Scout collaboration loop."
          actionLabel="Open Local Chat"
          href={`/projects/${projectId}/local-chat`}
          tone="active"
          statusText="No external account setup required"
        />
        <SetupStepCard
          step="3"
          title="Add Feishu only when needed"
          description="Configure App ID, App Secret, and Keeper pairing later when you want production-style external messaging."
          actionLabel="Open Feishu Settings"
          href={`/projects/${projectId}/settings`}
          tone={hasChannels ? "complete" : "upcoming"}
          statusText={hasChannels ? "External channel configured" : "Optional for dashboard-only evaluation"}
        />
      </div>
    </section>
  );
}

function SetupStepCard({
  step,
  title,
  description,
  href,
  actionLabel,
  tone,
  statusText,
}: {
  step: string;
  title: string;
  description: string;
  href?: string;
  actionLabel?: string;
  tone: "active" | "complete" | "upcoming";
  statusText?: string;
}) {
  const tones = {
    active: "border-blue-200 bg-blue-50",
    complete: "border-emerald-200 bg-emerald-50",
    upcoming: "border-slate-200 bg-slate-50",
  };
  const badgeTones = {
    active: "bg-blue-600 text-white",
    complete: "bg-emerald-600 text-white",
    upcoming: "bg-slate-700 text-white",
  };

  return (
    <div className={`rounded-xl border p-4 ${tones[tone]}`}>
      <div className={`inline-flex h-8 w-8 items-center justify-center rounded-full text-sm font-semibold ${badgeTones[tone]}`}>
        {step}
      </div>
      <h3 className="mt-4 text-sm font-semibold text-gray-900">{title}</h3>
      <p className="mt-2 text-sm leading-6 text-gray-600">{description}</p>
      {statusText && <p className="mt-3 text-xs font-medium uppercase tracking-wide text-gray-500">{statusText}</p>}
      {href && actionLabel && (
        <Link
          href={href}
          className="mt-4 inline-flex rounded-md border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50"
        >
          {actionLabel}
        </Link>
      )}
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    active: "bg-green-100 text-green-800",
    paused: "bg-yellow-100 text-yellow-800",
    archived: "bg-gray-100 text-gray-600",
  };
  return (
    <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${colors[status] ?? "bg-gray-100 text-gray-600"}`}>
      {status}
    </span>
  );
}

function ScoutRow({ scout }: { scout: ScoutInfo }) {
  const statusColors: Record<string, string> = {
    active: "text-green-600",
    idle: "text-yellow-600",
    error: "text-red-600",
  };
  return (
    <tr className="hover:bg-gray-50">
      <td className="px-4 py-3 font-medium">{scout.group_name}</td>
      <td className="px-4 py-3 text-gray-600 capitalize">{scout.group_type}</td>
      <td className={`px-4 py-3 font-medium ${statusColors[scout.status] ?? ""}`}>
        {scout.status}
      </td>
      <td className="px-4 py-3 text-gray-600">
        {scout.installed_skills.length > 0
          ? scout.installed_skills.join(", ")
          : <span className="text-gray-400">—</span>}
      </td>
    </tr>
  );
}

function ChangeRow({ change }: { change: ChangeRecord }) {
  const typeColors: Record<string, string> = {
    config_update: "bg-blue-100 text-blue-700",
    skill_install: "bg-purple-100 text-purple-700",
    forager_deploy: "bg-orange-100 text-orange-700",
    manual: "bg-gray-100 text-gray-700",
  };
  const actorLabels: Record<ChangeRecord["triggered_by"], string> = {
    keeper: "Keeper",
    pm: "PM",
    system: "System",
    validator: "Validator",
  };
  return (
    <div className="px-4 py-3 flex items-start gap-3">
      <span className={`shrink-0 mt-0.5 px-2 py-0.5 rounded text-xs font-medium ${typeColors[change.change_type] ?? "bg-gray-100 text-gray-700"}`}>
        {change.change_type.replace("_", " ")}
      </span>
      <div className="flex-1 min-w-0">
        <div className="text-sm text-gray-800">{change.description || "No description"}</div>
        <div className="text-xs text-gray-400 mt-0.5">
          {change.agent_id === "queen:__platform__" ? "Queen" : actorLabels[change.triggered_by]} · {new Date(change.created_at).toLocaleString()}
        </div>
        {change.agent_id === "queen:__platform__" && change.related_run_id && (
          <div className="mt-1">
            <Link
              href={`/admin?queenRun=${encodeURIComponent(change.related_run_id)}`}
              className="text-xs font-medium text-blue-600 hover:text-blue-800 hover:underline"
            >
              Open Queen run detail
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}

function FeedbackRow({ feedback }: { feedback: FeedbackRecord }) {
  const severityColors: Record<string, string> = {
    high: "text-red-600",
    medium: "text-orange-500",
    low: "text-gray-600",
  };
  return (
    <div className="px-4 py-3">
      <div className="flex items-center gap-2 mb-1">
        <span className={`text-xs font-medium uppercase ${severityColors[feedback.severity] ?? ""}`}>
          {feedback.severity}
        </span>
        <span className="text-xs text-gray-400">{feedback.feedback_type}</span>
      </div>
      <div className="text-sm text-gray-700">{feedback.raw_content}</div>
      <div className="text-xs text-gray-400 mt-1">
        {new Date(feedback.created_at).toLocaleString()}
      </div>
    </div>
  );
}
