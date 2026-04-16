import { cookies, headers } from "next/headers";
import {
  parseAcceptLanguageHeader,
  parseDashboardLanguageCookieValue,
  resolveDashboardLanguage,
  type ResolvedDashboardLanguage,
} from "@/lib/dashboard-language";

export async function getServerResolvedDashboardLanguage(): Promise<ResolvedDashboardLanguage> {
  const [cookieStore, headerStore] = await Promise.all([cookies(), headers()]);
  const preference = parseDashboardLanguageCookieValue(
    cookieStore.get("openhive_dashboard_language")?.value,
  );
  const requestLanguages = parseAcceptLanguageHeader(headerStore.get("accept-language"));
  return resolveDashboardLanguage(preference, requestLanguages);
}
