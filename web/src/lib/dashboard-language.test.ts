import { describe, expect, it } from "vitest";
import {
  applyDashboardLanguageToDocument,
  getDashboardLanguageLabelForUi,
  getDashboardLanguageSourceLabelForUi,
  readDashboardLanguagePreference,
  resolveDashboardLanguage,
  translateDashboardText,
  writeDashboardLanguagePreference,
} from "@/lib/dashboard-language";
import { dashboardCatalogs } from "@/lib/i18n/dashboard-catalogs";

describe("dashboard language helpers", () => {
  it("resolves an explicit language without consulting the browser", () => {
    expect(resolveDashboardLanguage("zh-CN", ["en-US"]))
      .toEqual({ preference: "zh-CN", effective: "zh-CN", source: "explicit" });
  });

  it("uses the first supported browser language when the preference is system", () => {
    expect(resolveDashboardLanguage("system", ["fr-FR", "zh-Hans-CN", "en-US"]))
      .toEqual({ preference: "system", effective: "zh-CN", source: "browser" });
  });

  it("falls back to English when the browser list is unsupported", () => {
    expect(resolveDashboardLanguage("system", ["fr-FR", "de-DE"]))
      .toEqual({ preference: "system", effective: "en", source: "fallback" });
  });

  it("reads and writes the stored preference", () => {
    const storage = new Map<string, string>();
    const storageApi = {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => {
        storage.set(key, value);
      },
      removeItem: (key: string) => {
        storage.delete(key);
      },
    };

    expect(readDashboardLanguagePreference(storageApi)).toBe("system");

    writeDashboardLanguagePreference(storageApi, "zh-CN");
    expect(readDashboardLanguagePreference(storageApi)).toBe("zh-CN");

    writeDashboardLanguagePreference(storageApi, "system");
    expect(readDashboardLanguagePreference(storageApi)).toBe("system");
  });

  it("applies the resolved language to the html element", () => {
    const root = document.documentElement;

    applyDashboardLanguageToDocument(root, {
      preference: "system",
      effective: "zh-CN",
      source: "browser",
    });

    expect(root.lang).toBe("zh-CN");
    expect(root.dataset.dashboardLanguage).toBe("zh-CN");
    expect(root.dataset.dashboardLanguageSource).toBe("browser");
  });

  it("returns translated option and source labels for the current UI language", () => {
    expect(getDashboardLanguageLabelForUi("system", "zh-CN")).toBe("跟随浏览器默认语言");
    expect(getDashboardLanguageSourceLabelForUi("browser", "zh-CN")).toBe("浏览器默认值");
  });

  it("looks up translated dashboard copy by key", () => {
    expect(translateDashboardText("zh-CN", "route.projects")).toBe("项目");
    expect(translateDashboardText("en", "settings.languageTitle")).toBe("Language");
  });

  it("interpolates placeholder values in translated copy", () => {
    expect(
      translateDashboardText("en", "settings.signedInAs", { username: "terry", role: "pm" }),
    ).toBe("Signed in as terry (pm)");
  });

  it("keeps every locale catalog aligned with the English message keys", () => {
    const baseKeys = Object.keys(dashboardCatalogs.en.messages).sort();

    (Object.keys(dashboardCatalogs) as Array<keyof typeof dashboardCatalogs>).forEach((locale) => {
      expect(Object.keys(dashboardCatalogs[locale].messages).sort()).toEqual(baseKeys);
    });
  });
});
