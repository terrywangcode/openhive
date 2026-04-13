"use client";

import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ConversationTranscript } from "@/components/conversation-transcript";
import { RunDetailPanel } from "@/components/run-detail";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import { Surface } from "@/components/ui/surface";
import { projectsApi } from "@/lib/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { getSampleRunDetailById, getSampleSessionById } from "@/lib/sample-workspace";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";

export default function SessionDetailPage() {
  const params = useParams();
  const router = useRouter();
  const queryClient = useQueryClient();
  const projectId = params.id as string;
  const sessionId = params.sessionId as string;
  const { language } = useDashboardLanguage();
  const { sampleWorkspace } = useSampleWorkspaceState(projectId, language);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  const { data: session, isPending, error } = useQuery({
    queryKey: ["project-session", projectId, sessionId],
    queryFn: () => projectsApi.getSession(projectId, sessionId),
    enabled: !sampleWorkspace,
  });

  const effectiveSession = sampleWorkspace ? getSampleSessionById(sessionId, sampleWorkspace) : session;

  const runIds = effectiveSession
    ? Array.from(
      new Set(
        effectiveSession.messages
          .map((message) => message.run_id)
          .filter((runId): runId is string => Boolean(runId)),
      ),
    )
    : [];

  const effectiveRunId = selectedRunId ?? runIds[0] ?? null;
  const isWebDirectSession = effectiveSession?.source === "web_direct";

  const { data: run } = useQuery({
    queryKey: ["project-run", projectId, effectiveRunId],
    queryFn: () => projectsApi.getRun(projectId, effectiveRunId as string),
    enabled: Boolean(effectiveRunId) && !sampleWorkspace,
  });

  const effectiveRun = sampleWorkspace && effectiveRunId
    ? getSampleRunDetailById(effectiveRunId, sampleWorkspace)
    : run;

  const sendMessage = useMutation({
    mutationFn: async (contentText: string) => {
      if (!session) {
        throw new Error("Session not loaded");
      }
      if (session.agent_role !== "keeper") {
        throw new Error("Only Keeper sessions can be continued from the dashboard.");
      }
      if (session.source === "web_direct") {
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

  if (!sampleWorkspace && isPending) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">Loading session...</div>
      </div>
    );
  }

  if (error || !effectiveSession) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">Failed to load session.</div>
      </div>
    );
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
      <div className="space-y-6">
        <ActionLink href={`/projects/${projectId}/sessions`} variant="subtle">
          Back to Sessions
        </ActionLink>

        <PageHeader
          kicker="Project Workspace"
          title="Session Transcript"
          subtitle={`${effectiveSession.agent_role} conversation for ${effectiveSession.agent_id}.`}
        />

        <Surface tone="tint" padding="compact" className="shadow-none">
          <p className="text-sm text-[var(--text-secondary)]">
            {sampleWorkspace
              ? "Review the full sample transcript, then follow the linked run and review surfaces for the rest of the story."
              : "Review the full session record, then continue the Keeper conversation here when the session supports it."}
          </p>
        </Surface>

        <ConversationTranscript messages={effectiveSession.messages} projectId={projectId} />

        {effectiveSession.agent_role === "keeper" && !sampleWorkspace ? (
          <Surface className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-[var(--text-primary)]">
                  {isWebDirectSession ? "Continue this session" : "Start a local session"}
                </h2>
                <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
                  {isWebDirectSession
                    ? "Send another message to Keeper and keep the conversation in this session."
                    : "This session came from a connected channel. Sending here will start a parallel local Keeper session."}
                </p>
              </div>
            </div>

            <form
              className="space-y-3"
              onSubmit={(event) => {
                event.preventDefault();
                const contentText = draft.trim();
                if (!contentText || sendMessage.isPending) return;
                sendMessage.mutate(contentText);
              }}
            >
              <label className="block">
                <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">Message</span>
                <textarea
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  rows={4}
                  placeholder="Ask Keeper for the next step or clarification..."
                  className="w-full rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2.5 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] focus:border-[var(--border-strong)] focus:outline-none"
                />
              </label>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="text-sm text-[var(--danger-primary)]">
                  {sendMessage.error instanceof Error ? sendMessage.error.message : ""}
                </div>
                <Button type="submit" disabled={sendMessage.isPending || draft.trim().length === 0}>
                  {sendMessage.isPending
                    ? "Sending..."
                    : isWebDirectSession
                      ? "Send"
                      : "Start local session"}
                </Button>
              </div>
            </form>
          </Surface>
        ) : null}
      </div>

      <aside className="space-y-4">
        <Surface className="space-y-4">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">Session</div>
          <dl className="grid gap-3 text-sm">
            <InfoRow label="Agent" value={effectiveSession.agent_id} mono />
            <InfoRow label="Role" value={effectiveSession.agent_role} />
            <InfoRow label="Source" value={effectiveSession.source} />
            <InfoRow label="Status" value={effectiveSession.status} />
            <InfoRow label="Counterparty" value={effectiveSession.counterparty_name ?? effectiveSession.counterparty_id ?? "-"} />
            <InfoRow label="Messages" value={String(effectiveSession.message_count)} />
            <InfoRow label="Started" value={new Date(effectiveSession.started_at).toLocaleString()} />
            <InfoRow label="Last active" value={new Date(effectiveSession.last_message_at).toLocaleString()} />
            <InfoRow label="Last trace" value={effectiveSession.last_trace_id ?? "-"} mono />
            <InfoRow label="Runs" value={String(runIds.length)} />
          </dl>
        </Surface>

        <RunDetailPanel
          run={effectiveRun ?? null}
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
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <dt className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">{label}</dt>
      <dd className={`mt-2 break-all text-[var(--text-primary)] ${mono ? "font-mono text-xs" : "text-sm"}`}>{value}</dd>
    </div>
  );
}
