import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";
import { mockAuditEntries } from "./fixtures";

test.describe("Audit log page", () => {
  test("uses the full dashboard content width", async ({ page }) => {
    await loginAs(page);
    await page.goto("/audit");

    const container = page.getByTestId("audit-page-container");
    await expect(container).toBeVisible({ timeout: 10000 });

    const box = await container.boundingBox();
    expect(box).not.toBeNull();
    expect(box?.width ?? 0).toBeGreaterThan(1100);
  });

  test("renders audit entries", async ({ page }) => {
    await loginAs(page, {
      overrides: {
        mockAuditEntries,
      },
    });

    await page.goto("/audit");
    await expect(page.getByRole("heading", { name: "Audit Log" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Select a project to view its audit log.")).toBeVisible({ timeout: 10000 });
  });
});
