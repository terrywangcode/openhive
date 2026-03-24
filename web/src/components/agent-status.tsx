import type { AgentStatus } from "@/types/api";

const STATUS_DOT: Record<AgentStatus["status"], string> = {
  active: "bg-green-500",
  idle: "bg-yellow-400",
  error: "bg-red-500",
  stopped: "bg-gray-400",
};

const STATUS_LABEL: Record<AgentStatus["status"], string> = {
  active: "Active",
  idle: "Idle",
  error: "Error",
  stopped: "Stopped",
};

interface AgentStatusBadgeProps {
  status: AgentStatus["status"];
  showLabel?: boolean;
}

export function AgentStatusBadge({
  status,
  showLabel = true,
}: AgentStatusBadgeProps) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        className={`inline-block w-2 h-2 rounded-full ${STATUS_DOT[status]}`}
        aria-hidden="true"
      />
      {showLabel && (
        <span className="text-sm text-gray-600">{STATUS_LABEL[status]}</span>
      )}
    </span>
  );
}

interface AgentCardProps {
  agent: AgentStatus;
}

export function AgentCard({ agent }: AgentCardProps) {
  const typeLabel =
    agent.agent_type.charAt(0).toUpperCase() + agent.agent_type.slice(1);

  return (
    <div className="border rounded-lg p-4 bg-white">
      <div className="flex justify-between items-start mb-2">
        <div>
          <div className="text-xs font-medium text-gray-500 uppercase tracking-wide">
            {typeLabel}
          </div>
          <div className="font-mono text-sm text-gray-800 mt-0.5 truncate max-w-[180px]">
            {agent.agent_id}
          </div>
        </div>
        <AgentStatusBadge status={agent.status} />
      </div>
      {agent.error_message && (
        <div className="mt-2 text-xs text-red-600 bg-red-50 rounded px-2 py-1">
          {agent.error_message}
        </div>
      )}
    </div>
  );
}
