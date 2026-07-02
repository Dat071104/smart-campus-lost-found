import { test, expect } from "@playwright/test";

test.describe("VI/EN locale smoke", () => {
  test("language switcher toggles visible feed text between EN and VI", async ({ page }) => {
    await page.goto("/feed");

    await page.getByRole("button", { name: "EN" }).click();
    await expect(page.getByRole("heading", { name: "Public Feed" })).toBeVisible();

    await page.getByRole("button", { name: "VI" }).click();
    await expect(page.getByRole("heading", { name: "Public Feed" })).not.toBeVisible();
  });
});
