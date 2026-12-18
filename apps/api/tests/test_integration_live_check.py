"""The live integration check reports honestly, makes only GET requests and leaks nothing (no network here)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import httpx

_spec = importlib.util.spec_from_file_location(
    "integration_live_check", Path(__file__).resolve().parent.parent / "scripts" / "integration_live_check.py")
assert _spec and _spec.loader
live = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(live)

APP = {"slug": "verisprint", "permissions": {"metadata": "read", "contents": "read", "pull_requests": "write"},
       "events": ["push"]}


def _get(routes: dict):
    def get(url, **_):
        for part, (code, body) in routes.items():
            if part in url:
                return httpx.Response(code, json=body)
        raise AssertionError(f"unexpected request {url}")
    return get


def _settings(**kw):
    return SimpleNamespace(**{"github_app_id": "1", "github_app_private_key": "k", "github_app_slug": "verisprint",
                              "resend_api_key": "re_secret", "email_from": "V <a@example.com>",
                              "stripe_secret_key": "", **kw})


def test_unconfigured_integrations_are_not_tested_never_passed():
    s = _settings(github_app_id="", resend_api_key="")
    assert live.check_github(s, lambda: "jwt", _get({}))["github_app"]["status"] == "not_tested"
    assert live.check_resend(s, _get({}))["resend_key"]["status"] == "not_tested"


def test_github_failures_are_reported():
    routes = {"/app/installations": (200, [{"account": {"login": "customer-name"}}]),
              "/app/hook/deliveries": (200, [{"status_code": 200}, {"status_code": 502}]),
              "/app": (200, {**APP, "slug": "other", "permissions": {"metadata": "read", "contents": "read"}})}
    out = live.check_github(_settings(), lambda: "jwt", _get(routes))
    assert out["github_app"]["status"] == "pass"
    assert {out[k]["status"] for k in ("github_slug", "github_permissions", "github_webhooks", "github_events")} == {"fail"}
    assert "deployment_status" in out["github_events"]["detail"]
    assert "pull_requests:write" in out["github_permissions"]["detail"]
    assert out["github_repository_read"]["status"] == "not_tested"
    assert "customer-name" not in json.dumps(out)
    assert live.check_github(_settings(), lambda: "jwt", _get({"/app": (401, {})}))["github_app"]["status"] == "fail"


def test_resend_never_claims_delivery():
    ok = live.check_resend(_settings(), _get({"/domains": (200, {"data": [{"name": "example.com", "status": "verified"}]})}))
    assert ok["resend_domain"]["status"] == "pass" and ok["resend_delivery"]["status"] == "not_tested"
    none = live.check_resend(_settings(), _get({"/domains": (200, {"data": []})}))
    assert none["resend_domain"]["status"] == "fail"
    send_only = live.check_resend(_settings(), _get({"/domains": (401, {"name": "restricted_api_key"})}))
    assert send_only["resend_key"]["status"] == "pass" and send_only["resend_domain"]["status"] == "not_tested"
    bad = live.check_resend(_settings(), _get({"/domains": (400, {"name": "validation_error"})}))
    assert bad["resend_key"]["status"] == "fail"


def test_stripe_stays_on_hold_and_errors_do_not_leak_secrets():
    assert live.check_stripe(_settings())["stripe_on_hold"]["status"] == "pass"
    assert live.check_stripe(_settings(stripe_secret_key="sk"))["stripe_on_hold"]["status"] == "fail"

    def boom():
        raise RuntimeError("re_secret")
    assert "re_secret" not in json.dumps(live.guarded("resend_key", boom))
