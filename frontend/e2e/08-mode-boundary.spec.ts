import { test, expect } from "@playwright/test";

import { API_BASE_URL, createAndPublishPost, registerAndLogin } from "./support/api";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

/**
 * Mode 0 determinism: preview/publish output is a deterministic function of the
 * submitted form fields, independent of any AI. (Since 13T the create-post form
 * does offer an optional text-AI suggest button, but in Mode 0 the endpoint
 * returns `source:"disabled"`, the button self-hides, and nothing it could return
 * is written into the published post - so publish output stays deterministic.
 * The button's Mode-0 behavior is covered by 11-text-ai-fill.spec.ts.)
 */
test.describe("Mode 0 deterministic boundary", () => {
  test("identical draft input produces the same public preview output twice", async ({ request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-mode0"));
    const description = "E2E fake synthetic deterministic description";
    const location = "E2E Deterministic Hall";

    const firstDraft = await request.post(`${API_BASE_URL}/api/v1/posts/drafts`, {
      headers: { Authorization: `Bearer ${user.token}` },
      data: { post_type: "lost", category: "key", description, location_text: location }
    });
    const first = await firstDraft.json();
    const firstPreview = await request.post(
      `${API_BASE_URL}/api/v1/posts/drafts/${first.id}/preview`,
      { headers: { Authorization: `Bearer ${user.token}` } }
    );
    const firstPreviewBody = await firstPreview.json();

    const secondDraft = await request.post(`${API_BASE_URL}/api/v1/posts/drafts`, {
      headers: { Authorization: `Bearer ${user.token}` },
      data: { post_type: "lost", category: "key", description, location_text: location }
    });
    const second = await secondDraft.json();
    const secondPreview = await request.post(
      `${API_BASE_URL}/api/v1/posts/drafts/${second.id}/preview`,
      { headers: { Authorization: `Bearer ${user.token}` } }
    );
    const secondPreviewBody = await secondPreview.json();

    expect(secondPreviewBody.title_public).toBe(firstPreviewBody.title_public);
    expect(secondPreviewBody.description_public).toBe(firstPreviewBody.description_public);
    expect(secondPreviewBody.location_public).toBe(firstPreviewBody.location_public);
  });

  test("published post contains no AI-authored fields beyond deterministic sanitizer output", async ({ request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-mode0b"));
    const post = await createAndPublishPost(request, user.token, {
      description: "E2E fake synthetic mode boundary description"
    });

    const detail = await request.get(`${API_BASE_URL}/api/v1/posts/${post.id}`);
    const body = await detail.json();

    // No AI-rewrite/AI-title/AI-suggestion fields are present on the public schema.
    expect(body).not.toHaveProperty("ai_title");
    expect(body).not.toHaveProperty("ai_rewrite");
    expect(body).not.toHaveProperty("suggested_category");
    expect(body).not.toHaveProperty("soft_pii_warning");
  });
});
