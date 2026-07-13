import { test, expect, type Page } from "@playwright/test";

import {
  API_BASE_URL,
  createAndPublishPost,
  registerAndLogin,
} from "./support/api";
import { mockCapabilities } from "./support/capabilities";
import { setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

async function openAssistant(page: Page) {
  await page.goto("/create-post");
  const launcher = page.getByTestId("ai-assistant-launcher");
  await expect(launcher).toBeVisible();
  await launcher.click();
  await expect(page.getByTestId("ai-assistant-intents")).toBeVisible();
}

const TEXT_SUGGEST_WALLET = {
  ok: true,
  category: "wallet",
  description: "Brown leather wallet with blue campus card holder",
  source: "ai",
  reason: "ok",
  latency_ms: 30,
  location_text: "Gate B entrance",
  event_time_start: "2026-06-22T08:00",
  event_time_end: "2026-06-22T12:00",
  assistant_hint: "Add a photo if you have one.",
  missing_fields: [] as string[],
};

const TEXT_SUGGEST_NO_CATEGORY = {
  ok: true,
  category: "",
  description: "Something I lost near the gate",
  source: "ai",
  reason: "ok",
  latency_ms: 20,
  location_text: null,
  event_time_start: null,
  event_time_end: null,
  assistant_hint: "Please specify what kind of item.",
  missing_fields: ["category"],
};

const FORBIDDEN_PROVIDER_TOKENS = [
  "deepseek",
  "gemini",
  "gemma3",
  "gemma",
  "ollama",
  "api.deepseek.com",
  "api.z.ai",
  "glm-4",
  "v4 flash",
];

/**
 * Stage D: match-first orchestration in the assistant shell.
 * AI extracts public-safe hints; deterministic /match-candidates/preview ranks posts.
 * Does not auto-create matches, publish drafts, or start conversations.
 */
test.describe("Stage D assistant match-first preview", () => {
  test("PW-04: ranked likely matches appear before draft; continue-draft path works", async ({
    page,
    request,
  }) => {
    const searcher = await registerAndLogin(request, uniqueEmail("e2e-match-searcher"));
    const finder = await registerAndLogin(request, uniqueEmail("e2e-match-finder"));

    const sharedDescription = "Brown leather wallet with blue campus card holder";
    const sharedLocation = "Gate B entrance";

    const foundPost = await createAndPublishPost(request, finder.token, {
      post_type: "found",
      category: "wallet",
      description: sharedDescription,
      location_text: sharedLocation,
    });

    await setSessionToken(page, searcher.token);
    await mockCapabilities(page);

    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(TEXT_SUGGEST_WALLET),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-match").click();
    await expect(page.getByTestId("assistant-match-orientation")).toBeVisible();
    await expect(page.getByTestId("match-orientation-lost")).toBeVisible();

    // Still on step 1 — no forced draft jump yet.
    await expect(
      page.locator("fieldset", { has: page.getByText("Step 1: Post type") }),
    ).toBeVisible();

    await page
      .getByTestId("ai-assistant-input")
      .fill("I think I just lost a brown wallet near Gate B");

    const previewWait = page.waitForResponse(
      (res) =>
        res.url().includes("/api/v1/match-candidates/preview") && res.request().method() === "POST",
    );
    const suggestWait = page.waitForResponse(
      (res) => res.url().includes("/api/v1/text-ai/suggest") && res.request().method() === "POST",
    );
    await page.getByTestId("ai-assistant-submit").click();
    const suggestRes = await suggestWait;
    expect(suggestRes.ok()).toBeTruthy();
    const previewRes = await previewWait;
    expect(previewRes.ok()).toBeTruthy();
    const previewBody = await previewRes.json();
    expect(previewBody.count).toBeGreaterThanOrEqual(1);
    expect(
      previewBody.items.some(
        (item: { candidate_post_id: string }) => item.candidate_post_id === foundPost.id,
      ),
    ).toBeTruthy();

    const previewPanel = page.getByTestId("assistant-match-preview");
    await expect(previewPanel).toBeVisible({ timeout: 15_000 });
    await expect(page.getByTestId("assistant-match-list")).toBeVisible();
    await expect(page.getByTestId("assistant-match-item").first()).toBeVisible();
    await expect(page.getByTestId("assistant-match-score").first()).toBeVisible();
    await expect(page.getByTestId("assistant-match-breakdown").first()).toBeVisible();
    await expect(page.getByTestId("assistant-match-view-post").first()).toBeVisible();
    await expect(page.getByTestId("assistant-match-continue-draft")).toBeVisible();

    // Must still be on step 1 — ranked matches first, not forced into draft.
    await expect(
      page.locator("fieldset", { has: page.getByText("Step 1: Post type") }),
    ).toBeVisible();
    await expect(
      page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) }),
    ).toHaveCount(0);

    // Our seeded found post must appear among ranked results (not necessarily first if seed has others).
    const viewHrefs = await page.getByTestId("assistant-match-view-post").evaluateAll((nodes) =>
      nodes.map((n) => (n as HTMLAnchorElement).getAttribute("href") || ""),
    );
    expect(viewHrefs.some((href) => href.includes(`/posts/${foundPost.id}`))).toBeTruthy();

    // Explicit continue-to-draft path applies extracted fields.
    await page.getByTestId("assistant-match-continue-draft").click();
    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    await expect(step2).toBeVisible();
    await expect(step2.getByPlaceholder("Describe your item...")).toHaveValue(
      /Brown leather wallet/i,
    );
    await expect(step2.getByPlaceholder("e.g. Library 1st floor")).toHaveValue(/Gate B/i);

    await page.getByRole("button", { name: "Back", exact: true }).click();
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1.getByRole("radio", { name: "Lost item" })).toBeChecked();
    await expect(step1.locator("select")).toHaveValue("wallet");

    const ui = (await page.locator("body").innerText()).toLowerCase();
    for (const forbidden of FORBIDDEN_PROVIDER_TOKENS) {
      expect(ui).not.toContain(forbidden);
    }
  });

  test("zero suitable matches shows honest empty copy and draft fallback", async ({
    page,
    request,
  }) => {
    const searcher = await registerAndLogin(request, uniqueEmail("e2e-match-empty"));
    await setSessionToken(page, searcher.token);
    await mockCapabilities(page);

    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(TEXT_SUGGEST_WALLET),
      });
    });
    // Mock empty preview so demo seed cannot invent false positives for this UI path.
    // Backend empty behavior is covered by the API test + backend pytest.
    await page.route("**/api/v1/match-candidates/preview", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          count: 0,
          items: [],
          message: "No suitable matches found.",
        }),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-match").click();
    await page.getByTestId("ai-assistant-input").fill("Lost a brown wallet near Gate B");
    await page.getByTestId("ai-assistant-submit").click();

    await expect(page.getByTestId("assistant-match-preview")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByTestId("assistant-match-empty")).toBeVisible();
    await expect(page.getByTestId("assistant-match-list")).toHaveCount(0);
    await expect(page.getByTestId("assistant-match-continue-draft")).toBeVisible();

    // Still not forced into posting.
    await expect(
      page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) }),
    ).toHaveCount(0);

    await page.getByTestId("assistant-match-continue-draft").click();
    await expect(
      page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) }),
    ).toBeVisible();
  });

  test("missing category does not call fake search; offers draft path", async ({
    page,
    request,
  }) => {
    const searcher = await registerAndLogin(request, uniqueEmail("e2e-match-nocat"));
    await setSessionToken(page, searcher.token);
    await mockCapabilities(page);

    await page.route("**/api/v1/text-ai/suggest", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(TEXT_SUGGEST_NO_CATEGORY),
      });
    });

    let previewHits = 0;
    await page.route("**/api/v1/match-candidates/preview", async (route) => {
      previewHits += 1;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ count: 0, items: [], message: "should not be called" }),
      });
    });

    await openAssistant(page);
    await page.getByTestId("assistant-intent-match").click();
    await page.getByTestId("ai-assistant-input").fill("I lost something near the gate");
    await page.getByTestId("ai-assistant-submit").click();

    await expect(page.getByTestId("assistant-match-preview")).toBeVisible();
    await expect(page.getByTestId("assistant-match-need-category")).toBeVisible();
    expect(previewHits).toBe(0);
    await expect(page.getByTestId("assistant-match-continue-draft")).toBeVisible();
  });

  test("match preview API is authenticated and returns public-safe items only", async ({
    request,
  }) => {
    const searcher = await registerAndLogin(request, uniqueEmail("e2e-match-api"));
    const finder = await registerAndLogin(request, uniqueEmail("e2e-match-api-f"));

    await createAndPublishPost(request, finder.token, {
      post_type: "found",
      category: "wallet",
      description: "API-check brown wallet Gate B",
      location_text: "Gate B entrance",
      private_identifying_info: "SECRET_PHONE_0938123432",
    });

    const unauth = await request.post(`${API_BASE_URL}/api/v1/match-candidates/preview`, {
      data: {
        post_type: "lost",
        category: "wallet",
        description: "API-check brown wallet Gate B",
        location_text: "Gate B entrance",
      },
    });
    expect([401, 403]).toContain(unauth.status());

    const res = await request.post(`${API_BASE_URL}/api/v1/match-candidates/preview`, {
      headers: { Authorization: `Bearer ${searcher.token}` },
      data: {
        post_type: "lost",
        category: "wallet",
        description: "API-check brown wallet Gate B",
        location_text: "Gate B entrance",
        event_time_start: "2026-06-22T08:00:00+07:00",
        event_time_end: "2026-06-22T12:00:00+07:00",
      },
    });
    expect(res.ok()).toBeTruthy();
    const body = await res.json();
    expect(body.count).toBeGreaterThanOrEqual(1);
    const text = JSON.stringify(body).toLowerCase();
    expect(text).not.toContain("secret_phone");
    expect(text).not.toContain("0938123432");
    expect(text).not.toContain("description_private");
    expect(text).not.toContain("private_identifying_info");
    for (const item of body.items) {
      expect(item.score).toBeGreaterThanOrEqual(50);
      expect(item.candidate_post).toBeTruthy();
      expect(item.candidate_post.description_private).toBeUndefined();
    }
  });
});
