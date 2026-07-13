import { test, expect } from "@playwright/test";

import { registerAndLogin } from "./support/api";
import { setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

/**
 * Phase 13W: webcam capture is additive to the existing file-picker path in
 * image-redaction-editor.tsx. Both legs here are CI-provable without a real
 * camera: (1) getUserMedia denies permission -> clean fallback, file picker
 * still works; (2) getUserMedia is entirely absent (older browser/no
 * mediaDevices) -> the webcam button is not rendered at all, file picker
 * still works. The real open->capture->redact->upload happy path requires a
 * physical camera and is documented as manual-only in the phase report; it
 * is deliberately NOT faked here.
 */
test.describe("Phase 13W webcam capture", () => {
  test("permission denied: clean fallback message, file picker still works", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-webcam-denied"));
    await setSessionToken(page, user.token);

    // Simulate a browser that HAS getUserMedia but the user denies permission.
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "mediaDevices", {
        configurable: true,
        value: {
          getUserMedia: () =>
            Promise.reject(new DOMException("Permission denied", "NotAllowedError")),
        },
      });
    });

    await page.goto("/create-post");

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Lost item" }).check({ force: true });
    await step1.locator("select").selectOption("wallet");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });

    const openWebcamButton = step2.getByRole("button", { name: /Open webcam/ });
    await expect(openWebcamButton).toBeVisible();
    await openWebcamButton.click();

    await expect(step2.getByText("Camera unavailable")).toBeVisible();

    // File picker remains fully usable after the denied permission.
    await expect(step2.locator('input[type="file"]')).toBeEnabled();
    await expect(openWebcamButton).toBeVisible();
  });

  test("feature-absent: no getUserMedia means no webcam button, file picker unaffected", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-webcam-absent"));
    await setSessionToken(page, user.token);

    // Simulate a browser with no mediaDevices/getUserMedia support at all.
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "mediaDevices", {
        configurable: true,
        value: undefined,
      });
    });

    await page.goto("/create-post");

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Found item" }).check({ force: true });
    await step1.locator("select").selectOption("key");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });

    await expect(step2.getByRole("button", { name: /Open webcam/ })).toHaveCount(0);
    await expect(step2.locator('input[type="file"]')).toBeEnabled();
  });
});
