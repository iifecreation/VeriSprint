"""Engine v3 pipeline: every stage timed, every failure recorded as uncertainty (RC2-9)."""
from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.verification.v3 import ENGINE_VERSION
from app.verification.v3.ai_entailment import DEFAULT_MODEL, CallFn, JudgementCache, default_call, judge_obligation
from app.verification.v3.changes import Workspace, materialise, parse_diff
from app.verification.v3.deps import analyse_dependencies
from app.verification.v3.flags import FlagState, analyse_flags
from app.verification.v3.frameworks import analyse_api_wiring
from app.verification.v3.integrity import inputs_manifest
from app.verification.v3.lang import is_comment_line, stems
from app.verification.v3.linking import Link, expand, link_obligations, prepare_candidates
from app.verification.v3.model import (
    FLAG_NONE,
    FLAG_OFF,
    FLAG_UNRESOLVED,
    PROV_TEST,
    REACH_UNKNOWN,
    AIUsage,
    Citation,
    CriterionResult,
    Finding,
    Obligation,
    StageRecord,
    Symbol,
    Verdict,
    VerificationBundle,
)
from app.verification.v3.placeholders import analyse_placeholders
from app.verification.v3.provenance import check_citations, grade
from app.verification.v3.reachability import (
    CallResolver,
    ReachabilityResult,
    analyse_reachability,
    dispatch_targets,
    keyed_dispatch,
)
from app.verification.v3.relevance import assess_set as relevance_set
from app.verification.v3.relevance import label as relevance_label
from app.verification.v3.requirements import decompose
from app.verification.v3.runtime import admit
from app.verification.v3.session import AnalysisSession, ChangeAnalysis
from app.verification.v3.symbols import CodeIndex, build_index, changed_symbols
from app.verification.v3.tests_analysis import TestReport, analyse_tests, read_tests
from app.verification.v3.untrusted import injection_lines, is_injection
from app.verification.v3.verdict import assess_criterion, decide, requirement_evidence_level

_ERROR_ASSERT = re.compile(r"pytest\.raises|assertRaises|toThrow|rejects\.|expectException|assertStatus\(\s*4\d\d|"
                           r"status(?:_code)?\s*==\s*4\d\d|toBe\(\s*4\d\d|assert_status\s*\(\s*4\d\d|\b4\d\d\b|"
                           r"assertForbidden|assertUnauthorized|assertInvalid|assertSessionHasErrors|Err\(|"
                           r"is_valid\(\)\s*(?:is|==)\s*False|assertFalse|toBeFalsy|t\.Error|\berror\b", re.IGNORECASE)


@dataclass
class EngineOptions:
    use_ai: bool = False
    ai_required: bool = False          # when True, an AI failure makes an otherwise-verified result `blocked`
    ai_call: CallFn | None = None
    ai_budget_usd: float = 0.50        # per verification; a call is made only if its worst case still fits
    ai_model: str = DEFAULT_MODEL      # the model `ai_call` will use: prices the worst case, keys the cache
    ai_cache: JudgementCache | None = None
    ai_cache_scope: str = ""
    ai_usage: AIUsage | None = None    # the caller's meter, so spend is known even if the engine later raises
    fault_injection: dict[str, Exception] = field(default_factory=dict)  # stage -> exception (evaluation only)
    session: AnalysisSession | None = None   # share the requirement-independent analysis within one run


class _Stages:
    def __init__(self, faults: dict[str, Exception]) -> None:
        self.records: list[StageRecord] = []
        self.faults = faults

    def run(self, name: str, fn: Callable[[], Any], default: Any) -> Any:
        t0 = time.perf_counter()
        try:
            if name in self.faults:
                raise self.faults[name]
            out = fn()
            self.records.append(StageRecord(name, True, round((time.perf_counter() - t0) * 1000, 3)))
            return out
        except Exception as exc:  # noqa: BLE001 — any analyser failure must become an abstention
            self.records.append(StageRecord(name, False, round((time.perf_counter() - t0) * 1000, 3),
                                            f"{type(exc).__name__}: {str(exc)[:300]}"))
            return default

    @property
    def failed(self) -> list[str]:
        return [r.name for r in self.records if not r.ok]


def _ingest(bundle: VerificationBundle, ws: Workspace) -> list[Finding]:
    out: list[Finding] = []
    for c in bundle.claims + ws.changes.narrative:
        if is_injection(c):
            out.append(Finding("prompt_injection", "major", "<claim>", None, "Instruction aimed at the reviewer/AI in "
                               "commit/PR text; ignored.", text=c[:200], source="ingest"))
    for fv in ws.files.values():
        lines = fv.text if fv.complete else "\n".join(fv.line(n) for n in sorted(fv.changed_lines))
        for no, ln in injection_lines(lines):
            out.append(Finding("prompt_injection", "major", fv.path, no if fv.complete else None,
                               "Instruction aimed at the reviewer/AI inside repository content; quarantined (removed "
                               "from AI input, never evidence).", text=ln.strip()[:200], source="ingest"))
    return out


def _module_symbols(ws: Workspace, idx: CodeIndex, existing: dict[str, Symbol]) -> dict[str, Symbol]:
    """Pseudo-symbols for changed module-level lines (route tables, registrations, top-level calls)."""
    out: dict[str, Symbol] = {}
    for fv in ws.by_role("source"):
        if not fv.changed_lines or fv.path not in idx.files:
            continue
        loose = [n for n in sorted(fv.changed_lines) if idx.enclosing(fv.path, n) is None
                 and fv.line(n).strip() and not is_comment_line(fv.line(n))]
        if not loose:
            continue
        body = "\n".join(fv.line(n) for n in loose)
        from app.verification.v3.lang import IDENT_RE
        sym = Symbol(name=f"<module {fv.path.rsplit('/', 1)[-1]}>", path=fv.path, start=loose[0], end=loose[-1],
                     kind="module", language=fv.language or "", calls=set(IDENT_RE.findall(body)), body=body)
        out[sym.key] = sym
    return out


def _callee_closure(idx: CodeIndex, changed: dict[str, Symbol], resolver: CallResolver, depth: int = 4,
                    keyed: dict[str, list[Symbol]] | None = None) -> dict[str, set[str]]:
    """key of any production symbol -> changed symbol keys reachable from it through resolved calls (including
    string-keyed dispatch such as authorize('delete-page') -> the gate's registered handler). Calls that resolve
    only ambiguously (a name several definitions share) are not followed: they cannot show which code a test ran."""
    prod = [s for s in idx.all_symbols() if not s.is_test]
    keyed = keyed or {}
    out: dict[str, set[str]] = {}
    for root in prod:
        seen: set[str] = set()
        frontier = [root]
        hits: set[str] = set()
        for _ in range(depth):
            nxt: list[Symbol] = []
            for s in frontier:
                if s.key in seen:
                    continue
                seen.add(s.key)
                if s.key in changed:
                    hits.add(s.key)
                for c in s.calls:
                    nxt.extend(sym for sym, amb in resolver.resolve(c, s.path, s, s.calls) if not amb)
                nxt.extend(dispatch_targets(s, keyed))
            frontier = nxt
        if hits:
            out[root.key] = hits
    return out


_STATUS_HELPERS = {"403": r"assertForbidden|forbidden", "401": r"assertUnauthorized|unauthori[sz]ed",
                   "404": r"assertNotFound|not_?found", "422": r"assertUnprocessable|unprocessable",
                   "204": r"assertNoContent|no_?content"}


def _asserted(lit: str, body: str) -> bool:
    if lit in body:
        return True
    pat = _STATUS_HELPERS.get(lit.strip())
    return bool(pat and re.search(pat, body, re.IGNORECASE))


def _test_relevant(ob: Obligation, body: str, name: str) -> bool:
    toks = stems(name + " " + body)
    distinct = expand(sorted(set(ob.tokens) - {"user", "should", "must", "able", "when", "can"}))
    lit_hit = any(lit.split()[-1] in body for lit in ob.literals if lit)
    rel = bool(toks & distinct) or lit_hit
    if ob.kind == "negative":
        rel = rel and bool(_ERROR_ASSERT.search(body))
    return rel


def _analyse_change(bundle: VerificationBundle, st: _Stages) -> ChangeAnalysis:
    """Every stage that depends only on the diff, the snapshot and the claims, never on the requirement."""
    limitations: list[str] = []
    changes = st.run("parse_diff", lambda: parse_diff(bundle.diff_text), None)
    if changes is None:
        from app.verification.v3.changes import ChangeSet
        changes = ChangeSet()
    ws: Workspace = st.run("materialise", lambda: materialise(changes, bundle.snapshot), None) or \
        Workspace(files={}, changes=changes, snapshot_complete=False)
    limitations.extend(ws.inconsistencies)
    findings: list[Finding] = st.run("ingest", lambda: _ingest(bundle, ws), [])
    idx: CodeIndex = st.run("index", lambda: build_index(ws), CodeIndex())
    changed: dict[str, Symbol] = st.run("changed_symbols", lambda: changed_symbols(ws, idx), {})
    changed.update(st.run("module_changes", lambda: _module_symbols(ws, idx, changed), {}))
    targets = list(changed.values())
    unparsed = [fi.path for fi in idx.files.values() if not fi.parse_ok and ws.files[fi.path].changed_lines]
    for p in unparsed:
        findings.append(Finding("unparseable_source", "major", p, None, f"Changed file does not parse "
                                f"({idx.files[p].parse_error}); its code cannot be analysed.", source="static"))
    source_changed = any(fv.changed_lines for fv in ws.by_role("source"))
    unparsed_changes = bool(unparsed) or (source_changed and not targets)

    reach: ReachabilityResult = st.run("reachability", lambda: analyse_reachability(ws, idx, targets),
                                       ReachabilityResult({}, set(), set(), "heuristic"))
    flag_states, flag_findings = st.run("flags", lambda: analyse_flags(ws, targets), ({}, []))
    findings += flag_findings
    findings += st.run("placeholders", lambda: analyse_placeholders(ws, idx, targets), [])
    dep_findings = st.run("dependencies", lambda: analyse_dependencies(ws, idx, targets), None)
    if dep_findings is None:
        limitations.append("Dependency analysis failed; imports and integrations were not verified.")
        dep_findings = []
    findings += dep_findings
    api_findings, api_limits = st.run("api_wiring", lambda: analyse_api_wiring(ws, targets), ([], []))
    findings += api_findings
    limitations += api_limits
    resolver = CallResolver(ws, idx, [s for s in idx.all_symbols() if not s.is_test])
    closure = st.run("call_closure",
                     lambda: _callee_closure(idx, changed, resolver, keyed=keyed_dispatch(ws, idx)), {})
    return ChangeAnalysis(changes=changes, ws=ws, idx=idx, changed=changed, targets=targets,
                          unparsed_changes=unparsed_changes, reach=reach, flag_states=flag_states, resolver=resolver,
                          closure=closure, findings=findings, limitations=limitations, stages=list(st.records))


def verify(bundle: VerificationBundle, options: EngineOptions | None = None) -> Verdict:
    opts = options or EngineOptions()
    st = _Stages(opts.fault_injection)
    t_start = time.perf_counter()
    # Injected faults must reach every stage, so an evaluation run never shares an analysis.
    session = opts.session if not opts.fault_injection else None
    ca = session.get(bundle) if session is not None else None
    if ca is not None:
        st.records.extend(StageRecord(r.name, r.ok, 0.0, r.error, reused=True) for r in ca.stages)
    else:
        ca = _analyse_change(bundle, st)
        if session is not None:
            session.put(bundle, ca)
    changes, ws, idx, changed, targets = ca.changes, ca.ws, ca.idx, ca.changed, ca.targets
    reach, flag_states, unparsed_changes = ca.reach, ca.flag_states, ca.unparsed_changes
    findings, limitations = ca.own_findings(), list(ca.limitations)
    decomposed = st.run("requirements", lambda: decompose(bundle.title, bundle.description,
                                                          bundle.acceptance_criteria, bundle.category), ([], None, []))
    obligations, unverifiable_reason, critical_reasons = decomposed
    tests: TestReport = st.run(
        "tests", lambda: analyse_tests(
            ws, idx, changed, obligations, bundle.test_runs, ca.closure, ca.resolver,
            read=ca.once("tests", lambda: read_tests(ws, idx, changed, ca.closure, ca.resolver))), TestReport())
    if tests.runs_ambiguous:
        limitations.append(f"{len(tests.runs_ambiguous)} executed test result(s) matched more than one test case "
                           f"(same name in several files, no file given) and were not counted, e.g. "
                           f"{tests.runs_ambiguous[0]}.")
    if tests.runs_flaky:
        limitations.append(f"{len(tests.runs_flaky)} test(s) both passed and failed on this commit (flaky) and are "
                           f"not counted as passing, e.g. {tests.runs_flaky[0]}.")
    runtime_obs, runtime_findings = admit(bundle.runtime)
    findings += runtime_findings
    links: dict[int, Link] = st.run(
        "linking", lambda: link_obligations(
            ws, idx, obligations, targets,
            prepared=ca.once("candidates", lambda: prepare_candidates(ws, idx, targets))), {})

    usage = opts.ai_usage if opts.ai_usage is not None else AIUsage()
    call = opts.ai_call or default_call
    results: list[CriterionResult] = []
    for ob in obligations:
        link = links.get(ob.index) or Link(ob, "none", gaps=["linking unavailable"])
        cr = CriterionResult(obligation=ob, implementation=link.implementation, symbols=[s.name for s in link.symbols],
                             citations=list(link.citations), gaps=list(link.gaps))
        if link.dead_only and link.symbols:
            s0 = link.symbols[0]
            findings.append(Finding("dead_implementation", "blocking", s0.path, s0.start,
                                    f"The code that matches this criterion in `{s0.name}` can never run.",
                                    symbol=s0.name, criterion_indexes=[ob.index], source="static"))
        linked_keys = {s.key for s in link.symbols}
        changed_linked = [s for s in link.symbols if s.key in changed]
        primary = changed_linked[0] if changed_linked else (link.symbols[0] if link.symbols else None)
        if primary is not None:
            r = reach.by_symbol.get(primary.key)
            cr.reachability = r.state if r else REACH_UNKNOWN
            if r and r.state not in ("reachable", "entrypoint"):
                cr.gaps.append(f"Reachability of `{primary.name}`: {r.detail}.")
            elif r:
                cr.citations.append(Citation(path=primary.path, line_start=primary.start, line_end=primary.start,
                                             snippet=ws.files[primary.path].line(primary.start).strip()[:200],
                                             provenance="code", symbol=primary.name,
                                             notes=["reachability: " + " -> ".join(r.path)], role="reachability"))
        states = [flag_states.get(k, FlagState(FLAG_NONE)) for k in linked_keys]
        if any(s.state == FLAG_OFF for s in states):
            cr.flag_state = FLAG_OFF
        elif any(s.state == FLAG_UNRESOLVED for s in states):
            cr.flag_state = FLAG_UNRESOLVED
        elif any(s.state != FLAG_NONE for s in states):
            cr.flag_state = "enabled"
        relevant = []
        for t in tests.assessments:
            if not linked_keys & set(t.exercised):
                continue
            fv = ws.files.get(t.path)
            body = "\n".join(fv.lines[t.line - 1:t.line + 60]) if fv else ""
            if _test_relevant(ob, body, t.name):
                relevant.append(t)
        cr.tests = relevant
        meaningful = [t for t in relevant if t.quality == "meaningful"]
        if any(t.executed in ("failed", "error") for t in meaningful):
            cr.test_evidence = "failing"
        elif any(t.executed == "passed" for t in meaningful):
            cr.test_evidence = "executed_pass"
        elif meaningful:
            cr.test_evidence = "meaningful_unexecuted"
            cr.gaps.extend(f"Executed test `{t.name}` ({t.path}:{t.line}) both passed and failed on this commit "
                           "(flaky); it is not counted as passing." for t in meaningful if t.executed == "flaky")
        elif relevant:
            cr.test_evidence = "ineffective"
            cr.gaps.extend(f"Test `{t.name}` ({t.path}:{t.line}) does not count: {t.reason}" for t in relevant[:3])
        observable = bool(ob.literals) or ob.kind == "negative"
        if (cr.implementation == "partial" and link.gap_kinds and observable
                and link.gap_kinds <= {"literal", "error_path", "terms"} and cr.test_evidence == "executed_pass"):
            # e.g. a Laravel policy returns false and the framework answers 403: the value (and the actor's
            # wording, "editors") is not in the code, but an executed, passing test that drives this code asserts
            # the concrete observable. Never applies when the operation itself is absent from the change.
            proven = []
            for t in meaningful:
                if t.executed != "passed":
                    continue
                fv = ws.files.get(t.path)
                body = "\n".join(fv.lines[t.line - 1:t.line + 60]) if fv else ""
                ok_lit = all(_asserted(lit, body) for lit in ob.literals)
                ok_err = ob.kind != "negative" or bool(_ERROR_ASSERT.search(body))
                if ok_lit and ok_err:
                    proven.append(t)
            if proven:
                cr.implementation = "strong"
                cr.gaps = [g for g in cr.gaps if not g.startswith(("Required value", "Criterion requires a rejection",
                                                                   "Linked code shares too few"))]
                cr.gaps.append(f"Required value/rejection is enforced outside the linked code and established by the "
                               f"executed test `{proven[0].name}`.")
        for t in relevant[:3]:
            fv = ws.files.get(t.path)
            cr.citations.append(Citation(path=t.path, line_start=t.line, line_end=t.line,
                                         snippet=fv.line(t.line).strip()[:200] if fv else t.name, provenance=PROV_TEST, role="test",
                                         symbol=t.name, changed=bool(fv and t.line in fv.changed_lines),
                                         entailment="supports" if t.quality == "meaningful" else "does_not_support",
                                         entailment_by="deterministic", notes=[t.reason]))
        for o in runtime_obs:
            if o.criterion_index in (ob.index, None):
                if o.result == "fail":
                    cr.runtime_evidence = "fail"
                elif o.result == "pass" and o.criterion_index == ob.index and cr.runtime_evidence != "fail":
                    cr.runtime_evidence = "pass"
                elif o.result == "blocked" and cr.runtime_evidence == "none":
                    cr.runtime_evidence = "blocked"
        # Deterministic entailment label on code citations.
        for c in cr.citations:
            if c.provenance != PROV_TEST:
                c.entailment = "supports" if link.implementation == "strong" else "partial"
                c.entailment_by = "deterministic"
        # Bounded AI: only when deterministic linking found something to judge.
        if opts.use_ai and ob.checkable and link.symbols and link.implementation != "none":
            def _judge(ob=ob, link=link, relevant=relevant):  # bind loop vars
                return judge_obligation(ob, link.symbols, relevant, ws, call, usage, budget_usd=opts.ai_budget_usd,
                                        model=opts.ai_model, cache=opts.ai_cache, cache_scope=opts.ai_cache_scope)
            j = st.run(f"ai_entailment[{ob.index}]", _judge, None)
            if j is not None:
                cr.ai_assessment = j.assessment
                for path, line, quote in j.evidence:
                    for c in cr.citations:
                        if c.path == path and c.line_start == line and j.assessment == "supported":
                            c.entailment, c.entailment_by = "supports", "ai"
                if j.assessment != "supported" and j.missing:
                    cr.gaps.append(f"AI entailment ({j.assessment}): {j.missing}")
                if j.assessment == "contradicted":
                    findings.append(Finding("ai_contradiction", "major", primary.path if primary else "<ai>",
                                            primary.start if primary else None,
                                            f"AI entailment judged the code incompatible with: {ob.text} — {j.missing}",
                                            source="ai", criterion_indexes=[ob.index]))
        results.append(cr)

    # Independent citation validation.
    all_cites = [c for cr in results for c in cr.citations]
    invalid = st.run("provenance", lambda: check_citations(all_cites, ws), None)
    if invalid is None:
        for c in all_cites:
            c.valid = False

    # Relevance: a second, line-level reading of what was cited (relevance.py), separate from validity and linking.
    dead = {p: set(fi.unreachable_lines) for p, fi in idx.files.items()}

    def _relevance() -> None:
        for cr in results:
            link = links.get(cr.obligation.index)
            linked_syms = list(link.symbols) if link else []
            for c in cr.citations:
                relevance_label(cr.obligation, c, ws, linked_syms, dead)
            cr.evidence_relevance = relevance_set(cr.obligation, cr.citations, ws,
                                                  executed=cr.test_evidence == "executed_pass")
    st.run("relevance", _relevance, None)   # a failure is recorded and blocks approval (V0)

    for cr in results:
        names = set(cr.symbols)
        linked = [f for f in findings if f.symbol in names or any(f.path == c.path and f.line == c.line_start
                                                                   for c in cr.citations if c.provenance == "code")]
        linked += [f for f in findings if cr.obligation.index in f.criterion_indexes and f not in linked]
        assess_criterion(cr, linked)

    ai_stage_failures = [n for n in st.failed if n.startswith("ai_entailment")]
    # Every deterministic stage is load-bearing: a failed dependency analysis could hide a missing module or an
    # undefined call, so it blocks approval like any other stage (found by fault injection, benchmark_v3).
    hard_failures = [n for n in st.failed if not n.startswith("ai_entailment")]
    if opts.use_ai and ai_stage_failures:
        limitations.append(f"AI entailment failed for {len(ai_stage_failures)} criterion(s); those rely on "
                           "deterministic evidence only.")
    if usage.skipped_budget:
        limitations.append(f"The AI budget could not cover {usage.skipped_budget} criterion(s); those rely on "
                           "deterministic evidence only.")
    if not opts.use_ai:
        limitations.append("AI entailment was not used; code-to-criterion entailment is deterministic only.")
    if not runtime_obs:
        limitations.append("No authorised runtime browser/API check ran; behaviour at runtime is unobserved.")
    if not bundle.test_runs:
        limitations.append("No CI test results were supplied; tests were read, not executed.")
    if not ws.snapshot_complete:
        limitations.append("Repository snapshot is partial; absent callers/registrations mean unknown, not absent.")
    if bundle.snapshot.manifest is not None:
        limitations += bundle.snapshot.manifest.limitations()     # which files, and why
    if reach.precision == "heuristic":
        limitations.append("Non-Python code was analysed with a heuristic scanner.")

    security_critical = bool(critical_reasons)
    status, confidence, trace, abstention, review = decide(
        criteria=results, findings=findings, unverifiable_reason=unverifiable_reason,
        diff_empty=changes.empty, diff_complete=bundle.diff_complete and not changes.truncated,
        history_nonempty=bundle.history_nonempty, has_claims=bool(bundle.claims),
        failed_stages=hard_failures, security_critical=security_critical, critical_reasons=critical_reasons,
        ai_required=opts.ai_required, ai_errors=usage.errors + [f"{n} failed" for n in ai_stage_failures],
        runtime_blocked=any(o.result == "blocked" for o in runtime_obs), unparsed_changes=unparsed_changes,
        any_runtime_pass=any(o.result == "pass" for o in runtime_obs),
    )
    contradictions = [f"Criterion {cr.obligation.index + 1}: {c}" for cr in results for c in cr.contradictions]
    contradictions += [f"[{f.kind}] {f.path}:{f.line or '?'} {f.detail}" for f in findings
                       if f.severity == "blocking" and not any(f.detail in c for c in contradictions)]
    gaps = [g for cr in results for g in cr.gaps]
    needs_review = status != "verified" or bool(review) or security_critical
    manifest = bundle.snapshot.manifest
    coverage = {
        "snapshot_complete": ws.snapshot_complete,
        # Which files at which revision the verdict was computed from (digest), and what was left out and why.
        "snapshot": manifest.summary() if manifest else {"revision": bundle.snapshot.revision, "manifest": None},
        "diff_complete": bundle.diff_complete,
        "criteria_total": len(results),
        "criteria_satisfied": sum(1 for c in results if c.status == "satisfied"),
        "criteria_contradicted": sum(1 for c in results if c.status == "contradicted"),
        "evidence_grades": {str(c.obligation.index): grade(c) for c in results},
        "citations": len(all_cites),
        "citations_valid": sum(1 for c in all_cites if c.valid),
        "changed_symbols": len(changed),
        "tests_seen": len(tests.assessments),
        "tests_meaningful": sum(1 for t in tests.assessments if t.quality == "meaningful"),
        "total_ms": round((time.perf_counter() - t_start) * 1000, 3),
    }
    return Verdict(
        status=status, confidence=confidence, engine_version=ENGINE_VERSION, rule_trace=trace, criteria=results,
        findings=findings, contradictions=contradictions, gaps=gaps[:40], limitations=limitations,
        abstention_reason=abstention, needs_human_review=needs_review, review_reasons=review,
        security_critical=security_critical, critical_reasons=critical_reasons, ai=usage, stages=st.records,
        coverage=coverage, evidence_level=requirement_evidence_level(results),
        inputs=inputs_manifest(bundle, ENGINE_VERSION),
    )
