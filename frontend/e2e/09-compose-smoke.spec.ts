import { expect, test } from "@playwright/test";

import { loginViaUi } from "./support/ui";

test.describe("Compose smoke", () => {
  test("public feed renders seeded demo posts", async ({ page }) => {
    await page.goto("/feed");
    await expect(page.getByRole("heading", { name: "Public Feed" })).toBeVisible();
    // The feed is ordered newest-first and paginated; when the whole suite runs,
    // dozens of test-created posts push the demo posts off page 1. Search for the
    // demo marker so this assertion is independent of how much other data exists.
    const filteredPostsResponse = page.waitForResponse((response) => {
      return (
        response.ok() &&
        response.url().includes("/api/v1/posts") &&
        response.url().includes("keyword=FAKE+DEMO")
      );
    });
    await page.getByPlaceholder("Search keywords...").fill("FAKE DEMO");
    await filteredPostsResponse;
    await expect(page.getByText("FAKE DEMO").first()).toBeVisible();
  });

  test("seeded lost user can log in and reach profile + my posts", async ({ page }) => {
    await loginViaUi(page, "demo-lost-user@example.com", "DemoPassword123!");
    await expect(page.getByText("demo-lost-user@example.com")).toBeVisible();

    await page.goto("/my-posts");
    await expect(page.getByText("FAKE DEMO - [Lost] Student card").first()).toBeVisible();
  });

  test("seeded admin can reach the open report queue", async ({ page }) => {
    await loginViaUi(page, "demo-admin@example.com", "DemoPassword123!");
    await page.goto("/admin");

    await expect(page.getByText("Admin backend access is available.")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Open reports" })).toBeVisible();
    await expect(page.getByText("FAKE DEMO - [Found] Phone").first()).toBeVisible();
  });
});
