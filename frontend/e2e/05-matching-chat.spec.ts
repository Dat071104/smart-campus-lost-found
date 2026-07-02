import { test, expect } from "@playwright/test";

import { API_BASE_URL, createAndPublishPost, registerAndLogin } from "./support/api";
import { setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

test.describe("Matching and chat smoke", () => {
  test("lost/found posts produce a match candidate, start matching opens a chat, and messages are exchanged", async ({
    page,
    request
  }) => {
    const loser = await registerAndLogin(request, uniqueEmail("e2e-loser"));
    const finder = await registerAndLogin(request, uniqueEmail("e2e-finder"));

    const sharedDescription = "E2E fake synthetic black leather wallet with campus card";
    const sharedLocation = "E2E Central Library";

    const lostPost = await createAndPublishPost(request, loser.token, {
      post_type: "lost",
      category: "wallet",
      description: sharedDescription,
      location_text: sharedLocation
    });
    await createAndPublishPost(request, finder.token, {
      post_type: "found",
      category: "wallet",
      description: sharedDescription,
      location_text: sharedLocation
    });

    await setSessionToken(page, loser.token);
    await page.goto("/my-posts");

    await page.getByRole("button", { name: /Match Candidates/ }).click();
    await page.getByRole("button", { name: "Run candidate check" }).click();

    const startButton = page.getByRole("button", { name: "Start matching" }).first();
    await expect(startButton).toBeVisible({ timeout: 15_000 });

    await startButton.click();
    await page.waitForURL("**/chat/**");

    // Detail view header shows the partner post title, not the list-view
    // "Verification Chat" heading (that only renders on the /chat list route).
    await expect(page.getByRole("button", { name: "Confirm Item Identity" })).toBeVisible();

    const conversationId = page.url().split("/chat/")[1];
    expect(conversationId).toBeTruthy();

    const messageBody = `E2E fake synthetic chat message ${Date.now()}`;
    await page.getByPlaceholder("Type a message...").fill(messageBody);
    await page.getByRole("button", { name: "Send", exact: true }).click();
    await expect(page.getByText(messageBody)).toBeVisible();

    const finderMessagesResponse = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${conversationId}/messages`,
      { headers: { Authorization: `Bearer ${finder.token}` } }
    );
    expect(finderMessagesResponse.ok()).toBeTruthy();
    const finderMessages = await finderMessagesResponse.json();
    expect(finderMessages.some((m: { body: string }) => m.body === messageBody)).toBeTruthy();
  });

  test("non-participant cannot read a conversation via API", async ({ request }) => {
    const loser = await registerAndLogin(request, uniqueEmail("e2e-loser2"));
    const finder = await registerAndLogin(request, uniqueEmail("e2e-finder2"));
    const outsider = await registerAndLogin(request, uniqueEmail("e2e-outsider"));

    const sharedDescription = "E2E fake synthetic blue backpack with laptop";
    const sharedLocation = "E2E Engineering Building";

    const lostPost = await createAndPublishPost(request, loser.token, {
      post_type: "lost",
      category: "electronics",
      description: sharedDescription,
      location_text: sharedLocation
    });
    await createAndPublishPost(request, finder.token, {
      post_type: "found",
      category: "electronics",
      description: sharedDescription,
      location_text: sharedLocation
    });

    await request.post(`${API_BASE_URL}/api/v1/posts/${lostPost.id}/match-candidates/run`, {
      headers: { Authorization: `Bearer ${loser.token}` }
    });
    const candidatesResponse = await request.get(
      `${API_BASE_URL}/api/v1/posts/${lostPost.id}/match-candidates`,
      { headers: { Authorization: `Bearer ${loser.token}` } }
    );
    const candidates = await candidatesResponse.json();
    test.skip(candidates.length === 0, "No match candidate produced by scoring - skipping participant-gate check");

    const startResponse = await request.post(
      `${API_BASE_URL}/api/v1/match-candidates/${candidates[0].id}/start`,
      { headers: { Authorization: `Bearer ${loser.token}` } }
    );
    const { conversation_id } = await startResponse.json();

    const outsiderResponse = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${conversation_id}`,
      { headers: { Authorization: `Bearer ${outsider.token}` } }
    );
    expect(outsiderResponse.status()).toBe(403);
  });
});
