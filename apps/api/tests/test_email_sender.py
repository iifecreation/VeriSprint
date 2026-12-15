"""Outgoing email uses EMAIL_FROM (a Resend-verified domain), never a hardcoded unverified one."""
from app.integrations import email_client


class _Resp:
    def raise_for_status(self): pass


def test_from_address_comes_from_settings(monkeypatch):
    sent = {}
    monkeypatch.setattr(email_client.httpx, "post", lambda url, **kw: sent.update(kw) or _Resp())
    monkeypatch.setattr(email_client.settings, "resend_api_key", "re_test")
    monkeypatch.setattr(email_client.settings, "email_from", "VeriSprint <noreply@verified.example>")
    email_client.send_email("a@b.c", "s", "t")
    assert sent["json"]["from"] == "VeriSprint <noreply@verified.example>"
    email_client.send_email("a@b.c", "s", "t", from_address="X <x@y.z>")
    assert sent["json"]["from"] == "X <x@y.z>"
    monkeypatch.setattr(email_client.settings, "email_from", "")
    email_client.send_email("a@b.c", "s", "t")
    assert sent["json"]["from"] == email_client.DEFAULT_FROM
