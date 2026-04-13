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
import { TableToolbar } from "@/components/ui/table-toolbar";
import { projectsApi } from "@/lib/api";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { getSampleSessionListItems, SAMPLE_AUDIT_PATH } from "@/lib/sample-workspace";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";
import { SampleSessionsIntro } from "../sample-workspace-sections";
import type { ConversationSessionListItem } from "@/types/api";

const SESSION_SOURCE_OPTIONS = [
  { value: "", label: "All sources" },
  { value: "feishu_private", label: "Feishu DM" },
  { value: "feishu_group", label: "Feishu Group" },
  { value: "web_direct", label: "Local Chat DM" },
  { value: "web_group", label: "Local Chat Room" },
] as const;

export default function ProjectSessionsPage() {
  const params = useParams();
  const router = useRouter();
  const queryClient = useQueryClient();
  const projectId = params.id as string;
  const { language } = useDashboardLanguage();
  const { sampleWorkspace } = useSampleWorkspaceState(projectId, language);
  const [source, setSource] = useState<string>("");
  const [agentId, setAgentId] = useState<string>("");
  const [draft, setDraft] = useState("");

  const { data: project, isPending: projectPending, error: projectError } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    enabled: !sampleWorkspace,
  });

  const { data: sessions, isPending: sessionsPending, error: sessionsError } = useQuery({
    queryKey: ["project-sessions", projectId, source, agentId],
    queryFn: () =>
      projectsApi.listSessions(projectId, {
        source: source || undefined,
        agentId: agentId || undefined,
        limit: 100,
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
  const effectiveSessions = sampleWorkspace
    ? getSampleSessionListItems(sampleWorkspace).filter((session) => (
      (source.length === 0 || session.source === source)
      && (agentId.length === 0 || session.agent_id === agentId)
    ))
    : sessions;

  const sessionColumns = useMemo<DataTableColumn<ConversationSessionListItem>[]>(
    () => [
      {
        key: "conversation",
        header: "Conversation",
        width: "w-[34%] min-w-[15rem]",
        renderCell: (session) => (
          <DataCellText
            primary={getSessionCounterparty(session)}
            secondary={`${formatSessionRole(session.agent_role)} · ${session.agent_id}`}
            primaryTruncate
            secondaryTruncate
            secondaryMono
          />
        ),
      },
      {
        key: "source",
        header: "Source",
        width: "w-[16%] min-w-[9rem]",
        renderCell: (session) => (
          <div className="space-y-2">
            <SessionSourceBadge source={session.source} />
            <div className="text-xs text-[var(--text-secondary)]">{session.status}</div>
          </div>
        ),
      },
      {
        key: "activity",
        header: "Activity",
        width: "w-[24%] min-w-[12rem]",
        renderCell: (session) => (
          <DataCellText
            primary={`Last active ${formatDateTime(session.last_message_at)}`}
            secondary={`Started ${formatDateTime(session.started_at)}`}
          />
        ),
      },
      {
        key: "messages",
        header: "Messages",
        width: "w-[14%] min-w-[10rem]",
        renderCell: (session) => (
          <DataCellText
            primary={`${session.message_count} message${session.message_count === 1 ? "" : "s"}`}
            secondary={session.last_trace_id ? `trace ${session.last_trace_id}` : "No trace yet"}
            secondaryTruncate
            secondaryMono
          />
        ),
      },
      {
        key: "open",
        header: "Open",
        width: "w-[12%] min-w-[8rem]",
        renderCell: (session) => (
          <ActionLink href={`/projects/${projectId}/sessions/${session.session_id}`}>Open transcript</ActionLink>
        ),
      },
    ],
    [projectId],
  );

  if ((!sampleWorkspace && projectPending) || (!sampleWorkspace && sessionsPending)) {
    return (
      <PageLoader
        title="Loading project sessions"
        description="Preparing Keeper and Scout conversation history for this project."
      />
    );
  }

  if (projectError || sessionsError || !effectiveProject) {
    return (
      <EmptyState
        title="Failed to load sessions"
        description="Project conversation history could not be loaded."
        tone="danger"
      />
    );
  }

  const agentOptions = [
    { value: "", label: "All agents" },
    ...effectiveProject.agents.map((agent) => ({
      value: agent.agent_id,
      label: `${formatSessionRole(agent.agent_type)} · ${agent.agent_id}`,
    })),
  ];
  const totalSessions = effectiveSessions?.length ?? 0;
  const localSessions = effectiveSessions?.filter((session) => session.source.startsWith("web_")).length ?? 0;

  return (
    <ProjectWorkspaceShell
      project={effectiveProject}
      projectId={projectId}
      title={effectiveProject.project_name}
      subtitle={sampleWorkspace
        ? "Review the conversations that led to the sample change proposal."
        : "Review Keeper and Scout session records, then open the exact conversation you need."}
      actions={sampleWorkspace ? <ActionLink href={SAMPLE_AUDIT_PATH}>Open audit</ActionLink> : <ActionLink href={`/projects/${projectId}/local-chat`}>Open Local Chat</ActionLink>}
    >
      <DashboardErrorBoundary
        title="Sessions surface unavailable"
        description="A session widget failed while rendering. Try again to restore this project view."
        resetKey={`${projectId}:${source}:${agentId}`}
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
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">Start a Keeper session</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Create a Keeper session here when you want a quick direct exchange without leaving the project.
            </p>
          </div>
          <Chip tone="neutral">Opens session after first reply</Chip>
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
            placeholder="Ask Keeper to review a change, explain a run trace, or sketch a Scout plan..."
            className="w-full rounded-[1.25rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3 text-sm text-[var(--text-primary)] outline-none transition focus:border-[var(--border-strong)]"
          />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-sm text-[var(--danger-primary)]">
              {startKeeperChat.error instanceof Error ? startKeeperChat.error.message : ""}
            </div>
            <Button type="submit" disabled={startKeeperChat.isPending || draft.trim().length === 0}>
              {startKeeperChat.isPending ? "Starting..." : "Start chat"}
            </Button>
          </div>
        </form>
      </Surface>
      )}

      <Surface className="space-y-5">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">Conversation history</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Filter by source or agent, then open the exact Keeper or Scout conversation you need.
              </p>
            </div>
          )}
          trailing={(
            <>
              <Chip tone="neutral">{totalSessions} session{totalSessions === 1 ? "" : "s"}</Chip>
              <Chip tone="neutral">{localSessions} local</Chip>
            </>
          )}
        >
          <SelectField
            label="Source"
            value={source}
            onChange={(event) => setSource(event.target.value)}
            options={SESSION_SOURCE_OPTIONS.map((option) => ({ ...option }))}
            controlSize="sm"
          />
          <SelectField
            label="Agent"
            value={agentId}
            onChange={(event) => setAgentId(event.target.value)}
            options={agentOptions}
            controlSize="sm"
          />
          <div className="flex items-end">
            <Button
              variant="secondary"
              size="sm"
              disabled={source.length === 0 && agentId.length === 0}
              onClick={() => {
                setSource("");
                setAgentId("");
              }}
            >
              Clear filters
            </Button>
          </div>
        </TableToolbar>

        {!effectiveSessions || effectiveSessions.length === 0 ? (
          <EmptyState
            title="No stored sessions yet"
            description="New Keeper and Scout sessions appear here automatically after Local Chat or connected-channel activity begins."
          />
        ) : (
          <DataTable
            ariaLabel="Project sessions"
            columns={sessionColumns}
            rows={effectiveSessions}
            getRowKey={(session) => session.session_id}
          />
        )}
      </Surface>
      </DashboardErrorBoundary>
    </ProjectWorkspaceShell>
  );
}

function SessionSourceBadge({ source }: { source: ConversationSessionListItem["source"] }) {
  const tones: Record<ConversationSessionListItem["source"], "neutral" | "success" | "warning"> = {
    feishu_private: "warning",
    feishu_group: "success",
    web_direct: "neutral",
    web_group: "neutral",
  };

  return <Chip tone={tones[source]}>{formatSessionSource(source)}</Chip>;
}

function getSessionCounterparty(session: ConversationSessionListItem) {
  return session.counterparty_name ?? session.counterparty_id ?? session.group_id ?? "Unknown counterparty";
}

function formatSessionSource(source: ConversationSessionListItem["source"]) {
  const labels: Record<ConversationSessionListItem["source"], string> = {
    feishu_private: "Feishu DM",
    feishu_group: "Feishu Group",
    web_direct: "Local Chat DM",
    web_group: "Local Chat Room",
  };
  return labels[source];
}

function formatSessionRole(role: string) {
  return role.charAt(0).toUpperCase() + role.slice(1);
}

function formatDateTime(value: string) {
  return new Date(value).toLocaleString();
}
