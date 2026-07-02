import { test, expect } from "@playwright/test";

import { API_BASE_URL } from "./support/api";

test.describe("App smoke", () => {
  test("frontend loads and backend health is reachable", async ({ page, request }) => {
    await page.goto("/feed");
    await expect(page.getByRole("heading", { name: "Public Feed" })).toBeVisible();

    const health = await request.get(`${API_BASE_URL}/api/v1/health`);
    expect(health.ok()).toBeTruthy();
    const body = await health.json();
    expect(body.status).toBe("ok");
  });

  test("bottom navigation links to core routes", async ({ page }) => {
    await page.goto("/feed");
    await expect(page.getByRole("link", { name: "Feed" }).first()).toBeVisible();
    await expect(page.getByRole("link", { name: "Post", exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: "Profile" })).toBeVisible();
  });
});
