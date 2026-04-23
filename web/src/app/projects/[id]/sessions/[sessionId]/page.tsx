"use client";

import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ConversationTranscript } from "@/components/conversation-transcript";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { RunDetailPanel } from "@/components/run-detail";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { Surface } from "@/components/ui/surface";
import { projectsApi } from "@/lib/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardDateTime } from "@/lib/dashboard-format";
import { getSampleRunDetailById, getSampleSessionById } from "@/lib/sample-workspace";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";
import { useConversationTranscriptHistory } from "@/lib/transcript-history";

const CHAT_PANEL_CLASS =
  "mt-1 flex min-h-[26rem] flex-1 flex-col overflow-hidden rounded-[1.25rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] xl:min-h-0 xl:max-h-[calc(100vh-22rem)]";
const CHAT_PANEL_HEADER_CLASS =
  "flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3";
const CHAT_PANEL_BODY_CLASS = "relative min-h-0 flex-1 overflow-y-auto px-4 py-4 scroll-pb-40";
const CHAT_PANEL_FOOTER_CLASS =
  "sticky bottom-0 z-10 border-t border-[var(--border-subtle)] bg-[color:rgba(250,250,248,0.94)] px-4 py-4 backdrop-blur";
const TEXTAREA_CLASS =
  "w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3.5 py-3 text-sm text-[var(--text-primary)] transition outline-none hover:border-[var(--border-strong)] focus:border-[var(--border-strong)] focus:bg-[#fbfbf9] focus:shadow-[0_0_0_3px_rgba(17,23,20,0.04)]";

export default function SessionDetailPage() {
  const params = useParams();
  const router = useRouter();
  const queryClient = useQueryClient();
  const projectId = params.id as string;
  const sessionId = params.sessionId as string;
  const { language, t } = useDashboardLanguage();
  const { sampleWorkspace } = useSampleWorkspaceState(projectId, language);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    enabled: !sampleWorkspace,
  });

  const { data: session, isPending, error } = useQuery({
    queryKey: ["project-session", projectId, sessionId],
    queryFn: () => projectsApi.getSession(projectId, sessionId),
    enabled: !sampleWorkspace,
  });

  const effectiveProject = sampleWorkspace?.project ?? project;
  const effectiveSession = sampleWorkspace ? getSampleSessionById(sessionId, sampleWorkspace) : session;
  const sessionHistory = useConversationTranscriptHistory({
    projectId,
    queryKey: ["project-session-messages", projectId, sampleWorkspace ? null : sessionId],
    sessionId: sampleWorkspace ? null : sessionId,
  });
  const transcriptMessages = sampleWorkspace
    ? effectiveSession?.messages ?? []
    : sessionHistory.messages;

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
        throw new Error(t("projectSessions.detail.sessionNotLoaded"));
      }
      if (session.agent_role !== "keeper") {
        throw new Error(t("projectSessions.detail.onlyKeeperContinuable"));
      }
      if (session.source === "web_direct") {
        return projectsApi.postSessionMessage(projectId, sessionId, { content_text: contentText });
      }
      return projectsApi.createKeeperSession(projectId, { content_text: contentText });
    },
    onSuccess: async (updatedSession) => {
      setDraft("");
      await queryClient.invalidateQueries({ queryKey: ["project-sessions", projectId] });
      await queryClient.invalidateQueries({
        queryKey: ["project-session-messages", projectId, updatedSession.session_id],
      });
      if (updatedSession.session_id === sessionId) {
        queryClient.setQueryData(["project-session", projectId, sessionId], updatedSession);
        return;
      }
      router.push(`/projects/${projectId}/sessions/${updatedSession.session_id}`);
    },
  });

  if (!sampleWorkspace && (isPending || projectPending)) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--text-secondary)]">{t("projectSessions.detail.loading")}</div>
      </div>
    );
  }

  if (error || projectError || !effectiveSession || !effectiveProject) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="text-[var(--danger-primary)]">{t("projectSessions.detail.failed")}</div>
      </div>
    );
  }

  return (
    <ProjectWorkspaceShell
      project={effectiveProject}
      projectId={projectId}
      title={effectiveProject.project_name}
      subtitle={t("projectSessions.detail.consoleSubtitle")}
      actions={(
        <>
          <ActionLink href={`/projects/${projectId}/sessions`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("projectSessions.detail.backToSessions")}
          </ActionLink>
          <ActionLink href={`/projects/${projectId}/runs`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("workspace.tabs.runs")}
          </ActionLink>
          <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle" className="flex-1 justify-center sm:flex-none">
            {t("workspace.tabs.localChat")}
          </ActionLink>
        </>
      )}
    >
      <Surface tone="tint" className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("projectSessions.detail.kicker")}
            </p>
            <h2 className="mt-1 break-all font-mono text-base font-semibold text-[var(--text-primary)]">{sessionId}</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {t("projectSessions.detail.subtitle", {
                role: formatRole(effectiveSession.agent_role),
                agentId: effectiveSession.agent_id,
              })}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Chip tone="neutral">{formatSource(effectiveSession.source, t)}</Chip>
            <Chip tone="neutral">{formatRole(effectiveSession.agent_role)}</Chip>
            <Chip tone={effectiveSession.status === "active" ? "success" : effectiveSession.status === "archived" ? "warning" : "neutral"}>
              {formatStatus(effectiveSession.status, t)}
            </Chip>
          </div>
        </div>
        <p className="text-sm text-[var(--text-secondary)]">
          {sampleWorkspace ? t("projectSessions.detail.sampleBanner") : t("projectSessions.detail.defaultBanner")}
        </p>
      </Surface>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-6">
          <Surface className="flex min-h-[42rem] flex-col gap-5">
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectSessions.detail.title")}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {sampleWorkspace
                  ? t("projectSessions.detail.sampleBanner")
                  : t("projectSessions.detail.defaultBanner")}
              </p>
            </div>

            <div className={CHAT_PANEL_CLASS}>
              <div className={CHAT_PANEL_HEADER_CLASS}>
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                    {t("localChat.page.transcript")}
                  </p>
                  <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
                    {t("localChat.page.transcriptDescription")}
                  </p>
                </div>
                <Chip tone="neutral">{t("projectSessions.detail.messageCount", { count: effectiveSession.message_count })}</Chip>
              </div>
              <div
                ref={sampleWorkspace ? undefined : sessionHistory.scrollRegionRef}
                data-testid="session-transcript-scroll-region"
                className={CHAT_PANEL_BODY_CLASS}
                onScroll={sampleWorkspace ? undefined : sessionHistory.handleScroll}
              >
                {!sampleWorkspace && sessionHistory.isLoadingOlder ? (
                  <div className="mb-3 flex justify-center">
                    <Chip tone="neutral">{t("localChat.page.loadingHistory")}</Chip>
                  </div>
                ) : null}
                {!sampleWorkspace && sessionHistory.error ? (
                  <div className="mb-3 text-sm text-[var(--danger-primary)]">{sessionHistory.error.message}</div>
                ) : null}
                {!sampleWorkspace && !sessionHistory.isLoading && sessionHistory.showJumpToLatest ? (
                  <div className="sticky bottom-3 z-10 mb-3 flex justify-center">
                    <Button type="button" size="sm" variant="secondary" onClick={sessionHistory.scrollToLatest}>
                      {t("localChat.page.jumpToLatest")}
                    </Button>
                  </div>
                ) : null}
                {!sampleWorkspace && sessionHistory.isLoading && transcriptMessages.length === 0 ? (
                  <div className="flex min-h-40 items-center justify-center text-sm text-[var(--text-secondary)]">
                    {t("localChat.page.loadingHistory")}
                  </div>
                ) : (
                  <ConversationTranscript
                    messages={transcriptMessages}
                    projectId={projectId}
                    variant="chat"
                  />
                )}
              </div>

              {effectiveSession.agent_role === "keeper" && !sampleWorkspace ? (
                <div className={CHAT_PANEL_FOOTER_CLASS}>
                  <div>
                    <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                      {t("projectSessions.detail.message")}
                    </p>
                    <h3 className="mt-1 text-base font-semibold text-[var(--text-primary)]">
                      {isWebDirectSession ? t("projectSessions.detail.continueTitle") : t("projectSessions.detail.startLocalTitle")}
                    </h3>
                    <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
                      {isWebDirectSession
                        ? t("projectSessions.detail.continueDescription")
                        : t("projectSessions.detail.startLocalDescription")}
                    </p>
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
                    <label className="block">
                      <span className="sr-only">{t("projectSessions.detail.message")}</span>
                      <textarea
                        value={draft}
                        onChange={(event) => setDraft(event.target.value)}
                        rows={4}
                        placeholder={t("projectSessions.detail.messagePlaceholder")}
                        className={TEXTAREA_CLASS}
                      />
                    </label>
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="text-sm text-[var(--danger-primary)]">
                        {sendMessage.error instanceof Error ? sendMessage.error.message : ""}
                      </div>
                      <Button type="submit" className="w-full justify-center sm:w-auto" disabled={sendMessage.isPending || draft.trim().length === 0}>
                        {sendMessage.isPending
                          ? t("projectSessions.detail.sending")
                          : isWebDirectSession
                            ? t("projectSessions.detail.send")
                            : t("projectSessions.detail.startLocalSession")}
                      </Button>
                    </div>
                  </form>
                </div>
              ) : null}
            </div>
          </Surface>
        </div>

        <aside className="space-y-4">
          <Surface className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{t("projectSessions.detail.session")}</div>
              <div className="flex flex-wrap gap-2">
                <ActionLink href={`/projects/${projectId}/runs`} variant="subtle">{t("workspace.tabs.runs")}</ActionLink>
                <ActionLink href={`/audit?scope=project&projectId=${encodeURIComponent(projectId)}`} variant="subtle">{t("route.audit")}</ActionLink>
              </div>
            </div>
            <dl className="grid gap-3 text-sm">
              <InfoRow label={t("projectSessions.detail.agent")} value={effectiveSession.agent_id} mono />
              <InfoRow label={t("projectSessions.detail.role")} value={formatRole(effectiveSession.agent_role)} />
              <InfoRow label={t("projectSessions.detail.source")} value={formatSource(effectiveSession.source, t)} />
              <InfoRow label={t("projectSessions.detail.status")} value={formatStatus(effectiveSession.status, t)} />
              <InfoRow label={t("projectSessions.detail.counterparty")} value={effectiveSession.counterparty_name ?? effectiveSession.counterparty_id ?? t("projectSessions.detail.none")} />
              <InfoRow label={t("projectSessions.detail.messages")} value={String(effectiveSession.message_count)} />
              <InfoRow label={t("projectSessions.detail.started")} value={formatDashboardDateTime(language, effectiveSession.started_at)} />
              <InfoRow label={t("projectSessions.detail.lastActive")} value={formatDashboardDateTime(language, effectiveSession.last_message_at)} />
              <InfoRow label={t("projectSessions.detail.lastTrace")} value={effectiveSession.last_trace_id ?? t("projectSessions.detail.none")} mono />
              <InfoRow label={t("projectSessions.detail.runs")} value={String(runIds.length)} />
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
    </ProjectWorkspaceShell>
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

function formatRole(role: string) {
  return role.charAt(0).toUpperCase() + role.slice(1);
}

function formatSource(source: string, t: ReturnType<typeof useDashboardLanguage>["t"]) {
  const map: Record<string, string> = {
    feishu_private: t("projectSessions.source.feishu_private"),
    feishu_group: t("projectSessions.source.feishu_group"),
    web_direct: t("projectSessions.source.web_direct"),
    web_group: t("projectSessions.source.web_group"),
  };
  return map[source] ?? source;
}

function formatStatus(status: string, t: ReturnType<typeof useDashboardLanguage>["t"]) {
  const map: Record<string, string> = {
    active: t("projectSessions.status.active"),
    archived: t("projectSessions.status.archived"),
    closed: t("projectSessions.status.closed"),
  };
  return map[status] ?? status;
}
