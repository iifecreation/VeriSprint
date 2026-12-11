import { expect, type APIRequestContext, type Page } from "@playwright/test";
import { API_URL, type Creds } from "./state";

/** Sign in through the real login form and dismiss the cookie banner. */
export async function signIn(page: Page, who: Creds) {
  await page.goto("/login");
  await page.getByPlaceholder("you@company.com").fill(who.email);
  await page.getByPlaceholder("Enter your password").fill(who.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"));
  const reject = page.getByRole("button", { name: "Reject non-essential" });
  if (await reject.isVisible().catch(() => false)) await reject.click();
}

const tokens = new Map<string, string>();

/** An API access token for direct checks, cached per person to spare the login rate limit. */
export async function apiToken(request: APIRequestContext, who: Creds): Promise<string> {
  const cached = tokens.get(who.email);
  if (cached) return cached;
  const res = await request.post(`${API_URL}/auth/login`, { data: { email: who.email, password: who.password } });
  expect(res.status()).toBe(200);
  const token = (await res.json()).access_token as string;
  tokens.set(who.email, token);
  return token;
}

export const bearer = (token: string) => ({ Authorization: `Bearer ${token}` });
