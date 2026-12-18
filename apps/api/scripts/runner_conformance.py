"""Run the runner-fleet conformance check against the configured fleet (ADR-0009) and write a JSON report.

Usage (from apps/api, with RUNTIME_RUNNER_DRIVER=remote and the RUNTIME_RUNNER_* settings of the fleet):
  python scripts/runner_conformance.py --repo OWNER/PROBE-REPO --commit SHA --probe-path conformance_probe.py \
      --out conformance-report.json [--token-env NAME]

The probe repository holds a copy of app/runtime_runner/conformance_probe.py at --probe-path. Exit status 0 only
when the fleet is conformant; 1 otherwise; 2 when no real fleet is configured. Nothing runs on this machine.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

from app.config import get_settings
from app.runtime_runner.conformance import run_conformance
from app.runtime_runner.driver import RunnerNotConfigured, get_driver


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--probe-path", default="conformance_probe.py")
    ap.add_argument("--out", required=True)
    ap.add_argument("--token-env", help="environment variable holding a read-only checkout token, if the probe "
                                        "repository is private (sent to the fleet as REPO_CHECKOUT_TOKEN)")
    a = ap.parse_args()
    s = get_settings()
    if s.runtime_runner_driver != "remote":
        print("RUNTIME_RUNNER_DRIVER must be 'remote': conformance is only meaningful against a real fleet.",
              file=sys.stderr)
        return 2
    try:
        driver = get_driver(s)
    except RunnerNotConfigured as exc:
        print(f"Runner not configured: {exc}", file=sys.stderr)
        return 2
    secrets = {"REPO_CHECKOUT_TOKEN": os.environ[a.token_env]} if a.token_env else {}
    report = asyncio.run(run_conformance(driver, repo=a.repo, commit=a.commit, probe_path=a.probe_path,
                                         secrets=secrets))
    with open(a.out, "w") as fh:
        json.dump(report, fh, indent=1)
    print(json.dumps(report["summary"]), "conformant" if report["conformant"] else "NOT conformant")
    return 0 if report["conformant"] else 1


if __name__ == "__main__":
    sys.exit(main())
