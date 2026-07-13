import fs from "node:fs";
import path from "node:path";

import { expect, test, type Locator, type Page, type Route } from "@playwright/test";

import {
  API_BASE_URL,
  E2E_ADMIN_EMAIL,
  E2E_ADMIN_PASSWORD,
  createAndPublishPost,
  redeemAccessCode,
  registerAndLogin,
} from "./support/api";
import { openAssistant, reviewPublishThroughUi, uniqueEmail } from "./support/assistant";
import { loginViaUi, setSessionToken } from "./support/ui";

/**
 * Opt-in, paid demo matrix. It deliberately uses only operator-supplied images,
 * is skipped unless explicitly enabled, and paces every forwarded paid request
 * by at least 15 seconds. It is evidence, not a deterministic CI gate.
 */
const liveEnabled = process.env.PW_LIVE_AI === "1";
const assetsDir = (process.env.PW_LIVE_DEMO_ASSETS_DIR ?? "").trim();
const requiredAssets = [
  "D02_found_phone_en_photo.png",
  "D05_found_student_card_vi_redaction.png",
  "D06_lost_bicycle_vi_photo.png",
  "D07_found_laptop_vi_photo.png",
  "D08_found_bottle_vi_partial.png",
];
const assetsReady =
  assetsDir.length > 0 && requiredAssets.every((asset) => fs.existsSync(path.join(assetsDir, asset)));

let lastPaidForwardedAt = 0;
const PAID_CALL_GAP_MS = 20_000;

function asset(name: string) {
  return path.resolve(assetsDir, name);
}

async function waitForPaidSlot() {
  const remaining = PAID_CALL_GAP_MS - (Date.now() - lastPaidForwardedAt);
  if (remaining > 0) {
    // eslint-disable-next-line no-console
    console.log(`[demo-matrix] waiting ${remaining}ms before the next paid API call`);
    await new Promise<void>((resolve) => setTimeout(resolve, remaining));
  }
  lastPaidForwardedAt = Date.now();
}

async function forwardWithPacing(route: Route) {
  await waitForPaidSlot();
  await route.continue();
}

async function installPaidPacing(page: Page) {
  await page.route("**/api/v1/vision/suggest", forwardWithPacing);
  await page.route("**/api/v1/text-ai/suggest", forwardWithPacing);
}

async function startSmartDraft(page: Page, token: string, locale: "vi" | "en") {
  await setSessionToken(page, token);
  await page.goto("/create-post");
  if (locale === "vi") {
    await page.getByRole("button", { name: "VI", exact: true }).click();
  }
  await page.getByTestId("ai-assistant-launcher").click();
  await page.getByTestId("ai-assistant-intents").waitFor();
}

async function confirmSmartImage(page: Page, imagePath: string, redactBoxes = 1) {
  await page.getByTestId("smart-draft-upload-cta").click();
  const host = page.getByTestId("smart-draft-redaction-host");
  await expect(host).toBeVisible();
  await host.locator('input[type="file"]').setInputFiles(imagePath);
  const canvas = host.locator("canvas");
  await expect(canvas).toBeVisible({ timeout: 30_000 });
  const box = await canvas.boundingBox();
  if (!box) throw new Error("redaction canvas bounding box unavailable");

  for (let index = 0; index < redactBoxes; index += 1) {
    const left = box.x + box.width * (index === 0 ? 0.02 : 0.35);
    const top = box.y + box.height * (index === 0 ? 0.02 : 0.35);
    const width = box.width * (redactBoxes > 1 ? 0.16 : 0.06);
    const height = box.height * (redactBoxes > 1 ? 0.16 : 0.06);
    await canvas.hover({ position: { x: left - box.x, y: top - box.y } });
    await page.mouse.down();
    await page.mouse.move(left + width, top + height, { steps: 8 });
    await page.mouse.up();
  }

  if (redactBoxes === 0) {
    await host.getByRole("button", { name: /Use this image|Dùng ảnh này/ }).click();
  } else {
    await expect(host.getByText(/rectangle\(s\) drawn|Đã vẽ \d+ hình chữ nhật/)).toContainText(
      String(redactBoxes),
      { timeout: 10_000 },
    );
    await host.getByRole("button", { name: /Apply redaction|Áp dụng che/ }).click();
    await host
      .getByRole("button", { name: /Use redacted image|Dùng ảnh đã che|Use this image|Dùng ảnh này/ })
      .click();
  }
  await expect(page.getByTestId("smart-draft-photo-ready")).toBeVisible();
}

async function prepareLive(page: Page, note: string, hasImage: boolean) {
  const visionWait = hasImage
    ? page.waitForResponse(
        (response) =>
          response.url().includes("/api/v1/vision/suggest") && response.request().method() === "POST",
        { timeout: 240_000 },
      )
    : null;
  const textWait = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/text-ai/suggest") && response.request().method() === "POST",
    { timeout: 240_000 },
  );

  await page.getByTestId("ai-assistant-input").fill(note);
  await page.getByTestId("ai-assistant-submit").click();

  const textResponse = await textWait;
  const visionResponse = visionWait ? await visionWait : null;
  return {
    text: await textResponse.json(),
    vision: visionResponse ? await visionResponse.json() : null,
  };
}

function reviewFieldset(page: Page) {
  return page.locator("fieldset", { has: page.getByText(/Step 3: Review & submit|Bước 3: Xác nhận & gửi/) });
}

test.describe("D01-D08 opt-in live demo matrix", () => {
  // playwright.config.ts already uses one worker and fullyParallel=false. Keep
  // tests independently selectable so a no-AI admin rerun never repeats paid cases.
  test.describe.configure({ timeout: 600_000 });
  test.skip(!liveEnabled || !assetsReady, "Set PW_LIVE_AI=1 and PW_LIVE_DEMO_ASSETS_DIR to the complete operator asset directory.");

  test("D02: English phone photo + note reaches reviewed phone draft", async ({ page, request }, testInfo) => {
    await installPaidPacing(page);
    const user = await registerAndLogin(request, uniqueEmail("demo-d02"), "Password123!", "en");
    await redeemAccessCode(request, user.token);
    await startSmartDraft(page, user.token, "en");
    await page.getByTestId("assistant-intent-found").click();
    await confirmSmartImage(page, asset("D02_found_phone_en_photo.png"));
    const result = await prepareLive(page, "Found this phone near the library entrance at 2 PM.", true);

    expect(result.vision?.ok).toBeTruthy();
    expect(result.vision?.source).toBe("ai");
    expect(result.vision?.category).toBe("phone");
    expect(result.text.ok).toBeTruthy();
    await expect(reviewFieldset(page)).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: /Back|Quay lại/, exact: true }).click();
    await expect(page.getByTestId("draft-details-location")).toHaveValue(/library|thư viện/i);
    await expect(page.getByTestId("event-time-start")).toHaveValue(/T14:00$/);
    await page.screenshot({ path: testInfo.outputPath("d02-phone-review.png"), fullPage: true });
  });

  test("D03: Vietnamese text-only keys draft reaches Review", async ({ page, request }, testInfo) => {
    await installPaidPacing(page);
    const user = await registerAndLogin(request, uniqueEmail("demo-d03"), "Password123!", "vi");
    await redeemAccessCode(request, user.token);
    await startSmartDraft(page, user.token, "vi");
    await page.getByTestId("assistant-intent-lost").click();
    const result = await prepareLive(page, "Tôi làm mất chùm chìa khóa có móc màu đỏ gần căn tin lúc 12 giờ trưa.", false);

    expect(result.text.ok).toBeTruthy();
    expect(result.text.source).toBe("ai");
    expect(result.text.category).toBe("key");
    await expect(reviewFieldset(page)).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: /Back|Quay lại/, exact: true }).click();
    await expect(page.getByTestId("event-time-start")).toHaveValue(/T12:00$/);
    await page.screenshot({ path: testInfo.outputPath("d03-keys-review.png"), fullPage: true });
  });

  test("D04: manual backpack flow stays usable without opening Smart Draft", async ({ page, request }, testInfo) => {
    const user = await registerAndLogin(request, uniqueEmail("demo-d04"));
    await setSessionToken(page, user.token);
    await page.goto("/create-post");
    await page.locator('input[value="lost"]').check({ force: true });
    await page.locator("fieldset").first().locator("select").selectOption("other");
    await page.getByRole("button", { name: "Next", exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await step2.getByPlaceholder("Describe your item...").fill("Blue backpack lost near the cafeteria.");
    await step2.getByPlaceholder("e.g. Library 1st floor").fill("Cafeteria");
    await step2.locator('input[type="datetime-local"]').first().fill("2026-07-13T15:00");
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(reviewFieldset(page)).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath("d04-manual-review.png"), fullPage: true });
  });

  test("D05: fictional student card is redacted before reviewed manual draft", async ({ page, request }, testInfo) => {
    const user = await registerAndLogin(request, uniqueEmail("demo-d05"), "Password123!", "vi");
    await setSessionToken(page, user.token);
    await page.goto("/create-post");
    await page.getByRole("button", { name: "VI", exact: true }).click();
    await page.locator('input[value="found"]').check({ force: true });
    await page.locator("fieldset").first().locator("select").selectOption("student_card");
    await page.getByRole("button", { name: "Tiếp", exact: true }).click();

    const step2 = page.locator("fieldset", {
      has: page.getByText(/Bước 2: Chi tiết bản nháp|Bước 2: Mô tả|Step 2: Draft details/),
    });
    await step2.locator('input[type="file"]').setInputFiles(asset("D05_found_student_card_vi_redaction.png"));
    const canvas = step2.locator("canvas");
    await expect(canvas).toBeVisible();
    const box = await canvas.boundingBox();
    if (!box) throw new Error("D05 canvas bounding box unavailable");
    for (const [x, y, width, height] of [[0.06, 0.48, 0.32, 0.33], [0.36, 0.50, 0.56, 0.28]]) {
      await canvas.hover({ position: { x: box.width * x, y: box.height * y } });
      await page.mouse.down();
      await page.mouse.move(box.x + box.width * (x + width), box.y + box.height * (y + height), { steps: 8 });
      await page.mouse.up();
    }
    await step2.getByRole("button", { name: /Áp dụng che|Apply redaction/ }).click();
    await page.screenshot({ path: testInfo.outputPath("d05-redaction-applied.png"), fullPage: true });
    await step2
      .getByRole("button", { name: /Dùng ảnh đã che|Use redacted image|Dùng ảnh này|Use this image/ })
      .click();
    await step2.getByPlaceholder("Mô tả đồ vật của bạn").fill("Thẻ sinh viên demo đã được che thông tin nhận dạng.");
    await step2.getByPlaceholder("Ví dụ: Thư viện tầng 1").fill("Thư viện");
    await step2.locator('input[type="datetime-local"]').first().fill("2026-07-13T09:00");
    await page.getByRole("button", { name: "Tiếp", exact: true }).click();
    await expect(reviewFieldset(page)).toBeVisible();
    await expect(page.locator("body")).not.toContainText("01234567");
    await page.screenshot({ path: testInfo.outputPath("d05-redacted-review.png"), fullPage: true });
  });

  test("D06: Vietnamese bicycle image + note yields vehicle-related reviewed draft", async ({ page, request }, testInfo) => {
    await installPaidPacing(page);
    const user = await registerAndLogin(request, uniqueEmail("demo-d06"), "Password123!", "vi");
    await redeemAccessCode(request, user.token);
    await startSmartDraft(page, user.token, "vi");
    await page.getByTestId("assistant-intent-lost").click();
    await confirmSmartImage(page, asset("D06_lost_bicycle_vi_photo.png"));
    const result = await prepareLive(page, "Tôi mất xe đạp gấp màu xanh ở bãi xe B lúc 4 giờ chiều.", true);

    expect(result.vision?.ok).toBeTruthy();
    expect(result.text.ok).toBeTruthy();
    await expect(reviewFieldset(page)).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: "Quay lại", exact: true }).click();
    await expect(page.getByTestId("event-time-start")).toHaveValue(/T16:00$/);
    await page.screenshot({ path: testInfo.outputPath("d06-bicycle-review.png"), fullPage: true });
    await expect(page.getByTestId("draft-details-category")).toHaveValue("vehicle_related");
  });

  test("D07: cross-language electronics posts produce candidate only, never auto-match/chat/alert", async ({ page, request }, testInfo) => {
    const lostOwner = await registerAndLogin(request, uniqueEmail("demo-d07-lost"), "Password123!", "en");
    const foundOwner = await registerAndLogin(request, uniqueEmail("demo-d07-found"), "Password123!", "vi");
    const marker = `D07-LAPTOP-${Date.now()}`;

    await createAndPublishPost(request, lostOwner.token, {
      post_type: "lost",
      category: "electronics",
      description: `I lost a silver laptop in a sleeve near B1. ${marker}`,
      location_text: "B1",
    });

    await installPaidPacing(page);
    await redeemAccessCode(request, foundOwner.token);
    await startSmartDraft(page, foundOwner.token, "vi");
    await page.getByTestId("assistant-intent-found").click();
    await confirmSmartImage(page, asset("D07_found_laptop_vi_photo.png"));
    const result = await prepareLive(
      page,
      "Nhặt được laptop bạc có túi đựng gần phòng B1 lúc 10 giờ sáng.",
      true,
    );
    expect(result.vision?.ok).toBeTruthy();
    expect(result.text.ok).toBeTruthy();
    // eslint-disable-next-line no-console
    console.log("[D07 evidence] vision.category=", result.vision?.category, "vision.description=", result.vision?.description);
    await expect(reviewFieldset(page)).toBeVisible({ timeout: 30_000 });

    // Make the post pair deliberately comparable after the reviewed AI draft;
    // this proves cross-language candidate generation, not autonomous matching.
    await page.getByRole("button", { name: "Quay lại", exact: true }).click();
    const step2 = page.locator("fieldset", {
      has: page.getByText(/Bước 2: Chi tiết bản nháp|Bước 2: Mô tả|Step 2: Draft details/),
    });
    await page.getByTestId("draft-details-description").fill(
      `Nhặt được laptop bạc có túi đựng gần B1. ${marker}`,
    );
    await page.getByTestId("draft-details-location").fill("B1");
    await page.getByTestId("draft-details-category").selectOption("electronics");
    await page.getByRole("button", { name: "Tiếp", exact: true }).click();
    await reviewPublishThroughUi(page);

    const conversations = await request.get(`${API_BASE_URL}/api/v1/conversations`, {
      headers: { Authorization: `Bearer ${foundOwner.token}` },
    });
    const notifications = await request.get(`${API_BASE_URL}/api/v1/notifications`, {
      headers: { Authorization: `Bearer ${foundOwner.token}` },
    });
    expect(await conversations.json()).toEqual([]);
    expect(await notifications.json()).toEqual([]);

    await page.goto("/my-posts");
    await page.getByRole("button", { name: /Match Candidates|Ứng viên trùng khớp/ }).first().click();
    await expect(page.getByText(marker).first()).toBeVisible({ timeout: 20_000 });
    await expect(page.getByRole("button", { name: /Start matching|Bắt đầu kết nối/ }).first()).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath("d07-cross-language-candidate.png"), fullPage: true });
  });

  test("D08: ordinary bottle remains reviewable and editable after partial/other AI output", async ({ page, request }, testInfo) => {
    await installPaidPacing(page);
    const user = await registerAndLogin(request, uniqueEmail("demo-d08"), "Password123!", "vi");
    await redeemAccessCode(request, user.token);
    await startSmartDraft(page, user.token, "vi");
    await page.getByTestId("assistant-intent-found").click();
    await confirmSmartImage(page, asset("D08_found_bottle_vi_partial.png"));
    const result = await prepareLive(page, "Nhặt được bình nước màu xanh ở hành lang khu A lúc 3 giờ.", true);

    // A generic bottle may be a valid Vision partial/fallback. Text AI still
    // supplies a safe reviewed draft; the user must be able to edit it.
    expect(result.vision).not.toBeNull();
    expect(result.text.ok).toBeTruthy();
    // AI supplied `other` is deliberately low confidence: remain on Step 2
    // until the student explicitly continues after reviewing/editing it.
    const step2 = page.locator("fieldset", {
      has: page.getByText(/Bước 2: Chi tiết bản nháp|Bước 2: Mô tả|Step 2: Draft details/),
    });
    await expect(step2).toBeVisible({ timeout: 30_000 });
    await expect(page.getByTestId("draft-details-step")).toBeVisible();
    // Evidence, not a fixed provider assertion: ordinary objects may resolve to other or a partial suggestion.
    // eslint-disable-next-line no-console
    console.log(
      "[D08 evidence] vision.ok=",
      result.vision?.ok,
      "vision.category=",
      result.vision?.category,
      "vision.description=",
      result.vision?.description,
      "reason=",
      result.vision?.reason,
    );
    await page.screenshot({ path: testInfo.outputPath("d08-bottle-editable.png"), fullPage: true });
    await expect(step2.getByPlaceholder("Mô tả đồ vật của bạn")).toBeEditable();
    await page.getByTestId("confirm-category-button").click();
    await expect(page.getByTestId("category-needs-confirmation-panel")).toHaveCount(0);
    await page.getByRole("button", { name: "Tiếp", exact: true }).click();
    await expect(reviewFieldset(page)).toBeVisible();
  });

  test("Admin: report, hide, restore, and dismiss remain human-controlled", async ({ page, request }, testInfo) => {
    const owner = await registerAndLogin(request, uniqueEmail("demo-admin-owner"));
    const reporter = await registerAndLogin(request, uniqueEmail("demo-admin-reporter"));
    const post = await createAndPublishPost(request, owner.token, {
      description: "Synthetic off-topic promotion for D-admin moderation demo.",
    });

    await setSessionToken(page, reporter.token);
    await page.goto(`/posts/${post.id}`);
    await page.getByRole("button", { name: "Report post" }).click();
    await page.locator("form").locator("select").selectOption("spam");
    await page.getByRole("button", { name: "Submit Report", exact: true }).click();
    await expect(page.getByText("Reported successfully.")).toBeVisible();

    // setSessionToken installs a page-scoped init script for the reporter. Use a
    // fresh page so that script cannot overwrite the real admin UI login token.
    const adminPage = await page.context().newPage();
    await loginViaUi(adminPage, E2E_ADMIN_EMAIL, E2E_ADMIN_PASSWORD);
    await adminPage.goto("/admin");
    await expect(adminPage.getByRole("heading", { name: "Open reports" })).toBeVisible();
    await adminPage.screenshot({ path: testInfo.outputPath("dadmin-open-report.png"), fullPage: true });

    const acceptDialog = async (button: Locator) => {
      const dialog = adminPage.waitForEvent("dialog");
      await button.click();
      await (await dialog).accept();
    };
    await acceptDialog(adminPage.getByRole("button", { name: "Hide post" }).first());
    await adminPage.screenshot({ path: testInfo.outputPath("dadmin-hidden.png"), fullPage: true });
    await acceptDialog(adminPage.getByRole("button", { name: "Restore post" }).first());
    await adminPage.screenshot({ path: testInfo.outputPath("dadmin-restored.png"), fullPage: true });
    await acceptDialog(adminPage.getByRole("button", { name: "Dismiss report" }).first());
    await adminPage.screenshot({ path: testInfo.outputPath("dadmin-dismissed.png"), fullPage: true });
  });
});
