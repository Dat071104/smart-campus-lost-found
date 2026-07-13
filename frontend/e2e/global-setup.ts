import { execFileSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { assertMode0BackendForDeterministicSuite } from "./support/mode0-preflight";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

/**
 * Runs once before the whole Playwright suite:
 * 1) Resets the dev DB and seeds the deterministic E2E superset.
 * 2) Asserts Mode 0 backend capabilities for deterministic runs (not live).
 *
 * Seed must run before the Mode 0 preflight so e2e-admin can log in.
 */
export default async function globalSetup() {
  const backendDir = path.resolve(__dirname, "../../backend");
  const pythonBin = path.join(backendDir, ".venv", "Scripts", "python.exe");
  const scriptPath = path.join(backendDir, "scripts", "e2e_seed.py");

  execFileSync(pythonBin, [scriptPath], {
    cwd: backendDir,
    stdio: "inherit",
  });

  await assertMode0BackendForDeterministicSuite();
}
