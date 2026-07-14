import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, type Page } from "@playwright/test";

const dirname = path.dirname(fileURLToPath(import.meta.url));

/** Unique campus-style email for isolated E2E users. */
export function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

/** Stable marker fragment for feed keyword search (no digits that look like phone PII). */
export function uniquePublicMarker(prefix: string) {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

export const FORBIDDEN_PROVIDER_TOKENS = [
  "deepseek",
  "gemini",
  "gemma3",
  "gemma",
  "ollama",
  "api.deepseek.com",
  "api.z.ai",
  "glm-4",
  "v4 flash",
];

/** Expanded Stage B suggestion shape used by text and vision mocks. */
export interface ShowcaseSuggestPayload {
  ok: boolean;
  category: string;
  description: string;
  source: string;
  reason: string;
  latency_ms: number | null;
  location_text: string | null;
  event_time_start: string | null;
  event_time_end: string | null;
  assistant_hint: string | null;
  missing_fields: string[];
}

export function defaultLostTextPayload(description: string): ShowcaseSuggestPayload {
  return {
    ok: true,
    category: "wallet",
    description,
    source: "ai",
    reason: "ok",
    latency_ms: 40,
    location_text: "thu vien khu A StageE",
    event_time_start: "2026-07-08T17:30",
    event_time_end: "2026-07-08T18:00",
    assistant_hint: "Add a photo if you have one.",
    missing_fields: [],
  };
}

export function defaultFoundVisionPayload(description: string): ShowcaseSuggestPayload {
  return {
    ok: true,
    category: "wallet",
    description,
    source: "ai",
    reason: "ok",
    latency_ms: 45,
    // Leave location blank so the showcase proves user review/edit.
    location_text: null,
    event_time_start: "2026-07-08T14:00",
    event_time_end: null,
    assistant_hint: "Confirm where you found the item.",
    missing_fields: ["location_text"],
  };
}

export async function openAssistant(page: Page) {
  await page.goto("/create-post");
  const launcher = page.getByTestId("ai-assistant-launcher");
  await expect(launcher).toBeVisible();
  await launcher.click();
  await expect(page.getByTestId("ai-assistant-intents")).toBeVisible();
  return page.getByTestId("ai-assistant-shell");
}

export async function mockTextAiSuggest(page: Page, payload: ShowcaseSuggestPayload) {
  await page.route("**/api/v1/text-ai/suggest", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(payload),
    });
  });
}

export async function mockVisionSuggest(page: Page, payload: ShowcaseSuggestPayload) {
  await page.route("**/api/v1/vision/suggest", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(payload),
    });
  });
}

/**
 * Confirm image via the existing redaction editor path (same fixture as 11/20).
 * Returns the step-2 fieldset locator.
 */
export async function selectAndConfirmImage(page: Page) {
  const step2 = page.locator("fieldset", {
    has: page.getByText(/Step 2: Draft details|Step 2: Description|Bước 2:/),
  });
  const filePath = path.join(dirname, "fixtures", "redaction-target.png");
  await step2.locator('input[type="file"]').setInputFiles(filePath);

  const canvas = step2.locator("canvas");
  await expect(canvas).toBeVisible();
  const box = await canvas.boundingBox();
  if (!box) throw new Error("canvas bounding box not available");

  await canvas.hover({ position: { x: 5, y: 5 } });
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 10 });
  await page.mouse.up();

  await expect(step2.getByText(/rectangle\(s\) drawn|Đã vẽ \d+ hình chữ nhật/)).toContainText(
    "1",
    { timeout: 10_000 },
  );
  await step2.getByRole("button", { name: /Apply redaction|Áp dụng che/ }).click();
  await step2
    .getByRole("button", { name: /Use redacted image|Dùng ảnh đã che|Use this image|Dùng ảnh này/ })
    .click();
  return step2;
}

/**
 * Step 3 → Preview post → Public Post Preview → Confirm and Publish.
 * Handles the publish-success match-reassurance modal.
 */
export async function reviewPublishThroughUi(page: Page, options?: { privateInfo?: string }) {
  const step3 = page.locator("fieldset", {
    has: page.getByText(/Step 3: Review & submit|Bước 3: Xác nhận & gửi/),
  });
  await expect(step3).toBeVisible();

  // Private proof remains manual-only unless the caller explicitly opts in.
  // Do not assert an English-only placeholder in normal reviewed-publish flows.
  if (options?.privateInfo) {
    const privateField = step3.getByTestId("private-identifying-info");
    await expect(privateField).toHaveCount(1);
    await privateField.fill(options.privateInfo);
  }

  await Promise.race([
    page.getByTestId("preview-post-cta").click().catch(() => undefined),
    page.getByRole("heading", { name: /Public Post Preview|Xem trước tin đăng công khai/ }).waitFor({ timeout: 15_000 }),
  ]);

  await expect(page.getByRole("heading", { name: /Public Post Preview|Xem trước tin đăng công khai/ })).toBeVisible({
    timeout: 15_000,
  });
  await page.getByRole("checkbox", { name: /I confirm that I have reviewed the preview|Tôi xác nhận/ }).check();
  await page.getByRole("button", { name: /Confirm and Publish|Đồng ý đăng tin/ }).click();
  await expect(page.getByRole("heading", { name: /Post Published!|Đăng tin thành công!/ })).toBeVisible();

  // Publish success surfaces a reassurance modal; dismiss so navigation is unblocked.
  const gotIt = page.getByRole("button", { name: /Got it|Đã hiểu/ });
  if (await gotIt.isVisible().catch(() => false)) {
    await gotIt.click();
  }
}

/** Search the public feed for a unique public description marker. */
export async function assertFeedShowsMarker(page: Page, marker: string) {
  await page.goto("/feed");
  await expect(page.getByRole("heading", { name: "Public Feed" })).toBeVisible();

  // Wait for the response that includes the full keyword (fill can fire partial queries).
  const filteredPostsResponse = page.waitForResponse((response) => {
    if (!response.ok() || !response.url().includes("/api/v1/posts")) return false;
    try {
      const url = new URL(response.url());
      return url.searchParams.get("keyword") === marker;
    } catch {
      return false;
    }
  });
  await page.getByPlaceholder("Search keywords...").fill(marker);
  await filteredPostsResponse;

  await expect(page.getByText(marker).first()).toBeVisible({ timeout: 15_000 });
}

export async function assertNoProviderLeakInBody(page: Page) {
  const ui = (await page.locator("body").innerText()).toLowerCase();
  for (const forbidden of FORBIDDEN_PROVIDER_TOKENS) {
    expect(ui).not.toContain(forbidden);
  }
}
