"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import Link from "next/link";
import { channelsApi, projectsApi } from "@/lib/api";
import { AgentCard } from "@/components/agent-status";
import { TrendChart, TrendRangeSelector } from "@/components/trend-chart";
import type { ChangeRecord, FeedbackRecord, ScoutInfo } from "@/types/api";

export default function ProjectDetailPage() {
  const params = useParams();
  const projectId = params.id as string;
  const [metricDays, setMetricDays] = useState(7);

  const {
    data: project,
    isPending: projectPending,
    error: projectError,
  } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    refetchInterval: 30_000,
  });

  const { data: metrics } = useQuery({
    queryKey: ["metrics", projectId, metricDays],
    queryFn: () => projectsApi.getMetrics(projectId, "negative_count", metricDays),
    enabled: !!project,
  });

  const { data: changes } = useQuery({
    queryKey: ["changes", projectId],
    queryFn: () => projectsApi.getChanges(projectId, 10),
    enabled: !!project,
  });

  const { data: feedback } = useQuery({
    queryKey: ["feedback", projectId],
    queryFn: () => projectsApi.getFeedback(projectId, "pending", 10),
    enabled: !!project,
  });

  const { data: channels } = useQuery({
    queryKey: ["project-channels", projectId],
    queryFn: () => channelsApi.list(projectId),
    enabled: !!project,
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

      {channels && channels.length === 0 && (
        <ChannelSetupBanner projectId={projectId} />
      )}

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
    <div className="flex items-center justify-between gap-4 bg-amber-50 border border-amber-200 rounded-lg px-4 py-3 text-sm text-amber-800">
      <span>
        <strong>飞书 Bot 未配置</strong> — 配置 App ID 和 App Secret 后，Keeper 和 Scout 才能通过飞书接收消息。
      </span>
      <Link
        href={`/projects/${projectId}/settings`}
        className="shrink-0 px-3 py-1.5 bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium rounded-md transition-colors"
      >
        立即配置
      </Link>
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
  return (
    <div className="px-4 py-3 flex items-start gap-3">
      <span className={`shrink-0 mt-0.5 px-2 py-0.5 rounded text-xs font-medium ${typeColors[change.change_type] ?? "bg-gray-100 text-gray-700"}`}>
        {change.change_type.replace("_", " ")}
      </span>
      <div className="flex-1 min-w-0">
        <div className="text-sm text-gray-800">{change.description || "No description"}</div>
        <div className="text-xs text-gray-400 mt-0.5">
          {change.triggered_by} · {new Date(change.created_at).toLocaleString()}
        </div>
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
