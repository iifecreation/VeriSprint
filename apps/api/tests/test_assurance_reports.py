"""Versioned delivery assurance reports (VS-08): immutable snapshots with an
input hash, every section present, no database IDs, exports that match the
stored snapshot (A21), scoped expiring revocable shares, and the legacy
narrative reports hidden behind a flag."""
import csv
import io
import json
import re
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.auth.security import create_access_token
from app.db.models import (
    AssuranceFinding, AssuranceProject, ProjectRequirement, RequirementVerification, User, UserRole,
)
from app.main import app

from conftest import unique_int

def _pdf_text(data: bytes) -> str:
    """Text drawn in a reportlab PDF: page streams are ASCII85 + Flate encoded."""
    import base64
    import zlib
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        raw = m.group(1).strip()
        try:
            raw = zlib.decompress(base64.a85decode(raw.removesuffix(b"~>"), adobe=False))
        except Exception:  # noqa: S112 - fonts and images aren't text streams
            continue
        out += [t.decode("latin-1") for t in re.findall(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", raw)]
    return " ".join(out).replace("\\(", "(").replace("\\)", ")")


UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def _bearer(u: User) -> dict[str, str]:
    return {"Authorization": "Bearer " + create_access_token(
        user_id=u.id, workspace_id=u.workspace_id, role=u.role.value, token_version=u.token_version)}


def _user(ws, role) -> User:
    n = unique_int()
    return User(github_id=n, github_login=f"rep-{n}", email=f"rep-{n}@example.com", role=role, workspace_id=ws.id)


@pytest.fixture
async def seeded(db, workspace, other_workspace, repo):
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Checkout M2", milestone_name="M2",
                               contractor_name="Acme Agency", milestone_amount_usd=1500.0,
                               last_audited_at=datetime(2026, 12, 1, tzinfo=UTC))
    db.add(project)
    await db.flush()
    r1 = ProjectRequirement(project_id=project.id, key="REQ-1", title="Card payments")
    r2 = ProjectRequirement(project_id=project.id, key="REQ-2", title="Refunds")
    r3 = ProjectRequirement(project_id=project.id, key="REQ-3", title="Receipts")
    db.add_all([r1, r2, r3])
    await db.flush()
    db.add_all([
        RequirementVerification(requirement_id=r1.id, status="verified", confidence_band="high", score=90,
                                rationale="Charge flow implemented and tested.", matched_files=["app/pay/charge.py"]),
        RequirementVerification(requirement_id=r2.id, status="missing", confidence_band="medium", score=10,
                                rationale="No refund handler.", gaps=["Add a refund endpoint and tests."]),
        AssuranceFinding(project_id=project.id, repo_id=repo.id, severity="high", category="security_secret",
                         title="Hard-coded API key", description="A key is committed.", file_path="app/pay/keys.py",
                         evidence_ref="abc123:12", recommendation="Move the key to the secret store and rotate it."),
    ])
    users = {
        "reviewer": _user(workspace, UserRole.REVIEWER), "developer": _user(workspace, UserRole.DEVELOPER),
        "viewer": _user(workspace, UserRole.VIEWER), "outsider": _user(other_workspace, UserRole.WORKSPACE_ADMIN),
    }
    db.add_all(users.values())
    await db.commit()
    yield project, users
    await db.execute(text("DELETE FROM requirement_verifications WHERE requirement_id IN (SELECT id FROM project_requirements "
                          "WHERE project_id = :p)"), {"p": project.id})
    await db.commit()


async def test_versions_snapshot_sections_hash_and_no_ids(db, seeded, repo):
    project, u = seeded
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        assert (await c.post(f"/assurance/projects/{project.id}/reports", headers=_bearer(u["viewer"]))).status_code == 403
        assert (await c.post(f"/assurance/projects/{project.id}/reports", headers=_bearer(u["outsider"]))).status_code in (403, 404)

        dec = await c.post(f"/assurance/projects/{project.id}/milestone-decision", headers=_bearer(u["reviewer"]),
                           json={"decision": "changes_requested", "notes": "Refunds missing."})
        assert dec.status_code == 200
        v1 = (await c.post(f"/assurance/projects/{project.id}/reports", headers=_bearer(u["developer"]))).json()
        v2 = (await c.post(f"/assurance/projects/{project.id}/reports", headers=_bearer(u["developer"]))).json()
        assert (v1["version"], v2["version"]) == (1, 2)
        assert v1["input_hash"] == v2["input_hash"] and len(v1["input_hash"]) == 64  # same state, same hash

        db.add(AssuranceFinding(project_id=project.id, repo_id=repo.id, severity="critical", category="placeholder_mock",
                                title="Mocked payment gateway", description="Returns success without calling the provider.",
                                recommendation="Call the real gateway."))
        await db.commit()
        v3 = (await c.post(f"/assurance/projects/{project.id}/reports", headers=_bearer(u["developer"]))).json()
        assert v3["version"] == 3 and v3["input_hash"] != v2["input_hash"]
        assert v3["findings"]["critical"] == 1

        listed = (await c.get(f"/assurance/projects/{project.id}/reports", headers=_bearer(u["viewer"]))).json()
        assert [r["version"] for r in listed] == [3, 2, 1]

        full = (await c.get(f"/reports/{v3['id']}", headers=_bearer(u["viewer"]))).json()
    snap = full["snapshot_json"]
    assert set(snap) >= {"executive_summary", "scope", "requirements", "audit_dimensions", "findings",
                         "unverified_areas", "remediation", "sign_off"}
    assert not UUID_RE.search(json.dumps(snap)), "the snapshot must not carry database IDs"
    assert [(r["key"], r["status"]) for r in snap["requirements"]] == [
        ("REQ-1", "verified"), ("REQ-2", "missing"), ("REQ-3", "not_checked")]
    assert snap["executive_summary"]["requirements"]["not_checked"] == 1
    assert snap["findings"]["high"][0]["file_path"] == "app/pay/keys.py"
    assert any("REQ-3" in a for a in snap["unverified_areas"])
    assert any("No runtime check" in a for a in snap["unverified_areas"])
    actions = [x["action"] for x in snap["remediation"]]
    assert "Call the real gateway." in actions and "Add a refund endpoint and tests." in actions
    assert snap["sign_off"]["status"] == "changes_requested"
    assert [h["decision"] for h in snap["sign_off"]["history"]] == ["changes_requested"]
    assert snap["scope"]["milestone_amount_usd"] == 1500.0


async def test_exports_render_the_stored_snapshot(seeded):
    project, u = seeded
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        v = (await c.post(f"/assurance/projects/{project.id}/reports", headers=_bearer(u["developer"]))).json()
        stored = (await c.get(f"/reports/{v['id']}", headers=_bearer(u["viewer"]))).json()["snapshot_json"]

        j = await c.get(f"/reports/{v['id']}/export?format=json", headers=_bearer(u["viewer"]))
        assert j.status_code == 200 and 'filename="checkout-m2-delivery-assurance-report-v1.json"' in j.headers["content-disposition"]
        doc = j.json()
        meta = doc.pop("report")
        assert datetime.fromisoformat(meta.pop("generated_at")).tzinfo is not None
        assert meta == {"title": "Checkout M2: Delivery Assurance Report", "version": 1,
                        "input_hash": v["input_hash"], "schema_version": 2}   # 2: verdict contract 1.0.0 coverage
        assert doc == stored  # A21: the export is exactly what the UI shows

        rows = list(csv.reader(io.StringIO((await c.get(f"/reports/{v['id']}/export?format=csv", headers=_bearer(u["viewer"]))).text)))
        assert rows[0][0] == "section" and ["requirement", "REQ-2"] == rows[2][:2] and rows[-1][:2] == ["finding", "high"]

        md = (await c.get(f"/reports/{v['id']}/export?format=md", headers=_bearer(u["viewer"]))).text
        for heading in ("## Executive summary", "## Scope", "## Coverage", "## Requirements", "## Findings by severity",
                        "## Evidence", "## Not verified", "## Remediation", "## Sign-off"):
            assert heading in md
        assert "$1,500.00" in md

        pdf = await c.get(f"/reports/{v['id']}/export?format=pdf", headers=_bearer(u["viewer"]))
        assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF-") and 'v1.pdf"' in pdf.headers["content-disposition"]
        again = await c.get(f"/reports/{v['id']}/export?format=pdf", headers=_bearer(u["viewer"]))
        assert again.content == pdf.content  # one version, one PDF
        text = _pdf_text(pdf.content)
        for needle in ("Executive summary", "Card payments", "Hard-coded API key", "app/pay/keys.py", "Sign-off", v["input_hash"]):
            assert needle in text, needle
        assert (await c.get(f"/reports/{v['id']}/export?format=docx", headers=_bearer(u["viewer"]))).status_code == 422
        assert (await c.get(f"/reports/{v['id']}/export", headers=_bearer(u["outsider"]))).status_code in (403, 404)


async def test_shares_are_scoped_expiring_and_revocable(seeded):
    project, u = seeded
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        v = (await c.post(f"/assurance/projects/{project.id}/reports", headers=_bearer(u["developer"]))).json()
        url = f"/reports/{v['id']}/shares"
        assert (await c.post(url, json={"expires_in_days": 7}, headers=_bearer(u["developer"]))).status_code == 403
        assert (await c.post(url, json={"expires_in_days": 7}, headers=_bearer(u["outsider"]))).status_code in (403, 404)
        for bad in (0, 91):
            assert (await c.post(url, json={"expires_in_days": bad}, headers=_bearer(u["reviewer"]))).status_code == 422

        summary = (await c.post(url, json={"expires_in_days": 7}, headers=_bearer(u["reviewer"]))).json()
        full = (await c.post(url, json={"expires_in_days": 7, "scope": "full"}, headers=_bearer(u["reviewer"]))).json()
        assert summary["scope"] == "summary" and summary["expires_at"]

        s_text = (await c.get(f"/portal/{summary['portal_path'].rsplit('/', 1)[1]}")).json()
        f_text = (await c.get(f"/portal/{full['portal_path'].rsplit('/', 1)[1]}")).json()
        assert s_text["version"] == 1 and s_text["input_hash"] == v["input_hash"]
        assert "app/pay/keys.py" not in s_text["summary_text"] and "Hard-coded API key" in s_text["summary_text"]
        assert "app/pay/keys.py" in f_text["summary_text"]
        assert s_text["pdf_available"] is True
        s_pdf = await c.get(f"/portal/{summary['portal_path'].rsplit('/', 1)[1]}/pdf")
        assert s_pdf.status_code == 200 and s_pdf.content.startswith(b"%PDF-")
        assert "app/pay/keys.py" not in _pdf_text(s_pdf.content) and "Hard-coded API key" in _pdf_text(s_pdf.content)
        assert "app/pay/keys.py" in _pdf_text((await c.get(f"/portal/{full['portal_path'].rsplit('/', 1)[1]}/pdf")).content)

        listed = (await c.get(url, headers=_bearer(u["viewer"]))).json()
        assert {s["id"] for s in listed} == {summary["id"], full["id"]}

        revoked = await c.delete(f"{url}/{summary['id']}", headers=_bearer(u["reviewer"]))
        assert revoked.status_code == 200 and revoked.json()["revoked"] and revoked.json()["revoked_at"]
        assert (await c.get(f"/portal/{summary['portal_path'].rsplit('/', 1)[1]}")).status_code == 404
        assert (await c.get(f"/portal/{summary['portal_path'].rsplit('/', 1)[1]}/pdf")).status_code == 404
        assert (await c.get(f"/portal/{full['portal_path'].rsplit('/', 1)[1]}")).status_code == 200


async def test_legacy_narrative_reports_are_hidden_until_enabled(seeded, workspace, enable_flag):
    _, u = seeded
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        assert (await c.get("/reports/custom/sections", headers=_bearer(u["developer"]))).status_code == 403
        await enable_flag("legacy_reports", workspace.id)
        assert (await c.get("/reports/custom/sections", headers=_bearer(u["developer"]))).status_code == 200
