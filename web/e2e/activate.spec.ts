import { expect, test } from "@playwright/test";
import { mockApi } from "./helpers";

test.describe("Activation page", () => {
  test("activates successfully and redirects to login with success hint", async ({ page }) => {
    await mockApi(page, { authenticated: false });
    await page.goto("/activate?token=valid-token");

    await expect(page.getByRole("heading", { name: "Activate OpenHive Account" })).toBeVisible();
    await expect(page.getByLabel("Activation Token")).toHaveValue("valid-token");

    await page.getByLabel("Username", { exact: true }).fill("new-user");
    await page.getByLabel("Display Name", { exact: true }).fill("New User");
    await page.getByLabel("Password", { exact: true }).fill("new_password_123");
    await page.getByLabel("Confirm Password", { exact: true }).fill("new_password_123");
    await page.getByRole("button", { name: "Activate Account" }).click();

    await page.waitForURL("**/login?activated=1&username=new-user", { timeout: 10000 });
    await expect(page.getByText("Account activated. Sign in with your new credentials.")).toBeVisible();
  });

  test("binds an admission to an existing account", async ({ page }) => {
    await mockApi(page, { authenticated: false });
    await page.goto("/activate?token=valid-token");

    await page.getByLabel("I already have an OpenHive account").check();
    await page.getByLabel("Existing Username", { exact: true }).fill("existing-user");
    await page.getByLabel("Existing Password", { exact: true }).fill("existing_password_123");
    await page.getByRole("button", { name: "Bind Existing Account" }).click();

    await page.waitForURL("**/login?activated=1&username=existing-user", { timeout: 10000 });
    await expect(page.getByText("Account activated. Sign in with your new credentials.")).toBeVisible();
  });

  test("shows an error for invalid or expired activation links", async ({ page }) => {
    await mockApi(page, { authenticated: false });
    await page.goto("/activate?token=expired-token");

    await page.getByLabel("Username", { exact: true }).fill("new-user");
    await page.getByLabel("Password", { exact: true }).fill("new_password_123");
    await page.getByLabel("Confirm Password", { exact: true }).fill("new_password_123");
    await page.getByRole("button", { name: "Activate Account" }).click();

    await expect(page.getByText("Activation link is invalid or has expired.")).toBeVisible({
      timeout: 10000,
    });
  });
});
