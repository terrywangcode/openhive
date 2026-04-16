"use client";

import Link from "next/link";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { Surface } from "@/components/ui/surface";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardDateTime } from "@/lib/dashboard-format";
import type { ConversationMessageItem } from "@/types/api";

export function ConversationTranscript({
  messages,
  projectId,
}: {
  messages: ConversationMessageItem[];
  projectId?: string;
}) {
  const { language, t } = useDashboardLanguage();

  if (messages.length === 0) {
    return (
      <EmptyState
        title={t("conversation.emptyTitle")}
        description={t("conversation.emptyDescription")}
      />
    );
  }

  return (
    <div className="space-y-4">
      {messages.map((message) => (
        <Surface
          key={message.message_id}
          as="article"
          tone={getMessageTone(message.role)}
          padding="compact"
          className="space-y-3 shadow-none"
        >
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <RoleBadge role={message.role} />
            <span className="font-medium text-[var(--text-primary)]">
              {message.sender_name ?? fallbackSender(message.role, t)}
            </span>
            <span className="text-[var(--text-tertiary)]">•</span>
            <time className="text-[var(--text-secondary)]">{formatDashboardDateTime(language, message.created_at)}</time>
            {message.trace_id ? (
              <>
                <span className="text-[var(--text-tertiary)]">•</span>
                <span className="font-mono text-[var(--text-secondary)]">{t("conversation.trace")} {message.trace_id}</span>
              </>
            ) : null}
            {message.run_id && projectId ? (
              <>
                <span className="text-[var(--text-tertiary)]">•</span>
                <Link
                  href={`/projects/${projectId}/runs/${message.run_id}`}
                  className="font-mono text-[var(--text-secondary)] underline decoration-dotted underline-offset-2 hover:text-[var(--text-primary)]"
                >
                  {t("conversation.run")} {message.run_id}
                </Link>
              </>
            ) : null}
          </div>

          <div className="whitespace-pre-wrap break-words text-sm leading-6 text-[var(--text-primary)]">
            {message.content_text}
          </div>
        </Surface>
      ))}
    </div>
  );
}

function RoleBadge({ role }: { role: string }) {
  const { t } = useDashboardLanguage();
  const tones: Record<string, "neutral" | "accent" | "warning" | "info"> = {
    user: "info",
    assistant: "accent",
    tool: "neutral",
    system: "warning",
  };

  const labelKeys = {
    user: "conversation.role.user",
    assistant: "conversation.role.assistant",
    tool: "conversation.role.tool",
    system: "conversation.role.system",
  } as const;

  return <Chip tone={tones[role] ?? "neutral"}>{t(labelKeys[role as keyof typeof labelKeys] ?? "conversation.role.user")}</Chip>;
}

function fallbackSender(
  role: string,
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labelKeys = {
    user: "conversation.sender.user",
    assistant: "conversation.sender.assistant",
    tool: "conversation.sender.tool",
    system: "conversation.sender.system",
  } as const;

  return t(labelKeys[role as keyof typeof labelKeys] ?? "conversation.sender.user");
}

function getMessageTone(role: string): "default" | "muted" | "tint" {
  if (role === "assistant") {
    return "tint";
  }
  if (role === "tool") {
    return "muted";
  }
  return "default";
}
