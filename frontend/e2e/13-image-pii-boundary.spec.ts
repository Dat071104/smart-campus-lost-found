import path from "node:path";
import { fileURLToPath } from "node:url";

import { test, expect } from "@playwright/test";

import { API_BASE_URL, registerAndLogin } from "./support/api";
import { setSessionToken } from "./support/ui";

const dirname = path.dirname(fileURLToPath(import.meta.url));

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

const FAKE_PHONE = "0938123432";
const FAKE_MSSV = "2251120345";

/**
 * T2 (production-readiness gap list §4): a post with an attached image and a
 * description that contains fake PII must never leak that raw PII on any
 * PUBLIC surface.
 *
 * This environment runs Mode 0 (USE_LOCAL_AI=false), where
 * `POST /vision/suggest` short-circuits to `source:"disabled"` before ever
 * calling `extract_text_from_image` (backend/app/api/routes/vision.py) — so
 * there is no live OCR-to-public-field pipeline to exercise here. What *does*
 * run regardless of AI mode is `build_public_preview()` -> `sanitize_text()`
 * (backend/app/services/sanitizer.py), the same deterministic masking pass
 * that OCR output is piped through (see test_ocr_gateway.py). This spec
 * exercises that shared boundary via the free-text description field and
 * checks it end-to-end from an unauthenticated client, which is the strongest
 * proof of "public surface" since these read endpoints require no auth at all.
 */
test.describe("Phase T2 image + PII public-surface boundary", () => {
  test("fake PII in a post with an image never appears raw on the public detail, feed, or image route", async ({
    page,
    request,
  }) => {
    const owner = await registerAndLogin(request, uniqueEmail("e2e-pii-owner"));
    await setSessionToken(page, owner.token);

    await page.goto("/create-post");

    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Found item" }).check({ force: true });
    await step1.locator("select").selectOption("student_card");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await step2
      .getByPlaceholder("Describe your item...")
      .fill(
        `E2E fake synthetic student card. Contact ${FAKE_PHONE} or MSSV ${FAKE_MSSV} to claim.`
      );
    await step2.getByPlaceholder("e.g. Library 1st floor").fill("E2E Library 1st floor");

    // Attach an image so this scenario matches T2's "post has an image" shape.
    const filePath = path.join(dirname, "support", "fixtures", "redaction-target.png");
    await step2.locator('input[type="file"]').setInputFiles(filePath);

    const canvas = step2.locator("canvas");
    await expect(canvas).toBeVisible();
    // Capture the bounding box only after the element has settled in the
    // viewport — querying it before an auto-scrolling action (e.g. .hover())
    // can return a stale position from before the scroll.
    await canvas.scrollIntoViewIfNeeded();
    const box = await canvas.boundingBox();
    if (!box) throw new Error("canvas bounding box not available");

    await canvas.hover({ position: { x: 5, y: 5 } });
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 10 });
    await page.mouse.up();

    await expect(step2.getByText(/rectangle\(s\) drawn/)).toContainText("1", { timeout: 10_000 });
    await step2.getByRole("button", { name: "Apply redaction", exact: true }).click();
    await step2.getByRole("button", { name: /Use redacted image|Use this image/ }).click();

    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await step3
      .getByPlaceholder("Contact info, student ID, full name...")
      .fill("E2E fake private note, separate from the public description.");

    // The submit button unmounts mid-click once the preview screen renders
    // (React swaps it out), so Playwright's actionability retry can hang
    // waiting for a vanished node — race the click against the next screen
    // instead of awaiting click completion directly.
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
    // Private contact must never appear on the mandatory public preview.
    await expect(page.getByText("E2E fake private note, separate from the public description.")).toHaveCount(0);
    await page
      .getByRole("checkbox", { name: /I confirm that I have reviewed the preview/ })
      .check();
    await page.getByRole("button", { name: "Confirm and Publish", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Post Published!" })).toBeVisible();

    // --- Public surface checks, fully unauthenticated ---

    // Fetch the post id via a plain authenticated REST call (the owner's own
    // post list) rather than intercepting the in-browser network request —
    // simpler and not subject to network-event timing races.
    const myPostsResponse = await request.get(`${API_BASE_URL}/api/v1/posts/my`, {
      headers: { Authorization: `Bearer ${owner.token}` },
    });
    expect(myPostsResponse.ok()).toBeTruthy();
    const myPosts = await myPostsResponse.json();
    const created = myPosts.find((p: { description_public?: string }) =>
      (p.description_public ?? "").includes("E2E fake synthetic student card")
    );
    if (!created) throw new Error("Could not find the just-published post in /posts/my");
    const postId: string = created.id;

    const detailResponse = await request.get(`${API_BASE_URL}/api/v1/posts/${postId}`);
    expect(detailResponse.ok()).toBeTruthy();
    const detailBody = await detailResponse.json();
    const detailJson = JSON.stringify(detailBody);
    expect(detailJson).not.toContain(FAKE_PHONE);
    expect(detailJson).not.toContain(FAKE_MSSV);
    // Proves genuine masking happened, not that the field was merely dropped.
    expect(detailBody.description_public).toContain("093");
    expect(detailBody.description_public).toContain("225");
    // Server-redacted student-card derivative may be public after reviewed publish.
    // Raw card is never public; this path used the redaction editor + server endpoint.
    expect(detailBody.public_image_ids.length).toBeGreaterThanOrEqual(1);
    const imageId = detailBody.public_image_ids[0] as string;
    const imageResp = await request.get(`${API_BASE_URL}/api/v1/images/${imageId}`);
    expect(imageResp.ok()).toBeTruthy();
    expect(imageResp.headers()["content-type"]).toContain("image/");
    // Public surfaces still must not leak description PII markers above.

    const feedResponse = await request.get(
      `${API_BASE_URL}/api/v1/posts?keyword=${encodeURIComponent("E2E fake synthetic student card")}`
    );
    expect(feedResponse.ok()).toBeTruthy();
    const feedJson = JSON.stringify(await feedResponse.json());
    expect(feedJson).not.toContain(FAKE_PHONE);
    expect(feedJson).not.toContain(FAKE_MSSV);
    expect(feedJson).not.toContain("E2E fake private note");
  });
});
