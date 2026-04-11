import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import type { AgentStatus } from "@/types/api";

const STATUS_LABEL: Record<AgentStatus["status"], string> = {
  active: "Active",
  idle: "Idle",
  error: "Error",
  stopped: "Stopped",
};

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
  if (showLabel) {
    return <StatusBadge label={STATUS_LABEL[status]} tone={STATUS_TONE[status]} />;
  }

  return (
    <span className="inline-flex items-center" aria-label={STATUS_LABEL[status]}>
      <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${STATUS_DOT[status]}`} />
    </span>
  );
}

interface AgentCardProps {
  agent: AgentStatus;
}

export function AgentCard({ agent }: AgentCardProps) {
  const typeLabel = agent.agent_type.charAt(0).toUpperCase() + agent.agent_type.slice(1);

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
