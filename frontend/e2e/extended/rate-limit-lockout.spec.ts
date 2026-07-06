import { expect, test } from "@playwright/test";

/**
 * Rate-limit lockout through-the-stack E2E.
 *
 * Runs against an ISOLATED backend (port 8010) started by
 * playwright.rate-limit.config.ts with RATE_LIMIT_ENABLED=true
 * and RATE_LIMIT_LOGIN=3/minute.
 *
 * The slowapi limiter on POST /api/v1/auth/login counts every
 * request regardless of credential validity (the decorator
 * wraps the function before the authenticate_user call), so
 * invalid-credential POSTs are sufficient to trigger 429.
 *
 * This spec does NOT use a browser; it relies on Playwright's
 * built-in APIRequestContext (the `request` fixture).
 */

const LOGIN_URL = "/api/v1/auth/login";
const INVALID_PAYLOAD = {
  email: "rate-limit-test@example.edu",
  password: "this-is-wrong",
};

test.describe("Rate-limit lockout (extended E2E)", () => {
  test("POST /auth/login returns standard 429 shape after exceeding the limit", async ({
    request,
  }) => {
    // Burn through the allowed 3/minute quota with invalid-credential POSTs.
    // Each gets HTTP 401 but still increments slowapi's in-memory counter.
    for (let i = 0; i < 3; i++) {
      const resp = await request.post(LOGIN_URL, { data: INVALID_PAYLOAD });
      // Invalid credentials → 401, but the rate limiter still counts the hit.
      expect(resp.status()).toBe(401);
    }

    // The 4th request must be blocked with the app's standard 429 shape.
    const blocked = await request.post(LOGIN_URL, { data: INVALID_PAYLOAD });
    expect(blocked.status()).toBe(429);

    const body = await blocked.json();
    expect(body).toMatchObject({
      error_code: "http_429",
      message_key: "errors.http_429",
    });
    // The standard error shape has exactly these keys (no extra noise).
    expect(Object.keys(body).sort()).toEqual(
      ["error_code", "message_key"].sort(),
    );
  });
});
