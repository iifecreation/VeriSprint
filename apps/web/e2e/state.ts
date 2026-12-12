import { readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

/** Seeded ids and per-run credentials. Lives outside the repository. */
export const STATE_PATH = process.env.E2E_STATE ?? join(tmpdir(), "verisprint-e2e-state.json");
export const API_URL = process.env.E2E_API_URL ?? "http://localhost:58100";

export type Creds = { email: string; password: string };
export type SeedState = {
  users: { owner: Creds; viewer: Creds; reviewer: Creds; developer: Creds; client: Creds; other_owner: Creds; erase_owner: Creds; erase_admin: Creds };
  project_a: string;
  delivery_sha: string;
  agent_token: string;
  repo_a: string;
  stripe_subscription_id: string;
  stripe_customer_id: string;
  project_b: string;
  repo_c: string;
  workspace_c: string;
};

export function loadState(): SeedState {
  return JSON.parse(readFileSync(STATE_PATH, "utf8")) as SeedState;
}
