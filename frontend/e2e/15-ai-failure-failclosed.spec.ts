import { test, expect, type Page, type Route } from "@playwright/test";

import { registerAndLogin } from "./support/api";
import { mockCapabilities } from "./support/capabilities";
import { setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

async function openCreatePostStep2(page: Page, description: string) {
  await page.goto("/create-post");

  const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
  await step1.getByRole("radio", { name: "Lost item" }).check({ force: true });
  await step1.locator("select").selectOption("wallet");
  await page.getByRole("button", { name: "Next", exact: true }).click();

  const step2 = page.locator("fieldset", { has: page.getByText("Step 2: Description") });
  await step2.getByPlaceholder("Describe your item...").fill(description);
  return step2;
}

async function finishManualPublish(page: Page, description: string, location: string, privateNote: string) {
  const step2 = page.locator("fieldset", { has: page.getByText("Step 2: Description") });
  await step2.getByPlaceholder("Describe your item...").fill(description);
  await step2.getByPlaceholder("e.g. Library 1st floor").fill(location);
  await page.getByRole("button", { name: "Next", exact: true }).click();

  const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
  await step3.getByPlaceholder("Contact info, student ID, full name...").fill(privateNote);

  await Promise.race([
    step3
      .getByRole("button", { name: "Save draft", exact: true })
      .click()
      .catch(() => undefined),
    page.getByRole("heading", { name: "Public Post Preview" }).waitFor({ timeout: 15_000 }),
  ]);

  await expect(page.getByRole("heading", { name: "Public Post Preview" })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(description)).toBeVisible();
  await page.getByRole("checkbox", { name: /I confirm that I have reviewed the preview/ }).check();
  await page.getByRole("button", { name: "Confirm and Publish", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Post Published!" })).toBeVisible();
}

test.describe("Phase T7 AI failure fail-closed UX", () => {
  test("HTTP 500 from text AI falls back to manual flow with no raw error leak", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-textai-500"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    let interceptedCalls = 0;
    await page.route("**/api/v1/text-ai/suggest", async (route: Route) => {
      interceptedCalls += 1;
      await route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({
          error_code: "upstream_failure_raw_token",
          message_key: "RAW_UPSTREAM_STACKTRACE_SHOULD_NOT_RENDER",
        }),
      });
    });

    const description = "E2E fake synthetic wallet lost near the library gate.";
    const step2 = await openCreatePostStep2(page, description);
    const suggestButton = step2.locator("button").filter({ hasText: /Suggest from description|Analyzing your description/ });
    const errorNote = step2.getByText("Could not get a suggestion right now. You can still fill the form manually.");

    const requestSeen = page.waitForRequest("**/api/v1/text-ai/suggest");
    await suggestButton.click();
    await requestSeen;

    await expect.poll(() => interceptedCalls, { timeout: 10_000 }).toBe(1);
    await expect(errorNote).toBeVisible({ timeout: 10_000 });
    await expect(suggestButton).toHaveText(/Suggest from description/, { timeout: 10_000 });
    await expect(step2.getByText("Analyzing your description...")).toHaveCount(0);
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(description);
    await expect(page.getByText(/RAW_UPSTREAM_STACKTRACE_SHOULD_NOT_RENDER/)).toHaveCount(0);
    await expect(page.getByText(/upstream_failure_raw_token/)).toHaveCount(0);

    await finishManualPublish(
      page,
      description,
      "E2E Library 1st floor",
      "E2E fake private note, phone 0900000000"
    );
  });

  test("aborted in-flight text AI request recovers from loading and manual publish still works", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-textai-abort"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    let interceptedCalls = 0;
    let releaseAbort: (() => void) | null = null;
    const abortReady = new Promise<void>((resolve) => {
      releaseAbort = resolve;
    });

    await page.route("**/api/v1/text-ai/suggest", async (route: Route) => {
      interceptedCalls += 1;
      await abortReady;
      await route.abort("timedout");
    });

    const description = "E2E fake synthetic keys left near the canteen.";
    const step2 = await openCreatePostStep2(page, description);
    const suggestButton = step2.locator("button").filter({ hasText: /Suggest from description|Analyzing your description/ });
    const errorNote = step2.getByText("Could not get a suggestion right now. You can still fill the form manually.");

    const requestSeen = page.waitForRequest("**/api/v1/text-ai/suggest");
    await suggestButton.click();
    await requestSeen;

    await expect.poll(() => interceptedCalls, { timeout: 10_000 }).toBe(1);
    await expect(suggestButton).toHaveText("Analyzing your description...", { timeout: 10_000 });

    if (!releaseAbort) throw new Error("Abort release handler was not initialized");
    releaseAbort();

    await expect(errorNote).toBeVisible({ timeout: 10_000 });
    await expect(suggestButton).toHaveText(/Suggest from description/, { timeout: 10_000 });
    await expect(step2.getByText("Analyzing your description...")).toHaveCount(0);
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(description);

    await finishManualPublish(
      page,
      description,
      "E2E Student Union hallway",
      "E2E fake private note, keyring engraving 1234"
    );
  });
});
