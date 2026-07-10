import { test, expect } from "@playwright/test";

import { API_BASE_URL, createAndPublishPost, registerAndLogin } from "./support/api";
import { setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

test.describe("Match-found and publish-reassurance popups", () => {
  test("recipient sees a match-found popup with the real score once a match starts", async ({ page, request }) => {
    const loser = await registerAndLogin(request, uniqueEmail("e2e-matchpopup-loser"));
    const finder = await registerAndLogin(request, uniqueEmail("e2e-matchpopup-finder"));

    const sharedDescription = "E2E fake synthetic red backpack with laptop charger";
    const sharedLocation = "E2E Central Library";

    const lostPost = await createAndPublishPost(request, loser.token, {
      post_type: "lost",
      category: "electronics",
      description: sharedDescription,
      location_text: sharedLocation,
    });
    const foundPost = await createAndPublishPost(request, finder.token, {
      post_type: "found",
      category: "electronics",
      description: sharedDescription,
      location_text: sharedLocation,
    });

    await request.post(`${API_BASE_URL}/api/v1/posts/${lostPost.id}/match-candidates/run`, {
      headers: { Authorization: `Bearer ${loser.token}` },
    });
    const candidatesResponse = await request.get(`${API_BASE_URL}/api/v1/posts/${lostPost.id}/match-candidates`, {
      headers: { Authorization: `Bearer ${loser.token}` },
    });
    const candidates = await candidatesResponse.json();
    const candidate = candidates.find(
      (entry: { candidate_post_id: string }) => entry.candidate_post_id === foundPost.id,
    );
    test.skip(!candidate, "No match candidate for this finder's post produced by scoring - skipping popup check");

    const startResponse = await request.post(
      `${API_BASE_URL}/api/v1/match-candidates/${candidate.id}/start`,
      { headers: { Authorization: `Bearer ${loser.token}` } },
    );
    expect(startResponse.ok()).toBe(true);
    const expectedScore = Math.round(candidate.score);

    // The recipient (finder) re-enters the app; the global watcher in
    // LayoutShell should surface the unread match_started notification as a
    // popup with the real score, without the user visiting /notifications first.
    await setSessionToken(page, finder.token);
    await page.goto("/feed");

    await expect(page.getByText("We found a possible match!")).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText(new RegExp(`${expectedScore}% match`))).toBeVisible();

    await page.getByRole("button", { name: "Check notifications" }).click();
    await page.waitForURL("**/notifications");
    await expect(page.getByText("We found a possible match!")).toHaveCount(0);

    // Re-entering the app again must not re-show the same popup: it has
    // already been marked as seen (independent of read/unread state).
    await page.goto("/feed");
    await expect(page.getByText("We found a possible match!")).toHaveCount(0);
  });

  test("publishing a post shows a reassurance popup about future match notifications", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-publish-reassure"));
    await setSessionToken(page, user.token);

    await page.goto("/create-post");
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await step1.getByRole("radio", { name: "Lost item" }).check({ force: true });
    await step1.locator("select").selectOption("phone");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step2 = page.locator("fieldset", { has: page.getByText("Step 2: Description") });
    await step2.getByPlaceholder("Describe your item...").fill("E2E fake synthetic phone lost near the gym.");
    await step2.getByPlaceholder("e.g. Library 1st floor").fill("E2E Gym entrance");
    await page.getByRole("button", { name: "Next", exact: true }).click();

    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await step3.getByPlaceholder("Contact info, student ID, full name...").fill("E2E fake private note 0900000001");

    await Promise.race([
      step3
        .getByRole("button", { name: "Save draft", exact: true })
        .click()
        .catch(() => undefined),
      page.getByRole("heading", { name: "Public Post Preview" }).waitFor({ timeout: 15_000 }),
    ]);
    await expect(page.getByRole("heading", { name: "Public Post Preview" })).toBeVisible({ timeout: 15_000 });
    await page.getByRole("checkbox", { name: /I confirm that I have reviewed the preview/ }).check();
    await page.getByRole("button", { name: "Confirm and Publish", exact: true }).click();

    await expect(page.getByRole("heading", { name: "Post Published!" })).toBeVisible();
    await expect(page.getByText("Candidate scan after publish")).toBeVisible();
    await expect(page.getByText(/one-time automatic scan/i)).toBeVisible();
    await expect(page.getByText(/not continuous watching/i)).toBeVisible();

    await page.getByRole("button", { name: "Got it", exact: true }).click();
    await expect(page.getByText("Candidate scan after publish")).toHaveCount(0);
  });
});
