import { defineConfig } from "@playwright/test";

/**
 * Dedicated config for the rate-limit lockout E2E spec.
 * Starts an ISOLATED backend on port 8010 with RATE_LIMIT_ENABLED=true
 * and a low RATE_LIMIT_LOGIN=3/minute so we can trigger a real 429.
 *
 * NOT included in the default `npx playwright test` run (testDir
 * points to e2e/extended, NOT e2e/). The default stack on :8000
 * keeps rate-limiting OFF — existing specs are never affected.
 */
const RATE_LIMITED_PORT = 8010;

export default defineConfig({
  testDir: "./e2e/extended",
  testMatch: /rate-limit-lockout\.spec\.ts/,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  outputDir: "e2e-results/rate-limit",
  use: {
    baseURL: `http://localhost:${RATE_LIMITED_PORT}`,
  },
  projects: [
    {
      name: "api-client",
    },
  ],
  webServer: [
    {
      command: [
        "..\\backend\\.venv\\Scripts\\python",
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        String(RATE_LIMITED_PORT),
      ].join(" "),
      cwd: "../backend",
      url: `http://localhost:${RATE_LIMITED_PORT}/api/v1/health`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        RATE_LIMIT_ENABLED: "true",
        RATE_LIMIT_LOGIN: "3/minute",
        DATABASE_URL:
          "postgresql+psycopg://postgres:postgres@localhost:5432/campus_lost_found",
        APP_ENV: "development",
        LOG_REQUESTS_ENABLED: "false",
        JWT_SECRET_KEY: "e2e-rate-limit-test-key-32-plus-chars!!",
      },
    },
  ],
});
