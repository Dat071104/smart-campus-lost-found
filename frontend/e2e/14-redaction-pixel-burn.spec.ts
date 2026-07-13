import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { test, expect, type Route } from "@playwright/test";

import { registerAndLogin } from "./support/api";
import { setSessionToken } from "./support/ui";
import { extractMultipartFilePart } from "./support/multipart";

const dirname = path.dirname(fileURLToPath(import.meta.url));
const FIXTURE_PATH = path.join(dirname, "support", "fixtures", "redaction-target.png");

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

// Fixture is a solid 200x150 light-gray PNG. calcDisplaySize() applies no
// *downscaling* since it's under MAX_CANVAS_W/H (600x500), but the canvas is
// still CSS-stretched to its container width (className="w-full") independent
// of its 200x150 bitmap resolution — so mouse positions must be converted
// from CSS pixels to bitmap pixels below. These points are bitmap-space
// coordinates; the exported image is always the fixture's natural 200x150
// regardless of on-screen CSS size.
const RECT = { x1: 20, y1: 20, x2: 70, y2: 70 };
const REDACTED_POINT = { x: 45, y: 45 }; // inside the drawn rectangle
const CONTROL_POINT = { x: 150, y: 120 }; // far outside it, still on-canvas

/**
 * T3 (production-readiness gap list §4): redaction must burn real pixels into
 * the exported/uploaded image, and the original (pre-redaction) file must
 * never reach the network.
 *
 * The redaction editor (image-redaction-editor.tsx) builds the exported PNG
 * on an off-screen canvas that is never attached to the DOM, so the only way
 * to check the actual bytes that leave the browser is to intercept the real
 * upload request. This test captures the raw multipart body of
 * `POST /posts/{id}/images` via route.request().postDataBuffer(), extracts
 * the file part, and decodes it back into pixels using a page.evaluate/canvas
 * round-trip in the browser (there is no PNG decoder on the Node side).
 */
test.describe("Phase T3 redaction pixel-burn + original-not-uploaded", () => {
  test("uploaded file has burned black pixels in the redacted zone and is not the original", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-redact-burn"));
    await setSessionToken(page, user.token);

    let uploadedBody: Buffer | null = null;
    let uploadedContentType: string | null = null;
    await page.route(/\/api\/v1\/posts\/[^/]+\/images\?scope=/, async (route: Route) => {
      uploadedBody = route.request().postDataBuffer();
      uploadedContentType = await route.request().headerValue("content-type");
      await route.continue();
    });

    await page.goto("/create-post");

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Lost item" }).check({ force: true });
    await step1.locator("select").selectOption("wallet");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await step2
      .getByPlaceholder("Describe your item...")
      .fill("E2E fake synthetic redaction pixel-burn test image.");
    await step2.getByPlaceholder("e.g. Library 1st floor").fill("E2E Library 1st floor");

    await step2.locator('input[type="file"]').setInputFiles(FIXTURE_PATH);

    const canvas = step2.locator("canvas");
    await expect(canvas).toBeVisible();
    // Capture the bounding box only after the element has settled in the
    // viewport — querying it before an auto-scrolling action (e.g. .hover())
    // can return a stale position from before the scroll.
    await canvas.scrollIntoViewIfNeeded();
    const box = await canvas.boundingBox();
    if (!box) throw new Error("canvas bounding box not available");

    // Convert intended bitmap-space rectangle corners to CSS-space drag
    // points, since the canvas is CSS-stretched independent of its 200x150
    // bitmap (see image-redaction-editor.tsx getCanvasPos).
    const scaleXtoCss = box.width / 200;
    const scaleYtoCss = box.height / 150;
    const cssStart = { x: RECT.x1 * scaleXtoCss, y: RECT.y1 * scaleYtoCss };
    const cssEnd = { x: RECT.x2 * scaleXtoCss, y: RECT.y2 * scaleYtoCss };

    await canvas.hover({ position: cssStart });
    await page.mouse.down();
    await page.mouse.move(box.x + cssEnd.x, box.y + cssEnd.y, { steps: 10 });
    await page.mouse.up();

    await expect(step2.getByText(/rectangle\(s\) drawn/)).toContainText("1", { timeout: 10_000 });
    await step2.getByRole("button", { name: "Apply redaction", exact: true }).click();
    await expect(step2.getByText("Redaction applied")).toBeVisible({ timeout: 10_000 });
    await step2.getByRole("button", { name: /Use redacted image|Use this image/ }).click();

    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await Promise.race([
      page
        .getByTestId("preview-post-cta")
        .click()
        .catch(() => undefined),
      page.getByRole("heading", { name: "Public Post Preview" }).waitFor({ timeout: 15_000 }),
    ]);
    await expect(page.getByRole("heading", { name: "Public Post Preview" })).toBeVisible({
      timeout: 15_000,
    });

    await expect.poll(() => uploadedBody !== null, { timeout: 10_000 }).toBe(true);
    expect(uploadedContentType).toBeTruthy();

    const fileBytes = extractMultipartFilePart(uploadedBody as unknown as Buffer, uploadedContentType as unknown as string);

    // (b) original-not-uploaded: the wire bytes must differ from the pristine
    // fixture on disk (the app only ever holds the redacted export in state).
    const originalBytes = fs.readFileSync(FIXTURE_PATH);
    expect(fileBytes.equals(originalBytes)).toBe(false);

    // (a) pixel burn: decode the actual uploaded bytes in-browser (no Node
    // PNG decoder available) and sample the redacted vs. control pixels.
    const base64 = fileBytes.toString("base64");
    const pixels = await page.evaluate(
      async ({ base64, redactedPoint, controlPoint }) => {
        const binary = atob(base64);
        const bytes = new Uint8Array(binary.length);
        for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
        const blob = new Blob([bytes], { type: "image/png" });
        const url = URL.createObjectURL(blob);
        try {
          const img = await new Promise<HTMLImageElement>((resolve, reject) => {
            const image = new Image();
            image.onload = () => resolve(image);
            image.onerror = () => reject(new Error("failed to decode uploaded image bytes"));
            image.src = url;
          });
          const decodeCanvas = document.createElement("canvas");
          decodeCanvas.width = img.naturalWidth;
          decodeCanvas.height = img.naturalHeight;
          const ctx = decodeCanvas.getContext("2d");
          if (!ctx) throw new Error("2d context unavailable");
          ctx.drawImage(img, 0, 0);
          const redacted = ctx.getImageData(redactedPoint.x, redactedPoint.y, 1, 1).data;
          const control = ctx.getImageData(controlPoint.x, controlPoint.y, 1, 1).data;
          return {
            width: decodeCanvas.width,
            height: decodeCanvas.height,
            redacted: Array.from(redacted),
            control: Array.from(control),
          };
        } finally {
          URL.revokeObjectURL(url);
        }
      },
      { base64, redactedPoint: REDACTED_POINT, controlPoint: CONTROL_POINT }
    );

    expect(pixels.width).toBe(200);
    expect(pixels.height).toBe(150);
    // Redacted-zone pixel must be black (with tolerance, not exact equality).
    expect(pixels.redacted[0]).toBeLessThan(10);
    expect(pixels.redacted[1]).toBeLessThan(10);
    expect(pixels.redacted[2]).toBeLessThan(10);
    // Control pixel (background 230,230,230) must NOT be black — proves the
    // whole image wasn't just blanked out.
    expect(pixels.control[0]).toBeGreaterThan(150);
    expect(pixels.control[1]).toBeGreaterThan(150);
    expect(pixels.control[2]).toBeGreaterThan(150);

    // Let the flow finish cleanly rather than abandoning it mid-publish.
    await page
      .getByRole("checkbox", { name: /I confirm that I have reviewed the preview/ })
      .check();
    await page.getByRole("button", { name: "Confirm and Publish", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Post Published!" })).toBeVisible();
  });
});
