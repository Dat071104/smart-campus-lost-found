import { test, expect } from "@playwright/test";

import { registerAndLogin } from "./support/api";
import {
  assertFeedShowsMarker,
  assertNoProviderLeakInBody,
  defaultLostTextPayload,
  mockTextAiSuggest,
  openAssistant,
  reviewPublishThroughUi,
  uniqueEmail,
  uniquePublicMarker,
} from "./support/assistant";
import { mockCapabilities } from "./support/capabilities";
import { setSessionToken } from "./support/ui";

/**
 * Stage E PW-02: one deterministic product story
 *   assistant entry → lost text suggest → review → publish → feed
 *
 * Keeps 11/22 as slice/regression coverage. AI is mocked at the API boundary;
 * assertions stay provider-agnostic.
 */
test.describe("Stage E showcase: lost text → review → publish → feed", () => {
  test("PW-02: full lost-text journey is reviewable, publishable, and feed-visible", async ({
    page,
    request,
  }) => {
    const marker = uniquePublicMarker("STAGEE-LOST-WALLET");
    const publicDescription = `Brown leather wallet showcase ${marker}`;
    const user = await registerAndLogin(request, uniqueEmail("e2e-stagee-lost"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await mockTextAiSuggest(page, defaultLostTextPayload(publicDescription));

    // --- assistant entry + lost intent ---
    await openAssistant(page);
    await expect(page.getByTestId("assistant-intent-lost")).toBeVisible();
    await page.getByTestId("assistant-intent-lost").click();

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1.getByRole("radio", { name: "Lost item" })).toBeChecked();

    await page
      .getByTestId("ai-assistant-input")
      .fill("Toi mat mot cai vi mau nau luc 17g30 o thu vien khu A");

    const suggestWait = page.waitForResponse(
      (res) => res.url().includes("/api/v1/text-ai/suggest") && res.request().method() === "POST",
    );
    await page.getByTestId("ai-assistant-submit").click();
    const suggestRes = await suggestWait;
    expect(suggestRes.ok()).toBeTruthy();

    // Complete Smart Draft auto-advances to Review (step 3) — never auto-publishes.
    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await expect(step3).toBeVisible();
    await expect(step3.getByText(publicDescription)).toBeVisible();
    await expect(step3.getByText("Wallet", { exact: true })).toBeVisible();
    await expect(page.getByTestId("ai-assistant-badge")).toBeVisible();
    await expect(page.getByTestId("assistant-hint")).toBeVisible();

    // Editable fields remain reachable via Back.
    await page.getByRole("button", { name: "Back", exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await expect(step2).toBeVisible();
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(publicDescription);
    await expect(step2.getByPlaceholder("e.g. Library 1st floor")).toHaveValue(
      "thu vien khu A StageE",
    );
    await expect(step2.locator('input[type="datetime-local"]').nth(0)).toHaveValue(
      "2026-07-08T17:30",
    );
    // Smart Draft does not invent an end time from a single timestamp.
    await expect(step2.locator('input[type="datetime-local"]').nth(1)).toHaveValue("");

    // Category applied on step 1.
    await page.getByRole("button", { name: "Back", exact: true }).click();
    await expect(step1.locator("select")).toHaveValue("wallet");
    await expect(step1.getByRole("radio", { name: "Lost item" })).toBeChecked();

    // --- review step 3: private proof must stay empty ---
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(step3.getByText(publicDescription)).toBeVisible();
    await expect(step3.getByText("Wallet", { exact: true })).toBeVisible();
    await expect(step3.getByPlaceholder("Contact info, student ID, full name...")).toHaveValue("");

    await assertNoProviderLeakInBody(page);

    // --- publish ---
    await reviewPublishThroughUi(page);
    await expect(page.getByRole("heading", { name: "Post Published!" })).toBeVisible();

    // --- feed visibility ---
    await assertFeedShowsMarker(page, marker);
    await expect(page.getByText(publicDescription).first()).toBeVisible();
    await assertNoProviderLeakInBody(page);
  });
});
