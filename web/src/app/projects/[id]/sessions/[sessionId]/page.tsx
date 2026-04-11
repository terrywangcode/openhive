"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ConversationTranscript } from "@/components/conversation-transcript";
import { RunDetailPanel } from "@/components/run-detail";
import { projectsApi } from "@/lib/api";

export default function SessionDetailPage() {
  const params = useParams();
  const router = useRouter();
  const queryClient = useQueryClient();
  const projectId = params.id as string;
  const sessionId = params.sessionId as string;
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  const { data: session, isPending, error } = useQuery({
    queryKey: ["project-session", projectId, sessionId],
    queryFn: () => projectsApi.getSession(projectId, sessionId),
  });

  const runIds = useMemo(() => {
    if (!session) return [];
    return Array.from(
      new Set(
        session.messages
          .map((message) => message.run_id)
          .filter((runId): runId is string => Boolean(runId)),
      ),
    );
  }, [session]);

  const effectiveRunId = selectedRunId ?? runIds[0] ?? null;
  const isWebDirectSession = session?.source === "web" || session?.source === "web_direct";

  const { data: run } = useQuery({
    queryKey: ["project-run", projectId, effectiveRunId],
    queryFn: () => projectsApi.getRun(projectId, effectiveRunId as string),
    enabled: Boolean(effectiveRunId),
  });

  const sendMessage = useMutation({
    mutationFn: async (contentText: string) => {
      if (!session) {
        throw new Error("Session not loaded");
      }
      if (session.agent_role !== "keeper") {
        throw new Error("Only Keeper sessions can be continued from the dashboard.");
      }
      if (session.source === "web" || session.source === "web_direct") {
        return projectsApi.postSessionMessage(projectId, sessionId, { content_text: contentText });
      }
      return projectsApi.createKeeperSession(projectId, { content_text: contentText });
    },
    onSuccess: async (updatedSession) => {
      setDraft("");
      await queryClient.invalidateQueries({ queryKey: ["project-sessions", projectId] });
      if (updatedSession.session_id === sessionId) {
        queryClient.setQueryData(["project-session", projectId, sessionId], updatedSession);
        return;
      }
      router.push(`/projects/${projectId}/sessions/${updatedSession.session_id}`);
    },
  });

  if (isPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-gray-500">Loading session…</div>
      </div>
    );
  }

  if (error || !session) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-red-600">Failed to load session.</div>
      </div>
    );
  }

  return (
    <div className="mx-auto grid max-w-7xl gap-6 px-4 py-8 sm:px-6 lg:grid-cols-[minmax(0,1fr)_360px] lg:px-8">
      <div className="space-y-6">
        <div>
          <Link
            href={`/projects/${projectId}/sessions`}
            className="mb-2 inline-block text-sm text-gray-500 hover:text-gray-700"
          >
            ← Sessions
          </Link>
          <h1 className="text-2xl font-bold text-gray-900">Session Transcript</h1>
          <p className="mt-1 text-sm text-gray-500">
            {session.agent_role} conversation for {session.agent_id}.
          </p>
        </div>

        <ConversationTranscript messages={session.messages} projectId={projectId} />

        {session.agent_role === "keeper" && (
          <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-gray-900">
                  {isWebDirectSession ? "Continue this session" : "Fork into a web session"}
                </h2>
                <p className="mt-1 text-sm text-gray-500">
                  {isWebDirectSession
                    ? "Send another message to Keeper and keep the transcript in this session."
                    : "This transcript came from Feishu. Sending here will start a parallel dashboard-native Keeper chat."}
                </p>
              </div>
            </div>

            <form
              className="mt-4 space-y-3"
              onSubmit={(event) => {
                event.preventDefault();
                const contentText = draft.trim();
                if (!contentText || sendMessage.isPending) return;
                sendMessage.mutate(contentText);
              }}
            >
              <textarea
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                rows={4}
                placeholder="Ask Keeper a follow-up question…"
                className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 outline-none ring-0 focus:border-gray-500"
              />
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="text-sm text-red-600">
                  {sendMessage.error instanceof Error ? sendMessage.error.message : ""}
                </div>
                <button
                  type="submit"
                  disabled={sendMessage.isPending || draft.trim().length === 0}
                  className="rounded-xl bg-gray-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-gray-800 disabled:cursor-not-allowed disabled:bg-gray-300"
                >
                  {sendMessage.isPending
                    ? "Sending…"
                    : isWebDirectSession
                      ? "Send"
                      : "Start web chat"}
                </button>
              </div>
            </form>
          </section>
        )}
      </div>

      <aside className="space-y-4">
        <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
          <div className="text-xs font-medium uppercase tracking-wide text-gray-500">Session</div>
          <dl className="mt-4 space-y-3 text-sm">
            <InfoRow label="Agent" value={session.agent_id} mono />
            <InfoRow label="Role" value={session.agent_role} />
            <InfoRow label="Source" value={session.source} />
            <InfoRow label="Status" value={session.status} />
            <InfoRow label="Counterparty" value={session.counterparty_name ?? session.counterparty_id ?? "-"} />
            <InfoRow label="Messages" value={String(session.message_count)} />
            <InfoRow label="Started" value={new Date(session.started_at).toLocaleString()} />
            <InfoRow label="Last active" value={new Date(session.last_message_at).toLocaleString()} />
            <InfoRow label="Last trace" value={session.last_trace_id ?? "-"} mono />
            <InfoRow label="Runs" value={String(runIds.length)} />
          </dl>
        </section>

        <RunDetailPanel
          run={run ?? null}
          selectedRunId={effectiveRunId}
          onSelectRun={setSelectedRunId}
          runIds={runIds}
        />
      </aside>
    </div>
  );
}

function InfoRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-gray-500">{label}</dt>
      <dd className={`mt-1 break-all text-gray-900 ${mono ? "font-mono text-xs" : ""}`}>{value}</dd>
    </div>
  );
}
