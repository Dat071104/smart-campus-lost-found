import { expect, test } from "@playwright/test";

/**
 * Reverse-proxy transport-contract E2E.
 *
 * Asserts what P-C only curl-verified: the HTTPS security
 * headers from infra/reverse-proxy/Caddyfile, the Server
 * header removal, the HTTP→HTTPS redirect, and that the
 * /api/v1/health endpoint is reachable through the proxy.
 *
 * Requires the proxy profile to be running:
 *   docker compose -f infra/docker-compose.yml --profile proxy up -d
 *
 * If the proxy is NOT reachable in the beforeAll probe, the
 * suite FAILS LOUD — it never silently skips or passes.
 *
 * Uses its own APIRequestContext with TLS verification disabled
 * because the proxy uses a Caddy `tls internal` self-signed cert.
 * The built-in `request` fixture does not honour the config's
 * `ignoreHTTPSErrors` option for API-level requests.
 */

const PROXY_HTTP_PORT = process.env.PROXY_HTTP_PORT || "8080";
const PROXY_HTTPS_PORT = process.env.PROXY_HTTPS_PORT || "8443";
const PROXY_HOST = process.env.PROXY_HOST || "localhost";

const HTTP_ORIGIN = `http://${PROXY_HOST}:${PROXY_HTTP_PORT}`;
const HTTPS_ORIGIN = `https://${PROXY_HOST}:${PROXY_HTTPS_PORT}`;

test.describe("Reverse-proxy transport contract", () => {
  test.beforeAll(async ({ playwright }) => {
    // Probe: the HTTPS proxy must be reachable. If not, fail
    // immediately with an actionable message — never skip.
    // Explicit context with ignoreHTTPSErrors for the self-signed cert.
    const probeCtx = await playwright.request.newContext({
      ignoreHTTPSErrors: true,
    });
    try {
      await probeCtx.get(`${HTTPS_ORIGIN}/api/v1/health`);
    } catch {
      throw new Error(
        [
          "Reverse-proxy profile is NOT reachable at",
          `${HTTPS_ORIGIN}/api/v1/health.`,
          "Start it first:",
          "  docker compose -f infra/docker-compose.yml --profile proxy up -d",
        ].join("\n"),
      );
    } finally {
      await probeCtx.dispose();
    }
  });

  test("HTTP → HTTPS redirect returns 308", async ({ playwright }) => {
    const ctx = await playwright.request.newContext({
      ignoreHTTPSErrors: true,
    });
    // Disable redirect-following to observe the 308.
    const resp = await ctx.fetch(`${HTTP_ORIGIN}/api/v1/health`, {
      maxRedirects: 0,
    });
    expect(resp.status()).toBe(308);
    expect(resp.headers()["location"]).toBe(
      `${HTTPS_ORIGIN}/api/v1/health`,
    );
    await ctx.dispose();
  });

  test("HTTPS security headers are present with expected values", async ({
    playwright,
  }) => {
    const ctx = await playwright.request.newContext({
      ignoreHTTPSErrors: true,
    });
    const resp = await ctx.get(`${HTTPS_ORIGIN}/api/v1/health`);
    expect(resp.status()).toBe(200);

    const headers = resp.headers();

    // Caddyfile "header { ... }" block values (exact strings).
    expect(headers["strict-transport-security"]).toBe("max-age=300");
    expect(headers["x-content-type-options"]).toBe("nosniff");
    expect(headers["x-frame-options"]).toBe("DENY");
    expect(headers["referrer-policy"]).toBe(
      "strict-origin-when-cross-origin",
    );

    // Permissions-Policy: camera=(self), microphone=(), geolocation=()
    // Caddy may normalise the value format; assert the key components.
    const permissionsPolicy = headers["permissions-policy"] || "";
    expect(permissionsPolicy).toContain("camera=");
    expect(permissionsPolicy).toContain("microphone=()");
    expect(permissionsPolicy).toContain("geolocation=()");

    // Content-Security-Policy: added by security review (2026-07-06).
    // Must be present; exact value is pinned in the Caddyfile.
    const csp = headers["content-security-policy"] || "";
    expect(csp).toContain("default-src 'self'");
    expect(csp).toContain("script-src");
    expect(csp).toContain("style-src");
    expect(csp).toContain("img-src");
    expect(csp).toContain("connect-src");
    expect(csp).toContain("object-src 'none'");
    expect(csp).toContain("base-uri 'self'");
    expect(csp).toContain("form-action 'self'");
    expect(csp).toContain("frame-ancestors 'none'");

    await ctx.dispose();
  });

  test("Server header is removed by the proxy", async ({ playwright }) => {
    const ctx = await playwright.request.newContext({
      ignoreHTTPSErrors: true,
    });
    const resp = await ctx.get(`${HTTPS_ORIGIN}/api/v1/health`);
    expect(resp.status()).toBe(200);
    // Caddyfile `-Server` strips the Server header entirely.
    expect(resp.headers()["server"]).toBeUndefined();
    await ctx.dispose();
  });

  test("/api/v1/health is reachable through the proxy", async ({
    playwright,
  }) => {
    const ctx = await playwright.request.newContext({
      ignoreHTTPSErrors: true,
    });
    const resp = await ctx.get(`${HTTPS_ORIGIN}/api/v1/health`);
    expect(resp.status()).toBe(200);
    const body = await resp.json();
    expect(body).toMatchObject({ status: "ok" });
    await ctx.dispose();
  });
});
