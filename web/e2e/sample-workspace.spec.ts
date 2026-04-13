import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

const sampleProjectId = "sample-customer-signal-monitor";

test.describe("Sample workspace", () => {
  test("renders the guided sample overview with story, pending review, and audit snapshot", async ({ page }) => {
    await loginAs(page);
    await page.goto(`/projects/${sampleProjectId}`);

    await expect(page.getByText("Guided sample workspace")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "See how OpenHive runs and governs one project" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Pending approval" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Audit snapshot" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open review" }).first()).toBeVisible({ timeout: 10000 });
  });

  test("highlights the review-linked Keeper run before the sample runs table", async ({ page }) => {
    await loginAs(page);
    await page.goto(`/projects/${sampleProjectId}/runs`);

    await expect(page.getByRole("heading", { name: "Highlighted Keeper run" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("run-keeper-sample-review-001").first()).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open run" }).first()).toBeVisible({ timeout: 10000 });

    await page.getByRole("link", { name: "Open run" }).first().click();
    await expect(page).toHaveURL(new RegExp(`/projects/${sampleProjectId}/runs/run-keeper-sample-review-001`));
    await expect(page.getByRole("heading", { name: "Run Detail" })).toBeVisible({ timeout: 10000 });
  });

  test("highlights the linked session before the sample sessions table", async ({ page }) => {
    await loginAs(page);
    await page.goto(`/projects/${sampleProjectId}/sessions`);

    await expect(page.getByRole("heading", { name: "Highlighted session" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Customer Safety Signals")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open transcript" }).first()).toBeVisible({ timeout: 10000 });

    await page.getByRole("link", { name: "Open transcript" }).first().click();
    await expect(page).toHaveURL(new RegExp(`/projects/${sampleProjectId}/sessions/`));
    await expect(page.getByText("Session Transcript")).toBeVisible({ timeout: 10000 });
  });

  test("exposes the read-only sample review surface with linked evidence", async ({ page }) => {
    await loginAs(page);
    await page.goto(`/projects/${sampleProjectId}/review`);

    await expect(page.getByRole("heading", { name: "Project-scoped review" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Tighten escalation threshold for safety complaints")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open audit" }).first()).toHaveAttribute(
      "href",
      `/audit?scope=project&projectId=${sampleProjectId}`,
    );
    await expect(page.getByText(/Approve and reject actions arrive in the next sample-review issue/i)).toBeVisible({ timeout: 10000 });
  });
});
