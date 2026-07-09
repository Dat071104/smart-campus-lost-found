import { test, expect } from "@playwright/test";

import { redeemAccessCode, registerAndLogin } from "./support/api";
import {
  assertFeedShowsMarker,
  assertNoProviderLeakInBody,
  openAssistant,
  reviewPublishThroughUi,
  selectAndConfirmImage,
  uniqueEmail,
  uniquePublicMarker,
} from "./support/assistant";
import { setSessionToken } from "./support/ui";

/**
 * Stage F: opt-in live hosted smoke (real backend / real keys).
 *
 * Guard:
 * - Skips unless PW_LIVE_AI=1
 * - Does not embed secrets
 * - Does not mock text-ai or vision routes
 * - Expects an already-running backend on :8000 that was started with live
 *   hosted-hybrid env (compose preferred). Playwright reuses that server when
 *   not in CI; if no server is present it may start a local uvicorn without
 *   compose keys — that is operator error and will fail closed.
 *
 * LIVE-02B (Gemini fallback) is extra-gated:
 * - Set PW_LIVE_AI_VISION_FALLBACK=1 only after intentionally making GLM
 *   unavailable (for example empty/invalid active ZAI_API_KEY + backend restart).
 * - Success alone does not name the provider in the UI; operator should also
 *   confirm backend logs show vision_provider=gemini for the attempt.
 *
 * Operator:
 *   $env:PW_LIVE_AI="1"
 *   npm run e2e -- e2e/28-ai-live-hosted-smoke.spec.ts
 */
const liveAiEnabled = process.env.PW_LIVE_AI === "1";
const liveVisionFallbackEnabled = process.env.PW_LIVE_AI_VISION_FALLBACK === "1";

// Hosted calls can be slow; keep retries at 0 (config) to avoid cost multiplication.
test.describe.configure({ timeout: 180_000 });

test.describe("Stage F: opt-in live hosted smoke", () => {
  test.skip(
    !liveAiEnabled,
    "Opt-in only. Set PW_LIVE_AI=1 after loading real keys into the backend runtime.",
  );

  test("LIVE-01: hosted text path fills draft and can publish", async ({ page, request }) => {
    const marker = uniquePublicMarker("STAGEF-LIVE-TEXT");
    const user = await registerAndLogin(request, uniqueEmail("e2e-stagef-text"));
    await redeemAccessCode(request, user.token);
    await setSessionToken(page, user.token);

    // Real capabilities from live backend — do not mock AI routes.
    await page.goto("/create-post");
    const launcher = page.getByTestId("ai-assistant-launcher");
    await expect(launcher).toBeVisible({ timeout: 30_000 });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-lost").click();

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1.getByRole("radio", { name: "Lost item" })).toBeChecked();

    const livePrompt =
      `Toi mat mot cai vi mau nau luc 17g30 o thu vien khu A. Marker ${marker}.`;
    await page.getByTestId("ai-assistant-input").fill(livePrompt);

    const suggestWait = page.waitForResponse(
      (res) =>
        res.url().includes("/api/v1/text-ai/suggest") && res.request().method() === "POST",
      { timeout: 120_000 },
    );
    await page.getByTestId("ai-assistant-submit").click();
    const suggestRes = await suggestWait;
    expect(suggestRes.ok(), `text-ai/suggest status ${suggestRes.status()}`).toBeTruthy();
    const body = await suggestRes.json();
    expect(body.ok, `text-ai fail-closed reason=${body.reason ?? "unknown"}`).toBeTruthy();
    expect(body.source).toBe("ai");
    // Provider-agnostic: category should resolve for a wallet description.
    expect(String(body.category || "").length).toBeGreaterThan(0);
    expect(String(body.description || "").length).toBeGreaterThan(0);

    const step2 = page.locator("fieldset", { has: page.getByText("Step 2: Description") });
    await expect(step2).toBeVisible();
    await expect(step2.getByPlaceholder("Describe your item...")).not.toHaveValue("");
    // Keep a stable public marker for feed proof (model may rewrite description).
    const publicDescription = `Live text wallet ${marker}`;
    await step2.getByPlaceholder("Describe your item...").fill(publicDescription);

    await page.getByRole("button", { name: "Next", exact: true }).click();
    await assertNoProviderLeakInBody(page);
    await reviewPublishThroughUi(page);
    await assertFeedShowsMarker(page, marker);
    await assertNoProviderLeakInBody(page);
  });

  test("LIVE-02: hosted vision path fills draft and can publish", async ({ page, request }) => {
    const marker = uniquePublicMarker("STAGEF-LIVE-VISION");
    const publicDescription = `Live vision wallet ${marker}`;
    const editedLocation = `Gate C live ${marker}`;

    const user = await registerAndLogin(request, uniqueEmail("e2e-stagef-vision"));
    await redeemAccessCode(request, user.token);
    await setSessionToken(page, user.token);

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1.getByRole("radio", { name: "Found item" })).toBeChecked();
    await step1.locator("select").selectOption("wallet");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = await selectAndConfirmImage(page);
    await expect(step2.getByRole("button", { name: /Suggest from photo/ })).toBeVisible();

    const visionWait = page.waitForResponse(
      (res) =>
        res.url().includes("/api/v1/vision/suggest") && res.request().method() === "POST",
      { timeout: 180_000 },
    );
    await step2.getByRole("button", { name: /Suggest from photo/ }).click();
    const visionRes = await visionWait;
    expect(visionRes.ok(), `vision/suggest status ${visionRes.status()}`).toBeTruthy();
    const body = await visionRes.json();
    expect(body.ok, `vision fail-closed reason=${body.reason ?? "unknown"}`).toBeTruthy();
    expect(body.source).toBe("ai");
    expect(
      String(body.category || body.description || "").length,
      "vision returned empty category+description",
    ).toBeGreaterThan(0);

    // Review/edit is mandatory product behavior.
    if (!(await step2.getByPlaceholder("Describe your item...").inputValue())) {
      await step2.getByPlaceholder("Describe your item...").fill(publicDescription);
    } else {
      // Keep model text if useful, but ensure unique marker for feed search.
      const current = await step2.getByPlaceholder("Describe your item...").inputValue();
      if (!current.includes(marker)) {
        await step2
          .getByPlaceholder("Describe your item...")
          .fill(`${current} ${marker}`.trim());
      }
    }
    await step2.getByPlaceholder("e.g. Library 1st floor").fill(editedLocation);

    await page.getByRole("button", { name: "Next", exact: true }).click();
    await assertNoProviderLeakInBody(page);
    await reviewPublishThroughUi(page);
    await assertFeedShowsMarker(page, marker);
    await assertNoProviderLeakInBody(page);
  });

  test("LIVE-02B: vision still succeeds when GLM is intentionally unavailable", async ({
    page,
    request,
  }) => {
    test.skip(
      !liveVisionFallbackEnabled,
      "Set PW_LIVE_AI_VISION_FALLBACK=1 only after making active ZAI/GLM unavailable and restarting backend. Confirm logs show Gemini (or local) attempt.",
    );

    const marker = uniquePublicMarker("STAGEF-LIVE-VFB");
    const user = await registerAndLogin(request, uniqueEmail("e2e-stagef-vfb"));
    await redeemAccessCode(request, user.token);
    await setSessionToken(page, user.token);

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.locator("select").selectOption("wallet");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = await selectAndConfirmImage(page);
    const visionWait = page.waitForResponse(
      (res) =>
        res.url().includes("/api/v1/vision/suggest") && res.request().method() === "POST",
      { timeout: 180_000 },
    );
    await step2.getByRole("button", { name: /Suggest from photo/ }).click();
    const visionRes = await visionWait;
    expect(visionRes.ok(), `vision/suggest status ${visionRes.status()}`).toBeTruthy();
    const body = await visionRes.json();
    expect(body.ok, `vision fallback fail-closed reason=${body.reason ?? "unknown"}`).toBeTruthy();
    expect(body.source).toBe("ai");

    const desc = String(body.description || `Live vision fallback ${marker}`);
    const withMarker = desc.includes(marker) ? desc : `${desc} ${marker}`;
    await step2.getByPlaceholder("Describe your item...").fill(withMarker);
    await step2.getByPlaceholder("e.g. Library 1st floor").fill(`Fallback lobby ${marker}`);

    await page.getByRole("button", { name: "Next", exact: true }).click();
    await assertNoProviderLeakInBody(page);
    await reviewPublishThroughUi(page);
    await assertFeedShowsMarker(page, marker);
  });
});
