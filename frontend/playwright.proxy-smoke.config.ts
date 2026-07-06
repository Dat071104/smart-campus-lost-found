import { defineConfig, devices } from "@playwright/test";

const proxyHttpsPort = process.env.PROXY_HTTPS_PORT || "8443";
const proxyBaseUrl =
  process.env.PLAYWRIGHT_BASE_URL || `https://localhost:${proxyHttpsPort}`;
const ignoreHttpsErrors =
  (process.env.PLAYWRIGHT_IGNORE_HTTPS_ERRORS || "true") === "true";

export default defineConfig({
  testDir: "./e2e",
  testMatch: /09-compose-smoke\.spec\.ts/,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  outputDir: "e2e-results/proxy-smoke",
  use: {
    baseURL: proxyBaseUrl,
    ignoreHTTPSErrors: ignoreHttpsErrors,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure"
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] }
    }
  ]
});
