import { expect, test, type Page } from "@playwright/test";
import { mkdir, writeFile } from "node:fs/promises";
import { loginAs } from "./helpers";

type DesignTarget = {
  name: string;
  path: string;
  maxWords: number;
};

type DesignMetrics = {
  url: string;
  h1: string | null;
  hasDashboardShell: boolean;
  touchTargetsUnder44: Array<{ tag: string; text: string; w: number; h: number }>;
  interactiveCount: number;
  bodyWordCount: number;
  scrollWidth: number;
  clientWidth: number;
  horizontalOverflow: boolean;
  viewport: { w: number; h: number };
};

const ARTIFACT_ROOT = "../.artifacts/design-regression";
const MOBILE_VIEWPORT = { width: 390, height: 844 };
const MOBILE_TARGETS: DesignTarget[] = [
  { name: "projects", path: "/projects", maxWords: 280 },
  { name: "project-detail", path: "/projects/proj-001", maxWords: 350 },
  { name: "project-settings", path: "/projects/proj-001/settings", maxWords: 450 },
  { name: "extensions", path: "/extensions", maxWords: 550 },
  { name: "settings", path: "/settings", maxWords: 150 },
  { name: "audit", path: "/audit", maxWords: 160 },
  { name: "admin", path: "/admin", maxWords: 160 },
];

async function collectDesignMetrics(page: Page): Promise<DesignMetrics> {
  return page.evaluate(() => {
    const interactive = [...document.querySelectorAll("a,button,input,select,textarea,[role=button]")]
      .map((el) => {
        const rect = el.getBoundingClientRect();
        return {
          tag: el.tagName,
          text: (el.textContent || el.getAttribute("aria-label") || "").trim().replace(/\s+/g, " ").slice(0, 80),
          w: Math.round(rect.width),
          h: Math.round(rect.height),
          visible: rect.width > 0 && rect.height > 0,
        };
      })
      .filter((item) => item.visible);

    return {
      url: location.href,
      h1: document.querySelector("h1")?.textContent?.trim() ?? null,
      hasDashboardShell: Boolean(document.querySelector('[data-testid="dashboard-shell"]')),
      touchTargetsUnder44: interactive
        .filter((item) => item.w < 44 || item.h < 44)
        .map(({ tag, text, w, h }) => ({ tag, text, w, h })),
      interactiveCount: interactive.length,
      bodyWordCount: document.body.innerText.trim().split(/\s+/).filter(Boolean).length,
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth,
      horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
      viewport: { w: innerWidth, h: innerHeight },
    };
  });
}

test.describe("Dashboard design regression gates", () => {
  test("keeps mobile dashboard routes scannable, tappable, and overflow-free", async ({ page }) => {
    test.setTimeout(120_000);
    await mkdir(`${ARTIFACT_ROOT}/metrics`, { recursive: true });
    await mkdir(`${ARTIFACT_ROOT}/screenshots`, { recursive: true });

    for (const target of MOBILE_TARGETS) {
      await page.setViewportSize(MOBILE_VIEWPORT);
      await loginAs(page);
      await page.goto(target.path, { waitUntil: "domcontentloaded" });
      await expect(page.getByTestId("dashboard-shell")).toBeVisible({ timeout: 10_000 });
      await page.waitForLoadState("networkidle").catch(() => undefined);

      const metrics = await collectDesignMetrics(page);
      await writeFile(`${ARTIFACT_ROOT}/metrics/${target.name}-mobile.json`, JSON.stringify(metrics, null, 2));
      await page.screenshot({ path: `${ARTIFACT_ROOT}/screenshots/${target.name}-mobile.png`, fullPage: true });

      expect(metrics.hasDashboardShell, `${target.name} should render inside the shared dashboard shell`).toBe(true);
      expect(metrics.horizontalOverflow, `${target.name} must not introduce mobile horizontal overflow`).toBe(false);
      expect(metrics.scrollWidth, `${target.name} scroll width should fit the viewport`).toBeLessThanOrEqual(metrics.clientWidth);
      expect(metrics.touchTargetsUnder44, `${target.name} has sub-44px mobile targets`).toEqual([]);
      expect(metrics.bodyWordCount, `${target.name} mobile default state is too copy-heavy`).toBeLessThanOrEqual(target.maxWords);
    }
  });
});
