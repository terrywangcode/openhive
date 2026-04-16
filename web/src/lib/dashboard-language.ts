import { dashboardCatalogs } from "@/lib/i18n/dashboard-catalogs";

export const DASHBOARD_LANGUAGE_STORAGE_KEY = "openhive.dashboard.language";
export const DASHBOARD_LANGUAGE_COOKIE_KEY = "openhive_dashboard_language";
export const DASHBOARD_LANGUAGE_CHANGED_EVENT = "openhive:dashboard-language-changed";

export type DashboardLanguageCode = keyof typeof dashboardCatalogs;
export type DashboardLanguagePreference = DashboardLanguageCode | "system";
export type DashboardLanguageSource = keyof (typeof dashboardCatalogs)["en"]["sourceLabels"];
export type DashboardTranslationKey = keyof (typeof dashboardCatalogs)["en"]["messages"];
export type DashboardTranslationValues = Record<string, string | number>;

export type ResolvedDashboardLanguage = {
  preference: DashboardLanguagePreference;
  effective: DashboardLanguageCode;
  source: DashboardLanguageSource;
};

export const DASHBOARD_LANGUAGE_OPTIONS = [
  { value: "system" as const },
  { value: "en" as const },
  { value: "zh-CN" as const },
] as const;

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

export function writeDashboardLanguagePreferenceCookie(
  documentTarget: Pick<Document, "cookie">,
  preference: DashboardLanguagePreference,
): void {
  if (preference === "system") {
    documentTarget.cookie = `${DASHBOARD_LANGUAGE_COOKIE_KEY}=; path=/; max-age=0; samesite=lax`;
    return;
  }

  documentTarget.cookie = `${DASHBOARD_LANGUAGE_COOKIE_KEY}=${encodeURIComponent(preference)}; path=/; max-age=31536000; samesite=lax`;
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
  return getDashboardLanguageLabelForUi(language, "en");
}

export function getDashboardLanguageSourceLabel(source: DashboardLanguageSource): string {
  return getDashboardLanguageSourceLabelForUi(source, "en");
}

export function getDashboardLanguageLabelForUi(
  language: DashboardLanguagePreference,
  uiLanguage: DashboardLanguageCode,
): string {
  return dashboardCatalogs[uiLanguage].languageLabels[language];
}

export function getDashboardLanguageSourceLabelForUi(
  source: DashboardLanguageSource,
  uiLanguage: DashboardLanguageCode,
): string {
  return dashboardCatalogs[uiLanguage].sourceLabels[source];
}

export function translateDashboardText(
  language: DashboardLanguageCode,
  key: DashboardTranslationKey,
  values?: DashboardTranslationValues,
): string {
  const template = dashboardCatalogs[language].messages[key];
  if (!values) {
    return template;
  }

  return template.replace(/\{(\w+)\}/g, (match, name: string) => {
    const value = values[name];
    return value == null ? match : String(value);
  });
}

export function applyDashboardLanguageToDocument(root: HTMLElement, resolved: ResolvedDashboardLanguage): void {
  root.lang = resolved.effective;
  root.dataset.dashboardLanguage = resolved.effective;
  root.dataset.dashboardLanguageSource = resolved.source;
}

export function parseDashboardLanguagePreference(value: string | null): DashboardLanguagePreference {
  if (value === "en" || value === "zh-CN") {
    return value;
  }

  return "system";
}

export function parseDashboardLanguageCookieValue(value: string | null | undefined): DashboardLanguagePreference {
  return parseDashboardLanguagePreference(value ? decodeURIComponent(value) : null);
}

export function parseAcceptLanguageHeader(value: string | null | undefined): string[] {
  if (!value) {
    return [];
  }

  return value
    .split(",")
    .map((segment) => segment.split(";")[0]?.trim())
    .filter((segment): segment is string => Boolean(segment));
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
