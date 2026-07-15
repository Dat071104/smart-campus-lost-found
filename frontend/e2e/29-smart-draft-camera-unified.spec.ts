import path from "node:path";
import { fileURLToPath } from "node:url";

import { test, expect, type Page } from "@playwright/test";

import {
  mergeUnifiedSmartDraft,
  parseTimeOfDayFromNote,
  buildGenericDescription,
  inferKnownCampusLocationFromNote,
  todayAtLocalTime,
} from "../src/features/posts/utils/unified-smart-draft";
import { registerAndLogin } from "./support/api";
import { openAssistant, uniqueEmail } from "./support/assistant";
import { mockCapabilities } from "./support/capabilities";
import { setSessionToken } from "./support/ui";

const dirname = path.dirname(fileURLToPath(import.meta.url));
const fixturePath = path.join(dirname, "support", "fixtures", "redaction-target.png");

/** Confirm photo after drawing one redaction rectangle (Apply → Use redacted image). */
async function selectAndConfirmImageInSmartDraft(page: Page, imagePath = fixturePath) {
  const host = page.getByTestId("smart-draft-redaction-host");
  await expect(host).toBeVisible();
  await host.locator('input[type="file"]').setInputFiles(imagePath);

  const canvas = host.locator("canvas");
  await expect(canvas).toBeVisible();
  const box = await canvas.boundingBox();
  if (!box) throw new Error("canvas bounding box not available");

  await canvas.hover({ position: { x: 5, y: 5 } });
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 10 });
  await page.mouse.up();

  // EN: "1 rectangle(s) drawn" / VI: "Đã vẽ 1 hình chữ nhật"
  // Avoid bare "hình chữ nhật" — that also matches the draw-help copy.
  await expect(host.getByText(/rectangle\(s\) drawn|Đã vẽ \d+ hình chữ nhật/)).toContainText(
    "1",
    { timeout: 10_000 },
  );
  await host.getByRole("button", { name: /Apply redaction|Áp dụng che/ }).click();
  await host
    .getByRole("button", { name: /Use redacted image|Dùng ảnh đã che|Use this image|Dùng ảnh này/ })
    .click();
  await expect(page.getByTestId("smart-draft-photo-ready")).toBeVisible();
}

/** Zero-rectangle path: primary "Use this image" becomes photo-ready in one action. */
async function selectAndConfirmImageNoRedaction(page: Page, imagePath = fixturePath) {
  const host = page.getByTestId("smart-draft-redaction-host");
  await expect(host).toBeVisible();
  await host.locator('input[type="file"]').setInputFiles(imagePath);
  const canvas = host.locator("canvas");
  await expect(canvas).toBeVisible();
  await expect(host.getByTestId("image-redaction-rect-count")).toContainText(/0/);
  await host.getByTestId("image-use-without-redaction").click();
  await expect(page.getByTestId("smart-draft-photo-ready")).toBeVisible();
}

/** Select an ordinary Smart Draft image but deliberately skip a second confirm action. */
async function selectImageWithoutSecondConfirm(page: Page, imagePath = fixturePath) {
  const host = page.getByTestId("smart-draft-redaction-host");
  await expect(host).toBeVisible();
  await host.locator('input[type="file"]').setInputFiles(imagePath);
  await expect(host.locator("canvas")).toBeVisible();
}

const step2Label = /Step 2: Draft details|Bước 2: Chi tiết bản nháp|Step 2: Description|Bước 2: Mô tả/;
const step3Label = /Step 3: Review & submit|Bước 3: Xác nhận & gửi/;

/**
 * Controlled UX slice G + Unified Smart Draft:
 * camera-first entry, no capture=environment, no auto getUserMedia on open,
 * one Prepare CTA, merge Vision+Text, one event time, auto-advance to Review only.
 */
test.describe("Smart Draft camera-first + unified prepare", () => {
  test("merge helper: wallet fixture contract + text-only partial + precedence", () => {
    const now = new Date(2026, 6, 10, 12, 0, 0); // local 2026-07-10

    // Image + note → category wallet, safe description, location, one start, blank end.
    const full = mergeUnifiedSmartDraft({
      postType: "found",
      note: "Thư viện, 5g chiều",
      current: {},
      locked: {},
      vision: {
        category: "wallet",
        description: "",
        location_text: null,
        event_time_start: null,
        event_time_end: null,
        assistant_hint: null,
        missing_fields: ["description", "location_text"],
      },
      text: {
        category: null,
        description: null,
        location_text: "Library A",
        event_time_start: null,
        event_time_end: "2026-07-10T18:00",
        assistant_hint: "Confirm details.",
        missing_fields: ["category"],
      },
      now,
      locale: "en",
    });
    expect(full.values.category).toBe("wallet");
    expect(full.values.location_text).toBe("Library A");
    expect(full.values.event_time_start).toBe(todayAtLocalTime(17, 0, now));
    expect(full.values.event_time_end).toBeUndefined();
    expect(full.values.description).toMatch(/Wallet reported near Library A/i);
    expect(full.canAutoAdvanceToReview).toBe(true);
    expect(full.timeAssumptionUsed).toBe(true);
    expect(full.categoryMissing).toBe(false);

    // Text-only partial: location/time ok; category + description stay missing; no review advance.
    const partial = mergeUnifiedSmartDraft({
      postType: "lost",
      note: "Thư viện, 5g chiều",
      current: {},
      locked: {},
      text: {
        category: null,
        description: null,
        location_text: "Library A",
        event_time_start: null,
        event_time_end: null,
        missing_fields: ["category", "description"],
      },
      now,
      locale: "en",
    });
    expect(partial.values.category).toBeUndefined();
    expect(partial.values.description).toBeUndefined();
    expect(partial.values.location_text).toBe("Library A");
    expect(partial.values.event_time_start).toBe(todayAtLocalTime(17, 0, now));
    expect(partial.canAutoAdvanceToReview).toBe(false);
    expect(partial.categoryMissing).toBe(true);

    // User-edit precedence: locked category never overwritten.
    const locked = mergeUnifiedSmartDraft({
      postType: "found",
      note: "note",
      current: { category: "key", location_text: "Gate B" },
      locked: { category: true, location_text: true },
      vision: { category: "wallet", description: "Vision wallet" },
      text: { category: "phone", location_text: "Library A" },
      now,
      locale: "en",
    });
    expect(locked.values.category).toBe("key");
    expect(locked.values.location_text).toBe("Gate B");
    expect(locked.values.description).toBe("Vision wallet");

    // Vision's broad `other` must not override Text AI's specific category.
    const specificTextBeatsOtherVision = mergeUnifiedSmartDraft({
      postType: "lost",
      note: "Xe đạp ở bãi xe",
      current: {},
      locked: {},
      vision: { category: "other", description: "Blue bicycle" },
      text: { category: "vehicle_related", description: "Xe đạp gấp màu xanh" },
      now,
      locale: "vi",
    });
    expect(specificTextBeatsOtherVision.values.category).toBe("vehicle_related");

    const aiOtherStaysEditable = mergeUnifiedSmartDraft({
      postType: "found",
      note: "Bình nước ở hành lang",
      current: {},
      locked: {},
      vision: { category: "other", description: "Bình nước màu xanh" },
      text: { category: "other", description: "Bình nước màu xanh" },
      now,
      locale: "vi",
    });
    expect(aiOtherStaysEditable.values.category).toBe("other");
    expect(aiOtherStaysEditable.canAutoAdvanceToReview).toBe(false);
    expect(aiOtherStaysEditable.status).toBe("partial");

    expect(parseTimeOfDayFromNote("5 PM")).toEqual({ hour: 17, minute: 0 });
    expect(parseTimeOfDayFromNote("5g chiều")).toEqual({ hour: 17, minute: 0 });
    expect(parseTimeOfDayFromNote("17:30")).toEqual({ hour: 17, minute: 30 });
    expect(parseTimeOfDayFromNote("12 giờ trưa")).toEqual({ hour: 12, minute: 0 });
    expect(parseTimeOfDayFromNote("5 giờ chiều")).toEqual({ hour: 17, minute: 0 });
    expect(parseTimeOfDayFromNote("9 giờ sáng")).toEqual({ hour: 9, minute: 0 });
    expect(parseTimeOfDayFromNote("Làm mất ở căn tin lúc 12 giờ trưa.")).toEqual({
      hour: 12,
      minute: 0,
    });
    expect(parseTimeOfDayFromNote("Nhặt được tại Thư viện lúc 5 giờ chiều.")).toEqual({
      hour: 17,
      minute: 0,
    });
    expect(parseTimeOfDayFromNote("Nhặt được gần thư viện lúc 9 giờ sáng.")).toEqual({
      hour: 9,
      minute: 0,
    });
    expect(parseTimeOfDayFromNote("Thư viện")).toBeNull();
    expect(buildGenericDescription("wallet", "Library A", "found", "en")).toBe(
      "Wallet reported near Library A",
    );
    expect(buildGenericDescription("wallet", "Thư viện", "found", "vi")).toBe(
      "Tìm thấy ví gần Thư viện",
    );
    expect(buildGenericDescription("wallet", "Thư viện", "lost", "vi")).toBe(
      "Báo mất ví gần Thư viện",
    );

    // Bottle / AI other: Draft Details path, not auto Review.
    expect(aiOtherStaysEditable.needsCategoryConfirmation).toBe(true);
  });

  test("merge helper: known-campus location fallback + locale generics + no free-text location", () => {
    const now = new Date(2026, 6, 10, 12, 0, 0);

    // Exact product note: Text AI has no location → deterministic “Thư viện”.
    const viFound = mergeUnifiedSmartDraft({
      postType: "found",
      note: "Thư viện, 5 PM",
      current: {},
      locked: {},
      vision: {
        category: "wallet",
        description: "Ví da màu nâu",
        location_text: null,
        event_time_start: null,
        event_time_end: null,
      },
      text: {
        category: null,
        description: null,
        location_text: null,
        event_time_start: null,
        event_time_end: null,
      },
      now,
      locale: "vi",
    });
    expect(viFound.values.category).toBe("wallet");
    expect(viFound.values.description).toBe("Ví da màu nâu");
    expect(viFound.values.location_text).toBe("Thư viện");
    expect(viFound.values.event_time_start).toBe(todayAtLocalTime(17, 0, now));
    expect(viFound.values.event_time_end).toBeUndefined();
    expect(viFound.canAutoAdvanceToReview).toBe(true);

    // Category-only Vision → Vietnamese generic description (no invented color/brand).
    const viGeneric = mergeUnifiedSmartDraft({
      postType: "found",
      note: "Thư viện, 5 PM",
      current: {},
      locked: {},
      vision: { category: "wallet", description: "" },
      text: { location_text: null, description: null },
      now,
      locale: "vi",
    });
    expect(viGeneric.values.description).toBe("Tìm thấy ví gần Thư viện");
    expect(viGeneric.canAutoAdvanceToReview).toBe(true);

    // Unknown free text must never become location_text.
    const unknownLoc = mergeUnifiedSmartDraft({
      postType: "found",
      note: "gần bàn học tầng 3 phòng 301, 5 PM",
      current: {},
      locked: {},
      vision: { category: "wallet", description: "Ví" },
      text: { location_text: null },
      now,
      locale: "vi",
    });
    expect(unknownLoc.values.location_text).toBeUndefined();
    expect(unknownLoc.values.event_time_start).toBe(todayAtLocalTime(17, 0, now));

    // Locked location never overwritten by allowlist or Text AI.
    const lockedLoc = mergeUnifiedSmartDraft({
      postType: "found",
      note: "Thư viện, 5 PM",
      current: { location_text: "Cổng B" },
      locked: { location_text: true },
      vision: { category: "wallet", description: "Ví" },
      text: { location_text: "AI place" },
      now,
      locale: "vi",
    });
    expect(lockedLoc.values.location_text).toBe("Cổng B");

    // Location/time alone without category → no Review advance.
    const noCategory = mergeUnifiedSmartDraft({
      postType: "found",
      note: "Thư viện, 5 PM",
      current: {},
      locked: {},
      text: { category: null, description: null, location_text: null },
      now,
      locale: "vi",
    });
    expect(noCategory.values.location_text).toBe("Thư viện");
    expect(noCategory.values.event_time_start).toBe(todayAtLocalTime(17, 0, now));
    expect(noCategory.values.category).toBeUndefined();
    expect(noCategory.values.description).toBeUndefined();
    expect(noCategory.canAutoAdvanceToReview).toBe(false);

    // Text AI location preferred over deterministic allowlist.
    const textPreferred = mergeUnifiedSmartDraft({
      postType: "found",
      note: "Thư viện, 5 PM",
      current: {},
      locked: {},
      vision: { category: "wallet", description: "Ví" },
      text: { location_text: "Library Building A" },
      now,
      locale: "en",
    });
    expect(textPreferred.values.location_text).toBe("Library Building A");

    // Deterministic allowlist preferred over vision location when text has none.
    const overVision = mergeUnifiedSmartDraft({
      postType: "found",
      note: "Thư viện, 5 PM",
      current: {},
      locked: {},
      vision: { category: "wallet", description: "Ví", location_text: "Somewhere vision" },
      text: { location_text: null },
      now,
      locale: "vi",
    });
    expect(overVision.values.location_text).toBe("Thư viện");

    expect(inferKnownCampusLocationFromNote("thu vien", "vi")).toBe("Thư viện");
    expect(inferKnownCampusLocationFromNote("library", "en")).toBe("Library");
    expect(inferKnownCampusLocationFromNote("căng tin", "vi")).toBe("Căn tin");
    expect(inferKnownCampusLocationFromNote("căn tin", "vi")).toBe("Căn tin");
    expect(inferKnownCampusLocationFromNote("main gate", "en")).toBe("Main gate");
    expect(inferKnownCampusLocationFromNote("bãi xe", "vi")).toBe("Bãi xe");
    expect(inferKnownCampusLocationFromNote("random corridor", "en")).toBeNull();

    // Product note examples: cafeteria + noon, library + afternoon, morning.
    const canteen = mergeUnifiedSmartDraft({
      postType: "lost",
      note: "Làm mất ở căn tin lúc 12 giờ trưa.",
      current: {},
      locked: {},
      vision: { category: "other", description: "Blue water bottle" },
      text: { category: "other", description: null },
      now,
      locale: "vi",
    });
    expect(canteen.values.location_text).toBe("Căn tin");
    expect(canteen.values.event_time_start).toBe(todayAtLocalTime(12, 0, now));
    expect(canteen.values.event_time_end).toBeUndefined();
    expect(canteen.needsCategoryConfirmation).toBe(true);
    expect(canteen.canAutoAdvanceToReview).toBe(false);

    const afternoon = mergeUnifiedSmartDraft({
      postType: "found",
      note: "Nhặt được tại Thư viện lúc 5 giờ chiều.",
      current: {},
      locked: {},
      vision: { category: "wallet", description: "Brown leather wallet" },
      text: { location_text: null },
      now,
      locale: "vi",
    });
    expect(afternoon.values.category).toBe("wallet");
    expect(afternoon.values.location_text).toBe("Thư viện");
    expect(afternoon.values.event_time_start).toBe(todayAtLocalTime(17, 0, now));
    expect(afternoon.values.event_time_end).toBeUndefined();
    expect(afternoon.canAutoAdvanceToReview).toBe(true);

    const morning = mergeUnifiedSmartDraft({
      postType: "found",
      note: "Nhặt được gần thư viện lúc 9 giờ sáng.",
      current: {},
      locked: {},
      vision: { category: "wallet", description: "Wallet" },
      now,
      locale: "vi",
    });
    expect(morning.values.event_time_start).toBe(todayAtLocalTime(9, 0, now));
    expect(morning.values.location_text).toBe("Thư viện");
  });

  test("Smart Draft open: camera icon + upload CTA; no capture=environment; no auto camera/network", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-open"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    let gumCalls = 0;
    await page.addInitScript(() => {
      const original = navigator.mediaDevices?.getUserMedia?.bind(navigator.mediaDevices);
      if (!original) return;
      Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
        configurable: true,
        value: (...args: Parameters<typeof original>) => {
          (window as unknown as { __gumCalls?: number }).__gumCalls =
            ((window as unknown as { __gumCalls?: number }).__gumCalls ?? 0) + 1;
          return original(...args);
        },
      });
    });

    const visionHits: string[] = [];
    const textHits: string[] = [];
    await page.route("**/api/v1/vision/suggest", async (route) => {
      visionHits.push(route.request().url());
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "wallet",
          description: "Wallet",
          source: "ai",
          reason: "ok",
          latency_ms: 1,
        }),
      });
    });
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      textHits.push(route.request().url());
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "",
          description: "",
          source: "ai",
          reason: "ok",
          latency_ms: 1,
          location_text: "Library A",
        }),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();

    await expect(page.getByTestId("smart-draft-camera-icon")).toBeVisible();
    await expect(page.getByTestId("smart-draft-upload-cta")).toBeVisible();

    // No capture="environment" anywhere on create-post.
    const captureAttrs = await page.locator("input[type='file'][capture]").count();
    expect(captureAttrs).toBe(0);
    const envCapture = await page.locator('input[capture="environment"]').count();
    expect(envCapture).toBe(0);

    gumCalls = await page.evaluate(() => (window as unknown as { __gumCalls?: number }).__gumCalls ?? 0);
    expect(gumCalls).toBe(0);
    expect(visionHits).toHaveLength(0);
    expect(textHits).toHaveLength(0);

    // Typing alone does not call AI.
    await page.getByTestId("ai-assistant-input").fill("Thư viện, 5g chiều");
    await page.waitForTimeout(200);
    expect(visionHits).toHaveLength(0);
    expect(textHits).toHaveLength(0);
  });

  test("camera chooser: Take photo calls getUserMedia only after explicit action; denied keeps upload", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-cam-deny"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    await page.addInitScript(() => {
      Object.defineProperty(navigator, "mediaDevices", {
        configurable: true,
        value: {
          getUserMedia: () =>
            Promise.reject(new DOMException("Permission denied", "NotAllowedError")),
        },
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-lost").click();

    await page.getByTestId("smart-draft-camera-icon").click();
    await expect(page.getByTestId("smart-draft-photo-chooser")).toBeVisible();
    await expect(page.getByTestId("smart-draft-take-photo")).toBeVisible();
    await expect(page.getByTestId("smart-draft-chooser-upload")).toBeVisible();
    await expect(page.getByTestId("smart-draft-chooser-cancel")).toBeVisible();

    await page.getByTestId("smart-draft-take-photo").click();
    await expect(page.getByTestId("webcam-error")).toBeVisible();
    await expect(page.getByText(/Camera unavailable/i)).toBeVisible();

    // Upload remains usable.
    await expect(page.getByTestId("smart-draft-upload-cta")).toBeEnabled();
    await page.getByTestId("smart-draft-upload-cta").click();
    await expect(page.locator('[data-testid="smart-draft-photo"] input[type="file"]')).toBeEnabled();
  });

  test("feature-absent mediaDevices: localized error path; upload still works", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-no-md"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    await page.addInitScript(() => {
      Object.defineProperty(navigator, "mediaDevices", {
        configurable: true,
        value: undefined,
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();
    await page.getByTestId("smart-draft-camera-icon").click();
    await page.getByTestId("smart-draft-take-photo").click();

    // Upload CTA always present; file input usable after open editor.
    await page.getByTestId("smart-draft-upload-cta").click();
    await expect(page.locator('[data-testid="smart-draft-photo"] input[type="file"]')).toBeEnabled();
  });

  test("capture → redaction → Prepare calls Vision once with image; Review auto-advance", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-wallet"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    const postCalls: string[] = [];
    page.on("request", (req) => {
      if (req.method() !== "POST") return;
      const url = req.url();
      if (url.includes("/api/v1/vision/suggest")) postCalls.push("vision");
      if (url.includes("/api/v1/text-ai/suggest")) postCalls.push("text");
    });
    await page.route("**/api/v1/vision/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "wallet",
          description: "",
          source: "ai",
          reason: "ok",
          latency_ms: 12,
          location_text: null,
          event_time_start: null,
          event_time_end: null,
          assistant_hint: "Confirm location.",
          missing_fields: ["location_text", "description"],
        }),
      });
    });
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "",
          description: "",
          source: "ai",
          reason: "ok",
          latency_ms: 10,
          location_text: "Library A",
          event_time_start: null,
          event_time_end: null,
          assistant_hint: null,
          missing_fields: ["category"],
        }),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();

    // Selecting a file alone must not call Vision.
    await page.getByTestId("smart-draft-upload-cta").click();
    await selectAndConfirmImageInSmartDraft(page);
    expect(postCalls.filter((c) => c === "vision")).toHaveLength(0);
    expect(postCalls.filter((c) => c === "text")).toHaveLength(0);

    // Step 1 Smart Draft must not show manual location/time inputs.
    await expect(page.getByTestId("smart-draft-location")).toHaveCount(0);
    await expect(page.getByTestId("smart-draft-event-time")).toHaveCount(0);

    await page.getByTestId("ai-assistant-input").fill("Thư viện, 5g chiều");
    await expect(page.getByTestId("ai-assistant-input")).toHaveValue("Thư viện, 5g chiều");

    await page.getByTestId("ai-assistant-submit").click();
    await expect
      .poll(() => postCalls.filter((c) => c === "vision").length, { timeout: 15_000 })
      .toBe(1);
    await expect
      .poll(() => postCalls.filter((c) => c === "text").length, { timeout: 15_000 })
      .toBe(1);

    const step3 = page.locator("fieldset", { has: page.getByText(step3Label) });
    await expect(step3).toBeVisible();
    await expect(step3.getByText("Wallet", { exact: true })).toBeVisible();
    await expect(step3.getByText(/Wallet reported near Library A/i)).toBeVisible();
    await expect(step3.getByText("Library A", { exact: true })).toBeVisible();

    // One event_time_start, blank end — inspect via Back.
    await page.getByRole("button", { name: "Back", exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(step2Label) });
    const startVal = await step2.locator('input[type="datetime-local"]').nth(0).inputValue();
    expect(startVal).toMatch(/T17:00$/);
    await expect(step2.locator('input[type="datetime-local"]').nth(1)).toHaveValue("");

    // Auto-advance never publishes.
    await expect(page.getByRole("heading", { name: "Post Published!" })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Public Post Preview" })).toHaveCount(0);
  });

  test("VI found + wallet photo note: Vision description kept; location/time deterministic; Review only", async ({
    page,
    request,
  }) => {
    // VI locale registration + switcher so generic/location labels are Vietnamese.
    const user = await registerAndLogin(
      request,
      uniqueEmail("e2e-sd-vi-wallet"),
      "Password123!",
      "vi",
    );
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    const postCalls: string[] = [];
    page.on("request", (req) => {
      if (req.method() !== "POST") return;
      const url = req.url();
      if (url.includes("/api/v1/vision/suggest")) postCalls.push("vision");
      if (url.includes("/api/v1/text-ai/suggest")) postCalls.push("text");
    });

    // Vision succeeds with category + description; Text has no usable location/time.
    await page.route("**/api/v1/vision/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "wallet",
          description: "Ví da màu nâu",
          source: "ai",
          reason: "ok",
          latency_ms: 12,
          location_text: null,
          event_time_start: null,
          event_time_end: null,
          assistant_hint: null,
          missing_fields: ["location_text"],
        }),
      });
    });
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "",
          description: "",
          source: "ai",
          reason: "ok",
          latency_ms: 8,
          location_text: null,
          event_time_start: null,
          event_time_end: null,
          assistant_hint: null,
          missing_fields: ["location_text", "event_time_start"],
        }),
      });
    });

    const authenticated = page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/v1/auth/me") &&
        response.request().method() === "GET" &&
        response.ok(),
    );
    await page.goto("/create-post");
    await authenticated;

    const localePersisted = page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/v1/auth/me/locale") &&
        response.request().method() === "PATCH" &&
        response.ok(),
    );
    await page.getByRole("button", { name: "VI" }).click();
    await localePersisted;
    // Locale persistence is asynchronous for authenticated users. Wait until
    // the UI has actually adopted Vietnamese before preparing this Vietnamese
    // note; otherwise the merge contract correctly produces the English
    // campus label ("Cafeteria") from a still-English form locale.
    await expect(page.getByRole("button", { name: "VI" })).toHaveAttribute("aria-pressed", "true");
    await page.getByTestId("ai-assistant-launcher").click();
    await expect(page.getByTestId("ai-assistant-intents")).toBeVisible();
    await page.getByTestId("assistant-intent-found").click();

    await page.getByTestId("smart-draft-upload-cta").click();
    // Redaction UI strings stay EN when the redaction component uses hard-coded EN in some paths;
    // prefer role/testid; fall back through shared helper that matches current EN copy on host.
    await selectAndConfirmImageInSmartDraft(page);

    await page.getByTestId("ai-assistant-input").fill("Thư viện, 5 PM");
    await page.getByTestId("ai-assistant-submit").click();

    await expect
      .poll(() => postCalls.filter((c) => c === "vision").length, { timeout: 15_000 })
      .toBe(1);
    await expect
      .poll(() => postCalls.filter((c) => c === "text").length, { timeout: 15_000 })
      .toBe(1);

    // Step 3 Review (VI label).
    const step3 = page.locator("fieldset", { has: page.getByText(step3Label) });
    await expect(step3).toBeVisible({ timeout: 15_000 });
    await expect(step3.getByText(/Ví|Wallet/).first()).toBeVisible();
    await expect(step3.getByText("Ví da màu nâu", { exact: true })).toBeVisible();
    await expect(step3.getByText("Thư viện", { exact: true })).toBeVisible();

    // Found remains selected — inspect draft details after back-navigation.
    await page.getByRole("button", { name: /Quay lại|Back/, exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(step2Label) });
    await expect(step2).toBeVisible();
    const startVal = await step2.locator('input[type="datetime-local"]').nth(0).inputValue();
    expect(startVal).toMatch(/T17:00$/);
    await expect(step2.locator('input[type="datetime-local"]').nth(1)).toHaveValue("");
    await expect(page.getByTestId("draft-details-location")).toHaveValue("Thư viện");
    await expect(page.getByTestId("draft-details-description")).toHaveValue("Ví da màu nâu");

    await page.getByRole("button", { name: /Quay lại|Back/, exact: true }).click();
    const step1 = page.locator("fieldset", {
      has: page.getByText(/Bước 1: Loại bài đăng|Step 1: Post type/),
    });
    // Intent buttons stay English by product contract; radio may be VI/EN.
    await expect(
      step1.getByRole("radio", { name: /Đồ nhặt được|Found item/ }),
    ).toBeChecked();
    await expect(step1.locator("select")).toHaveValue("wallet");

    // Never publish/preview from auto-advance.
    await expect(page.getByRole("heading", { name: /Post Published|Đã đăng/ })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: /Public Post Preview|Xem trước/ })).toHaveCount(
      0,
    );

    // Provider names must not appear in normal UI.
    const bodyText = (await page.locator("body").innerText()).toLowerCase();
    for (const forbidden of ["deepseek", "gemini", "ollama", "glm-4", "api.deepseek.com"]) {
      expect(bodyText).not.toContain(forbidden);
    }
  });

  test("VI category-only Vision → generic description; failed Text still uses location fallback", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(
      request,
      uniqueEmail("e2e-sd-vi-generic"),
      "Password123!",
      "vi",
    );
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    await page.route("**/api/v1/vision/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "wallet",
          description: "",
          source: "ai",
          reason: "ok",
          latency_ms: 5,
          location_text: null,
        }),
      });
    });
    // Failed Text: Vision alone + deterministic note fallback must still complete Review.
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ error_code: "text_unavailable", message_key: "TEXT_FAIL" }),
      });
    });

    await page.goto("/create-post");
    await page.getByRole("button", { name: "VI" }).click();
    await page.getByTestId("ai-assistant-launcher").click();
    await page.getByTestId("assistant-intent-found").click();
    await page.getByTestId("smart-draft-upload-cta").click();
    await selectAndConfirmImageInSmartDraft(page);
    await page.getByTestId("ai-assistant-input").fill("Thư viện, 5 PM");
    await page.getByTestId("ai-assistant-submit").click();

    const step3 = page.locator("fieldset", { has: page.getByText(step3Label) });
    await expect(step3).toBeVisible({ timeout: 15_000 });
    await expect(step3.getByText("Tìm thấy ví gần Thư viện", { exact: true })).toBeVisible();
    await expect(step3.getByText("Thư viện", { exact: true })).toBeVisible();

    await page.getByRole("button", { name: /Quay lại|Back/, exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(step2Label) });
    const startVal = await step2.locator('input[type="datetime-local"]').nth(0).inputValue();
    expect(startVal).toMatch(/T17:00$/);
    await expect(step2.locator('input[type="datetime-local"]').nth(1)).toHaveValue("");
  });

  test("zero-rectangle Smart Draft selection is photo-ready without a second image confirmation", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-zero-rect"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();
    await page.getByTestId("smart-draft-upload-cta").click();
    await selectImageWithoutSecondConfirm(page);
    await expect(page.getByTestId("smart-draft-photo-ready")).toBeVisible();
    // No misleading forced Apply when count is 0.
    await expect(page.getByTestId("image-apply-redaction")).toHaveCount(0);
  });

  test("wallet + note 5 giờ chiều fills Draft Details then Review; blank end time", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-5h-chieu"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    await page.route("**/api/v1/vision/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "wallet",
          description: "Brown leather wallet",
          source: "ai",
          reason: "ok",
          latency_ms: 5,
          location_text: null,
        }),
      });
    });
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "",
          description: "",
          source: "ai",
          reason: "ok",
          latency_ms: 5,
          location_text: null,
        }),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();
    await expect(page.getByTestId("smart-draft-location")).toHaveCount(0);
    await page.getByTestId("smart-draft-upload-cta").click();
    await selectAndConfirmImageNoRedaction(page);
    await page.getByTestId("ai-assistant-input").fill("Nhặt được tại Thư viện lúc 5 giờ chiều.");
    await page.getByTestId("ai-assistant-submit").click();

    const step3 = page.locator("fieldset", { has: page.getByText(step3Label) });
    await expect(step3).toBeVisible({ timeout: 15_000 });
    await expect(step3.getByText("Wallet", { exact: true })).toBeVisible();
    await expect(step3.getByText("Brown leather wallet", { exact: true })).toBeVisible();
    await expect(step3.getByText("Library", { exact: true })).toBeVisible();

    await page.getByRole("button", { name: "Back", exact: true }).click();
    await expect(page.getByTestId("draft-details-step")).toBeVisible();
    await expect(page.getByTestId("event-time-start")).toHaveValue(/T17:00$/);
    await expect(page.getByTestId("event-time-end")).toHaveValue("");
  });

  test("căn tin + 12 giờ trưa → Cafeteria/Căn tin + 12:00; bottle other needs confirmation", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(
      request,
      uniqueEmail("e2e-sd-bottle-other"),
      "Password123!",
      "vi",
    );
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    await page.route("**/api/v1/vision/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "other",
          description: "Bình nước màu xanh",
          source: "ai",
          reason: "ok",
          latency_ms: 5,
        }),
      });
    });
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "other",
          description: "",
          source: "ai",
          reason: "ok",
          latency_ms: 5,
          location_text: null,
        }),
      });
    });

    await page.goto("/create-post");
    await page.getByRole("button", { name: "VI" }).click();
    await page.getByTestId("ai-assistant-launcher").click();
    await page.getByTestId("assistant-intent-lost").click();
    await page.getByTestId("smart-draft-upload-cta").click();
    await selectAndConfirmImageNoRedaction(page);
    await page.getByTestId("ai-assistant-input").fill("Làm mất ở căn tin lúc 12 giờ trưa.");
    await page.getByTestId("ai-assistant-submit").click();

    // Draft Details, not Review; category needs confirmation.
    await expect(page.getByTestId("draft-details-step")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByTestId("category-needs-confirmation-panel")).toBeVisible();
    await expect(page.getByTestId("draft-details-category")).toHaveValue("other");
    await expect(page.getByTestId("draft-details-location")).toHaveValue("Căn tin");
    await expect(page.getByTestId("event-time-start")).toHaveValue(/T12:00$/);
    await expect(page.getByTestId("event-time-end")).toHaveValue("");
    await expect(page.locator("fieldset", { has: page.getByText(step3Label) })).toHaveCount(0);

    // Cannot proceed to Step 3 until category is confirmed.
    await page.getByRole("button", { name: /Tiếp|Next/ }).click();
    await expect(page.getByTestId("category-confirm-required")).toBeVisible();
    await expect(page.getByTestId("draft-details-step")).toBeVisible();

    await page.getByTestId("confirm-category-button").click();
    await page.getByRole("button", { name: /Tiếp|Next/ }).click();
    await expect(page.locator("fieldset", { has: page.getByText(step3Label) })).toBeVisible();
    // Never auto-publish.
    await expect(page.getByRole("heading", { name: /Post Published|Đã đăng/ })).toHaveCount(0);
  });

  test("9 giờ sáng parses to 09:00 on Draft Details", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-9h-sang"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    await page.route("**/api/v1/vision/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "wallet",
          description: "Wallet",
          source: "ai",
          reason: "ok",
          latency_ms: 5,
        }),
      });
    });
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "",
          description: "",
          source: "ai",
          reason: "ok",
          latency_ms: 5,
        }),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();
    await page.getByTestId("smart-draft-upload-cta").click();
    await selectAndConfirmImageNoRedaction(page);
    await page.getByTestId("ai-assistant-input").fill("Nhặt được gần thư viện lúc 9 giờ sáng.");
    await page.getByTestId("ai-assistant-submit").click();

    const step3 = page.locator("fieldset", { has: page.getByText(step3Label) });
    await expect(step3).toBeVisible({ timeout: 15_000 });
    await page.getByRole("button", { name: "Back", exact: true }).click();
    await expect(page.getByTestId("event-time-start")).toHaveValue(/T09:00$/);
  });

  test("unknown location text does not become location_text; locked location preserved", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-loc-guard"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    await page.route("**/api/v1/vision/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "wallet",
          description: "Wallet",
          source: "ai",
          reason: "ok",
          latency_ms: 5,
        }),
      });
    });
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "",
          description: "",
          source: "ai",
          reason: "ok",
          latency_ms: 5,
          location_text: null,
        }),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();
    await page.getByTestId("smart-draft-upload-cta").click();
    await selectAndConfirmImageInSmartDraft(page);
    // Note has no allowlist place — must not invent location from free text.
    await page.getByTestId("ai-assistant-input").fill("near table 12 room 301, 5 PM");
    await page.getByTestId("ai-assistant-submit").click();

    const step3 = page.locator("fieldset", { has: page.getByText(step3Label) });
    await expect(step3).toBeVisible({ timeout: 15_000 });
    await expect(step3.getByText("near table 12 room 301")).toHaveCount(0);

    await page.getByRole("button", { name: "Back", exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(step2Label) });
    await expect(page.getByTestId("draft-details-location")).toHaveValue("");

    // User locks location on Draft Details; second prepare must not overwrite.
    await page.getByTestId("draft-details-location").fill("My Gate");
    await page.getByTestId("ai-assistant-input").fill("near table 12 room 301, 5 PM again");
    await page.getByTestId("ai-assistant-submit").click();
    // Second prepare may auto-advance to Review — wait, then return to Draft Details.
    await expect
      .poll(
        async () => {
          if (await page.locator("fieldset", { has: page.getByText(step3Label) }).isVisible()) {
            return "step3";
          }
          if (await page.getByTestId("draft-details-step").isVisible()) {
            return "step2";
          }
          return "pending";
        },
        { timeout: 15_000 },
      )
      .not.toBe("pending");
    if (await page.locator("fieldset", { has: page.getByText(step3Label) }).isVisible()) {
      await page.getByRole("button", { name: "Back", exact: true }).click();
    }
    await expect(page.getByTestId("draft-details-step")).toBeVisible();
    await expect(page.getByTestId("draft-details-location")).toHaveValue("My Gate");
  });

  test("no category → no automatic Review advance even when location/time parse", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-no-cat"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    // Text-only path with empty category/description; no image → no Vision category.
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "",
          description: "",
          source: "ai",
          reason: "ok",
          latency_ms: 5,
          location_text: null,
          event_time_start: null,
          event_time_end: null,
          missing_fields: ["category", "description"],
        }),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();
    await page.getByTestId("ai-assistant-input").fill("Thư viện, 5 PM");
    await page.getByTestId("ai-assistant-submit").click();

    // Stays on Draft Details (Step 2), not Review.
    const step2 = page.locator("fieldset", { has: page.getByText(step2Label) });
    await expect(step2).toBeVisible({ timeout: 15_000 });
    await expect(page.locator("fieldset", { has: page.getByText(step3Label) })).toHaveCount(0);

    await expect(page.getByTestId("draft-details-location")).toHaveValue("Library");
    const startVal = await step2.locator('input[type="datetime-local"]').nth(0).inputValue();
    expect(startVal).toMatch(/T17:00$/);
  });

  test("user-edit precedence: manual category/location/time not overwritten", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-lock"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "wallet",
          description: "Suggested wallet text",
          source: "ai",
          reason: "ok",
          latency_ms: 5,
          location_text: "AI Location",
          event_time_start: "2026-07-08T10:00",
          event_time_end: "2026-07-08T11:00",
        }),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-lost").click();
    await page.getByTestId("ai-assistant-input").fill("some note");
    await page.getByTestId("ai-assistant-submit").click();

    // Complete draft may land on Review; step back to inspect editable values.
    const step3 = page.locator("fieldset", { has: page.getByText(step3Label) });
    await expect(step3).toBeVisible({ timeout: 15_000 });
    await page.getByRole("button", { name: "Back", exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(step2Label) });
    await expect(step2).toBeVisible();
    await expect(page.getByTestId("draft-details-location")).toHaveValue("AI Location");
    await expect(page.getByTestId("draft-details-category")).toHaveValue("wallet");

    // User edits on Draft Details lock and survive a second prepare.
    await page.getByTestId("draft-details-location").fill("Edited Gate");
    await page.getByTestId("event-time-start").fill("2026-07-01T09:15");
    await page.getByTestId("ai-assistant-input").fill("second prepare note");
    await page.getByTestId("ai-assistant-submit").click();
    await expect
      .poll(
        async () => {
          if (await page.locator("fieldset", { has: page.getByText(step3Label) }).isVisible()) {
            return "step3";
          }
          if (await page.getByTestId("draft-details-step").isVisible()) {
            return "step2";
          }
          return "pending";
        },
        { timeout: 15_000 },
      )
      .not.toBe("pending");
    if (await page.locator("fieldset", { has: page.getByText(step3Label) }).isVisible()) {
      await page.getByRole("button", { name: "Back", exact: true }).click();
    }
    await expect(page.getByTestId("draft-details-step")).toBeVisible();
    await expect(page.getByTestId("draft-details-location")).toHaveValue("Edited Gate");
    await expect(page.getByTestId("event-time-start")).toHaveValue("2026-07-01T09:15");
  });

  test("Vision failure fail-closed: no auto-advance, no private mutation, no raw error", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-vfail"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/vision/suggest", async (route) => {
      await route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({
          error_code: "upstream_raw_should_not_render",
          message_key: "RAW_PROVIDER_STACK",
        }),
      });
    });
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ error_code: "text_raw", message_key: "TEXT_RAW" }),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();
    await page.getByTestId("smart-draft-upload-cta").click();
    await selectAndConfirmImageInSmartDraft(page);
    await page.getByTestId("ai-assistant-input").fill("note");
    await page.getByTestId("ai-assistant-submit").click();

    await expect(page.getByTestId("ai-assistant-error")).toBeVisible();
    await expect(page.getByText(/RAW_PROVIDER_STACK/)).toHaveCount(0);
    await expect(page.getByText(/upstream_raw_should_not_render/)).toHaveCount(0);
    await expect(page.locator("fieldset", { has: page.getByText("Step 1: Post type") })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Public Post Preview" })).toHaveCount(0);
  });

  test("Mode 0: no Smart Draft shell; manual creation still works", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-sd-mode0"));
    await setSessionToken(page, user.token);
    // No capability mock → Mode 0 fail-closed.
    await page.goto("/create-post");
    await expect(page.getByTestId("ai-assistant-shell")).toHaveCount(0);
    await expect(page.getByTestId("smart-draft-camera-icon")).toHaveCount(0);

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Lost item" }).check({ force: true });
    await step1.locator("select").selectOption("wallet");
    await page.getByRole("button", { name: "Next", exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await step2.getByPlaceholder("Describe your item...").fill("Manual mode0 wallet");
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByText("Step 3: Review & submit")).toBeVisible();
  });
});
