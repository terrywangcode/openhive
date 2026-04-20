import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Project skill governance", () => {
  test("lets an operator install, upgrade, and remove a skill for a concrete target agent", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001/settings");

    await expect(page.getByRole("heading", { name: "Skill governance" })).toBeVisible({ timeout: 10000 });

    await page.getByLabel("Target agent").selectOption({ label: "Customer Group A · Scout" });

    await page.getByRole("button", { name: /Install to Customer Group A/i }).nth(1).click();

    await expect(page.getByText(/installed on target agent scout:proj-001:grp1/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByLabel("Installed skill")).toContainText("data-query-basic");

    await page.getByLabel("Installed skill").selectOption("data-query-basic");
    await page.getByLabel("Target version").fill("1.3.0");
    await page.getByRole("button", { name: /Upgrade Customer Group A skill/i }).click();

    await expect(page.getByText(/upgraded to version 1\.3\.0 on target agent scout:proj-001:grp1/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Target 1\.3\.0/i)).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: /Remove from Customer Group A/i }).click();

    await expect(page.getByText(/removed from target agent scout:proj-001:grp1/i)).toBeVisible({ timeout: 10000 });
  });
});
