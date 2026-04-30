import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Project detail page", () => {
  test("shows project name and agents", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Project Atlas", level: 1 })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Agents" })).toBeVisible({ timeout: 10000 });
  });

  test("shows scouts table", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Scouts" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("cell", { name: "Customer Group A" })).toBeVisible({ timeout: 10000 });
  });

  test("renders chart and metrics", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Setup checklist" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Recent Changes" })).toBeVisible({ timeout: 10000 });
  });

  test("shows Queen remediation events in recent project changes", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByText(/Queen restarted this project's Keeper/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Queen ·/i).first()).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open Queen run detail" }).first()).toBeVisible({ timeout: 10000 });
  });

  test("project Queen remediation link opens admin run detail", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    const runDetailLink = page.getByRole("link", { name: "Open Queen run detail" }).first();
    await expect(runDetailLink).toHaveAttribute("href", "/admin?queenRun=queen-run-001");

    await runDetailLink.click();

    await expect(page).toHaveURL(/\/admin\?queenRun=queen-run-001/);
    await expect(page.getByText("Session Runs")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Run Detail")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("queen-run-001").first()).toBeVisible({ timeout: 10000 });
  });

  test("explains that Keeper pairing is different from platform invite codes", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await page.getByRole("button", { name: "Show setup details" }).click();
    await expect(page.getByText(/separate from platform-level account activation/i)).toBeVisible({
      timeout: 10000,
    });
  });

  test("shows the recommended project setup order in English", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    await expect(page.getByRole("heading", { name: "Setup checklist" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: "Show setup details" })).toBeVisible({ timeout: 10000 });
    await page.getByRole("button", { name: "Show setup details" }).click();
    await expect(page.getByRole("heading", { name: "Open Local Chat" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Create a Scout room" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Configure project channels" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open Configuration" }).first()).toBeVisible({ timeout: 10000 });
  });

  test("review queue keeps fallback operator paths visible in the mocked workspace", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001");
    await expect(page.getByText("Loading project…")).not.toBeVisible({ timeout: 15000 });

    const reviewQueueSection = page.locator("section").filter({
      has: page.getByRole("heading", { name: "Actionable review queue" }),
    });
    await expect(reviewQueueSection.getByRole("heading", { name: "Actionable review queue" })).toBeVisible({
      timeout: 10000,
    });
    await expect(reviewQueueSection.getByText("No actionable review candidates")).toBeVisible({ timeout: 10000 });
    await expect(
      reviewQueueSection.getByText("Durable facts and installed local-copy patch proposals will appear here after completed runs."),
    ).toBeVisible({ timeout: 10000 });
    await expect(reviewQueueSection.getByRole("link", { name: "Open Local Chat" })).toHaveAttribute(
      "href",
      "/projects/proj-001/local-chat",
    );
    await expect(reviewQueueSection.getByRole("link", { name: "Open audit" }).first()).toHaveAttribute(
      "href",
      "/audit?scope=project&projectId=proj-001",
    );
  });
});
