"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { projectsApi } from "@/lib/api";

export default function ProjectSessionsPage() {
  const params = useParams();
  const router = useRouter();
  const queryClient = useQueryClient();
  const projectId = params.id as string;
  const [source, setSource] = useState<string>("");
  const [agentId, setAgentId] = useState<string>("");
  const [draft, setDraft] = useState("");

  const { data: project, isPending: projectPending } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
  });

  const { data: sessions, isPending, error } = useQuery({
    queryKey: ["project-sessions", projectId, source, agentId],
    queryFn: () =>
      projectsApi.listSessions(projectId, {
        source: source || undefined,
        agentId: agentId || undefined,
        limit: 100,
      }),
  });

  const startKeeperChat = useMutation({
    mutationFn: async (contentText: string) =>
      projectsApi.createKeeperSession(projectId, { content_text: contentText }),
    onSuccess: async (session) => {
      setDraft("");
      await queryClient.invalidateQueries({ queryKey: ["project-sessions", projectId] });
      router.push(`/projects/${projectId}/sessions/${session.session_id}`);
    },
  });

  if (projectPending || isPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-gray-500">Loading sessions…</div>
      </div>
    );
  }

  if (error || !project) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-red-600">Failed to load sessions.</div>
      </div>
    );
  }

  const agentOptions = project.agents.map((agent) => ({
    id: agent.agent_id,
    label: `${agent.agent_type} · ${agent.agent_id}`,
  }));

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <div>
        <Link
          href={`/projects/${projectId}`}
          className="mb-2 inline-block text-sm text-gray-500 hover:text-gray-700"
        >
          ← Project
        </Link>
        <h1 className="text-2xl font-bold text-gray-900">Sessions</h1>
        <p className="mt-1 text-sm text-gray-500">
          Keeper and Scout conversation transcripts for {project.project_name}.
        </p>
      </div>

      <section className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm">
        <div className="mb-4 rounded-2xl border border-amber-200 bg-amber-50/70 p-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-sm font-semibold text-gray-900">Start a Keeper web chat</h2>
              <p className="mt-1 text-sm text-gray-600">
                This creates a dashboard-native Keeper session that you can continue here.
              </p>
            </div>
          </div>
          <form
            className="mt-4 space-y-3"
            onSubmit={(event) => {
              event.preventDefault();
              const contentText = draft.trim();
              if (!contentText || startKeeperChat.isPending) return;
              startKeeperChat.mutate(contentText);
            }}
          >
            <textarea
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              rows={3}
              placeholder="Ask Keeper to review a change, create a Scout, or explain a run trace…"
              className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
            />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="text-sm text-red-600">
                {startKeeperChat.error instanceof Error ? startKeeperChat.error.message : ""}
              </div>
              <button
                type="submit"
                disabled={startKeeperChat.isPending || draft.trim().length === 0}
                className="rounded-xl bg-gray-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-gray-800 disabled:cursor-not-allowed disabled:bg-gray-300"
              >
                {startKeeperChat.isPending ? "Starting…" : "Start chat"}
              </button>
            </div>
          </form>
        </div>

        <div className="grid gap-3 md:grid-cols-2">
          <label className="space-y-1">
            <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Source</span>
            <select
              value={source}
              onChange={(e) => setSource(e.target.value)}
              className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
            >
              <option value="">All sources</option>
              <option value="feishu_private">Feishu DM</option>
              <option value="feishu_group">Feishu Group</option>
              <option value="web_direct">Local Chat DM</option>
              <option value="web_group">Local Chat Room</option>
              <option value="web">Web</option>
            </select>
          </label>

          <label className="space-y-1">
            <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Agent</span>
            <select
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
              className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
            >
              <option value="">All agents</option>
              {agentOptions.map((agent) => (
                <option key={agent.id} value={agent.id}>
                  {agent.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </section>

      {!sessions || sessions.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-gray-300 bg-white p-12 text-center">
          <div className="text-4xl">🧵</div>
          <p className="mt-3 font-medium text-gray-700">No stored sessions yet</p>
          <p className="mt-1 text-sm text-gray-400">
            New Keeper and Scout conversations will appear here automatically.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {sessions.map((session) => (
            <Link
              key={session.session_id}
              href={`/projects/${projectId}/sessions/${session.session_id}`}
              className="block rounded-2xl border border-gray-200 bg-white p-4 shadow-sm transition-colors hover:border-gray-300 hover:bg-gray-50"
            >
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <SessionSourceBadge source={session.source} />
                    <SessionRoleBadge role={session.agent_role} />
                    <span className="font-medium text-gray-900">{session.agent_id}</span>
                  </div>
                  <div className="text-sm text-gray-600">
                    {session.counterparty_name ?? session.counterparty_id ?? session.group_id ?? "Unknown counterparty"}
                  </div>
                  <div className="text-xs text-gray-400">
                    Started {new Date(session.started_at).toLocaleString()}
                  </div>
                </div>

                <div className="min-w-44 space-y-2 text-right">
                  <div className="text-sm font-medium text-gray-900">
                    {session.message_count} message{session.message_count === 1 ? "" : "s"}
                  </div>
                  <div className="text-xs text-gray-500">
                    Last active {new Date(session.last_message_at).toLocaleString()}
                  </div>
                  {session.last_trace_id && (
                    <div className="font-mono text-[11px] text-gray-400">
                      trace {session.last_trace_id}
                    </div>
                  )}
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

function SessionSourceBadge({ source }: { source: string }) {
  const styles: Record<string, string> = {
    feishu_private: "bg-blue-100 text-blue-800",
    feishu_group: "bg-emerald-100 text-emerald-800",
    web_direct: "bg-slate-200 text-slate-800",
    web_group: "bg-stone-200 text-stone-800",
    web: "bg-slate-200 text-slate-800",
  };
  const labels: Record<string, string> = {
    feishu_private: "DM",
    feishu_group: "Group",
    web_direct: "Local DM",
    web_group: "Room",
    web: "Web",
  };
  return (
    <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${styles[source] ?? "bg-gray-100 text-gray-700"}`}>
      {labels[source] ?? source}
    </span>
  );
}

function SessionRoleBadge({ role }: { role: string }) {
  const styles: Record<string, string> = {
    keeper: "bg-amber-100 text-amber-800",
    scout: "bg-violet-100 text-violet-800",
  };
  return (
    <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${styles[role] ?? "bg-gray-100 text-gray-700"}`}>
      {role}
    </span>
  );
}
