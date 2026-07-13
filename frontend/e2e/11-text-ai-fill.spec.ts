import path from "node:path";
import { fileURLToPath } from "node:url";

import { test, expect } from "@playwright/test";

import { API_BASE_URL, registerAndLogin } from "./support/api";
import { mockCapabilities } from "./support/capabilities";
import { setSessionToken } from "./support/ui";

const dirname = path.dirname(fileURLToPath(import.meta.url));

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

/**
 * Phase 13T + strict T6: default Mode 0 now hides the affordance on first
 * paint via /capabilities. These specs force capabilities on only where needed
 * so the remaining text-AI defense-in-depth behavior stays covered, while the
 * live disabled-source contract is still asserted through the direct API check.
 */
test.describe("Phase 13T text-AI no-photo fill", () => {
  test("mocked AI-ON capabilities still self-hide on disabled backend source without mutating the form", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-textai-mode0"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);
    await page.route("**/api/v1/text-ai/suggest", async (route) => {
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
    await step1.locator("select").selectOption("wallet");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await step2.getByPlaceholder("Describe your item...").fill("E2E fake synthetic brown leather wallet.");

    const suggestButton = step2.getByRole("button", { name: /Suggest from description/ });
    await expect(suggestButton).toBeVisible();
    const requestSeen = page.waitForRequest("**/api/v1/text-ai/suggest");
    await suggestButton.click();
    await requestSeen;

    // Defense-in-depth: even if a stale capabilities answer exposes the button,
    // a disabled backend response must still avoid mutating the form or leaving
    // the affordance visible.
    await expect(step2.getByText("AI suggested")).toHaveCount(0);
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(
      "E2E fake synthetic brown leather wallet."
    );
    await expect(step2.getByText("Could not get a suggestion right now. You can still fill the form manually.")).toHaveCount(0);
    await expect(suggestButton).toHaveCount(0);

    await step2.getByPlaceholder("e.g. Library 1st floor").fill("E2E Library 1st floor");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await expect(step3.getByText("Wallet", { exact: true })).toBeVisible();
  });

  test("suggest button is hidden once a photo is confirmed (state c is photo-less only)", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-textai-photo"));
    await setSessionToken(page, user.token);
    await mockCapabilities(page);

    await page.goto("/create-post");

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Found item" }).check({ force: true });
    await step1.locator("select").selectOption("key");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await step2.getByPlaceholder("Describe your item...").fill("E2E fake synthetic set of keys.");

    await expect(step2.getByRole("button", { name: /Suggest from description/ })).toBeVisible();

    // A larger fixture is required here: the redaction canvas is CSS-stretched
    // to its container width (see image-redaction-editor.tsx getCanvasPos),
    // so pointer positions are scaled down into bitmap space. A 4x4px image
    // (the old sample.png) can no longer produce a >2px bitmap rectangle once
    // that scaling is correct, so this uses the same 200x150 fixture as the
    // dedicated redaction pixel-burn spec.
    const filePath = path.join(dirname, "support", "fixtures", "redaction-target.png");
    await step2.locator('input[type="file"]').setInputFiles(filePath);

    // Draw a redaction rectangle on the canvas so "Apply redaction" is enabled.
    // The editor listens for pointer events (not mouse events), so dispatch
    // PointerEvents directly rather than relying on page.mouse synthesis.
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

    // Once a photo is confirmed, the text-AI suggest button (state c is
    // photo-less only) must no longer be offered.
    await expect(step2.getByRole("button", { name: /Suggest from description/ })).toHaveCount(0);
  });

  test("disabled backend source never mutates the form (direct API check)", async ({ request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-textai-api"));
    const response = await request.post(`${API_BASE_URL}/api/v1/text-ai/suggest`, {
      headers: { Authorization: `Bearer ${user.token}` },
      data: { description: "E2E fake synthetic description for API check." },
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
