import { defineConfig } from "@playwright/test";

/**
 * Dedicated config for the reverse-proxy transport-contract E2E spec.
 *
 * Reuses the already-running proxy profile (docker compose
 * --profile proxy up -d). No webServer is started here — if the
 * proxy is not up, the spec fails loudly in its beforeAll hook.
 *
 * NOT included in the default `npx playwright test` run
 * (testDir points to e2e/extended, NOT e2e/).
 */

const proxyHttpsPort = process.env.PROXY_HTTPS_PORT || "8443";
const proxyHttpPort = process.env.PROXY_HTTP_PORT || "8080";
const proxyBaseUrl =
  process.env.PLAYWRIGHT_BASE_URL || `https://localhost:${proxyHttpsPort}`;
const ignoreHttpsErrors =
  (process.env.PLAYWRIGHT_IGNORE_HTTPS_ERRORS || "true") === "true";

export default defineConfig({
  testDir: "./e2e/extended",
  testMatch: /proxy-transport\.spec\.ts/,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  outputDir: "e2e-results/proxy-transport",
  use: {
    baseURL: proxyBaseUrl,
    ignoreHTTPSErrors: ignoreHttpsErrors,
  },
  projects: [
    {
      name: "api-client",
    },
  ],
});
