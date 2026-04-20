export function isPublicDashboardPath(pathname: string): boolean {
  return pathname === "/login" || pathname === "/activate" || pathname === "/dashboard-healthz";
}
