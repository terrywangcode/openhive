import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DashboardLanguageProvider, useDashboardLanguage } from "@/lib/dashboard-language-provider";

function LanguagePreviewHarness() {
  const { language, t, applyLanguagePreference } = useDashboardLanguage();

  return (
    <div>
      <p>{language}</p>
      <p>{t("settings.languageTitle")}</p>
      <button type="button" onClick={() => applyLanguagePreference("zh-CN")}>
        Switch to zh-CN
      </button>
    </div>
  );
}

describe("DashboardLanguageProvider", () => {
  it("updates dashboard copy immediately when the selected language changes", async () => {
    render(
      <DashboardLanguageProvider>
        <LanguagePreviewHarness />
      </DashboardLanguageProvider>,
    );

    expect(screen.getByText("en")).toBeInTheDocument();
    expect(screen.getByText("Language")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Switch to zh-CN" }));

    expect(screen.getByText("zh-CN")).toBeInTheDocument();
    expect(screen.getByText("语言")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("zh-CN");
  });
});
