import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Audit log page", () => {
  test("uses the full dashboard content width", async ({ page }) => {
    await loginAs(page);
    await page.goto("/audit");

    const container = page.locator('[data-testid="audit-page-container"]:visible').first();
    await expect(container).toBeVisible({ timeout: 10000 });

    const box = await container.boundingBox();
    expect(box).not.toBeNull();
    expect(box?.width ?? 0).toBeGreaterThan(900);
  });

  test("defaults to project audit mode", async ({ page }) => {
    await loginAs(page);
    await page.goto("/audit");
    await expect(page.getByRole("heading", { name: "Audit Log" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("tab", { name: "Project scope" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("combobox", { name: "Project" })).toHaveValue("");
    await expect(page.getByRole("heading", { name: "Start with a project" }).first()).toBeVisible({ timeout: 10000 });
  });

  test("recovers a non-admin platform URL back to explicit project selection", async ({ page }) => {
    await loginAs(page, {
      overrides: {
        mockUser: {
          username: "pm-user",
          role: "pm",
          projects: ["proj-001"],
        },
      },
    });
    await page.goto("/audit?scope=platform&agent=queen%3A__platform__");

    await expect(page.getByRole("combobox", { name: "Project" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("combobox", { name: "Project" })).toHaveValue("");
    await expect(page.getByRole("heading", { name: "Start with a project" }).first()).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("tab", { name: "Platform scope" })).toHaveCount(0);
  });

  test("can open platform events for Queen", async ({ page }) => {
    await loginAs(page);
    await page.goto("/audit?scope=platform&agent=queen%3A__platform__");

    await expect(page.getByRole("tab", { name: "Platform scope" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByText(/platform-level Queen events and remediation history/i)).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByRole("table", { name: "Audit records" }).getByText(/Queen restarted Keeper/i).first()).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByText("Selected event")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Escalation, metadata, and next actions/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open run" }).first()).toBeVisible({ timeout: 10000 });
  });

  test("platform Queen audit link opens admin run detail", async ({ page }) => {
    await loginAs(page);
    await page.goto("/audit?scope=platform&agent=queen%3A__platform__");

    const runDetailLink = page.getByRole("link", { name: "Open run" }).first();
    await expect(runDetailLink).toHaveAttribute("href", "/admin?queenRun=queen-run-001");

    await runDetailLink.click();

    await expect(page).toHaveURL(/\/admin\?queenRun=queen-run-001/);
    await expect(page.getByText("Session Runs")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Run Detail")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("queen-run-001").first()).toBeVisible({ timeout: 10000 });
  });
});
