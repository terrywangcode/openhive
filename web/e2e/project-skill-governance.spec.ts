import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Project skill governance", () => {
  test("lets an operator install, edit, upgrade, and remove a skill for a concrete target agent", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001/settings");

    const skillGovernanceSection = page.locator("#project-skill-assignments");
    await expect(skillGovernanceSection.getByRole("heading", { name: "Skill assignments" })).toBeVisible({ timeout: 10000 });

    await skillGovernanceSection.getByLabel("Target agent").selectOption({ label: "Customer Group A · Scout" });

    await page.getByRole("button", { name: /Install to Customer Group A/i }).nth(1).click();

    await expect(page.getByText(/installed on target agent scout:proj-001:grp1/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByLabel("Installed skill")).toContainText("data-query-basic");

    await page.getByLabel("Installed skill").selectOption("data-query-basic");
    await page.getByLabel("scripts/run.py").fill('print("edited local copy")');
    await page.getByRole("button", { name: /Save local copy/i }).click();

    await expect(page.getByText(/installed local copy updated/i)).toBeVisible({ timeout: 10000 });

    await page.getByLabel("Target version").fill("1.3.0");
    await page.getByRole("button", { name: /Upgrade Customer Group A skill/i }).click();
    await expect(page.getByText(/has local modifications on target agent scout:proj-001:grp1/i).first()).toBeVisible({ timeout: 10000 });
    await page.getByRole("button", { name: /Overwrite local changes/i }).click();

    await expect(page.getByText(/upgraded to version 1\.3\.0 on target agent scout:proj-001:grp1/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Target 1\.3\.0/i)).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: /Remove from Customer Group A/i }).click();

    await expect(page.getByText(/removed from target agent scout:proj-001:grp1/i)).toBeVisible({ timeout: 10000 });
  });
});
