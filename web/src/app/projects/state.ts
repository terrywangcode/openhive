export function hasActiveProjectFilters({
  query,
  statusFilter,
  keeperFilter,
}: {
  query: string;
  statusFilter: string;
  keeperFilter: string;
}) {
  return query.trim().length > 0 || statusFilter !== "all" || keeperFilter !== "all";
}
