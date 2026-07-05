import { test, expect } from "@playwright/test";

import { API_BASE_URL, createAndPublishPost, registerAndLogin } from "./support/api";
import { setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

/** Creates a matched lost/found pair and starts the conversation via the API, returning its id. */
async function createMatchedConversation(
  request: import("@playwright/test").APIRequestContext,
  loserToken: string,
  finderToken: string,
  seedSuffix: string
): Promise<string> {
  const sharedDescription = `E2E fake synthetic realtime chat item ${seedSuffix}`;
  const sharedLocation = `E2E Realtime Building ${seedSuffix}`;

  const lostPost = await createAndPublishPost(request, loserToken, {
    post_type: "lost",
    category: "wallet",
    description: sharedDescription,
    location_text: sharedLocation,
  });
  const foundPost = await createAndPublishPost(request, finderToken, {
    post_type: "found",
    category: "wallet",
    description: sharedDescription,
    location_text: sharedLocation,
  });

  await request.post(`${API_BASE_URL}/api/v1/posts/${lostPost.id}/match-candidates/run`, {
    headers: { Authorization: `Bearer ${loserToken}` },
  });
  const candidatesResponse = await request.get(
    `${API_BASE_URL}/api/v1/posts/${lostPost.id}/match-candidates`,
    { headers: { Authorization: `Bearer ${loserToken}` } }
  );
  const candidates = await candidatesResponse.json();
  // Pick the candidate that points at THIS finder's found post. When the whole
  // suite runs, many other `wallet` posts exist, so scoring can rank a different
  // post first; blindly taking candidates[0] would start a conversation the
  // finder is not a participant in (→ 403 for them). Match on candidate_post_id.
  const candidate = candidates.find(
    (c: { candidate_post_id: string }) => c.candidate_post_id === foundPost.id
  );
  test.skip(!candidate, "No match candidate for this finder's post produced by scoring - skipping realtime chat check");

  const startResponse = await request.post(
    `${API_BASE_URL}/api/v1/match-candidates/${candidate.id}/start`,
    { headers: { Authorization: `Bearer ${loserToken}` } }
  );
  expect(startResponse.ok()).toBeTruthy();
  const { conversation_id } = await startResponse.json();

  // Confirm the conversation is actually retrievable for both participants before
  // the UI opens it. Without this, a fresh browser context can fire its first
  // detail fetch before the just-created row is visible to its session, get a
  // miss, and React Query caches the "Conversation not found." state (the page
  // then never recovers). Polling the API here makes the setup order-independent.
  for (const token of [loserToken, finderToken]) {
    await expect
      .poll(
        async () => {
          const res = await request.get(
            `${API_BASE_URL}/api/v1/conversations/${conversation_id}`,
            { headers: { Authorization: `Bearer ${token}` } }
          );
          return res.status();
        },
        { timeout: 10_000 }
      )
      .toBe(200);
  }

  return conversation_id as string;
}

test.describe("Chat realtime (Phase 13S-C Tier 1)", () => {
  test("two-way delivery: A sends, B sees it within 3s of polling", async ({ browser, request }) => {
    const loser = await registerAndLogin(request, uniqueEmail("e2e-rt-loser"));
    const finder = await registerAndLogin(request, uniqueEmail("e2e-rt-finder"));

    const conversationId = await createMatchedConversation(request, loser.token, finder.token, "two-way");

    // Two independent browser contexts, one per participant, so both can have the
    // conversation open at the same time (proves the reverse direction for real,
    // not just via a direct API poll).
    const loserContext = await browser.newContext();
    const finderContext = await browser.newContext();
    const loserPage = await loserContext.newPage();
    const finderPage = await finderContext.newPage();

    await setSessionToken(loserPage, loser.token);
    await setSessionToken(finderPage, finder.token);

    await loserPage.goto(`/chat/${conversationId}`);
    await finderPage.goto(`/chat/${conversationId}`);
    // Readiness (app boot + auth hydration + initial fetch) is not part of the
    // measured window below, so allow generous headroom here.
    await expect(loserPage.getByRole("button", { name: "Confirm Item Identity" })).toBeVisible({
      timeout: 15_000,
    });
    await expect(finderPage.getByRole("button", { name: "Confirm Item Identity" })).toBeVisible({
      timeout: 15_000,
    });

    // Finder's view is already open (and has already fetched once) *before* the
    // message exists, so seeing it requires a live poll tick, not the initial load.
    const messageBody = `E2E realtime message ${Date.now()}`;
    const sentAt = Date.now();
    await loserPage.getByPlaceholder("Type a message...").fill(messageBody);
    await loserPage.getByRole("button", { name: "Send", exact: true }).click();
    await expect(loserPage.getByText(messageBody)).toBeVisible();

    await expect(finderPage.getByText(messageBody)).toBeVisible({ timeout: 3_500 });
    const observedLatencyMs = Date.now() - sentAt;
    console.log(`[chat-realtime] finder UI observed new message after ${observedLatencyMs}ms`);
    expect(observedLatencyMs).toBeLessThan(3_500);

    await loserContext.close();
    await finderContext.close();
  });

  test("non-participant is rejected from the conversation (privacy)", async ({ request }) => {
    const loser = await registerAndLogin(request, uniqueEmail("e2e-rt-loser2"));
    const finder = await registerAndLogin(request, uniqueEmail("e2e-rt-finder2"));
    const outsider = await registerAndLogin(request, uniqueEmail("e2e-rt-outsider"));

    const conversationId = await createMatchedConversation(request, loser.token, finder.token, "privacy");

    const outsiderConvResponse = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${conversationId}`,
      { headers: { Authorization: `Bearer ${outsider.token}` } }
    );
    expect(outsiderConvResponse.status()).toBe(403);

    const outsiderMessagesResponse = await request.get(
      `${API_BASE_URL}/api/v1/conversations/${conversationId}/messages`,
      { headers: { Authorization: `Bearer ${outsider.token}` } }
    );
    expect(outsiderMessagesResponse.status()).toBe(403);
  });

  test("polling stops once the conversation view is closed", async ({ page, request }) => {
    const loser = await registerAndLogin(request, uniqueEmail("e2e-rt-loser3"));
    const finder = await registerAndLogin(request, uniqueEmail("e2e-rt-finder3"));

    const conversationId = await createMatchedConversation(request, loser.token, finder.token, "poll-stop");

    let messagesRequestCount = 0;
    // Requests go through the frontend's own origin (Vite dev proxy forwards
    // /api/* to the backend), not directly to API_BASE_URL, so intercept there.
    await page.route(`**/api/v1/conversations/${conversationId}/messages`, async (route) => {
      messagesRequestCount += 1;
      await route.continue();
    });

    await setSessionToken(page, loser.token);
    await page.goto(`/chat/${conversationId}`);
    await expect(page.getByRole("button", { name: "Confirm Item Identity" })).toBeVisible();

    // Let it poll for a bit while the view is open.
    await page.waitForTimeout(3_500);
    const countWhileOpen = messagesRequestCount;
    expect(countWhileOpen).toBeGreaterThan(0);

    // Close the conversation view (navigate back to the list).
    await page.getByRole("button", { name: "Back" }).click();
    await expect(page).toHaveURL(/\/chat$/);

    const countRightAfterClose = messagesRequestCount;

    // Wait past two more poll cycles; no further /messages requests should land.
    await page.waitForTimeout(7_000);
    const countAfterWaiting = messagesRequestCount;

    expect(countAfterWaiting).toBe(countRightAfterClose);
  });

  test("polling stops when the tab is hidden", async ({ page, request }) => {
    const loser = await registerAndLogin(request, uniqueEmail("e2e-rt-loser4"));
    const finder = await registerAndLogin(request, uniqueEmail("e2e-rt-finder4"));

    const conversationId = await createMatchedConversation(request, loser.token, finder.token, "visibility");

    let messagesRequestCount = 0;
    // Requests go through the frontend's own origin (Vite dev proxy forwards
    // /api/* to the backend), not directly to API_BASE_URL, so intercept there.
    await page.route(`**/api/v1/conversations/${conversationId}/messages`, async (route) => {
      messagesRequestCount += 1;
      await route.continue();
    });

    await setSessionToken(page, loser.token);
    await page.goto(`/chat/${conversationId}`);
    await expect(page.getByRole("button", { name: "Confirm Item Identity" })).toBeVisible();

    await page.waitForTimeout(3_500);
    const countWhileVisible = messagesRequestCount;
    expect(countWhileVisible).toBeGreaterThan(0);

    // Simulate the tab being backgrounded: override document.visibilityState and
    // dispatch the event the app listens for.
    await page.evaluate(() => {
      Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
      document.dispatchEvent(new Event("visibilitychange"));
    });

    await expect(page.getByText(/Paused|Tạm dừng/)).toBeVisible();

    const countRightAfterHide = messagesRequestCount;
    await page.waitForTimeout(7_000);
    const countAfterWaitingHidden = messagesRequestCount;

    expect(countAfterWaitingHidden).toBe(countRightAfterHide);

    // Restore visibility and confirm polling resumes.
    await page.evaluate(() => {
      Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" });
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await expect
      .poll(() => messagesRequestCount, { timeout: 5_000 })
      .toBeGreaterThan(countAfterWaitingHidden);
  });
});
