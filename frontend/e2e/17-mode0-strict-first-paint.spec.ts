import { test, expect, type Page } from "@playwright/test";

import { registerAndLogin } from "./support/api";
import { mockCapabilities, mockCapabilitiesFailure } from "./support/capabilities";
import { setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

async function openCreatePostStep2(page: Page) {
  await page.goto("/create-post");

  const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
  await step1.getByRole("radio", { name: "Found item" }).check({ force: true });
  await step1.locator("select").selectOption("wallet");
  await page.getByRole("button", { name: "Next", exact: true }).click();

  return page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
}

test.describe("Phase T6 Mode 0 strict first-paint gate", () => {
  test("Mode 0 never renders the suggest affordance on first paint", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-mode0-strict"));
    await setSessionToken(page, user.token);

    const step2 = await openCreatePostStep2(page);

    await expect(step2.getByRole("button", { name: /Suggest from description/ })).toHaveCount(0);
  });

  test("capabilities fetch failure keeps the suggest affordance hidden", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-mode0-capfail"));
    await setSessionToken(page, user.token);
    await mockCapabilitiesFailure(page);

    const step2 = await openCreatePostStep2(page);

    await expect(step2.getByRole("button", { name: /Suggest from description/ })).toHaveCount(0);
  });

  test("mocked AI-ON capabilities eventually render the suggest affordance", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-mode0-capon"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page, { text_ai_suggest: true, vision_suggest: true });

    const step2 = await openCreatePostStep2(page);

    await expect(step2.getByRole("button", { name: /Suggest from description/ })).toBeVisible();
  });
});
