import { test, expect } from "@playwright/test";

import { registerAndLogin } from "./support/api";
import { setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

test.describe("Draft -> preview -> publish", () => {
  test("authenticated user can create a draft, preview it, and publish it", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-publish"));
    await setSessionToken(page, user.token);

    await page.goto("/create-post");

    // Form labels are not `htmlFor`-associated to their inputs, so steps are
    // scoped by fieldset legend rather than getByLabel.
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Lost item" }).check({ force: true });
    await step1.locator("select").selectOption("wallet");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText("Step 2: Description") });
    await step2.getByPlaceholder("Describe your item...").fill("E2E fake synthetic brown leather wallet.");
    await step2.getByPlaceholder("e.g. Library 1st floor").fill("E2E Library 1st floor");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await step3
      .getByPlaceholder("Contact info, student ID, full name...")
      .fill("E2E fake private note, phone 0900000000");
    // Submitting swaps the form for the preview screen, so the button unmounts
    // mid-click; race the click against the next screen instead of awaiting
    // click completion, since Playwright keeps retrying against a vanished node.
    await Promise.race([
      page.getByRole("button", { name: "Save draft", exact: true }).click().catch(() => undefined),
      page.getByRole("heading", { name: "Public Post Preview" }).waitFor({ timeout: 15_000 })
    ]);

    await expect(page.getByRole("heading", { name: "Public Post Preview" })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("E2E fake synthetic brown leather wallet.")).toBeVisible();

    await page
      .getByRole("checkbox", { name: /I confirm that I have reviewed the preview/ })
      .check();
    await page.getByRole("button", { name: "Confirm and Publish", exact: true }).click();

    await expect(page.getByRole("heading", { name: "Post Published!" })).toBeVisible();
  });

  test("unauthenticated visitor sees a login-required gate on create-post", async ({ page }) => {
    await page.goto("/create-post");
    await expect(page.getByRole("heading", { name: "Login required" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Login" })).toBeVisible();
  });
});
