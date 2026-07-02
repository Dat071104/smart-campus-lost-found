import { execFileSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

/**
 * Runs once before the whole Playwright suite: resets the dev DB to a clean
 * deterministic state and seeds one fixed synthetic admin user (no API path
 * exists to promote a user to admin, so this mirrors the pytest fixture
 * pattern in backend/app/tests/test_phase12_admin.py directly against the DB).
 */
export default function globalSetup() {
  const backendDir = path.resolve(__dirname, "../../backend");
  const pythonBin = path.join(backendDir, ".venv", "Scripts", "python.exe");
  const scriptPath = path.join(backendDir, "scripts", "e2e_seed.py");

  execFileSync(pythonBin, [scriptPath], {
    cwd: backendDir,
    stdio: "inherit"
  });
}
