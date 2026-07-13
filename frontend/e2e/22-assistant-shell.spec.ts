import path from "node:path";
import { fileURLToPath } from "node:url";

import { test, expect, type Page } from "@playwright/test";

import { registerAndLogin } from "./support/api";
import { mockCapabilities, mockCapabilitiesFailure } from "./support/capabilities";
import { setSessionToken } from "./support/ui";

const dirname = path.dirname(fileURLToPath(import.meta.url));

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

async function openAssistant(page: Page) {
  await page.goto("/create-post");
  const launcher = page.getByTestId("ai-assistant-launcher");
  await expect(launcher).toBeVisible();
  await launcher.click();
  await expect(page.getByTestId("ai-assistant-intents")).toBeVisible();
  return page.getByTestId("ai-assistant-shell");
}

const EXPANDED_OK_PAYLOAD = {
  ok: true,
  category: "wallet",
  description: "Ví da nâu, có vết xước nhẹ.",
  source: "ai",
  reason: "ok",
  latency_ms: 40,
  location_text: "thư viện khu A",
  event_time_start: "2026-07-08T17:30",
  event_time_end: "2026-07-08T18:00",
  assistant_hint: "Thêm ảnh sẽ giúp người nhặt nhận diện nhanh hơn.",
  missing_fields: [] as string[],
};

const PARTIAL_HINT_PAYLOAD = {
  ok: true,
  category: "wallet",
  description: "Ví bị mất, chi tiết chưa rõ.",
  source: "ai",
  reason: "ok",
  latency_ms: 35,
  location_text: null,
  event_time_start: null,
  event_time_end: null,
  assistant_hint: "Hãy bổ sung nơi mất và khoảng thời gian.",
  missing_fields: ["location_text", "event_time_start"],
};

const INVALID_DATETIME_PAYLOAD = {
  ok: true,
  category: "key",
  description: "Chìa khóa có móc xanh.",
  source: "ai",
  reason: "ok",
  latency_ms: 20,
  location_text: "cổng B",
  event_time_start: "not-a-datetime",
  event_time_end: "2026-99-99T99:99",
  assistant_hint: null,
  missing_fields: ["event_time_start"],
};

const FORBIDDEN_PROVIDER_TOKENS = [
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

/**
 * Stage C shell + Stage B expanded field adoption + Stage D match intent enablement.
 * Secondary step-2 suggest buttons stay in place for slice regression (11/15/17/20).
 * Detailed match-first preview coverage lives in 23-assistant-match-first.spec.ts.
 */
test.describe("Stage C assistant shell and expanded autofill", () => {
  test("PW-01: shell shows exactly three intents and Vietnamese helper diacritics", async ({
    page,
    request,
  }) => {
    // Register as VI so auth context loads Vietnamese helper copy (with diacritics).
    // Intent labels stay English by product contract in both locales.
    const user = await registerAndLogin(request, uniqueEmail("e2e-asst-shell"), "Password123!", "vi");
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    // Ensure UI language is VI even if localStorage/browser defaulted to EN before /me sync.
    await page.goto("/create-post");
    await page.getByRole("button", { name: "VI" }).click();

    await openAssistant(page);

    await expect(page.getByTestId("assistant-intent-match")).toBeVisible();
    await expect(page.getByTestId("assistant-intent-lost")).toBeVisible();
    await expect(page.getByTestId("assistant-intent-found")).toBeVisible();

    await expect(page.getByRole("button", { name: "Tìm đồ phù hợp" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Tôi bị mất đồ" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Tôi nhặt được đồ" })).toBeVisible();

    // Exactly three intent buttons in the intent group.
    await expect(page.getByTestId("ai-assistant-intents").getByRole("button")).toHaveCount(3);

    const tips = await page.getByTestId("assistant-helper-tips").textContent();
    expect(tips).toMatch(/[ăâêôơưđáàảãạéèẻẽẹíìỉĩịóòỏõọúùủũụýỳỷỹỵĂÂÊÔƠƯĐ]/);

    // Stage D: match intent is enabled (no longer deferred/disabled).
    await expect(page.getByTestId("assistant-intent-match")).toBeEnabled();
    await page.getByTestId("assistant-intent-match").click();
    const helper = await page.getByTestId("assistant-helper").textContent();
    expect(helper).toMatch(/[ăâêôơưđáàảãạéèẻẽẹíìỉĩịóòỏõọúùủũụýỳỷỹỵĂÂÊÔƠƯĐ]/);
    await expect(page.getByTestId("assistant-match-orientation")).toBeVisible();
    await expect(page.getByTestId("ai-assistant-input")).toBeVisible();
    // Must not claim a search already ran before the user submits.
    await expect(page.getByTestId("assistant-match-preview")).toHaveCount(0);
  });

  test("lost intent preselects post_type=lost; found preselects found", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-asst-intent"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    await openAssistant(page);

    await page.getByTestId("assistant-intent-lost").click();
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1.getByRole("radio", { name: "Lost item" })).toBeChecked();

    await page.getByTestId("assistant-intent-found").click();
    await expect(step1.getByRole("radio", { name: "Found item" })).toBeChecked();
  });

  test("expanded text suggestion fills location, times, hint; never private fields", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-asst-expand"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(EXPANDED_OK_PAYLOAD),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-lost").click();
    await page.getByTestId("ai-assistant-input").fill(
      "Tôi mất một cái ví màu nâu lúc 17g30 ở thư viện khu A",
    );

    const requestSeen = page.waitForRequest("**/api/v1/text-ai/suggest");
    await page.getByTestId("ai-assistant-submit").click();
    await requestSeen;

    // Complete Smart Draft (type + category + description) auto-advances to Review only.
    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await expect(step3).toBeVisible();
    await expect(step3.getByText("Ví da nâu, có vết xước nhẹ.")).toBeVisible();
    await expect(step3.getByText("thư viện khu A")).toBeVisible();
    await expect(page.getByTestId("assistant-hint")).toHaveText(
      "Thêm ảnh sẽ giúp người nhặt nhận diện nhanh hơn.",
    );
    await expect(page.getByTestId("ai-assistant-badge")).toBeVisible();

    // Back to step 2: one primary event time applied; end time stays blank (no invented range).
    await page.getByRole("button", { name: "Back", exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await expect(step2).toBeVisible();
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(
      "Ví da nâu, có vết xước nhẹ.",
    );
    await expect(step2.getByPlaceholder("e.g. Library 1st floor")).toHaveValue("thư viện khu A");
    await expect(step2.locator('input[type="datetime-local"]').nth(0)).toHaveValue("2026-07-08T17:30");
    await expect(step2.locator('input[type="datetime-local"]').nth(1)).toHaveValue("");

    // Category was applied — confirm on step 1.
    await page.getByRole("button", { name: "Back", exact: true }).click();
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1.locator("select")).toHaveValue("wallet");
    await expect(step1.getByRole("radio", { name: "Lost item" })).toBeChecked();

    // Private proof field remains manual-only (step 3).
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(step3.getByPlaceholder("Contact info, student ID, full name...")).toHaveValue("");
  });

  test("partial suggestion shows assistant_hint and missing_fields chips", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-asst-partial"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(PARTIAL_HINT_PAYLOAD),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-lost").click();
    await page.getByTestId("ai-assistant-input").fill("Tôi làm rơi ví");
    await page.getByTestId("ai-assistant-submit").click();

    // Category + description present → Review; missing location/time still surfaced as chips.
    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await expect(step3).toBeVisible();
    await expect(step3.getByText(/Ví bị mất/)).toBeVisible();
    await expect(page.getByTestId("assistant-hint")).toHaveText(
      "Hãy bổ sung nơi mất và khoảng thời gian.",
    );
    await expect(page.getByTestId("ai-missing-location_text")).toBeVisible();
    await expect(page.getByTestId("ai-missing-event_time_start")).toBeVisible();

    await page.getByRole("button", { name: "Back", exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(/Ví bị mất/);
    await expect(step2.getByPlaceholder("e.g. Library 1st floor")).toHaveValue("");
    await expect(step2.locator('input[type="datetime-local"]').nth(0)).toHaveValue("");
  });

  test("invalid datetime values are not forced into datetime-local inputs", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-asst-badtime"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(INVALID_DATETIME_PAYLOAD),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-found").click();
    await page.getByTestId("ai-assistant-input").fill("Nhặt chìa khóa ở cổng B");
    await page.getByTestId("ai-assistant-submit").click();

    // Category + description → Review; invalid times never forced into inputs.
    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await expect(step3).toBeVisible();
    await expect(step3.getByText(/Chìa khóa/)).toBeVisible();
    await expect(page.getByText("not-a-datetime")).toHaveCount(0);
    await expect(page.getByText("2026-99-99")).toHaveCount(0);
    await expect(page.getByTestId("ai-assistant-datetime-skip")).toBeVisible();

    await page.getByRole("button", { name: "Back", exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(/Chìa khóa/);
    await expect(step2.getByPlaceholder("e.g. Library 1st floor")).toHaveValue("cổng B");
    await expect(step2.locator('input[type="datetime-local"]').nth(0)).toHaveValue("");
    await expect(step2.locator('input[type="datetime-local"]').nth(1)).toHaveValue("");
  });

  test("step-2 text suggest also adopts expanded Stage B fields", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-asst-step2"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(EXPANDED_OK_PAYLOAD),
      });
    });

    await page.goto("/create-post");
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Lost item" }).check({ force: true });
    await step1.locator("select").selectOption("key");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await step2.getByPlaceholder("Describe your item...").fill("E2E brown wallet near library.");
    await step2.getByRole("button", { name: /Suggest from description/ }).click();

    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(
      "Ví da nâu, có vết xước nhẹ.",
    );
    await expect(step2.getByPlaceholder("e.g. Library 1st floor")).toHaveValue("thư viện khu A");
    await expect(step2.locator('input[type="datetime-local"]').nth(0)).toHaveValue("2026-07-08T17:30");
    await expect(page.getByTestId("assistant-hint")).toBeVisible();
  });

  test("vision suggest applies expanded fields without mutating private info", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-asst-vision"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/vision/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ...EXPANDED_OK_PAYLOAD,
          description: "E2E vision-suggested brown leather wallet.",
          assistant_hint: "Confirm location from where the photo was taken.",
        }),
      });
    });

    await page.goto("/create-post");
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Found item" }).check({ force: true });
    await step1.locator("select").selectOption("key");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    const filePath = path.join(dirname, "support", "fixtures", "redaction-target.png");
    await step2.locator('input[type="file"]').setInputFiles(filePath);
    const canvas = step2.locator("canvas");
    await expect(canvas).toBeVisible();
    const box = await canvas.boundingBox();
    if (!box) throw new Error("canvas bounding box not available");
    await canvas.hover({ position: { x: 5, y: 5 } });
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 10 });
    await page.mouse.up();
    await expect(step2.getByText(/rectangle\(s\) drawn/)).toContainText("1", { timeout: 10_000 });
    await step2.getByRole("button", { name: "Apply redaction", exact: true }).click();
    await step2.getByRole("button", { name: /Use redacted image|Use this image/ }).click();

    await step2.getByRole("button", { name: /Suggest from photo/ }).click();
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(
      "E2E vision-suggested brown leather wallet.",
    );
    await expect(step2.getByPlaceholder("e.g. Library 1st floor")).toHaveValue("thư viện khu A");
    await expect(page.getByTestId("assistant-hint")).toHaveText(
      "Confirm location from where the photo was taken.",
    );
  });

  test("capability fail-closed: shell hidden until capabilities prove AI is on", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-asst-gate"));
    await setSessionToken(page, user.token);

    // Default Mode 0 (no capability mock): shell must not appear.
    await page.goto("/create-post");
    await expect(page.getByTestId("ai-assistant-shell")).toHaveCount(0);
    await expect(page.getByTestId("ai-assistant-launcher")).toHaveCount(0);

    // Explicit both-false
    await mockCapabilities(page, { text_ai_suggest: false, vision_suggest: false });
    await page.goto("/create-post");
    await expect(page.getByTestId("ai-assistant-shell")).toHaveCount(0);

    // Capabilities failure
    await mockCapabilitiesFailure(page);
    await page.goto("/create-post");
    await expect(page.getByTestId("ai-assistant-shell")).toHaveCount(0);
  });

  test("AI failure does not mutate fields or leak raw errors", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-asst-fail"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({
          error_code: "upstream_failure_raw_token",
          message_key: "RAW_UPSTREAM_STACKTRACE_SHOULD_NOT_RENDER",
        }),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-lost").click();
    const original = "E2E original description that must stay put.";
    await page.getByTestId("ai-assistant-input").fill(original);
    await page.getByTestId("ai-assistant-submit").click();

    await expect(page.getByTestId("ai-assistant-error")).toBeVisible();
    await expect(page.getByText(/RAW_UPSTREAM_STACKTRACE_SHOULD_NOT_RENDER/)).toHaveCount(0);
    await expect(page.getByText(/upstream_failure_raw_token/)).toHaveCount(0);
    // Still on step 1 (no jump to step 2 on failure) — form description not mutated via shell path.
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1).toBeVisible();
    await expect(step1.locator("select")).toHaveValue("");
  });

  test("PW-08: normal UI copy never exposes provider names", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-asst-providers"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(EXPANDED_OK_PAYLOAD),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-lost").click();
    await page.getByTestId("ai-assistant-input").fill("Lost a brown wallet");
    await page.getByTestId("ai-assistant-submit").click();
    await expect(page.getByTestId("ai-assistant-badge")).toBeVisible();

    const ui = (await page.locator("body").innerText()).toLowerCase();
    for (const forbidden of FORBIDDEN_PROVIDER_TOKENS) {
      expect(ui).not.toContain(forbidden);
    }
  });
});
