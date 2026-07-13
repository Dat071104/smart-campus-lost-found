import path from "node:path";
import { fileURLToPath } from "node:url";

import { test, expect, type Page } from "@playwright/test";

import { API_BASE_URL, registerAndLogin } from "./support/api";
import { mockCapabilities } from "./support/capabilities";
import { setSessionToken } from "./support/ui";

const dirname = path.dirname(fileURLToPath(import.meta.url));

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

/**
 * Draws one redaction rectangle and confirms the image, leaving step2 with a
 * selected image (the precondition for the vision-suggest button to appear).
 * Mirrors the image setup in 11-text-ai-fill.spec.ts.
 */
async function selectAndConfirmImage(page: Page) {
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
  return step2;
}

test.describe("Phase 13V-F vision image-to-form autofill", () => {
  test("vision suggest button only appears once an image is confirmed, and applies category/description", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-vision-fill"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/vision/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          category: "wallet",
          description: "E2E vision-suggested brown leather wallet.",
          source: "ai",
          reason: "ok",
          latency_ms: 42,
        }),
      });
    });

    await page.goto("/create-post");

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Found item" }).check({ force: true });
    await step1.locator("select").selectOption("key");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    const visionButton = step2.getByRole("button", { name: /Suggest from photo/ });
    await expect(visionButton).toHaveCount(0);

    await selectAndConfirmImage(page);

    await expect(visionButton).toBeVisible();
    const requestSeen = page.waitForRequest("**/api/v1/vision/suggest");
    await visionButton.click();
    await requestSeen;

    await expect(step2.getByText("AI suggested from photo")).toBeVisible();
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(
      "E2E vision-suggested brown leather wallet.",
    );

    await page.getByRole("button", { name: "Next", exact: true }).click();
    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await expect(step3.getByText("Wallet", { exact: true })).toBeVisible();
  });

  test("mocked AI-ON capabilities still self-hide on disabled backend source without mutating the form", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-vision-mode0"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/vision/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: false,
          category: "",
          description: "",
          source: "disabled",
          reason: "disabled",
          latency_ms: null,
        }),
      });
    });

    await page.goto("/create-post");

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Lost item" }).check({ force: true });
    await step1.locator("select").selectOption("electronics");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = await selectAndConfirmImage(page);
    const visionButton = step2.getByRole("button", { name: /Suggest from photo/ });
    await expect(visionButton).toBeVisible();

    const requestSeen = page.waitForRequest("**/api/v1/vision/suggest");
    await visionButton.click();
    await requestSeen;

    // Defense-in-depth: a disabled backend response must self-hide the
    // affordance and must never mutate the form, even if a stale capabilities
    // answer exposed the button.
    await expect(step2.getByText("AI suggested from photo")).toHaveCount(0);
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue("");
    await expect(visionButton).toHaveCount(0);
  });

  test("consent notice is visible when vision AI is available and image is selected", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-vision-consent"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.goto("/create-post");

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Found item" }).check({ force: true });
    await step1.locator("select").selectOption("key");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });

    // Before an image is confirmed, the consent notice should NOT be visible
    await expect(step2.getByText(/Your image stays on the server/)).toHaveCount(0);

    await selectAndConfirmImage(page);

    // After image is confirmed and vision is available, the consent notice MUST be visible
    const consentNotice = step2.getByText(/Your image stays on the server/);
    await expect(consentNotice).toBeVisible();

    // The notice must NOT contain provider or model names (D5 requirement)
    const noticeText = await consentNotice.textContent();
    expect(noticeText).not.toBeNull();
    const lower = (noticeText ?? "").toLowerCase();
    for (const forbidden of ["deepseek", "ollama", "gemma", "api.deepseek.com", "v4", "model"]) {
      expect(lower).not.toContain(forbidden);
    }
  });

  test("consent notice is hidden when vision suggest is disabled (capability false)", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-vision-consent-off"));
    await setSessionToken(page, user.token);
    // vision_suggest=false → no vision affordance at all
    await mockCapabilities(page, { text_ai_suggest: true, vision_suggest: false });
    await page.goto("/create-post");

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Found item" }).check({ force: true });
    await step1.locator("select").selectOption("key");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    const filePath = path.join(dirname, "support", "fixtures", "redaction-target.png");
    await step2.locator('input[type="file"]').setInputFiles(filePath);

    // Even with an image selected, the consent notice must NOT appear when vision is off
    await expect(step2.getByText(/Your image stays on the server/)).toHaveCount(0);
    await expect(step2.getByRole("button", { name: /Suggest from photo/ })).toHaveCount(0);
  });

  test("disabled backend source never fabricates a suggestion (direct API check)", async ({ request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-vision-api"));
    const pngBytes = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
      "base64",
    );
    const response = await request.post(`${API_BASE_URL}/api/v1/vision/suggest`, {
      headers: { Authorization: `Bearer ${user.token}` },
      multipart: {
        file: {
          name: "photo.png",
          mimeType: "image/png",
          buffer: pngBytes,
        },
      },
    });
    expect(response.ok()).toBe(true);
    const body = await response.json();
    // Mode 0 default (USE_LOCAL_AI=false in this environment): disabled source,
    // no category/description fabricated.
    expect(body.source).toBe("disabled");
    expect(body.ok).toBe(false);
    expect(body.category).toBe("");
    expect(body.description).toBe("");
  });
});
