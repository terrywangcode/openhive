"use client";

import Link from "next/link";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { Surface } from "@/components/ui/surface";
import type { ConversationMessageItem } from "@/types/api";

export function ConversationTranscript({
  messages,
  projectId,
}: {
  messages: ConversationMessageItem[];
  projectId?: string;
}) {
  if (messages.length === 0) {
    return (
      <EmptyState
        title="No messages in this session yet."
        description="Keeper, Scout, and tool replies will appear here once the conversation starts."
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
              {message.sender_name ?? fallbackSender(message.role)}
            </span>
            <span className="text-[var(--text-tertiary)]">•</span>
            <time className="text-[var(--text-secondary)]">{new Date(message.created_at).toLocaleString()}</time>
            {message.trace_id ? (
              <>
                <span className="text-[var(--text-tertiary)]">•</span>
                <span className="font-mono text-[var(--text-secondary)]">trace {message.trace_id}</span>
              </>
            ) : null}
            {message.run_id && projectId ? (
              <>
                <span className="text-[var(--text-tertiary)]">•</span>
                <Link
                  href={`/projects/${projectId}/runs/${message.run_id}`}
                  className="font-mono text-[var(--text-secondary)] underline decoration-dotted underline-offset-2 hover:text-[var(--text-primary)]"
                >
                  run {message.run_id}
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
  const tones: Record<string, "neutral" | "accent" | "warning" | "info"> = {
    user: "info",
    assistant: "accent",
    tool: "neutral",
    system: "warning",
  };

  return <Chip tone={tones[role] ?? "neutral"}>{role}</Chip>;
}

function fallbackSender(role: string) {
  if (role === "assistant") return "Agent";
  if (role === "tool") return "Tool";
  if (role === "system") return "System";
  return "User";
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
