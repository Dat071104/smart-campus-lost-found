import { expect, test } from "@playwright/test";

/**
 * Readiness endpoint smoke (live 200).
 *
 * Runs against the DEFAULT stack (:8000 backend started by
 * playwright.config.ts). Only asserts the happy path — the
 * 503 / database-unavailable branch is already covered by
 * backend/app/tests/test_health.py and is intentionally NOT
 * duplicated here (it would require disrupting the live DB).
 */

const READINESS_URL = "/api/v1/health/ready";

test.describe("Readiness smoke", () => {
  test("GET /health/ready returns 200 with expected JSON shape", async ({
    request,
  }) => {
    const resp = await request.get(READINESS_URL);

    expect(resp.status()).toBe(200);

    const body = await resp.json();
    expect(body).toEqual({
      status: "ok",
      service: "campus-lost-found-api",
      database: "ok",
    });
    expect(Object.keys(body).sort()).toEqual(
      ["database", "service", "status"].sort(),
    );
  });
});
