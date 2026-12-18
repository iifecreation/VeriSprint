# Usage (from apps/api): PYTHONPATH=$PWD python scripts/pilot_preflight.py --plan PLAN.json [--integrations LIVE.json] [--json OUT]
"""Is everything in place to start the engine v3 pilot? (ADR-0015) Read-only: it never starts, enrols or changes anything.

Run it where the pilot would run, with that environment's settings. Each check is:
  pass          established here, now;
  fail          established to be wrong;
  unconfirmed   this script cannot see it and the plan does not record it. Never counted as a pass.

The plan (docs/transformation/pilot/plan.template.json) records what only people can know: each participant's agreement and
the owner's confirmations, each with who, when and where the proof is. The script checks that those entries are
filled in; it cannot check that they are true, and reports them as `pass (recorded by ...)`.
Exit code 0 only when every check passes.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

API = Path(__file__).resolve().parent.parent
MAX_WORKSPACES = 3
CONFIRMATIONS = {
    "owner_approval": "the owner approved starting this pilot",
    "staging_run": "the same build ran the pilot job on staging",
    "backup_restore": "a backup of this database was restored and compared",
    "rollback_rehearsed": "the pilot was switched off on staging and queued jobs were dropped",
    "on_call": "a named person watches the pilot and can switch it off",
    "stop_rules_agreed": "the stop rules were agreed before the start",
}
Check = dict[str, str]


def check(status: str, detail: str) -> Check:
    return {"status": status, "detail": detail}


def ok_if(condition: bool, good: str, bad: str) -> Check:
    return check("pass", good) if condition else check("fail", bad)


def recorded(entry: Any, what: str) -> Check:
    e = entry if isinstance(entry, dict) else {}
    missing = [k for k in ("by", "on", "evidence") if not str(e.get(k) or "").strip()]
    if missing:
        return check("unconfirmed", f"Not recorded in the plan ({', '.join(missing)} missing): {what}.")
    try:
        when = date.fromisoformat(str(e["on"]))
    except ValueError:
        return check("fail", f"'on' must be a date (YYYY-MM-DD): {what}.")
    if when > datetime.now(UTC).date():
        return check("fail", f"Dated in the future: {what}.")
    return check("pass", f"Recorded by {e['by']} on {when}: {what}. Not verified by this script.")


def config_checks(s: Any) -> dict[str, Check]:
    from app.config import is_production_like, validate_production_settings, validate_public_urls
    out: dict[str, Check] = {}
    if not is_production_like(s.env):
        out["environment"] = check("fail", f"ENV is '{s.env}'. Run this where the pilot would run, not on a development machine.")
    else:
        try:
            validate_production_settings(s)
            validate_public_urls(s)
            out["environment"] = check("pass", f"ENV is '{s.env}' and its production settings are valid.")
        except ValueError as exc:
            out["environment"] = check("fail", str(exc))
    out["advisory_only"] = ok_if(s.verification_enforcement == "advisory", "Enforcement is advisory.", "Enforcement is not advisory.")
    out["customers_see_primary_engine"] = ok_if(
        s.verification_engine_version.lower() in ("v1", "v2"), f"Customers see {s.verification_engine_version}.",
        "VERIFICATION_ENGINE_VERSION is v3: customers would see pilot verdicts.")
    out["not_started"] = ok_if(not s.verification_v3_shadow, "The pilot switch is off.", "The pilot switch is already on.")
    out["seal_key"] = ok_if(len(s.verification_seal_key.encode()) >= 32, "Verdicts are sealed with a key.",
                            "VERIFICATION_SEAL_KEY is missing or shorter than 32 bytes: a forged verdict would not be detected.")
    out["stripe_on_hold"] = ok_if(not s.stripe_secret_key, "No Stripe key is configured.", "A Stripe key is configured; Stripe is on hold.")
    out["runner_off"] = ok_if(s.runtime_runner_driver == "disabled", "The runtime runner is off.",
                              "The runtime runner is on; it has no conformance report and is not part of this pilot.")
    out["alerts"] = ok_if(bool(s.operator_alert_email and s.sentry_dsn), "Operator email and Sentry are configured (delivery not tested).",
                          "OPERATOR_ALERT_EMAIL and SENTRY_DSN must both be set, or a failing pilot goes unnoticed.")
    return out


def participant_checks(plan: dict, enrolled: frozenset[str]) -> dict[str, Check]:
    people = [p for p in plan.get("participants", []) if isinstance(p, dict) and str(p.get("workspace_id") or "").strip()]
    ids: set[str] = set()
    problems = []
    for i, p in enumerate(people, 1):
        try:
            ids.add(str(UUID(str(p.get("workspace_id")))))
        except ValueError:
            problems.append(f"participant {i} has no valid workspace_id")
            continue
        if recorded(p.get("agreement"), "agreement")["status"] != "pass":
            problems.append(f"participant {i} has no recorded agreement")
    size = check("unconfirmed", "The plan names no participants.") if not people else ok_if(
        len(ids) <= MAX_WORKSPACES, f"{len(ids)} workspace(s).", f"{len(ids)} workspaces; the pilot starts with at most {MAX_WORKSPACES}.")
    agreed = check("unconfirmed", "The plan names no participants.") if not people else ok_if(
        not problems, "Every participant has a recorded agreement to the pilot reading their whole repository.", "; ".join(problems) + ".")
    match = check("unconfirmed", "VERIFICATION_V3_PILOT_WORKSPACES is empty; nobody is enrolled.") if not enrolled else ok_if(
        enrolled == ids, "The setting names exactly the agreed workspaces.",
        f"The setting and the plan differ: {len(enrolled - ids)} enrolled without agreement, {len(ids - enrolled)} agreed but not enrolled.")
    return {"participants": size, "agreements": agreed, "enrolment_matches_plan": match}


def integration_checks(path: Path | None) -> Check:
    if path is None:
        return check("unconfirmed", "No report given. Run scripts/integration_live_check.py with this environment's credentials.")
    data = json.loads(path.read_text())
    if not data.get("checked_at"):
        return check("unconfirmed", "The report has no date, so it cannot be tied to the current setup. Run the check again.")
    if datetime.now(UTC) - datetime.fromisoformat(data["checked_at"]) > timedelta(days=7):
        return check("fail", "The integration report is older than 7 days.")
    bad = sorted(n for n, c in data["checks"].items() if c["status"] == "fail")
    untested = sorted(n for n, c in data["checks"].items() if c["status"] == "not_tested" and n != "stripe_on_hold")
    if bad:
        return check("fail", f"Failing: {', '.join(bad)}.")
    return check("unconfirmed", f"Not tested: {', '.join(untested)}.") if untested else check("pass", "All live integration checks pass.")


def build_check() -> Check:
    try:
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "app"], cwd=API, capture_output=True, text=True, check=True).stdout.strip()
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=API, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return check("unconfirmed", "No git checkout here: record the deployed commit in the plan's staging_run evidence.")
    return ok_if(not dirty, f"The code is exactly commit {head}.",
                 f"{len(dirty.splitlines())} uncommitted change(s) under app/: the pilot would run code no commit describes.")


async def database_checks(enrolled: frozenset[str]) -> dict[str, Check]:
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import func, select, text

    from app.db.models import (
        AssuranceProject,
        OutboxEvent,
        ProjectRequirement,
        SystemMetric,
        Workspace,
        WorkspaceStatus,
    )
    from app.db.session import AsyncSessionLocal
    from app.verification.seal_audit import audit_stored_seals
    out: dict[str, Check] = {}
    cfg = Config(str(API / "alembic.ini"))
    cfg.set_main_option("script_location", str(API / "alembic"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        await db.execute(text("SET TRANSACTION READ ONLY"))
        current = await db.scalar(text("SELECT version_num FROM alembic_version"))
        out["schema"] = ok_if(current == head, "The database is at the latest migration.", f"Database is at {current}, the code expects {head}.")
        seals = (await audit_stored_seals(db)).counts
        out["stored_seals"] = ok_if(not seals["tampered"], f"{sum(seals.values())} stored v3 verdict(s), none altered.",
                                    f"{seals['tampered']} stored verdict(s) fail their seal.")
        stuck = await db.scalar(select(func.count()).select_from(OutboxEvent).where(
            OutboxEvent.status == "pending", OutboxEvent.created_at < now - timedelta(minutes=10)))
        out["queue"] = ok_if(not stuck, "No job has waited over 10 minutes.", f"{stuck} job(s) have waited over 10 minutes.")
        beat = await db.scalar(select(func.max(SystemMetric.recorded_at)).where(SystemMetric.metric_name == "queue_depth"))
        out["worker"] = ok_if(beat is not None and now - beat < timedelta(minutes=15), "A worker reported in the last 15 minutes.",
                              "No worker has reported in the last 15 minutes; pilot jobs would not run.")
        if enrolled:
            ids = [UUID(x) for x in enrolled]
            usable = set((await db.execute(
                select(Workspace.id).join(AssuranceProject, AssuranceProject.workspace_id == Workspace.id)
                .join(ProjectRequirement, ProjectRequirement.project_id == AssuranceProject.id)
                .where(Workspace.id.in_(ids), Workspace.status == WorkspaceStatus.ACTIVE, Workspace.github_installation_id > 0,
                       ProjectRequirement.retired_at.is_(None)))).scalars())
            out["workspaces_usable"] = ok_if(usable == set(ids), "Every workspace is active, connected to GitHub and has requirements.",
                                             f"{len(set(ids) - usable)} enrolled workspace(s) do not exist here, are inactive, not connected, or have no requirements.")
        else:
            out["workspaces_usable"] = check("unconfirmed", "Nobody is enrolled.")
        await db.rollback()
    return out


async def collect(settings: Any, plan: dict, integrations: Path | None) -> dict[str, Any]:
    enrolled = settings.pilot_workspace_ids
    checks = {**config_checks(settings), "build": build_check(), **participant_checks(plan, enrolled)}
    try:
        checks |= await database_checks(enrolled)
    except Exception as exc:  # noqa: BLE001 - an unreachable database is a failed check, not a crash
        checks["database"] = check("fail", f"Could not be checked ({type(exc).__name__}).")
    checks["integrations"] = integration_checks(integrations)
    confirmations = plan.get("confirmations") or {}
    checks |= {name: recorded(confirmations.get(name), what) for name, what in CONFIRMATIONS.items()}
    ready = all(c["status"] == "pass" for c in checks.values())
    return {"checked_at": datetime.now(UTC).isoformat(timespec="seconds"), "read_only": True,
            "result": "READY FOR THE OWNER TO START" if ready else "NOT READY",
            "counts": {s: sum(1 for c in checks.values() if c["status"] == s) for s in ("pass", "fail", "unconfirmed")},
            "checks": checks}


def main() -> int:
    ap = argparse.ArgumentParser(description="Engine v3 pilot readiness (read-only)")
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--integrations", type=Path)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    from app.config import get_settings
    out = asyncio.run(collect(get_settings(), json.loads(args.plan.read_text()), args.integrations))
    for name, c in out["checks"].items():
        print(f"{c['status'].upper():12}{name:30}{c['detail']}")
    print(f"\n{out['result']}  {out['counts']}\nNothing was started or changed.")
    if args.json:
        args.json.write_text(json.dumps(out, indent=1) + "\n")
    return 0 if out["result"].startswith("READY") else 1


if __name__ == "__main__":
    sys.exit(main())
