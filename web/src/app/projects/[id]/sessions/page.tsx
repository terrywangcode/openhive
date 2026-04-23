"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams, useRouter } from "next/navigation";
import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { DashboardErrorBoundary } from "@/components/ui/error-boundary";
import { PageLoader } from "@/components/ui/page-loader";
import { SelectField } from "@/components/ui/select-field";
import { Surface } from "@/components/ui/surface";
import { TablePagination } from "@/components/ui/table-pagination";
import { TableToolbar } from "@/components/ui/table-toolbar";
import { projectsApi } from "@/lib/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardDateTime, formatDashboardNumber } from "@/lib/dashboard-format";
import { getSampleSessionListItems, SAMPLE_AUDIT_PATH } from "@/lib/sample-workspace";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";
import { hasSessionFilters } from "@/lib/project-console-toolbar-state";
import { SampleSessionsIntro } from "../sample-workspace-sections";
import { SessionConversationCell } from "./session-conversation-cell";
import type { ConversationSessionListItem } from "@/types/api";

const PAGE_SIZE = 100;

export default function ProjectSessionsPage() {
  const params = useParams();
  const router = useRouter();
  const queryClient = useQueryClient();
  const projectId = params.id as string;
  const { language, t } = useDashboardLanguage();
  const { sampleWorkspace } = useSampleWorkspaceState(projectId, language);
  const [source, setSource] = useState<string>("");
  const [agentId, setAgentId] = useState<string>("");
  const [draft, setDraft] = useState("");
  const [page, setPage] = useState(1);
  const offset = (page - 1) * PAGE_SIZE;

  const sourceOptions = [
    { value: "", label: t("projectSessions.source.all") },
    { value: "feishu_private", label: t("projectSessions.source.feishu_private") },
    { value: "feishu_group", label: t("projectSessions.source.feishu_group") },
    { value: "web_direct", label: t("projectSessions.source.web_direct") },
    { value: "web_group", label: t("projectSessions.source.web_group") },
  ];

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    enabled: !sampleWorkspace,
  });

  const { data: sessions, isPending: sessionsPending, error: sessionsError } = useQuery({
    queryKey: ["project-sessions", projectId, source, agentId, page],
    queryFn: () =>
      projectsApi.listSessions(projectId, {
        source: source || undefined,
        agentId: agentId || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    enabled: !sampleWorkspace,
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

  const effectiveProject = sampleWorkspace?.project ?? project;
  const filteredSampleSessions = useMemo(() => (
    sampleWorkspace
      ? getSampleSessionListItems(sampleWorkspace).filter((session) => (
        (source.length === 0 || session.source === source)
        && (agentId.length === 0 || session.agent_id === agentId)
      ))
      : []
  ), [agentId, sampleWorkspace, source]);
  const effectiveSessions = sampleWorkspace
    ? filteredSampleSessions.slice(offset, offset + PAGE_SIZE)
    : sessions;
  const paginationTotal = sampleWorkspace
    ? filteredSampleSessions.length
    : (effectiveSessions?.length ?? 0) < PAGE_SIZE
      ? offset + (effectiveSessions?.length ?? 0)
      : offset + PAGE_SIZE + 1;

  const sessionColumns = useMemo<DataTableColumn<ConversationSessionListItem>[]>(
    () => [
      {
        key: "conversation",
        header: t("projectSessions.page.conversation"),
        width: "w-[34%] min-w-0",
        className: "min-w-0",
        renderCell: (session) => (
          <SessionConversationCell session={session} />
        ),
      },
      {
        key: "source",
        header: t("projectSessions.page.source"),
        width: "w-[15%] min-w-[8rem]",
        renderCell: (session) => (
          <div className="space-y-2">
            <SessionSourceBadge source={session.source} label={sourceLabel(session.source, t)} />
            <div className="text-xs text-[var(--text-secondary)]">{statusLabel(session.status, t)}</div>
          </div>
        ),
      },
      {
        key: "activity",
        header: t("projectSessions.page.activity"),
        width: "w-[22%] min-w-[11rem]",
        renderCell: (session) => (
          <DataCellText
            primary={t("projectSessions.page.lastActive", { time: formatDashboardDateTime(language, session.last_message_at) })}
            secondary={t("projectSessions.page.started", { time: formatDashboardDateTime(language, session.started_at) })}
          />
        ),
      },
      {
        key: "messages",
        header: t("projectSessions.page.messages"),
        width: "w-[13%] min-w-[9rem]",
        renderCell: (session) => (
          <DataCellText
            primary={t(
              session.message_count === 1
                ? "projectSessions.page.messageCountSingular"
                : "projectSessions.page.messageCount",
              { count: formatDashboardNumber(language, session.message_count) },
            )}
            secondary={session.last_trace_id
              ? t("projectSessions.page.traceLabel", { traceId: session.last_trace_id })
              : t("projectSessions.page.noTraceYet")}
            secondaryTruncate
            secondaryMono
          />
        ),
      },
      {
        key: "open",
        header: t("projectSessions.page.open"),
        width: "w-[11%] min-w-[7rem]",
        renderCell: (session) => (
          <ActionLink href={`/projects/${projectId}/sessions/${session.session_id}`}>{t("projectSessions.page.openTranscript")}</ActionLink>
        ),
      },
    ],
    [language, projectId, t],
  );

  if ((!sampleWorkspace && projectPending) || (!sampleWorkspace && sessionsPending)) {
    return <PageLoader title={t("projectSessions.page.loadingTitle")} description={t("projectSessions.page.loadingDescription")} />;
  }

  if (projectError || sessionsError || !effectiveProject) {
    return <EmptyState title={t("projectSessions.page.errorTitle")} description={t("projectSessions.page.errorDescription")} tone="danger" />;
  }

  const agentOptions = [
    { value: "", label: t("projectSessions.page.allAgents") },
    ...effectiveProject.agents.map((agent) => ({
      value: agent.agent_id,
      label: `${formatSessionRole(agent.agent_type)} · ${agent.agent_id}`,
    })),
  ];
  const totalSessions = effectiveSessions?.length ?? 0;
  const localSessions = effectiveSessions?.filter((session) => session.source.startsWith("web_")).length ?? 0;
  const hasActiveFilters = hasSessionFilters({ source, agentId });

  return (
    <ProjectWorkspaceShell
      project={effectiveProject}
      projectId={projectId}
      title={effectiveProject.project_name}
      subtitle={sampleWorkspace ? t("projectSessions.page.sampleSubtitle") : t("projectSessions.page.defaultSubtitle")}
      actions={sampleWorkspace
        ? <ActionLink href={SAMPLE_AUDIT_PATH} className="w-full justify-center sm:w-auto">{t("projectSessions.page.openAudit")}</ActionLink>
        : <ActionLink href={`/projects/${projectId}/local-chat`} className="w-full justify-center sm:w-auto">{t("projectSessions.page.openLocalChat")}</ActionLink>}
    >
      <DashboardErrorBoundary
        title={t("projectSessions.page.boundaryTitle")}
        description={t("projectSessions.page.boundaryDescription")}
        resetKey={`${projectId}:${source}:${agentId}:${page}`}
      >
        {sampleWorkspace ? (
          <SampleSessionsIntro
            sampleWorkspace={sampleWorkspace}
            language={language}
            filteredSessions={effectiveSessions ?? []}
          />
        ) : (
          <Surface tone="tint" className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="max-w-3xl">
                <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectSessions.page.startKeeperTitle")}</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">{t("projectSessions.page.startKeeperDescription")}</p>
              </div>
              <Chip tone="neutral">{t("projectSessions.page.opensAfterReply")}</Chip>
            </div>

            <form
              className="space-y-3"
              onSubmit={(event) => {
                event.preventDefault();
                const contentText = draft.trim();
                if (!contentText || startKeeperChat.isPending) {
                  return;
                }
                startKeeperChat.mutate(contentText);
              }}
            >
              <textarea
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                rows={3}
                placeholder={t("projectSessions.page.startPlaceholder")}
                className="w-full rounded-[1.25rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3 text-sm text-[var(--text-primary)] outline-none transition focus:border-[var(--border-strong)]"
              />
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="text-sm text-[var(--danger-primary)]">
                  {startKeeperChat.error instanceof Error ? startKeeperChat.error.message : ""}
                </div>
                <Button type="submit" className="w-full justify-center sm:w-auto" disabled={startKeeperChat.isPending || draft.trim().length === 0}>
                  {startKeeperChat.isPending ? t("projectSessions.page.starting") : t("projectSessions.page.startChat")}
                </Button>
              </div>
            </form>
          </Surface>
        )}

        <Surface className="space-y-5">
          <TableToolbar
            leading={(
              <div>
                <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("projectSessions.page.conversationHistory")}</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">{t("projectSessions.page.conversationHistoryDescription")}</p>
              </div>
            )}
            trailing={(
              <>
                <Chip tone="neutral">
                  {t(
                    totalSessions === 1
                      ? "projectSessions.page.sessionCountSingular"
                      : "projectSessions.page.sessionCount",
                    { count: formatDashboardNumber(language, totalSessions) },
                  )}
                </Chip>
                <Chip tone="neutral">{formatDashboardNumber(language, localSessions)} {t("projectSessions.page.local")}</Chip>
                {hasActiveFilters ? <Chip tone="warning">{t("projectSessions.page.filteredView")}</Chip> : null}
              </>
            )}
          >
            <SelectField
              label={t("projectSessions.page.source")}
              value={source}
              onChange={(event) => {
                setSource(event.target.value);
                setPage(1);
              }}
              options={sourceOptions}
              controlSize="sm"
            />
            <SelectField
              label={t("projectSessions.page.agent")}
              value={agentId}
              onChange={(event) => {
                setAgentId(event.target.value);
                setPage(1);
              }}
              options={agentOptions}
              controlSize="sm"
            />
            <div className="flex w-full items-end sm:w-auto">
              <Button
                variant="secondary"
                size="sm"
                className="w-full justify-center sm:w-auto"
                disabled={!hasActiveFilters}
                onClick={() => {
                  setSource("");
                  setAgentId("");
                  setPage(1);
                }}
              >
                {t("projectSessions.page.clearFilters")}
              </Button>
            </div>
          </TableToolbar>

          {!effectiveSessions || effectiveSessions.length === 0 ? (
            <EmptyState
              title={t("projectSessions.page.noSessionsTitle")}
              description={t("projectSessions.page.noSessionsDescription")}
              actions={hasActiveFilters ? (
                <>
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setSource("");
                      setAgentId("");
                      setPage(1);
                    }}
                  >
                    {t("projectSessions.page.clearFilters")}
                  </Button>
                  <ActionLink href={`/projects/${projectId}/local-chat`} variant="subtle">
                    {t("projectSessions.page.openLocalChat")}
                  </ActionLink>
                </>
              ) : (
                <ActionLink href={`/projects/${projectId}/local-chat`} variant="accent">
                  {t("projectSessions.page.openLocalChat")}
                </ActionLink>
              )}
            />
          ) : (
            <DataTable
              ariaLabel={t("projectSessions.page.ariaLabel")}
              columns={sessionColumns}
              rows={effectiveSessions}
              getRowKey={(session) => session.session_id}
            />
          )}

          {effectiveSessions && effectiveSessions.length > 0 ? (
            <TablePagination
              page={page}
              pageSize={PAGE_SIZE}
              total={paginationTotal}
              onPageChange={setPage}
              itemLabel={t("projectSessions.page.paginationLabel")}
            />
          ) : null}
        </Surface>
      </DashboardErrorBoundary>
    </ProjectWorkspaceShell>
  );
}

function SessionSourceBadge({ source, label }: { source: ConversationSessionListItem["source"]; label: string }) {
  const tones: Record<ConversationSessionListItem["source"], "neutral" | "success" | "warning"> = {
    feishu_private: "warning",
    feishu_group: "success",
    web_direct: "neutral",
    web_group: "neutral",
  };

  return <Chip tone={tones[source]}>{label}</Chip>;
}

function sourceLabel(
  source: ConversationSessionListItem["source"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  return t(`projectSessions.source.${source}` as never);
}

function formatSessionRole(role: string) {
  return role.charAt(0).toUpperCase() + role.slice(1);
}

function statusLabel(status: string, t: ReturnType<typeof useDashboardLanguage>["t"]) {
  const keyMap: Record<string, "projectSessions.status.active" | "projectSessions.status.archived" | "projectSessions.status.closed"> = {
    active: "projectSessions.status.active",
    archived: "projectSessions.status.archived",
    closed: "projectSessions.status.closed",
  };
  return keyMap[status] ? t(keyMap[status]) : status;
}
