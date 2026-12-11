"""PDF export of an assurance report version (VS-08), rendered on the server
from the stored snapshot: the same content as the UI, JSON, CSV and Markdown
(acceptance A21).

reportlab is pure Python, so the API image needs no system libraries. The
document is built in invariant mode (fixed creation date and document ID),
so one version always produces byte-identical PDFs.

Limitation: the built-in Helvetica covers Latin-1/WinAnsi text. Characters
outside it (for example CJK or emoji in a requirement title) won't render
until a Unicode TTF font is bundled and registered here.
"""
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors  # type: ignore[import-untyped]  # no stubs published
from reportlab.lib.pagesizes import A4  # type: ignore[import-untyped]  # no stubs published
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # type: ignore[import-untyped]  # no stubs published
from reportlab.lib.units import mm  # type: ignore[import-untyped]  # no stubs published
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # type: ignore[import-untyped]  # no stubs published

from app.assurance_report import SEVERITIES

_styles = getSampleStyleSheet()
TITLE = ParagraphStyle("t", parent=_styles["Title"], fontSize=17, leading=21, alignment=0, spaceAfter=4)
H2 = ParagraphStyle("h2", parent=_styles["Heading2"], fontSize=12, leading=15, spaceBefore=10, spaceAfter=4)
H3 = ParagraphStyle("h3", parent=_styles["Heading3"], fontSize=10, leading=13, spaceBefore=6, spaceAfter=2)
BODY = ParagraphStyle("b", parent=_styles["BodyText"], fontSize=9, leading=12)
SMALL = ParagraphStyle("s", parent=BODY, fontSize=8, leading=10, textColor=colors.HexColor("#555555"))
CELL = ParagraphStyle("c", parent=BODY, fontSize=8, leading=10)
BULLET = ParagraphStyle("li", parent=BODY, leftIndent=10, bulletIndent=2)

GRID = TableStyle([
    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")),
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f2f4f5")),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LEFTPADDING", (0, 0), (-1, -1), 4),
    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
])


def _p(text: object, style: ParagraphStyle = BODY) -> Paragraph:
    return Paragraph(escape("" if text is None else str(text)), style)


def _bullets(items: list[str]) -> list:
    return [Paragraph(escape(i), BULLET, bulletText="•") for i in items] or [_p("Nothing outstanding.")]


def _table(header: list[str], rows: list[list[object]], widths: list[float]) -> Table:
    data = [[_p(h, CELL) for h in header]] + [[_p(c, CELL) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(GRID)
    return t


def render_pdf(snapshot: dict, meta: dict) -> bytes:
    es, sc, so = snapshot["executive_summary"], snapshot["scope"], snapshot["sign_off"]
    width = A4[0] - 36 * mm
    story: list = [
        _p(meta["title"], TITLE),
        _p(f"Version {meta['version']} · generated {meta['generated_at']}", SMALL),
        _p(f"Input hash {meta['input_hash']}", SMALL),
    ]
    if snapshot.get("redacted"):
        story.append(_p("Shared summary: file paths and evidence references are left out.", SMALL))

    story += [_p("Executive summary", H2), _p(f"Status: {es['readiness_label']}"), Spacer(1, 2), _p(es["text"])]

    scope_rows = [[label, sc.get(key) or "none"] for label, key in (
        ("Project", "project"), ("Milestone", "milestone"), ("Contractor", "contractor"), ("Repository", "repository"),
        ("Staging URL", "staging_url"), ("Static audit", "static_audit_at"), ("Runtime audit", "runtime_audit_at"))]
    for label, key in (("Contract value", "contract_value_usd"), ("Milestone amount", "milestone_amount_usd")):
        if sc.get(key) is not None:
            scope_rows.append([label, f"${sc[key]:,.2f}"])
    story += [_p("Scope", H2), _table(["Item", "Value"], scope_rows, [0.28 * width, 0.72 * width])]

    r = es["requirements"]
    story += [_p("Coverage", H2), _p(
        f"{r['verified']} verified, {r['partial']} partly implemented, {r.get('contradicted', 0)} contradicted, "
        f"{r['missing']} not found, {r.get('inconclusive', 0)} inconclusive, "
        f"{r['unverifiable']} can't be verified, {r['not_checked']} not checked, of {r['total']} ({es['coverage_pct']}%).")]

    story += [_p("Requirements", H2), _table(
        ["Key", "Requirement", "Priority", "Status", "Confidence"],
        [[q["key"], q["title"], q["priority"], q["status_label"], q["confidence"] or "-"] for q in snapshot["requirements"]],
        [0.1 * width, 0.42 * width, 0.12 * width, 0.22 * width, 0.14 * width],
    )]

    if snapshot.get("audit_dimensions"):
        story += [_p("Audit scorecard", H2), _table(
            ["Area", "Result", "Findings", "Method"],
            [[d["label"], d["status"].replace("_", " "), d["findings"], d["method"].replace("_", " ")]
             for d in snapshot["audit_dimensions"]],
            [0.45 * width, 0.17 * width, 0.13 * width, 0.25 * width],
        )]

    story.append(_p("Findings by severity", H2))
    for sev in SEVERITIES:
        items = snapshot["findings"][sev]
        block: list = [_p(f"{sev.capitalize()} ({len(items)})", H3)]
        for f in items:
            where = f" ({f['file_path']})" if f.get("file_path") else ""
            block.append(Paragraph(f"<b>{escape(f['title'])}</b>{escape(where)}: {escape(f['description'])}", BULLET, bulletText="•"))
        if not items:
            block.append(_p("None", SMALL))
        story.append(KeepTogether(block))

    story.append(_p("Evidence", H2))
    evidence = []
    for q in snapshot["requirements"]:
        if q["status"] == "not_checked":
            continue
        files = f" Files: {', '.join(q['matched_files'])}." if q["matched_files"] else ""
        evidence.append(f"{q['key']}: {q['rationale'] or 'No rationale recorded.'}{files}")
    story += _bullets(evidence)

    story += [_p("Not verified", H2), *_bullets(snapshot["unverified_areas"])]
    story += [_p("Remediation", H2), *_bullets([f"[{x['priority']}] {x['item']}: {x['action']}" for x in snapshot["remediation"]])]

    signed = f", by {so['approved_by']} at {so['approved_at']}" if so.get("approved_by") else ""
    story += [_p("Sign-off", H2), _p(f"Status: {so['status'].replace('_', ' ')}{signed}")]
    if so.get("notes"):
        story.append(_p(f"Notes: {so['notes']}"))
    story += _bullets([f"{h['at']}: {(h['decision'] or '').replace('_', ' ')} by {h['by']}" + (f" ({h['notes']})" if h.get("notes") else "")
                       for h in so["history"]]) if so["history"] else []

    footer = f"{meta['title']} · v{meta['version']} · {meta['input_hash'][:16]}"

    def _page(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(18 * mm, 10 * mm, footer[:110])
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
        title=meta["title"], author="VeriSprint", subject=f"Version {meta['version']}", invariant=1,
    )
    doc.build(story, onFirstPage=_page, onLaterPages=_page)
    return buf.getvalue()
