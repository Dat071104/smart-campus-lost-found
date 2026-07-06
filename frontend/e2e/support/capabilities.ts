import type { Page } from "@playwright/test";

interface CapabilitiesPayload {
  text_ai_suggest: boolean;
  vision_suggest: boolean;
}

export async function mockCapabilities(
  page: Page,
  capabilities: CapabilitiesPayload = { text_ai_suggest: true, vision_suggest: true }
) {
  await page.route("**/api/v1/capabilities", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(capabilities),
    });
  });
}

export async function mockCapabilitiesFailure(page: Page, status = 500) {
  await page.route("**/api/v1/capabilities", async (route) => {
    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify({
        error_code: "capabilities_unavailable",
        message_key: "errors.request_failed",
      }),
    });
  });
}
