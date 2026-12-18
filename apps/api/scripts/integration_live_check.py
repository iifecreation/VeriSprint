# Usage (from apps/api): PYTHONPATH=$PWD python scripts/integration_live_check.py [--env-file PATH] [--json out.json]
"""Read-only live check of the external integrations (Phase 8, ADR-0013).

Only GET requests are made. Nothing is sent, published, created or changed:
  * GitHub App: authenticates with the production JWT code, then reads the app, its installations (count only),
    its granted permissions and the status of recent webhook deliveries. It mints no installation token, so reading a
    customer repository is NOT covered.
  * Resend: reads the domain list to see whether the key works and the sender domain is verified. It sends no email,
    so delivery is NOT covered.
  * Stripe: on hold. Reports whether a key is configured and never contacts Stripe.

Every result is `pass`, `fail` or `not_tested` with the reason; "not configured" is never a pass. The output carries
no secrets, account names or addresses. --env-file loads only the variables named in NEEDED, into this process.
Exit code 1 when a check fails.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parseaddr
from pathlib import Path
from typing import Any

import httpx

NEEDED = ("GITHUB_APP_ID", "GITHUB_APP_PRIVATE_KEY", "GITHUB_APP_SLUG", "GITHUB_WEBHOOK_SECRET", "RESEND_API_KEY",
          "EMAIL_FROM", "STRIPE_SECRET_KEY")
# What the code calls: commit and tree reads, pull request files, labels and reviewer requests.
REQUIRED_PERMISSIONS = {"metadata": "read", "contents": "read", "pull_requests": "write"}
# Repository events routers/github_app.py handles (installation events are always delivered to an app).
REQUIRED_EVENTS = ("push", "pull_request", "pull_request_review", "deployment_status")
_RANK = {"read": 1, "write": 2, "admin": 3}
Get = Callable[..., httpx.Response]


def result(status: str, detail: str, **extra: Any) -> dict[str, Any]:
    return {"status": status, "detail": detail, **extra}


def load_env(path: Path) -> None:
    from dotenv import dotenv_values
    values = dotenv_values(path)
    for name in NEEDED:
        if values.get(name) and not os.environ.get(name):
            os.environ[name] = str(values[name])


def missing_permissions(granted: dict[str, str]) -> list[str]:
    return [f"{name}:{level}" for name, level in REQUIRED_PERMISSIONS.items()
            if _RANK.get(granted.get(name, ""), 0) < _RANK[level]]


def check_github(settings: Any, make_jwt: Callable[[], str], get: Get = httpx.get) -> dict[str, dict]:
    if not (settings.github_app_id and settings.github_app_private_key):
        return {"github_app": result("not_tested", "GITHUB_APP_ID / GITHUB_APP_PRIVATE_KEY are not configured")}
    headers = {"Authorization": f"Bearer {make_jwt()}", "Accept": "application/vnd.github+json"}

    def api(path: str) -> httpx.Response:
        return get(f"https://api.github.com{path}", headers=headers, timeout=20)
    r = api("/app")
    if r.status_code != 200:
        return {"github_app": result("fail", f"GET /app answered {r.status_code}: the app id and key do not work")}
    app = r.json()
    out = {"github_app": result("pass", "the app id and private key authenticate")}
    slug = getattr(settings, "github_app_slug", "")
    if slug:
        same = app.get("slug") == slug
        out["github_slug"] = result("pass" if same else "fail", "configured slug matches the app" if same else
                                    "GITHUB_APP_SLUG is not this app's slug: install links go to the wrong place")
    missing = missing_permissions(app.get("permissions") or {})
    out["github_permissions"] = result("fail" if missing else "pass",
                                       f"missing {', '.join(missing)}" if missing else "covers what the code calls")
    unheard = [e for e in REQUIRED_EVENTS if e not in (app.get("events") or [])]
    out["github_events"] = result("fail" if unheard else "pass", f"not subscribed to {', '.join(unheard)}: the code "
                                  "that handles them never runs" if unheard else "every handled event is subscribed")
    r = api("/app/installations?per_page=100")
    out["github_installations"] = (result("pass", f"{len(r.json())} installation(s) on the first page")
                                   if r.status_code == 200 else result("fail", f"answered {r.status_code}"))
    r = api("/app/hook/deliveries?per_page=50")
    if r.status_code != 200:
        out["github_webhooks"] = result("not_tested", f"deliveries answered {r.status_code}")
    elif not r.json():
        out["github_webhooks"] = result("not_tested", "GitHub lists no recent deliveries, so receipt is unproven")
    else:
        codes = Counter(str(d.get("status_code")) for d in r.json())
        bad = sum(n for c, n in codes.items() if not c.startswith("2"))
        out["github_webhooks"] = result("fail" if bad else "pass", f"{bad} of {sum(codes.values())} recent deliveries "
                                        "were not accepted", by_status=dict(codes))
    out["github_repository_read"] = result("not_tested", "needs an installation token; this check mints none")
    return out


def check_resend(settings: Any, get: Get = httpx.get) -> dict[str, dict]:
    delivery = result("not_tested", "no email was sent; delivery needs an approved recipient")
    if not settings.resend_api_key:
        return {"resend_key": result("not_tested", "RESEND_API_KEY is not configured"), "resend_delivery": delivery}
    r = get("https://api.resend.com/domains", headers={"Authorization": f"Bearer {settings.resend_api_key}"}, timeout=20)
    if r.status_code != 200:
        name = ""
        try:
            name = str(r.json().get("name") or "")
        except ValueError:
            pass
        if name == "restricted_api_key":      # Resend recognised the key and refused the read: it may only send
            return {"resend_key": result("pass", "the key is recognised and limited to sending"),
                    "resend_domain": result("not_tested", "a send-only key cannot read domain status"),
                    "resend_delivery": delivery}
        return {"resend_key": result("fail", f"GET /domains answered {r.status_code} {name}".strip()),
                "resend_delivery": delivery}
    from app.integrations.email_client import DEFAULT_FROM
    sender = parseaddr(settings.email_from or DEFAULT_FROM)[1].rpartition("@")[2].lower()
    status = {str(d.get("name", "")).lower(): d.get("status") for d in r.json().get("data") or []}.get(sender)
    if sender == "resend.dev":
        domain = result("fail", "the sender is Resend's shared test domain: it only delivers to the account owner")
    elif status == "verified":
        domain = result("pass", "the sender domain is verified")
    else:
        domain = result("fail", f"the sender domain is {status or 'not registered'} in this Resend account")
    return {"resend_key": result("pass", "the key authenticates"), "resend_domain": domain, "resend_delivery": delivery}


def check_stripe(settings: Any) -> dict[str, dict]:
    if settings.stripe_secret_key:
        return {"stripe_on_hold": result("fail", "STRIPE_SECRET_KEY is set although Stripe is on hold; not contacted")}
    return {"stripe_on_hold": result("pass", "no Stripe key is configured; Stripe was not contacted")}


def guarded(name: str, check: Callable[[], dict[str, dict]]) -> dict[str, dict]:
    try:
        return check()
    except Exception as exc:  # noqa: BLE001 — a message may quote the key or request, so only the type is reported
        return {name: result("fail", f"{type(exc).__name__} while checking")}


def main() -> int:
    ap = argparse.ArgumentParser(description="Read-only live check of GitHub App, Resend and the Stripe hold")
    ap.add_argument("--env-file", type=Path)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    if args.env_file:
        load_env(args.env_file)
    from app.config import get_settings
    from app.integrations.github_client import _app_jwt
    s = get_settings()
    checks = {**guarded("github_app", lambda: check_github(s, _app_jwt)),
              **guarded("resend_key", lambda: check_resend(s)), **guarded("stripe_on_hold", lambda: check_stripe(s))}
    text = json.dumps({"read_only": True, "checked_at": datetime.now(UTC).isoformat(timespec="seconds"), "checks": checks}, indent=1)
    print(text)
    if args.json:
        args.json.write_text(text + "\n")
    return 1 if any(c["status"] == "fail" for c in checks.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
