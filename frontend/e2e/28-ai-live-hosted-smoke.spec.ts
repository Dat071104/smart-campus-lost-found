import { test, expect } from "@playwright/test";

/**
 * Stage F-prep: opt-in live hosted smoke scaffold only.
 *
 * - Skips unless PW_LIVE_AI=1
 * - Does not run in the default Playwright suite path operators use daily
 * - Does NOT call hosted providers or load real keys from this file
 * - Must not be treated as Stage F proof until an operator runs it against a
 *   backend already configured with real DEEPSEEK_API_KEY / ZAI_API_KEY /
 *   GEMINI_API_KEY and expands the assertions intentionally
 *
 * Operator later:
 *   $env:PW_LIVE_AI="1"
 *   npm run e2e -- e2e/28-ai-live-hosted-smoke.spec.ts
 */
const liveAiEnabled = process.env.PW_LIVE_AI === "1";

test.describe("Stage F-prep: opt-in live hosted smoke scaffold", () => {
  test.skip(
    !liveAiEnabled,
    "Opt-in only. Set PW_LIVE_AI=1 after loading real keys into the backend runtime. This scaffold is not hosted proof.",
  );

  test("LIVE scaffold gate is explicit and does not claim hosted proof", async () => {
    // Scaffold-only: proves the opt-in harness is reachable when enabled.
    // Replace / extend with real text + vision live cases only after keys are
    // loaded into the backend process and the operator intentionally expands
    // this file. Never embed secrets here.
    test.info().annotations.push({
      type: "note",
      description:
        "Scaffold only — mocked unit coverage exists; live hosted proof is still pending.",
    });
    expect(liveAiEnabled).toBe(true);
    expect(process.env.PW_LIVE_AI).toBe("1");
  });
});
