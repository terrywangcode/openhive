"use client";

import Link from "next/link";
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
      <div className="bg-white border rounded-xl p-8 text-center text-sm text-gray-400">
        No messages in this session yet.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {messages.map((message) => (
        <article
          key={message.message_id}
          className={`rounded-2xl border px-4 py-3 shadow-sm ${
            message.role === "assistant"
              ? "bg-amber-50/70 border-amber-200"
              : message.role === "tool"
                ? "bg-slate-50 border-slate-200"
                : "bg-white border-gray-200"
          }`}
        >
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <RoleBadge role={message.role} />
            <span className="font-medium text-gray-700">
              {message.sender_name ?? fallbackSender(message.role)}
            </span>
            <span className="text-gray-300">•</span>
            <time className="text-gray-500">
              {new Date(message.created_at).toLocaleString()}
            </time>
            {message.trace_id && (
              <>
                <span className="text-gray-300">•</span>
                <span className="font-mono text-gray-500">trace {message.trace_id}</span>
              </>
            )}
            {message.run_id && projectId && (
              <>
                <span className="text-gray-300">•</span>
                <Link
                  href={`/projects/${projectId}/runs/${message.run_id}`}
                  className="font-mono text-gray-500 underline decoration-dotted underline-offset-2 hover:text-gray-700"
                >
                  run {message.run_id}
                </Link>
              </>
            )}
          </div>

          <div className="mt-3 whitespace-pre-wrap break-words text-sm leading-6 text-gray-800">
            {message.content_text}
          </div>
        </article>
      ))}
    </div>
  );
}

function RoleBadge({ role }: { role: string }) {
  const styles: Record<string, string> = {
    user: "bg-blue-100 text-blue-800",
    assistant: "bg-amber-100 text-amber-800",
    tool: "bg-slate-200 text-slate-700",
    system: "bg-purple-100 text-purple-800",
  };

  return (
    <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${styles[role] ?? "bg-gray-100 text-gray-700"}`}>
      {role}
    </span>
  );
}

function fallbackSender(role: string) {
  if (role === "assistant") return "Agent";
  if (role === "tool") return "Tool";
  if (role === "system") return "System";
  return "User";
}
