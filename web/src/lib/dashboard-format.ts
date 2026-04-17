import type { DashboardLanguageCode } from "@/lib/dashboard-language";

function getIntlLocale(language: DashboardLanguageCode): string {
  return language === "zh-CN" ? "zh-CN" : "en-US";
}

export function formatDashboardNumber(language: DashboardLanguageCode, value: number): string {
  return new Intl.NumberFormat(getIntlLocale(language)).format(value);
}

export function formatDashboardCurrency(
  language: DashboardLanguageCode,
  value: number | null | undefined,
  currency = "USD",
): string {
  if (value == null) {
    return "-";
  }

  return new Intl.NumberFormat(getIntlLocale(language), {
    style: "currency",
    currency,
  }).format(value);
}

export function formatDashboardDateTime(language: DashboardLanguageCode, value: string): string {
  return new Date(value).toLocaleString(getIntlLocale(language));
}

export function formatDashboardTime(language: DashboardLanguageCode, value: string): string {
  return new Date(value).toLocaleTimeString(getIntlLocale(language));
}

export function formatDashboardDate(language: DashboardLanguageCode, value: string): string {
  return new Date(value).toLocaleDateString(getIntlLocale(language), {
    month: "short",
    day: "numeric",
  });
}

export function formatDashboardRelativeTime(language: DashboardLanguageCode, value: string): string {
  const formatter = new Intl.RelativeTimeFormat(getIntlLocale(language), { numeric: "auto" });
  const deltaMs = Date.now() - new Date(value).getTime();
  const deltaMinutes = Math.max(1, Math.round(deltaMs / 60000));

  if (deltaMinutes < 60) {
    return formatter.format(-deltaMinutes, "minute");
  }

  const deltaHours = Math.round(deltaMinutes / 60);
  if (deltaHours < 24) {
    return formatter.format(-deltaHours, "hour");
  }

  const deltaDays = Math.round(deltaHours / 24);
  return formatter.format(-deltaDays, "day");
}

export function formatDashboardRelativeTargetTime(language: DashboardLanguageCode, value: string): string {
  const formatter = new Intl.RelativeTimeFormat(getIntlLocale(language), { numeric: "auto" });
  const deltaMs = new Date(value).getTime() - Date.now();
  const absoluteMinutes = Math.round(Math.abs(deltaMs) / 60000);

  if (absoluteMinutes < 60) {
    return formatter.format(Math.round(deltaMs / 60000), "minute");
  }

  const absoluteHours = Math.round(absoluteMinutes / 60);
  if (absoluteHours < 24) {
    return formatter.format(Math.round(deltaMs / 3600000), "hour");
  }

  const absoluteDays = Math.round(absoluteHours / 24);
  return formatter.format(Math.round(deltaMs / 86400000), "day");
}
