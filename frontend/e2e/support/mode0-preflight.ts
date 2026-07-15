/**
 * Deterministic Playwright Mode 0 backend guard.
 *
 * The suite asserts fail-closed AI UI (assistant shell / suggest affordances
 * absent when capabilities are off). Reusing a compose backend with
 * USE_LOCAL_AI=true makes those assertions fail for environment reasons.
 *
 * - Default deterministic runs require AI capabilities OFF.
 * - Opt-in live runs (PW_LIVE_AI=1) skip this guard.
 * - Operator override: PW_SKIP_MODE0_PREFLIGHT=1 (not for CI).
 */

export const MODE0_API_BASE =
  process.env.PW_API_BASE_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

/** Matches backend/scripts/e2e_seed.py E2E admin (seeded in global-setup). */
const E2E_ADMIN_EMAIL = "e2e-admin@example.edu";
const E2E_ADMIN_PASSWORD = "Password123!";

export type CapabilitiesSnapshot = {
  text_ai_suggest: boolean;
  vision_suggest: boolean;
};

async function loginAsE2eAdmin(baseUrl: string = MODE0_API_BASE): Promise<string> {
  const loginRes = await fetch(`${baseUrl}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: E2E_ADMIN_EMAIL,
      password: E2E_ADMIN_PASSWORD,
    }),
  });
  if (!loginRes.ok) {
    const body = await loginRes.text();
    throw new Error(
      `Mode 0 preflight: login as ${E2E_ADMIN_EMAIL} failed ` +
        `(HTTP ${loginRes.status}). Is the backend up on ${baseUrl}? Body: ${body.slice(0, 200)}`,
    );
  }
  const loginJson = (await loginRes.json()) as { access_token?: string };
  if (!loginJson.access_token) {
    throw new Error("Mode 0 preflight: login response missing access_token");
  }
  return loginJson.access_token;
}

export async function fetchCapabilitiesAsE2eAdmin(
  baseUrl: string = MODE0_API_BASE,
): Promise<CapabilitiesSnapshot> {
  const token = await loginAsE2eAdmin(baseUrl);

  const capsRes = await fetch(`${baseUrl}/api/v1/capabilities`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!capsRes.ok) {
    const body = await capsRes.text();
    throw new Error(
      `Mode 0 preflight: GET /capabilities failed (HTTP ${capsRes.status}): ${body.slice(0, 200)}`,
    );
  }
  const caps = (await capsRes.json()) as CapabilitiesSnapshot;
  return {
    text_ai_suggest: Boolean(caps.text_ai_suggest),
    vision_suggest: Boolean(caps.vision_suggest),
  };
}

/**
 * Fail closed for the deterministic suite when the reused/started backend
 * reports AI capabilities enabled.
 */
export async function assertMode0BackendForDeterministicSuite(): Promise<void> {
  if (process.env.PW_LIVE_AI === "1") {
    // eslint-disable-next-line no-console
    console.log(
      "[playwright] PW_LIVE_AI=1 — skipping Mode 0 backend preflight (opt-in live suite).",
    );
    return;
  }
  if (process.env.PW_SKIP_MODE0_PREFLIGHT === "1") {
    // eslint-disable-next-line no-console
    console.warn(
      "[playwright] PW_SKIP_MODE0_PREFLIGHT=1 — Mode 0 backend preflight skipped (operator override).",
    );
    return;
  }

  const caps = await fetchCapabilitiesAsE2eAdmin();
  if (caps.text_ai_suggest || caps.vision_suggest) {
    throw new Error(
      [
        "Deterministic Playwright requires a Mode 0 backend (AI capabilities off).",
        `Reused or running server at ${MODE0_API_BASE} reports:`,
        `  text_ai_suggest=${caps.text_ai_suggest} vision_suggest=${caps.vision_suggest}`,
        "",
        "This usually means docker compose backend was started with USE_LOCAL_AI=true",
        "and Playwright reused it (reuseExistingServer).",
        "",
        "Fix (pick one):",
        "  1) Stop the AI-enabled backend so Playwright can start host uvicorn in Mode 0:",
        "       docker compose -p infra -f infra/docker-compose.yml stop backend",
        "     then re-run: npm run e2e   (or npm run e2e:deterministic)",
        "  2) Run host backend yourself with Mode 0 before tests:",
        "       USE_LOCAL_AI=false LOCAL_AI_MODE=disabled  (PowerShell: $env:USE_LOCAL_AI='false')",
        "  3) Opt-in live AI suite only (separate):",
        "       $env:PW_LIVE_AI='1'; npm run e2e -- e2e/28-ai-live-hosted-smoke.spec.ts",
        "",
        "See docs/runbooks/playwright-deterministic-mode0.md",
      ].join("\n"),
    );
  }

  // Capabilities are entitlement-aware: an AI-enabled backend can still return
  // false for an admin with no redeemed code. Probe the endpoint contract too,
  // so that case is not mistaken for a true Mode 0 backend.
  const token = await loginAsE2eAdmin();
  const probeRes = await fetch(`${MODE0_API_BASE}/api/v1/text-ai/suggest`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ description: "Mode zero deterministic probe." }),
  });
  if (!probeRes.ok) {
    throw new Error(`Mode 0 preflight: text suggestion probe failed (HTTP ${probeRes.status}).`);
  }
  const probe = (await probeRes.json()) as { source?: string };
  if (probe.source !== "disabled") {
    throw new Error(
      [
        "Deterministic Playwright requires the AI runtime itself to be disabled.",
        `The reused backend returned text suggestion source=${String(probe.source)}.`,
        "A no-entitlement capability response is not equivalent to Mode 0.",
        "Stop the compose backend so Playwright can start its host Mode 0 backend, then rerun.",
      ].join("\n"),
    );
  }

  // eslint-disable-next-line no-console
  console.log(
    "[playwright] Mode 0 backend preflight OK " +
      `(text_ai_suggest=false vision_suggest=false at ${MODE0_API_BASE}).`,
  );
}
