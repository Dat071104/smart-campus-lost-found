import { test, expect } from "@playwright/test";

import { createAndPublishPost, registerAndLogin } from "./support/api";
import { setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

/**
 * Stage H1 browser proof:
 * Automatic post-publish candidate generation is visible under My Posts
 * without pressing "Run candidate check" first.
 *
 * This is NOT AI-draft passive preview and NOT a durable background worker.
 */
test.describe("Stage H1 automatic post-publish candidates (My Posts UI)", () => {
  test("owner sees auto-generated candidates without running manual check first", async ({
    page,
    request,
  }) => {
    const loser = await registerAndLogin(request, uniqueEmail("e2e-h1-loser"));
    const finder = await registerAndLogin(request, uniqueEmail("e2e-h1-finder"));

    const sharedDescription = "E2E H1 auto-scan synthetic teal backpack with charger";
    const sharedLocation = "E2E H1 Central Library";

    // Opposite post must exist first so publish of the lost post can scan it.
    await createAndPublishPost(request, finder.token, {
      post_type: "found",
      category: "electronics",
      description: sharedDescription,
      location_text: sharedLocation,
    });

    // Publish lost post — H1 runs one in-request candidate scan after commit.
    // Deliberately do NOT call /match-candidates/run after this.
    await createAndPublishPost(request, loser.token, {
      post_type: "lost",
      category: "electronics",
      description: sharedDescription,
      location_text: sharedLocation,
    });

    await setSessionToken(page, loser.token);
    await page.goto("/my-posts");

    // Expand candidates only — do not click "Run candidate check".
    const expandCandidates = page.getByRole("button", { name: /Match Candidates/ }).first();
    await expect(expandCandidates).toBeVisible({ timeout: 10_000 });
    await expandCandidates.click();

    // Manual control remains available, but we must not press it for this proof.
    await expect(page.getByRole("button", { name: "Run candidate check" })).toBeVisible();

    // Auto-generated candidate row should already be listed.
    await expect(
      page.getByText(/E2E H1 auto-scan synthetic teal backpack|electronics/i).first(),
    ).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("button", { name: "Start matching" }).first()).toBeVisible({
      timeout: 15_000,
    });

    // Copy boundary: no continuous-watching claim on My Posts / shell.
    await expect(page.getByText(/keep watching|continuous watching/i)).toHaveCount(0);
    await expect(
      page.getByText(/automatically scans for candidates and alerts you/i),
    ).toHaveCount(0);
  });
});
