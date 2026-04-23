export function hasSessionFilters({
  source,
  agentId,
}: {
  source: string;
  agentId: string;
}) {
  return source.length > 0 || agentId.length > 0;
}

export function hasRunFilters({
  agentId,
  status,
}: {
  agentId: string;
  status: string;
}) {
  return agentId.length > 0 || status.length > 0;
}
