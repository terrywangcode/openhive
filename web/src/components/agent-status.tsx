import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { AgentStatus } from "@/types/api";

const STATUS_TONE: Record<AgentStatus["status"], "success" | "warning" | "danger" | "neutral"> = {
  active: "success",
  idle: "warning",
  error: "danger",
  stopped: "neutral",
};

const STATUS_DOT: Record<AgentStatus["status"], string> = {
  active: "bg-emerald-500",
  idle: "bg-amber-500",
  error: "bg-rose-500",
  stopped: "bg-[var(--text-tertiary)]",
};

interface AgentStatusBadgeProps {
  status: AgentStatus["status"];
  showLabel?: boolean;
}

export function AgentStatusBadge({
  status,
  showLabel = true,
}: AgentStatusBadgeProps) {
  const { t } = useDashboardLanguage();
  const statusLabel = formatAgentStatusLabel(status, t);

  if (showLabel) {
    return <StatusBadge label={statusLabel} tone={STATUS_TONE[status]} />;
  }

  return (
    <span className="inline-flex items-center" aria-label={statusLabel}>
      <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${STATUS_DOT[status]}`} />
    </span>
  );
}

interface AgentCardProps {
  agent: AgentStatus;
}

export function AgentCard({ agent }: AgentCardProps) {
  const { t } = useDashboardLanguage();
  const typeLabel = formatAgentTypeLabel(agent.agent_type, t);

  return (
    <Surface as="article" padding="compact" className="h-full">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {typeLabel}
          </div>
          <div className="mt-1 truncate font-mono text-sm text-[var(--text-primary)]">{agent.agent_id}</div>
        </div>
        <AgentStatusBadge status={agent.status} />
      </div>
      {agent.error_message ? (
        <div role="alert" className="mt-3 rounded-2xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {agent.error_message}
        </div>
      ) : null}
    </Surface>
  );
}

function formatAgentStatusLabel(
  status: AgentStatus["status"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<AgentStatus["status"], string> = {
    active: t("projectCommon.agentStatus.active"),
    idle: t("projectCommon.agentStatus.idle"),
    error: t("projectCommon.agentStatus.error"),
    stopped: t("projectCommon.agentStatus.stopped"),
  };
  return labels[status];
}

function formatAgentTypeLabel(
  agentType: AgentStatus["agent_type"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  const labels: Record<AgentStatus["agent_type"], string> = {
    keeper: t("projectCommon.agentType.keeper"),
    scout: t("projectCommon.agentType.scout"),
    forager: t("projectCommon.agentType.forager"),
  };
  return labels[agentType];
}
