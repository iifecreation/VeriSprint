# Usage (from apps/api): PYTHONPATH=$PWD python scripts/verify_verdict_seals.py [--workspace <uuid>] [--json out.json]
"""Re-check the integrity seal of every stored engine-v3 verdict. Read-only; writes nothing to the database.

Uses DATABASE_URL and, for keyed seals, VERIFICATION_SEAL_KEY from the environment. Exit code 0 when no verdict is
`tampered`, 1 when at least one is (unsealed and unverifiable verdicts are reported but do not fail the check: they
are what verdicts written before sealing, or checked without the key, look like).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from uuid import UUID

from app.db.session import AsyncSessionLocal
from app.verification.seal_audit import audit_stored_seals


async def _run(workspace: UUID | None) -> dict:
    async with AsyncSessionLocal() as db:
        return (await audit_stored_seals(db, workspace)).as_dict()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workspace", type=UUID, default=None)
    ap.add_argument("--json", default=None, help="also write the report to this file")
    args = ap.parse_args()
    report = asyncio.run(_run(args.workspace))
    text = json.dumps(report, indent=1)
    print(text)
    if args.json:
        with open(args.json, "w") as fh:
            fh.write(text)
    return 1 if report["by_result"].get("tampered") else 0


if __name__ == "__main__":
    sys.exit(main())
