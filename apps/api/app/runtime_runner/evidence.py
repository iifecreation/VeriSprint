"""Turn runner artifacts into evidence for the verification engine (ADR-0009).

Outputs match engine v3's inputs:
  test result  {name, path, outcome: passed|failed|skipped|error, source, artifact, classname}
  observation  {criterion_index, result: pass|fail|blocked, method, target, authorized, artifact, detail}

The API decides pass/fail for HTTP checks itself, from the raw HAR against the
expectation it set when the job was requested. Browser results come from
Playwright's JSON report. `authorized` always comes from the job record (the
workspace's confirmed test target), never from the runner. Every input here is
untrusted guest output: parsers cap sizes and counts and refuse XML DTDs.
"""
from __future__ import annotations

import base64
import binascii
import json
import xml.etree.ElementTree as ET
import xml.parsers.expat as xml_expat
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

MAX_XML_BYTES = 10 * 1024 * 1024
MAX_JSON_BYTES = 25 * 1024 * 1024
MAX_TESTCASES = 20_000
MAX_HAR_ENTRIES = 5_000
MAX_BODY_SCAN = 1_000_000
SOURCE = "verisprint_runner"


class EvidenceError(ValueError):
    """An artifact could not be parsed safely."""


@dataclass(frozen=True)
class StoredArtifact:
    name: str
    kind: str
    sha256: str
    content: bytes


# ---------------------------------------------------------------- JUnit XML
def _refuse_dtd(*_: object) -> None:
    raise EvidenceError("JUnit report declares a DTD or entities; refused.")


def _refuse_external(*_: object) -> int:
    raise EvidenceError("JUnit report declares a DTD or entities; refused.")


def _safe_xml(data: bytes) -> ET.Element:
    """Parse a JUnit report produced by untrusted repository code.

    A byte search for `<!DOCTYPE` alone is not enough: the same declaration encoded as UTF-16 or UTF-32 passes it
    and its entities are expanded. So one expat pass, whatever the encoding, refuses any document type, entity or
    external entity declaration (the approach of defusedxml, without the dependency) and builds the tree itself.
    """
    if len(data) > MAX_XML_BYTES:
        raise EvidenceError("JUnit report is too large.")
    head = data.lower()
    if b"<!doctype" in head or b"<!entity" in head:
        raise EvidenceError("JUnit report declares a DTD or entities; refused.")
    builder = ET.TreeBuilder()
    parser = xml_expat.ParserCreate()
    parser.StartDoctypeDeclHandler = _refuse_dtd
    parser.EntityDeclHandler = _refuse_dtd
    parser.UnparsedEntityDeclHandler = _refuse_dtd
    parser.ExternalEntityRefHandler = _refuse_external
    parser.StartElementHandler = builder.start
    parser.EndElementHandler = builder.end
    parser.CharacterDataHandler = builder.data
    try:
        parser.Parse(data, True)
        return builder.close()
    except (xml_expat.ExpatError, AssertionError) as exc:    # TreeBuilder asserts on an empty document
        raise EvidenceError(f"JUnit report is not valid XML: {exc}") from exc


def parse_junit(data: bytes, *, artifact: str | None = None) -> list[dict[str, Any]]:
    root = _safe_xml(data)
    results: list[dict[str, Any]] = []
    for case in root.iter("testcase"):
        if len(results) >= MAX_TESTCASES:
            raise EvidenceError(f"JUnit report has more than {MAX_TESTCASES} test cases.")
        tags = {child.tag for child in case}
        if "error" in tags:
            outcome = "error"
        elif "failure" in tags:
            outcome = "failed"
        elif "skipped" in tags:
            outcome = "skipped"
        else:
            outcome = "passed"
        name = (case.get("name") or "").strip()
        if not name:
            continue
        results.append({
            "name": name[:300],
            "path": (case.get("file") or "").strip()[:500] or None,
            "classname": (case.get("classname") or "").strip()[:500] or None,
            "outcome": outcome,
            "source": SOURCE,
            "artifact": artifact,
        })
    return results


# ---------------------------------------------------------------- JSON helpers
def _safe_json(data: bytes, what: str) -> Any:
    if len(data) > MAX_JSON_BYTES:
        raise EvidenceError(f"{what} is too large.")
    try:
        return json.loads(data)
    except ValueError as exc:
        raise EvidenceError(f"{what} is not valid JSON.") from exc


def _obs(criterion_index: int | None, result: str, method: str, target: str, authorized: bool,
         artifact: str | None, detail: str, requirement_id: str | None = None) -> dict[str, Any]:
    return {"requirement_id": requirement_id, "criterion_index": criterion_index, "result": result,
            "method": method, "target": target, "authorized": bool(authorized), "artifact": artifact,
            "detail": detail[:500]}


def target_for(job_target_url: str | None, job_id: str, path: str) -> str:
    base = job_target_url.rstrip("/") if job_target_url else f"sandbox://{job_id}"
    return base + path


# ---------------------------------------------------------------- HAR / HTTP
def parse_har(data: bytes) -> list[dict[str, Any]]:
    har = _safe_json(data, "HAR")
    entries = (har.get("log") or {}).get("entries") if isinstance(har, dict) else None
    if not isinstance(entries, list):
        raise EvidenceError("HAR has no log.entries.")
    if len(entries) > MAX_HAR_ENTRIES:
        raise EvidenceError(f"HAR has more than {MAX_HAR_ENTRIES} entries.")
    out = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        req, resp = e.get("request") or {}, e.get("response") or {}
        content = resp.get("content") or {}
        text = content.get("text") or ""
        if content.get("encoding") == "base64" and isinstance(text, str):
            try:
                text = base64.b64decode(text[: MAX_BODY_SCAN * 2], validate=False).decode("utf-8", "replace")
            except (binascii.Error, ValueError):
                text = ""
        status = resp.get("status")
        out.append({"method": str(req.get("method", "")).upper(), "url": str(req.get("url", "")),
                    "status": status if isinstance(status, int) else None,
                    "body": text[:MAX_BODY_SCAN] if isinstance(text, str) else ""})
    return out


def _path_of(url: str) -> str:
    p = urlparse(url)
    return (p.path or "/") + (f"?{p.query}" if p.query else "")


def http_observations(checks: list[dict[str, Any]], entries: list[dict[str, Any]] | None, *, job_id: str,
                      target_url: str | None, authorized: bool, har_sha: str | None) -> list[dict[str, Any]]:
    target_host = (urlparse(target_url).hostname or "").lower() if target_url else None
    out = []
    for check in checks:
        method, path = check["method"].upper(), check["path"]
        label = f"http_probe {method} {path}"
        target = target_for(target_url, job_id, path)
        ci, rid = check.get("criterion_index"), check.get("requirement_id")
        if entries is None:
            out.append(_obs(ci, "blocked", label, target, authorized, None, "No HAR was returned for this job.", requirement_id=rid))
            continue
        match = next((e for e in entries if e["method"] == method and _path_of(e["url"]) == path
                      and (target_host is None or (urlparse(e["url"]).hostname or "").lower() == target_host)), None)
        if match is None or match["status"] is None:
            out.append(_obs(ci, "blocked", label, target, authorized, har_sha,
                            "The request was not made or got no response.", requirement_id=rid))
            continue
        expected = int(check["expect_status"])
        problems = []
        if match["status"] != expected:
            problems.append(f"expected HTTP {expected}, got {match['status']}")
        needle = check.get("expect_body_contains")
        if needle and needle not in match["body"]:
            problems.append("response body did not contain the expected text")
        if problems:
            out.append(_obs(ci, "fail", label, target, authorized, har_sha, "; ".join(problems) + ".", requirement_id=rid))
        else:
            out.append(_obs(ci, "pass", label, target, authorized, har_sha,
                            f"HTTP {match['status']} as expected" + (" with expected text." if needle else "."), requirement_id=rid))
    return out


# ---------------------------------------------------------------- Playwright
def parse_playwright_report(data: bytes) -> dict[str, dict[str, Any]]:
    """Map spec title -> {status, attachments: [{name, path, contentType}], error}."""
    report = _safe_json(data, "Playwright report")
    if not isinstance(report, dict):
        raise EvidenceError("Playwright report has an unexpected shape.")
    specs: dict[str, dict[str, Any]] = {}

    def walk(suites: Any, depth: int = 0) -> None:
        if depth > 20 or not isinstance(suites, list):
            return
        for suite in suites:
            if not isinstance(suite, dict):
                continue
            for spec in suite.get("specs") or []:
                if not isinstance(spec, dict) or len(specs) >= MAX_TESTCASES:
                    continue
                tests = [t for t in spec.get("tests") or [] if isinstance(t, dict)]
                statuses = {t.get("status") for t in tests}
                if "unexpected" in statuses:
                    status = "unexpected"
                elif "flaky" in statuses:
                    status = "flaky"
                elif statuses and statuses <= {"skipped"}:
                    status = "skipped"
                elif statuses and statuses <= {"expected"}:
                    status = "expected"
                else:
                    status = "unknown"
                attachments, error = [], None
                for t in tests:
                    results = [r for r in t.get("results") or [] if isinstance(r, dict)]
                    if results:
                        last = results[-1]
                        attachments += [a for a in last.get("attachments") or [] if isinstance(a, dict)]
                        err = last.get("error")
                        if isinstance(err, dict) and err.get("message"):
                            error = str(err["message"])[:300]
                specs[str(spec.get("title", ""))] = {"status": status, "attachments": attachments, "error": error}
            walk(suite.get("suites"), depth + 1)

    walk(report.get("suites"))
    return specs


def browser_check_title(index: int) -> str:
    """Title the fleet's harness gives the Playwright test for browser check `index`."""
    return f"vs-check-{index}"


def _attachment_sha(att: dict[str, Any], by_name: dict[str, str]) -> str | None:
    path = str(att.get("path") or "")
    if path in by_name:
        return by_name[path]
    tail = path.rsplit("/", 1)[-1]
    return next((sha for name, sha in by_name.items() if name.rsplit("/", 1)[-1] == tail and tail), None)


def browser_observations(checks: list[dict[str, Any]], specs: dict[str, dict[str, Any]] | None, *, job_id: str,
                         target_url: str | None, authorized: bool,
                         artifacts_by_name: dict[str, str]) -> list[dict[str, Any]]:
    out = []
    for i, check in enumerate(checks):
        path, ci, rid = check["path"], check.get("criterion_index"), check.get("requirement_id")
        target = target_for(target_url, job_id, path)
        spec = (specs or {}).get(browser_check_title(i))
        if spec is None:
            out.append(_obs(ci, "blocked", "playwright", target, authorized, None,
                            "No Playwright result was returned for this check.", requirement_id=rid))
            continue
        shots = [a for a in spec["attachments"] if "image" in str(a.get("contentType", ""))
                 or a.get("name") == "screenshot"]
        traces = [a for a in spec["attachments"] if a.get("name") == "trace"]
        artifact = next((s for s in (_attachment_sha(a, artifacts_by_name) for a in shots + traces) if s), None)
        status = spec["status"]
        if status == "expected":
            detail = "Browser check passed." + ("" if artifact else " No screenshot or trace was returned.")
            out.append(_obs(ci, "pass", "playwright", target, authorized, artifact, detail, requirement_id=rid))
        elif status in ("unexpected", "flaky"):
            why = "flaky: failed before passing on retry" if status == "flaky" else (spec["error"] or "check failed")
            out.append(_obs(ci, "fail", "playwright", target, authorized, artifact, f"Browser check failed ({why}).", requirement_id=rid))
        else:
            out.append(_obs(ci, "blocked", "playwright", target, authorized, artifact,
                            f"Browser check did not run ({status}).", requirement_id=rid))
    return out


# ---------------------------------------------------------------- assembly
def build_evidence(*, job_id: str, target_kind: str, spec: dict[str, Any], target_url: str | None,
                   authorized: bool, artifacts: list[StoredArtifact], final_state: str,
                   reason: str | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Return (test_results, observations, problems). Problems are disclosed, never raised."""
    problems: list[str] = []
    test_results: list[dict[str, Any]] = []
    by_name = {a.name: a.sha256 for a in artifacts}
    log_sha = next((a.sha256 for a in artifacts if a.kind == "execution_log"), None)

    for a in artifacts:
        if a.kind == "junit":
            try:
                test_results += parse_junit(a.content, artifact=a.sha256)
            except EvidenceError as exc:
                problems.append(f"{a.name}: {exc}")

    observations: list[dict[str, Any]] = []
    if target_kind == "http":
        har = next((a for a in artifacts if a.kind == "har"), None)
        entries = None
        if har is not None:
            try:
                entries = parse_har(har.content)
            except EvidenceError as exc:
                problems.append(f"{har.name}: {exc}")
        observations = http_observations(spec.get("http_checks") or [], entries, job_id=job_id, target_url=target_url,
                                         authorized=authorized, har_sha=har.sha256 if har and entries is not None else None)
    elif target_kind == "browser":
        rep = next((a for a in artifacts if a.kind == "playwright_report"), None)
        specs = None
        if rep is not None:
            try:
                specs = parse_playwright_report(rep.content)
            except EvidenceError as exc:
                problems.append(f"{rep.name}: {exc}")
        observations = browser_observations(spec.get("browser_checks") or [], specs, job_id=job_id,
                                            target_url=target_url, authorized=authorized, artifacts_by_name=by_name)

    if final_state != "completed":
        # A job that did not finish cannot confirm anything: keep failures it
        # did observe, and turn everything else into an operational block.
        why = f"Job {final_state}" + (f": {reason}" if reason else ".")
        observations = [o if o["result"] == "fail" else
                        {**o, "result": "blocked", "artifact": o["artifact"] or log_sha, "detail": why[:500]}
                        for o in observations]
    return test_results, observations, problems


def counts_as_passing(observation: dict[str, Any]) -> bool:
    """Mirror of engine v3 `runtime.admit`: a pass counts only if authorized and attested by an artifact."""
    return observation.get("result") == "pass" and bool(observation.get("authorized")) and bool(observation.get("artifact"))
