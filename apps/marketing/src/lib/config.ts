// Separate Next.js/FastAPI origins for the marketing site, authenticated dashboard, and API.
export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:53002").replace(/\/+$/, "");
export const APP_URL = (process.env.NEXT_PUBLIC_APP_URL ?? "http://localhost:53000").replace(/\/+$/, "");
export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:58000").replace(/\/+$/, "");

export const LOGIN_URL = `${APP_URL}/login`;
export const INSTALL_URL = `${API_BASE_URL}/github/install`;
export const CONTACT_EMAIL = "hello@verisprint.dev";
