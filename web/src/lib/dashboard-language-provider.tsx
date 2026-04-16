"use client";

import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  DASHBOARD_LANGUAGE_CHANGED_EVENT,
  applyDashboardLanguageToDocument,
  readDashboardLanguagePreference,
  resolveDashboardLanguage,
  translateDashboardText,
  type DashboardLanguageCode,
  type DashboardTranslationKey,
  type DashboardTranslationValues,
  type ResolvedDashboardLanguage,
} from "@/lib/dashboard-language";

type DashboardLanguageContextValue = {
  language: DashboardLanguageCode;
  resolvedLanguage: ResolvedDashboardLanguage;
  t: (key: DashboardTranslationKey, values?: DashboardTranslationValues) => string;
  applyLanguagePreference: (preference: ResolvedDashboardLanguage["preference"]) => void;
};

const DEFAULT_RESOLVED_LANGUAGE: ResolvedDashboardLanguage = {
  preference: "system",
  effective: "en",
  source: "fallback",
};

const DashboardLanguageContext = createContext<DashboardLanguageContextValue>({
  language: "en",
  resolvedLanguage: DEFAULT_RESOLVED_LANGUAGE,
  t: (key, values) => translateDashboardText("en", key, values),
  applyLanguagePreference: () => {},
});

export function DashboardLanguageProvider({
  children,
  initialResolvedLanguage = DEFAULT_RESOLVED_LANGUAGE,
}: {
  children: ReactNode;
  initialResolvedLanguage?: ResolvedDashboardLanguage;
}) {
  const [resolvedLanguage, setResolvedLanguage] = useState<ResolvedDashboardLanguage>(initialResolvedLanguage);

  useEffect(() => {
    const applyResolvedLanguage = (preference: ResolvedDashboardLanguage["preference"]) => {
      const nextResolvedLanguage = resolveDashboardLanguage(preference, window.navigator.languages);
      applyDashboardLanguageToDocument(document.documentElement, nextResolvedLanguage);
      setResolvedLanguage(nextResolvedLanguage);
    };

    const syncLanguagePreference = () => {
      try {
        const preference = readDashboardLanguagePreference(window.localStorage);
        applyResolvedLanguage(preference);
      } catch {
        applyDashboardLanguageToDocument(document.documentElement, DEFAULT_RESOLVED_LANGUAGE);
        setResolvedLanguage(DEFAULT_RESOLVED_LANGUAGE);
      }
    };

    syncLanguagePreference();
    window.addEventListener("storage", syncLanguagePreference);
    window.addEventListener(DASHBOARD_LANGUAGE_CHANGED_EVENT, syncLanguagePreference as EventListener);

    return () => {
      window.removeEventListener("storage", syncLanguagePreference);
      window.removeEventListener(DASHBOARD_LANGUAGE_CHANGED_EVENT, syncLanguagePreference as EventListener);
    };
  }, []);

  const value = useMemo<DashboardLanguageContextValue>(
    () => ({
      language: resolvedLanguage.effective,
      resolvedLanguage,
      t: (key, values) => translateDashboardText(resolvedLanguage.effective, key, values),
      applyLanguagePreference: (preference) => {
        if (typeof window === "undefined") {
          return;
        }

        const nextResolvedLanguage = resolveDashboardLanguage(preference, window.navigator.languages);
        applyDashboardLanguageToDocument(document.documentElement, nextResolvedLanguage);
        setResolvedLanguage(nextResolvedLanguage);
      },
    }),
    [resolvedLanguage],
  );

  return (
    <DashboardLanguageContext.Provider value={value}>
      {children}
    </DashboardLanguageContext.Provider>
  );
}

export function useDashboardLanguage() {
  return useContext(DashboardLanguageContext);
}
