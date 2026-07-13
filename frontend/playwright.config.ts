import { defineConfig, devices } from "@playwright/test";

const FRONTEND_PORT = 5173;
const BACKEND_PORT = 8000;

/**
 * Deterministic suite defaults to Mode 0 host backend (AI off).
 *
 * - When Playwright *starts* uvicorn, these env vars force Mode 0 regardless of
 *   the parent shell/compose-oriented environment.
 * - When an existing server is reused, e2e/global-setup.ts Mode 0 preflight
 *   rejects AI-enabled backends unless PW_LIVE_AI=1 (opt-in live suite).
 *
 * See docs/runbooks/playwright-deterministic-mode0.md
 */
const mode0BackendEnv: Record<string, string> = {
  ...Object.fromEntries(
    Object.entries(process.env).filter((entry): entry is [string, string] => entry[1] != null),
  ),
  USE_LOCAL_AI: "false",
  LOCAL_AI_MODE: "disabled",
};

// Explicit reuse only: PW_REUSE_BACKEND=1. CI never reuses. Non-CI may still
// reuse an already-running server, but Mode 0 preflight will fail if AI is on.
const reuseBackend =
  process.env.CI === "true" || process.env.CI === "1"
    ? false
    : process.env.PW_REUSE_BACKEND === "0"
      ? false
      : true;

export default defineConfig({
  testDir: "./e2e",
  testIgnore: ["e2e/extended/**"],
  globalSetup: "./e2e/global-setup.ts",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["html", { open: "never", outputFolder: "e2e-report" }], ["list"]],
  outputDir: "e2e-results",
  use: {
    baseURL: `http://localhost:${FRONTEND_PORT}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure"
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] }
    }
  ],
  webServer: [
    {
      command:
        "..\\backend\\.venv\\Scripts\\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000",
      cwd: "../backend",
      url: `http://localhost:${BACKEND_PORT}/api/v1/health`,
      reuseExistingServer: reuseBackend,
      timeout: 60_000,
      env: mode0BackendEnv,
    },
    {
      command: "node ./node_modules/vite/bin/vite.js",
      cwd: ".",
      url: `http://localhost:${FRONTEND_PORT}`,
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
      env: {
        VITE_API_BASE_URL: ""
      }
    }
  ]
});
