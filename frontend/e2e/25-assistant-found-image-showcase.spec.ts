import { test, expect } from "@playwright/test";

import { registerAndLogin } from "./support/api";
import {
  assertFeedShowsMarker,
  assertNoProviderLeakInBody,
  defaultFoundVisionPayload,
  mockVisionSuggest,
  openAssistant,
  reviewPublishThroughUi,
  selectAndConfirmImage,
  uniqueEmail,
  uniquePublicMarker,
} from "./support/assistant";
import { mockCapabilities } from "./support/capabilities";
import { setSessionToken } from "./support/ui";

/**
 * Stage E PW-03: one deterministic product story
 *   assistant found entry → image redaction path → vision autofill →
 *   review/edit missing fields → publish → feed
 *
 * Image understanding still runs through the existing step-2 redaction +
 * vision-suggest seam (assistant shell itself remains text-first). AI is mocked
 * at the API boundary; assertions stay provider-agnostic.
 */
test.describe("Stage E showcase: found image → review → publish → feed", () => {
  test("PW-03: full found-image journey is editable, publishable, and feed-visible", async ({
    page,
    request,
  }) => {
    const marker = uniquePublicMarker("STAGEE-FOUND-WALLET");
    const publicDescription = `Found brown wallet showcase ${marker}`;
    const editedLocation = `Gate C lobby ${marker}`;

    const user = await registerAndLogin(request, uniqueEmail("e2e-stagee-found"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await mockVisionSuggest(page, defaultFoundVisionPayload(publicDescription));

    // --- assistant entry + found intent (preselects post_type=found) ---
    await openAssistant(page);
    await expect(page.getByTestId("assistant-intent-found")).toBeVisible();
    await page.getByTestId("assistant-intent-found").click();

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1.getByRole("radio", { name: "Found item" })).toBeChecked();
    // Category is still required to enter step 2; vision will refine it.
    await step1.locator("select").selectOption("key");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    // --- image path: redaction editor → confirm ---
    const step2 = await selectAndConfirmImage(page);
    await expect(step2.getByRole("button", { name: /Suggest from photo/ })).toBeVisible();
    await expect(step2.getByText(/Your image stays on the server/)).toBeVisible();

    const visionWait = page.waitForResponse(
      (res) => res.url().includes("/api/v1/vision/suggest") && res.request().method() === "POST",
    );
    await step2.getByRole("button", { name: /Suggest from photo/ }).click();
    const visionRes = await visionWait;
    expect(visionRes.ok()).toBeTruthy();

    // --- autofill + review/edit missing location ---
    await expect(step2.getByText("AI suggested from photo")).toBeVisible();
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(publicDescription);
    await expect(step2.getByPlaceholder("e.g. Library 1st floor")).toHaveValue("");
    await expect(step2.locator('input[type="datetime-local"]').nth(0)).toHaveValue(
      "2026-07-08T14:00",
    );
    await expect(page.getByTestId("assistant-hint")).toBeVisible();
    await expect(page.getByTestId("ai-missing-location_text")).toBeVisible();

    // User edit proves review is real, not auto-publish.
    await step2.getByPlaceholder("e.g. Library 1st floor").fill(editedLocation);
    await expect(step2.getByPlaceholder("e.g. Library 1st floor")).toHaveValue(editedLocation);

    // Category was refined by vision (wallet), confirm on step 1.
    await page.getByRole("button", { name: "Back", exact: true }).click();
    await expect(step1.locator("select")).toHaveValue("wallet");
    await expect(step1.getByRole("radio", { name: "Found item" })).toBeChecked();

    // --- review step 3: private proof empty; image present ---
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await page.getByRole("button", { name: "Next", exact: true }).click();
    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await expect(step3.getByText(publicDescription)).toBeVisible();
    await expect(step3.getByText(editedLocation)).toBeVisible();
    await expect(step3.getByText("Wallet", { exact: true })).toBeVisible();
    await expect(step3.getByPlaceholder("Contact info, student ID, full name...")).toHaveValue("");
    // Review summary shows image confirmed (Yes, not the em dash empty marker).
    await expect(step3.getByText("Yes", { exact: true }).first()).toBeVisible();

    await assertNoProviderLeakInBody(page);

    // --- publish (uploads redacted image with the draft) ---
    await reviewPublishThroughUi(page);

    // --- feed visibility ---
    await assertFeedShowsMarker(page, marker);
    await expect(page.getByText(publicDescription).first()).toBeVisible();
    await assertNoProviderLeakInBody(page);
  });
});
