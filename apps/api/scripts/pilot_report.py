# Usage (from apps/api): PYTHONPATH=$PWD python scripts/pilot_report.py --since 2027-01-11 [--until DATE] [--json out.json]
"""Report on the engine v3 pilot (ADR-0015). Read-only; prints counts and ids, no requirement text or customer code.

Reads the workspaces in VERIFICATION_V3_PILOT_WORKSPACES, or --workspace (repeatable) once the pilot is off.
Exit code: 2 when a stop rule is met, otherwise 0.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID


def _date(text: str) -> datetime:
    d = datetime.fromisoformat(text)
    return d if d.tzinfo else d.replace(tzinfo=UTC)


async def run(args: argparse.Namespace) -> int:
    from app.config import get_settings
    from app.db.session import AsyncSessionLocal
    from app.verification.pilot_report import build_report
    ids = [UUID(w) for w in (args.workspace or sorted(get_settings().pilot_workspace_ids))]
    if not ids:
        print("No pilot workspaces: set VERIFICATION_V3_PILOT_WORKSPACES or pass --workspace.", file=sys.stderr)
        return 1
    async with AsyncSessionLocal() as db:
        report = await build_report(db, ids, args.since, args.until or datetime.now(UTC) + timedelta(seconds=1))
    text = json.dumps(report, indent=1)
    print(text)
    if args.json:
        args.json.write_text(text + "\n")
    return 2 if report["outcome"] == "stop" else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Engine v3 pilot report (read-only)")
    ap.add_argument("--since", type=_date, required=True)
    ap.add_argument("--until", type=_date)
    ap.add_argument("--workspace", action="append")
    ap.add_argument("--json", type=Path)
    sys.exit(asyncio.run(run(ap.parse_args())))
