import fs from "node:fs";
import path from "node:path";

import { test, expect, type Page } from "@playwright/test";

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
 * LIVE-03 (unified Smart Draft wallet photo + note) is extra-gated:
 * - PW_LIVE_AI=1 and PW_LIVE_SMART_DRAFT_IMAGE must point to an existing local image.
 * - Never hard-codes operator image paths into the repo.
 *
 * Operator:
 *   $env:PW_LIVE_AI="1"
 *   npm run e2e -- e2e/28-ai-live-hosted-smoke.spec.ts
 */
const liveAiEnabled = process.env.PW_LIVE_AI === "1";
const liveVisionFallbackEnabled = process.env.PW_LIVE_AI_VISION_FALLBACK === "1";
const liveSmartDraftImage = (process.env.PW_LIVE_SMART_DRAFT_IMAGE ?? "").trim();
const liveSmartDraftImageReady =
  liveSmartDraftImage.length > 0 && fs.existsSync(liveSmartDraftImage);

/**
 * After successful Smart Draft assist the product auto-advances to Step 3 Review.
 * To inject a stable public feed marker, step Back to Step 2, edit, then return.
 */
async function injectMarkerOnStep2ThenReturnToReview(page: Page, publicDescription: string) {
  const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
  await expect(step3).toBeVisible({ timeout: 30_000 });

  await page.getByRole("button", { name: "Back", exact: true }).click();
  const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
  await expect(step2).toBeVisible();
  await expect(step2.getByPlaceholder("Describe your item...")).not.toHaveValue("");
  await step2.getByPlaceholder("Describe your item...").fill(publicDescription);
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect(step3).toBeVisible();
}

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

    // Product auto-advances to Step 3 Review after successful Smart Draft assist.
    const publicDescription = `Live text wallet ${marker}`;
    await injectMarkerOnStep2ThenReturnToReview(page, publicDescription);

    await assertNoProviderLeakInBody(page);
    await reviewPublishThroughUi(page);
    await assertFeedShowsMarker(page, marker);
    await assertNoProviderLeakInBody(page);
  });

  /**
   * LIVE-01B (Stage G): Vietnamese prompt WITH diacritics.
   * Proves the primary student-facing VI text path through reviewed publish.
   * Still opt-in (PW_LIVE_AI=1). Not a provider-fallback proof.
   */
  test("LIVE-01B: Vietnamese diacritics text path fills draft and can publish", async ({
    page,
    request,
  }) => {
    const marker = uniquePublicMarker("STAGEG-LIVE-VI");
    const user = await registerAndLogin(request, uniqueEmail("e2e-stageg-vi"));
    await redeemAccessCode(request, user.token);
    await setSessionToken(page, user.token);

    await page.goto("/create-post");
    const launcher = page.getByTestId("ai-assistant-launcher");
    await expect(launcher).toBeVisible({ timeout: 30_000 });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-lost").click();

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1.getByRole("radio", { name: "Lost item" })).toBeChecked();

    // Synthetic Vietnamese with diacritics (no real personal data).
    // Keep this string as UTF-8 source (do not re-encode or strip diacritics).
    const livePrompt =
      `Tôi mất một cái ví da nâu lúc 17g30 ở thư viện khu A gần cổng chính. Marker ${marker}.`;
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
    expect(String(body.category || "").length).toBeGreaterThan(0);
    expect(String(body.description || "").length).toBeGreaterThan(0);

    // Product auto-advances to Step 3 Review after successful Smart Draft assist.
    const publicDescription = `Ví da nâu synthetic ${marker}`;
    await injectMarkerOnStep2ThenReturnToReview(page, publicDescription);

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

  /**
   * LIVE-03: real unified Smart Draft flow — found + operator wallet image + note
   * "Thư viện, 5 PM" → Prepare once → Review only.
   *
   * Extra gates: PW_LIVE_AI=1 and PW_LIVE_SMART_DRAFT_IMAGE → existing local file.
   * Never hard-codes operator image paths. Does not mock Vision/Text routes.
   * Does not run LIVE-02B / does not claim Gemini fallback.
   */
  test("LIVE-03: unified Smart Draft wallet photo + Thư viện 5 PM reaches Review", async ({
    page,
    request,
  }, testInfo) => {
    test.skip(
      !liveSmartDraftImageReady,
      "Set PW_LIVE_SMART_DRAFT_IMAGE to an existing local wallet image path (operator-supplied; never commit paths).",
    );

    const imagePath = path.resolve(liveSmartDraftImage);
    const user = await registerAndLogin(
      request,
      uniqueEmail("e2e-live03-sd"),
      "Password123!",
      "vi",
    );
    await redeemAccessCode(request, user.token);
    await setSessionToken(page, user.token);

    await page.goto("/create-post");
    await page.getByRole("button", { name: "VI" }).click();
    const launcher = page.getByTestId("ai-assistant-launcher");
    await expect(launcher).toBeVisible({ timeout: 30_000 });
    await launcher.click();
    await expect(page.getByTestId("ai-assistant-intents")).toBeVisible();

    await page.getByTestId("assistant-intent-found").click();

    // Use normal Smart Draft image selection + redaction confirmation UI.
    await page.getByTestId("smart-draft-upload-cta").click();
    const host = page.getByTestId("smart-draft-redaction-host");
    await expect(host).toBeVisible();
    await host.locator('input[type="file"]').setInputFiles(imagePath);

    const canvas = host.locator("canvas");
    await expect(canvas).toBeVisible({ timeout: 30_000 });
    // Normal selection already belongs to the form before optional redaction.
    await expect(page.getByTestId("smart-draft-photo-ready")).toBeVisible();
    const box = await canvas.boundingBox();
    if (!box) throw new Error("canvas bounding box not available");
    await canvas.hover({ position: { x: 5, y: 5 } });
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 10 });
    await page.mouse.up();
    await expect(host.getByText(/rectangle\(s\) drawn|Đã vẽ \d+ hình chữ nhật/)).toContainText(
      "1",
      { timeout: 10_000 },
    );
    await host.getByRole("button", { name: /Apply redaction|Áp dụng che/ }).click();
    await host
      .getByRole("button", { name: /Use redacted image|Dùng ảnh đã che|Use this image|Dùng ảnh này/ })
      .click();
    await expect(page.getByTestId("smart-draft-photo-ready")).toBeVisible();

    await page.getByTestId("ai-assistant-input").fill("Nhặt được tại Thư viện lúc 5 giờ chiều.");

    const visionWait = page.waitForResponse(
      (res) =>
        res.url().includes("/api/v1/vision/suggest") && res.request().method() === "POST",
      { timeout: 180_000 },
    );
    const textWait = page.waitForResponse(
      (res) =>
        res.url().includes("/api/v1/text-ai/suggest") && res.request().method() === "POST",
      { timeout: 180_000 },
    );

    await page.getByTestId("ai-assistant-submit").click();

    const [visionRes, textRes] = await Promise.all([visionWait, textWait]);
    expect(visionRes.ok(), `vision/suggest status ${visionRes.status()}`).toBeTruthy();
    expect(textRes.ok(), `text-ai/suggest status ${textRes.status()}`).toBeTruthy();

    const visionBody = await visionRes.json();
    const textBody = await textRes.json();
    expect(visionBody.ok, `vision fail-closed reason=${visionBody.reason ?? "unknown"}`).toBeTruthy();
    expect(visionBody.source).toBe("ai");
    expect(textBody.ok, `text fail-closed reason=${textBody.reason ?? "unknown"}`).toBeTruthy();
    expect(textBody.source).toBe("ai");
    // Wallet fixture: category must resolve to wallet (provider-neutral field).
    expect(String(visionBody.category || "").toLowerCase()).toBe("wallet");

    // Evidence only: report actual hosted Vision description (non-deterministic wording).
    // Do not assert exact brown leather phrasing.
    // eslint-disable-next-line no-console
    console.log(
      "[LIVE-03 evidence] vision.category=",
      visionBody.category,
      "vision.description=",
      visionBody.description,
    );

    // Review only — never publish from auto-advance.
    const step3 = page.locator("fieldset", {
      has: page.getByText(/Bước 3: Xác nhận & gửi|Step 3: Review & submit/),
    });
    await expect(step3).toBeVisible({ timeout: 30_000 });
    await page.screenshot({ path: testInfo.outputPath("live03-review.png"), fullPage: true });
    await expect(page.getByRole("heading", { name: /Post Published|Đã đăng/ })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: /Public Post Preview|Xem trước/ })).toHaveCount(
      0,
    );

    // Inspect fields via Back.
    await page.getByRole("button", { name: /Quay lại|Back/ }).click();
    const step2 = page.locator("fieldset", {
      has: page.getByText(/Bước 2: Chi tiết bản nháp|Bước 2: Mô tả|Step 2: Draft details|Step 2: Description/),
    });
    await expect(step2).toBeVisible();
    await expect(page.getByTestId("draft-details-location")).toHaveValue("Thư viện");
    const startVal = await page.getByTestId("event-time-start").inputValue();
    expect(startVal).toMatch(/T17:00$/);
    await expect(page.getByTestId("event-time-end")).toHaveValue("");
    const descVal = await page
      .getByTestId("draft-details-description")
      .inputValue();
    expect(descVal.trim().length).toBeGreaterThan(0);

    await assertNoProviderLeakInBody(page);
  });
});
