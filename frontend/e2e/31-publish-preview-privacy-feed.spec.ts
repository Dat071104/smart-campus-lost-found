import path from "node:path";
import { fileURLToPath } from "node:url";

import { test, expect } from "@playwright/test";

import { API_BASE_URL, registerAndLogin } from "./support/api";
import { setSessionToken } from "./support/ui";

const dirname = path.dirname(fileURLToPath(import.meta.url));
const fixturePath = path.join(dirname, "support", "fixtures", "redaction-target.png");

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

const PRIVATE_MARKER = "E2E-PRIVATE-CONTACT-MARKER-0900123456";

async function fillManualThroughStep2(
  page: import("@playwright/test").Page,
  opts: { category: string; description: string; location?: string },
) {
  await page.goto("/create-post");
  const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
  await step1.getByRole("radio", { name: "Found item" }).check({ force: true });
  await step1.locator("select").selectOption(opts.category);
  await page.getByRole("button", { name: "Next", exact: true }).click();

  const step2 = page.locator("fieldset", {
    has: page.getByText(/Step 2: Draft details|Step 2: Description/),
  });
  await step2.getByPlaceholder("Describe your item...").fill(opts.description);
  await step2
    .getByPlaceholder("e.g. Library 1st floor")
    .fill(opts.location ?? "E2E Library 1st floor");
  return step2;
}

async function goToStep3(page: import("@playwright/test").Page) {
  await page.getByRole("button", { name: "Next", exact: true }).click();
  const step3 = page.getByTestId("draft-step-3");
  await expect(step3).toBeVisible();
  return step3;
}

async function previewAndPublish(
  page: import("@playwright/test").Page,
  privateMarker?: string,
) {
  await Promise.race([
    page.getByTestId("preview-post-cta").click().catch(() => undefined),
    page.getByRole("heading", { name: "Public Post Preview" }).waitFor({ timeout: 15_000 }),
  ]);
  await expect(page.getByRole("heading", { name: "Public Post Preview" })).toBeVisible({
    timeout: 15_000,
  });
  if (privateMarker) {
    await expect(page.getByText(privateMarker)).toHaveCount(0);
  }
  await expect(page.getByRole("checkbox", { name: /I confirm that I have reviewed the preview/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /Save as Draft Only/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm and Publish", exact: true })).toBeVisible();
  await page.getByRole("checkbox", { name: /I confirm that I have reviewed the preview/ }).check();
  await page.getByRole("button", { name: "Confirm and Publish", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Post Published!" })).toBeVisible();
}

/**
 * Publish-flow correctness + public-image privacy slice.
 * Deterministic Mode 0 only (no paid AI).
 *
 * Note: Playwright global-setup reseeds the DB via backend/scripts/e2e_seed.py
 * (demo_seed superset) before the suite.
 */
test.describe("Publish preview privacy + feed image contract", () => {
  test("private-info filled: Step3 Preview → Publish; private marker never public", async ({
    page,
    request,
  }) => {
    const marker = `E2E-PRIV-FILL-${Date.now()}`;
    const user = await registerAndLogin(request, uniqueEmail("e2e-priv-fill"));
    await setSessionToken(page, user.token);

    await fillManualThroughStep2(page, {
      category: "wallet",
      description: `E2E private-filled wallet ${marker}`,
    });
    const step3 = await goToStep3(page);
    // Must remain on Step 3 (no auto-submit race from Step2→3 button swap).
    await expect(step3).toBeVisible();
    await expect(page.getByRole("heading", { name: "Public Post Preview" })).toHaveCount(0);
    await expect(page.getByTestId("preview-post-cta")).toBeEnabled();
    await expect(page.getByTestId("preview-post-cta")).toHaveText(/Preview post|Xem trước bài đăng/);
    await page.getByTestId("private-identifying-info").fill(PRIVATE_MARKER);
    await expect(page.getByTestId("step3-review-private")).toHaveText(/Yes|Có/);

    await previewAndPublish(page);

    // Private marker must not appear in Preview, Feed, detail, or public API.
    await page.goto("/feed");
    await expect(page.getByText(marker).first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(PRIVATE_MARKER)).toHaveCount(0);

    const feedApi = await request.get(
      `${API_BASE_URL}/api/v1/posts?keyword=${encodeURIComponent(marker)}`,
    );
    expect(feedApi.ok()).toBeTruthy();
    const feedBody = await feedApi.json();
    expect(JSON.stringify(feedBody)).not.toContain(PRIVATE_MARKER);
    expect(JSON.stringify(feedBody)).not.toContain("[PRIVATE INFO]");

    const postId = feedBody.items[0].id as string;
    const detailApi = await request.get(`${API_BASE_URL}/api/v1/posts/${postId}`);
    expect(detailApi.ok()).toBeTruthy();
    expect(JSON.stringify(await detailApi.json())).not.toContain(PRIVATE_MARKER);

    await page.goto(`/posts/${postId}`);
    await expect(page.getByText(marker).first()).toBeVisible();
    await expect(page.getByText(PRIVATE_MARKER)).toHaveCount(0);
  });

  test("private-info empty: identical Step3 → Preview → Publish affordance", async ({
    page,
    request,
  }) => {
    const marker = `E2E-PRIV-EMPTY-${Date.now()}`;
    const user = await registerAndLogin(request, uniqueEmail("e2e-priv-empty"));
    await setSessionToken(page, user.token);

    await fillManualThroughStep2(page, {
      category: "key",
      description: `E2E private-empty key ${marker}`,
    });
    const step3 = await goToStep3(page);
    await expect(step3).toBeVisible();
    await expect(page.getByRole("heading", { name: "Public Post Preview" })).toHaveCount(0);
    await expect(page.getByTestId("preview-post-cta")).toBeEnabled();
    await expect(page.getByTestId("preview-post-cta")).toHaveText(/Preview post|Xem trước bài đăng/);
    await expect(page.getByTestId("private-identifying-info")).toHaveValue("");
    await expect(page.getByTestId("step3-review-private")).toHaveText(/No|Không/);
    await expect(step3.getByTestId("step3-review-image")).toContainText(/No image|Không có ảnh/);

    await previewAndPublish(page);
    await page.goto("/feed");
    await expect(page.getByText(marker).first()).toBeVisible({ timeout: 15_000 });
  });

  test("missing category: cannot silently submit from Step 3; stays on Draft Details", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-cat-missing"));
    await setSessionToken(page, user.token);

    await page.goto("/create-post");
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Lost item" }).check({ force: true });
    await step1.locator("select").selectOption("phone");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", {
      has: page.getByText(/Step 2: Draft details|Step 2: Description/),
    });
    await step2.getByPlaceholder("Describe your item...").fill("E2E category missing guard");
    // Clear category on Draft Details then try to advance.
    await step2.getByTestId("draft-details-category").selectOption("");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    await expect(page.getByTestId("draft-details-step")).toBeVisible();
    await expect(page.getByTestId("draft-step-3")).toHaveCount(0);
    await expect(
      page.getByText(/Please select a category|Vui lòng chọn danh mục/),
    ).toBeVisible();
  });

  test("ordinary public image (headphones-equivalent): create → preview → publish → feed + detail", async ({
    page,
    request,
  }) => {
    const marker = `E2E-IMG-ORD-${Date.now()}`;
    const privateMarker = `E2E-IMG-PRIVATE-${Date.now()}`;
    const owner = await registerAndLogin(request, uniqueEmail("e2e-img-ord"));
    const viewer = await registerAndLogin(request, uniqueEmail("e2e-img-viewer"));
    await setSessionToken(page, owner.token);

    const step2 = await fillManualThroughStep2(page, {
      category: "electronics",
      description: `E2E ordinary public headphones image ${marker}`,
    });

    await step2.locator('input[type="file"]').setInputFiles(fixturePath);
    const canvas = step2.locator("canvas");
    await expect(canvas).toBeVisible();
    // Zero-rectangle ordinary selection is immediately form-owned. It must
    // survive to reviewed publish without a second "Use this image" click.
    await expect(step2.getByTestId("image-redaction-rect-count")).toContainText(/0/);

    await goToStep3(page);
    await expect(page.getByTestId("step3-review-image")).toContainText(/Attached|Đã đính kèm/);
    await expect(page.getByTestId("step3-review-image")).not.toHaveText("—");
    await expect(page.getByTestId("step3-review-image")).not.toHaveText("-");
    await page.getByTestId("private-identifying-info").fill(privateMarker);
    await expect(page.getByTestId("step3-review-private")).toHaveText(/Yes|Có/);

    await previewAndPublish(page, privateMarker);

    const myPosts = await request.get(`${API_BASE_URL}/api/v1/posts/my`, {
      headers: { Authorization: `Bearer ${owner.token}` },
    });
    expect(myPosts.ok()).toBeTruthy();
    const myPostsBody = await myPosts.json();
    const created = myPostsBody.find((p: { description_public?: string }) =>
      (p.description_public ?? "").includes(marker),
    ) as { id: string; public_image_ids: string[] } | undefined;
    if (!created) throw new Error("published ordinary image post not found");
    expect(created.public_image_ids.length).toBeGreaterThanOrEqual(1);
    const detail = await request.get(`${API_BASE_URL}/api/v1/posts/${created.id}`);
    expect(detail.ok()).toBeTruthy();
    const detailBody = await detail.json();
    expect(JSON.stringify(detailBody)).not.toContain(privateMarker);
    expect(detailBody.public_image_ids.length).toBeGreaterThanOrEqual(1);

    const imageId = detailBody.public_image_ids[0] as string;
    const imageResp = await request.get(`${API_BASE_URL}/api/v1/images/${imageId}`);
    expect(imageResp.ok()).toBeTruthy();
    expect(imageResp.headers()["content-type"]).toContain("image/");

    // Second signed-in user can retrieve the public image.
    const viewerImage = await request.get(`${API_BASE_URL}/api/v1/images/${imageId}`, {
      headers: { Authorization: `Bearer ${viewer.token}` },
    });
    expect(viewerImage.ok()).toBeTruthy();

    await page.goto("/feed");
    const card = page.locator("a", { hasText: marker }).first();
    await expect(card).toBeVisible({ timeout: 15_000 });
    const feedImg = card.locator("img");
    await expect(feedImg).toBeVisible();
    await expect(feedImg).toHaveAttribute("src", new RegExp(`/api/v1/images/${imageId}`));

    await page.goto("/my-posts");
    const myPostCard = page.locator("div.ui-card", { hasText: marker }).first();
    await expect(myPostCard).toBeVisible({ timeout: 15_000 });
    await expect(myPostCard.locator("img")).toHaveAttribute(
      "src",
      new RegExp(`/api/v1/images/${imageId}`),
    );

    await page.goto(`/posts/${created.id}`);
    await expect(page.locator("img").first()).toBeVisible();
    await expect(page.locator("img").first()).toHaveAttribute(
      "src",
      new RegExp(`/api/v1/images/${imageId}`),
    );

    await setSessionToken(page, viewer.token);
    await page.goto("/feed");
    const viewerCard = page.locator("a", { hasText: marker }).first();
    await expect(viewerCard).toBeVisible({ timeout: 15_000 });
    await expect(viewerCard.locator("img")).toBeVisible();
  });

  test("ordinary image upload failure: no false attached claim; retry UX visible", async ({
    page,
    request,
  }) => {
    const marker = `E2E-IMG-FAIL-${Date.now()}`;
    const user = await registerAndLogin(request, uniqueEmail("e2e-img-fail"));
    await setSessionToken(page, user.token);

    await page.route(/\/api\/v1\/posts\/[^/]+\/images(\?|$)/, async (route) => {
      if (route.request().method() === "POST" && !route.request().url().includes("server-redacted")) {
        await route.fulfill({
          status: 415,
          contentType: "application/json",
          body: JSON.stringify({
            error_code: "unsupported_image_type",
            message_key: "images.errors.unsupported_type",
          }),
        });
        return;
      }
      await route.continue();
    });

    const step2 = await fillManualThroughStep2(page, {
      category: "wallet",
      description: `E2E ordinary image upload failure ${marker}`,
    });
    await step2.locator('input[type="file"]').setInputFiles(fixturePath);
    await expect(step2.locator("canvas")).toBeVisible();
    await step2.getByTestId("image-use-without-redaction").click();
    await goToStep3(page);
    await expect(page.getByTestId("step3-review-image")).toContainText(/Attached|Đã đính kèm/);

    await Promise.race([
      page.getByTestId("preview-post-cta").click().catch(() => undefined),
      page.getByTestId("image-upload-retry-error").waitFor({ timeout: 15_000 }),
    ]);

    await expect(page.getByRole("heading", { name: "Public Post Preview" })).toHaveCount(0);
    await expect(page.getByTestId("image-upload-retry-error")).toBeVisible();
    await expect(page.getByTestId("step3-review-image")).toContainText(/failed|thất bại|retry|thử lại/i);
    // Selection preserved — user can retry without re-picking.
    await expect(page.getByTestId("step3-review-image")).not.toContainText(/No image|Không có ảnh/);
  });

  test("no-photo post remains publishable without broken image UI", async ({ page, request }) => {
    const marker = `E2E-NOIMG-${Date.now()}`;
    const user = await registerAndLogin(request, uniqueEmail("e2e-noimg"));
    await setSessionToken(page, user.token);

    await fillManualThroughStep2(page, {
      category: "electronics",
      description: `E2E no-photo post ${marker}`,
    });
    await goToStep3(page);
    await expect(page.getByTestId("step3-review-image")).toContainText(/No image/);
    await previewAndPublish(page);

    await page.goto("/feed");
    const card = page.locator("a", { hasText: marker }).first();
    await expect(card).toBeVisible({ timeout: 15_000 });
    await expect(card.locator("img")).toHaveCount(0);
    // No broken-image tile placeholder.
    await expect(card.locator("img[alt]")).toHaveCount(0);
  });

  test("owner can attach an image after publishing a no-photo post and sees it without reload", async ({
    page,
    request,
  }) => {
    const marker = `E2E-LATE-IMG-${Date.now()}`;
    const user = await registerAndLogin(request, uniqueEmail("e2e-late-img"));
    await setSessionToken(page, user.token);

    await fillManualThroughStep2(page, {
      category: "electronics",
      description: `E2E attach image after publish ${marker}`,
    });
    await goToStep3(page);
    await previewAndPublish(page);

    const myPostsResponse = await request.get(`${API_BASE_URL}/api/v1/posts/my`, {
      headers: { Authorization: `Bearer ${user.token}` },
    });
    expect(myPostsResponse.ok()).toBeTruthy();
    const created = (await myPostsResponse.json()).find((post: { description_public?: string }) =>
      (post.description_public ?? "").includes(marker),
    ) as { id: string; public_image_ids: string[] } | undefined;
    if (!created) throw new Error("published no-photo post not found");
    expect(created.public_image_ids).toEqual([]);

    await page.goto("/my-posts");
    const myPostCard = page.locator("div.ui-card", { hasText: marker }).first();
    await expect(myPostCard).toBeVisible({ timeout: 15_000 });
    await expect(myPostCard.locator("img")).toHaveCount(0);

    const uploadResponse = page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        response.url().includes(`/api/v1/posts/${created.id}/images?scope=public`),
    );
    await myPostCard.locator('input[type="file"]').setInputFiles(fixturePath);
    expect((await uploadResponse).ok()).toBeTruthy();

    const refreshedCard = page.locator("div.ui-card", { hasText: marker }).first();
    const attachedImage = refreshedCard.locator("img");
    await expect(attachedImage).toBeVisible({ timeout: 15_000 });
    const imageSrc = await attachedImage.getAttribute("src");
    expect(imageSrc).toMatch(/\/api\/v1\/images\//);

    await page.goto("/feed");
    const feedCard = page.locator("a", { hasText: marker }).first();
    await expect(feedCard).toBeVisible({ timeout: 15_000 });
    await expect(feedCard.locator("img")).toHaveAttribute("src", imageSrc!);
  });

  test("student-card: no rectangle blocks public redacted publish path", async ({
    page,
    request,
  }) => {
    const marker = `E2E-CARD-NORECT-${Date.now()}`;
    const user = await registerAndLogin(request, uniqueEmail("e2e-card-norect"));
    await setSessionToken(page, user.token);

    const step2 = await fillManualThroughStep2(page, {
      category: "student_card",
      description: `E2E student card no-rect ${marker}`,
    });
    await step2.locator('input[type="file"]').setInputFiles(fixturePath);
    const canvas = step2.locator("canvas");
    await expect(canvas).toBeVisible();
    await expect(step2.getByTestId("image-use-without-redaction")).toHaveCount(0);
    await step2.getByTestId("image-apply-redaction").click();
    await expect(step2.getByTestId("image-redaction-required-error")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Public Post Preview" })).toHaveCount(0);
  });

  test("student-card server-redacted: Feed/detail show derivative; raw never public", async ({
    page,
    request,
  }) => {
    const marker = `E2E-CARD-REDACT-${Date.now()}`;
    const user = await registerAndLogin(request, uniqueEmail("e2e-card-redact"));
    await setSessionToken(page, user.token);

    let usedServerRedactedPath = false;
    let usedGenericImageUpload = false;
    await page.route(/\/api\/v1\/posts\/[^/]+\/images/, async (route) => {
      const url = route.request().url();
      if (route.request().method() === "POST") {
        if (url.includes("server-redacted")) {
          usedServerRedactedPath = true;
        } else {
          usedGenericImageUpload = true;
        }
      }
      await route.continue();
    });

    const step2 = await fillManualThroughStep2(page, {
      category: "student_card",
      description: `E2E student card server redaction ${marker}`,
    });

    await expect(page.getByTestId("student-card-privacy-warning").first()).toBeVisible();
    await step2.locator('input[type="file"]').setInputFiles(fixturePath);
    const canvas = step2.locator("canvas");
    await expect(canvas).toBeVisible();
    // Unredacted "Use this image" is not a public-sharing path for student cards.
    await expect(step2.getByTestId("image-use-without-redaction")).toHaveCount(0);
    await expect(step2.getByTestId("image-apply-redaction")).toBeVisible();

    await canvas.scrollIntoViewIfNeeded();
    const box = await canvas.boundingBox();
    if (!box) throw new Error("canvas bounding box not available");
    await canvas.hover({ position: { x: 5, y: 5 } });
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 10 });
    await page.mouse.up();
    await expect(step2.getByTestId("image-redaction-rect-count")).toContainText("1", {
      timeout: 10_000,
    });
    await step2.getByTestId("image-apply-redaction").click();
    await step2.getByRole("button", { name: /Use redacted image|Use this image/ }).click();

    await goToStep3(page);
    await expect(page.getByTestId("student-card-privacy-warning").first()).toBeVisible();
    await expect(page.getByTestId("step3-review-image")).toContainText(
      /Redacted image will appear publicly|Ảnh đã che sẽ hiện công khai/,
    );

    await previewAndPublish(page);
    expect(usedServerRedactedPath).toBe(true);
    expect(usedGenericImageUpload).toBe(false);

    const myPosts = await request.get(`${API_BASE_URL}/api/v1/posts/my`, {
      headers: { Authorization: `Bearer ${user.token}` },
    });
    expect(myPosts.ok()).toBeTruthy();
    const created = (await myPosts.json()).find((p: { description_public?: string }) =>
      (p.description_public ?? "").includes(marker),
    );
    if (!created) throw new Error("published student-card post not found");

    const detail = await request.get(`${API_BASE_URL}/api/v1/posts/${created.id}`);
    expect(detail.ok()).toBeTruthy();
    const detailBody = await detail.json();
    expect(detailBody.public_image_ids.length).toBeGreaterThanOrEqual(1);

    const imageId = detailBody.public_image_ids[0] as string;
    const imageResp = await request.get(`${API_BASE_URL}/api/v1/images/${imageId}`);
    expect(imageResp.ok()).toBeTruthy();
    expect(imageResp.headers()["content-type"]).toContain("image/");

    await page.goto("/feed");
    const card = page.locator("a", { hasText: marker }).first();
    await expect(card).toBeVisible({ timeout: 15_000 });
    await expect(card.locator("img")).toBeVisible();
    await expect(card.locator("img")).toHaveAttribute(
      "src",
      new RegExp(`/api/v1/images/${imageId}`),
    );

    await page.goto(`/posts/${created.id}`);
    await expect(page.locator("img").first()).toBeVisible();
  });

  test("seeded demo ordinary posts expose public_image_ids for Feed thumbnails", async ({
    request,
  }) => {
    // Relies on e2e_seed → demo_seed public images for wallet/phone/key.
    const feed = await request.get(`${API_BASE_URL}/api/v1/posts?size=100&keyword=FAKE%20DEMO`);
    expect(feed.ok()).toBeTruthy();
    const items = (await feed.json()).items as Array<{
      category: string;
      public_image_ids: string[];
      title_public?: string;
    }>;
    const withImages = items.filter((p) => p.public_image_ids.length > 0);
    expect(withImages.length).toBeGreaterThanOrEqual(1);

    const ordinary = withImages.find((p) =>
      ["wallet", "phone", "key", "electronics"].includes(p.category),
    );
    expect(ordinary).toBeTruthy();
    const imageId = ordinary!.public_image_ids[0];
    const imageResp = await request.get(`${API_BASE_URL}/api/v1/images/${imageId}`);
    expect(imageResp.ok()).toBeTruthy();
    expect(imageResp.headers()["content-type"]).toContain("image/");

    // Demo-seeded student_card rows ship without public images (raw ID never seeded).
    // Runtime server-redacted student_card posts from other tests may have public
    // derivatives — only assert on FAKE DEMO seed descriptions.
    const demoStudentCards = items.filter(
      (p) =>
        p.category === "student_card" &&
        ((p as { description_public?: string }).description_public ?? "").includes(
          "FAKE DEMO",
        ),
    );
    expect(demoStudentCards.length).toBeGreaterThanOrEqual(1);
    for (const card of demoStudentCards) {
      expect(card.public_image_ids).toEqual([]);
    }
  });
});
