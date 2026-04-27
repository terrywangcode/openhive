export function hasActiveProjectFilters({
  query,
  keeperFilter,
}: {
  query: string;
  keeperFilter: string;
}) {
  return query.trim().length > 0 || keeperFilter !== "all";
}
