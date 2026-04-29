import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Local Chat page", () => {
  test("presents Local Chat as the zero-dependency Keeper and Scout path", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001/local-chat");

    const canvas = page.getByTestId("page-canvas");
    await expect(canvas.getByRole("heading", { name: "Project Atlas" })).toBeVisible({ timeout: 10000 });
    await expect(canvas.getByRole("link", { name: "Local Chat" })).toHaveAttribute("aria-current", "page", {
      timeout: 10000,
    });
    await expect(
      page.getByText("Validate Keeper and Scout flows before enabling connected channels."),
    ).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Keeper DM" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Message Keeper directly inside the dashboard.")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Scout Rooms" })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("link", { name: "Open session detail" }).first()).toBeVisible({ timeout: 10000 });
  });

  test("creates a Scout room and sends a room message from an explicit local actor", async ({ page }) => {
    await loginAs(page);
    await page.goto("/projects/proj-001/local-chat");

    await page.getByRole("button", { name: "New Scout room" }).click();
    await page.getByLabel("Room name").fill("Ops Review");
    await page.getByRole("button", { name: "Create Scout Room" }).click();

    await expect(page.getByRole("button", { name: "Ops Review" })).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: "Ops Review" }).click();
    await page.getByLabel("Sender").selectOption("alice");
    await page.getByPlaceholder(/Post a room message/i).fill("Please summarize the top launch risks.");
    await page.getByRole("button", { name: "Send Room Message" }).click();

    await expect(page.getByText("Please summarize the top launch risks.", { exact: true })).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByText(/Mock Scout reply for Alice/i)).toBeVisible({ timeout: 10000 });
  });
});
