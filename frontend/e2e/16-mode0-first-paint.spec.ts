import { test, expect, type Route } from "@playwright/test";

import { registerAndLogin } from "./support/api";
import { setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

/**
 * Pragmatic T6 coverage only: in Mode 0, first paint must show no AI badge and
 * a manual publish flow must not trigger text/vision suggest calls. The
 * stricter "no AI affordance rendered at all on first paint" variant still
 * needs a capabilities endpoint and is intentionally left out of this spec.
 */
test.describe("Phase T6 Mode 0 first-paint pragmatic proof", () => {
  test("manual create-post flow makes zero AI suggest calls and shows no AI badge on first paint", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-mode0-firstpaint"));
    await setSessionToken(page, user.token);

    let textAiCalls = 0;
    let visionCalls = 0;
    await page.route("**/api/v1/text-ai/suggest", async (route: Route) => {
      textAiCalls += 1;
      await route.continue();
    });
    await page.route("**/api/v1/vision/suggest", async (route: Route) => {
      visionCalls += 1;
      await route.continue();
    });

    await page.goto("/create-post");

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Found item" }).check({ force: true });
    await step1.locator("select").selectOption("wallet");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText("Step 2: Description") });
    await expect(step2.getByText("AI suggested — please check")).toHaveCount(0);
    await expect(step2.getByText("Could not get a suggestion right now. You can still fill the form manually.")).toHaveCount(0);

    await step2
      .getByPlaceholder("Describe your item...")
      .fill("E2E fake synthetic wallet manually published with no AI interactions.");
    await step2.getByPlaceholder("e.g. Library 1st floor").fill("E2E Dormitory lobby");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await step3
      .getByPlaceholder("Contact info, student ID, full name...")
      .fill("E2E fake private note, receipt number 4455");

    await Promise.race([
      step3
        .getByRole("button", { name: "Save draft", exact: true })
        .click()
        .catch(() => undefined),
      page.getByRole("heading", { name: "Public Post Preview" }).waitFor({ timeout: 15_000 }),
    ]);

    await expect(page.getByRole("heading", { name: "Public Post Preview" })).toBeVisible({ timeout: 15_000 });
    await page.getByRole("checkbox", { name: /I confirm that I have reviewed the preview/ }).check();
    await page.getByRole("button", { name: "Confirm and Publish", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Post Published!" })).toBeVisible();

    expect(textAiCalls).toBe(0);
    expect(visionCalls).toBe(0);
  });
});
