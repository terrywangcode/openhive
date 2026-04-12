export const DASHBOARD_LANGUAGE_STORAGE_KEY = "openhive.dashboard.language";
export const DASHBOARD_LANGUAGE_CHANGED_EVENT = "openhive:dashboard-language-changed";

export const DASHBOARD_LANGUAGE_OPTIONS = [
  { value: "system", label: "Use browser default" },
  { value: "en", label: "English" },
  { value: "zh-CN", label: "Simplified Chinese" },
] as const;

export type DashboardLanguageCode = "en" | "zh-CN";
export type DashboardLanguagePreference = DashboardLanguageCode | "system";
export type DashboardLanguageSource = "explicit" | "browser" | "fallback";

export type ResolvedDashboardLanguage = {
  preference: DashboardLanguagePreference;
  effective: DashboardLanguageCode;
  source: DashboardLanguageSource;
};

export function readDashboardLanguagePreference(storage: Pick<Storage, "getItem">): DashboardLanguagePreference {
  const storedValue = storage.getItem(DASHBOARD_LANGUAGE_STORAGE_KEY);
  return parseDashboardLanguagePreference(storedValue);
}

export function writeDashboardLanguagePreference(
  storage: Pick<Storage, "setItem" | "removeItem">,
  preference: DashboardLanguagePreference,
): void {
  if (preference === "system") {
    storage.removeItem(DASHBOARD_LANGUAGE_STORAGE_KEY);
    return;
  }

  storage.setItem(DASHBOARD_LANGUAGE_STORAGE_KEY, preference);
}

export function dispatchDashboardLanguageChanged(target: Pick<Window, "dispatchEvent">): void {
  target.dispatchEvent(new Event(DASHBOARD_LANGUAGE_CHANGED_EVENT));
}

export function resolveDashboardLanguage(
  preference: DashboardLanguagePreference,
  browserLanguages: readonly string[],
): ResolvedDashboardLanguage {
  if (preference !== "system") {
    return {
      preference,
      effective: preference,
      source: "explicit",
    };
  }

  const browserLanguage = pickSupportedDashboardLanguage(browserLanguages);
  if (browserLanguage) {
    return {
      preference,
      effective: browserLanguage,
      source: "browser",
    };
  }

  return {
    preference,
    effective: "en",
    source: "fallback",
  };
}

export function getDashboardLanguageLabel(language: DashboardLanguagePreference): string {
  return DASHBOARD_LANGUAGE_OPTIONS.find((option) => option.value === language)?.label ?? "English";
}

export function getDashboardLanguageSourceLabel(source: DashboardLanguageSource): string {
  if (source === "explicit") {
    return "Saved preference";
  }
  if (source === "browser") {
    return "Browser default";
  }
  return "English fallback";
}

export function applyDashboardLanguageToDocument(root: HTMLElement, resolved: ResolvedDashboardLanguage): void {
  root.lang = resolved.effective;
  root.dataset.dashboardLanguage = resolved.effective;
  root.dataset.dashboardLanguageSource = resolved.source;
}

function pickSupportedDashboardLanguage(browserLanguages: readonly string[]): DashboardLanguageCode | null {
  for (const language of browserLanguages) {
    const normalized = normalizeDashboardLanguageCode(language);
    if (normalized) {
      return normalized;
    }
  }

  return null;
}

function parseDashboardLanguagePreference(value: string | null): DashboardLanguagePreference {
  if (value === "en" || value === "zh-CN") {
    return value;
  }

  return "system";
}

function normalizeDashboardLanguageCode(language: string): DashboardLanguageCode | null {
  const normalized = language.toLowerCase();

  if (normalized.startsWith("zh")) {
    return "zh-CN";
  }

  if (normalized.startsWith("en")) {
    return "en";
  }

  return null;
}
