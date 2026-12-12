import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { STATE_PATH } from "./state";

/** Runs apps/api/scripts/e2e_seed.py with the current environment (DATABASE_URL etc.). */
export function runSeed(action: "seed" | "clean" | "reset-login-limits"): void {
  const python = process.env.E2E_PYTHON ?? "python3";
  const apiDir = resolve(__dirname, "../../api");
  execFileSync(python, ["scripts/e2e_seed.py", action, STATE_PATH], { cwd: apiDir, stdio: "inherit" });
}
