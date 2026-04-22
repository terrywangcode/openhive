export function hasActiveExtensionFilters({
  typeFilter,
  sourceFilter,
  trustFilter,
  searchQuery,
}: {
  typeFilter: string;
  sourceFilter: string;
  trustFilter: string;
  searchQuery: string;
}) {
  return (
    typeFilter.length > 0 ||
    sourceFilter.length > 0 ||
    trustFilter.length > 0 ||
    searchQuery.trim().length > 0
  );
}
