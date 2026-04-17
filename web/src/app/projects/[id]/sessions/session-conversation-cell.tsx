"use client";

import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ConversationSessionListItem } from "@/types/api";

export function SessionConversationCell({ session }: { session: ConversationSessionListItem }) {
  const { t } = useDashboardLanguage();

  return (
    <div className="min-w-0">
      <p className="text-sm font-medium leading-5 text-[var(--text-primary)] [overflow-wrap:anywhere]">
        {getSessionCounterparty(session, t)}
      </p>
      <p className="mt-1 break-all font-mono text-xs leading-5 text-[var(--text-secondary)]">
        {formatSessionRole(session.agent_role)} · {session.agent_id}
      </p>
    </div>
  );
}

function getSessionCounterparty(
  session: ConversationSessionListItem,
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  return session.counterparty_name ?? session.counterparty_id ?? session.group_id ?? t("projectSessions.page.unknownCounterparty");
}

function formatSessionRole(role: string) {
  return role.charAt(0).toUpperCase() + role.slice(1);
}
