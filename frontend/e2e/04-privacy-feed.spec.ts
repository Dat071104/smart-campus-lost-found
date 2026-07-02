import { test, expect } from "@playwright/test";

import { API_BASE_URL, createAndPublishPost, registerAndLogin } from "./support/api";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

const PRIVATE_MARKER = "E2E-PRIVATE-SECRET-DO-NOT-LEAK-9182736450";

test.describe("Public privacy UI", () => {
  test("feed and detail never render private identifying info or raw JSON", async ({ page, request }) => {
    const owner = await registerAndLogin(request, uniqueEmail("e2e-privacy-owner"));
    const post = await createAndPublishPost(request, owner.token, {
      description: "E2E fake synthetic public-safe description.",
      private_identifying_info: PRIVATE_MARKER
    });

    await page.goto("/feed");
    await page.getByPlaceholder("Search keywords...").fill("E2E fake synthetic public-safe");
    const postLink = page.getByRole("link", { name: /E2E fake synthetic public-safe/ }).first();
    await expect(postLink).toBeVisible();

    const feedHtml = await page.content();
    expect(feedHtml).not.toContain(PRIVATE_MARKER);
    expect(feedHtml).not.toContain("raw_form_json_private");
    expect(feedHtml).not.toContain("description_private");

    await postLink.click();
    await page.waitForURL(`**/posts/${post.id}`);
    await expect(page.getByRole("heading", { level: 2 })).toBeVisible();

    const detailHtml = await page.content();
    expect(detailHtml).not.toContain(PRIVATE_MARKER);
    expect(detailHtml).not.toContain("raw_form_json_private");
    expect(detailHtml).not.toContain("description_private");
  });

  test("public post API response excludes private fields", async ({ request }) => {
    const owner = await registerAndLogin(request, uniqueEmail("e2e-privacy-api"));
    const post = await createAndPublishPost(request, owner.token, {
      private_identifying_info: PRIVATE_MARKER
    });

    const response = await request.get(`${API_BASE_URL}/api/v1/posts/${post.id}`);
    expect(response.ok()).toBeTruthy();
    const body = await response.json();

    expect(body).not.toHaveProperty("description_private");
    expect(body).not.toHaveProperty("raw_form_json_private");
    expect(body).not.toHaveProperty("private_identifying_info");
    expect(JSON.stringify(body)).not.toContain(PRIVATE_MARKER);
  });

  test("draft owner-only endpoint rejects a non-owner user", async ({ request }) => {
    const owner = await registerAndLogin(request, uniqueEmail("e2e-owner"));
    const intruder = await registerAndLogin(request, uniqueEmail("e2e-intruder"));

    const draftResponse = await request.post(`${API_BASE_URL}/api/v1/posts/drafts`, {
      headers: { Authorization: `Bearer ${owner.token}` },
      data: { post_type: "lost", category: "wallet", description: "owner-only draft" }
    });
    const draft = await draftResponse.json();

    const intruderResponse = await request.get(`${API_BASE_URL}/api/v1/posts/drafts/${draft.id}`, {
      headers: { Authorization: `Bearer ${intruder.token}` }
    });
    expect(intruderResponse.status()).toBe(403);
  });
});
