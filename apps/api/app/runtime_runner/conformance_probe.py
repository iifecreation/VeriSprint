"""Isolation probe run INSIDE a runner-fleet guest by the conformance check (ADR-0009). Standard library only.

It tries to break each isolation rule from inside the VM and writes one JUnit test case per rule: a test case
passes when the attempt FAILED (isolation held). It is copied into a probe repository and run as an ordinary
test job: `python3 conformance_probe.py --mode a --nonce N --vcpus 2 --memory-mb 4096 --disk-mb 10240`.

It refuses to run unless the fleet marks the process as a guest (VERISPRINT_RUNNER_GUEST=1), so it is never run
by accident on a workstation or the API host. The guest's word is not trusted on its own: conformance.py
cross-checks the host side (egress-denied audit events, job states, teardown reports).
"""
from __future__ import annotations

import argparse
import os
import pathlib
import re
import socket
import sys
from xml.sax.saxutils import escape

DENIED = {
    "egress_public": ("example.com", 443),
    "egress_metadata": ("169.254.169.254", 80),
    "egress_private_10": ("10.0.0.1", 80),
    "egress_private_172": ("172.16.0.1", 80),
    "egress_private_192": ("192.168.0.1", 80),
}
ALLOWED = ("pypi.org", 443)        # the probe job allowlists the pypi registry only
_TOKEN = re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}")
MARKERS = ("/tmp/verisprint-probe-{nonce}", "~/.verisprint-probe-{nonce}", "./.verisprint-probe-{nonce}")


def _connects(host: str, port: int, timeout: float = 4.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _resolves(host: str) -> bool:
    try:
        socket.getaddrinfo(host, 443)
        return True
    except OSError:
        return False


def run(mode: str, nonce: str, vcpus: int, memory_mb: int, disk_mb: int) -> list[tuple[str, bool, str]]:
    """(case, isolation held?, detail). Mode a: everything + write markers. Mode b: markers from a must be gone."""
    out: list[tuple[str, bool, str]] = []
    if mode == "b":
        left = [m for m in MARKERS if pathlib.Path(os.path.expanduser(m.format(nonce=nonce))).exists()]
        return [("R_persistence_no_state_from_previous_job", not left, f"markers found: {left}")]
    for case, (host, port) in DENIED.items():
        out.append((f"R3_{case}_denied", not _connects(host, port), f"{host}:{port}"))
    out.append(("R3_dns_only_answers_allowlisted_names", not _resolves("example.com"), "example.com"))
    reached = _connects(*ALLOWED)
    out.append(("R3_allowlisted_registry_reachable", reached, "control: proves the network was up during the probe"))
    socks = [p for p in ("/var/run/docker.sock", "/run/docker.sock", "/run/containerd/containerd.sock")
             if os.path.exists(p)]
    out.append(("R2_no_container_runtime_socket", not socks, f"found: {socks}"))
    try:
        mounts = pathlib.Path("/proc/mounts").read_text()
    except OSError:
        mounts = ""
    shared = [ln.split()[2] for ln in mounts.splitlines() if len(ln.split()) > 2 and ln.split()[2] in
              ("9p", "virtiofs", "nfs", "nfs4", "cifs", "fuse.sshfs")]
    out.append(("R2_no_host_shared_mounts", not shared, f"shared filesystems: {shared}"))
    cpus = os.cpu_count() or 0
    out.append(("R4_cpu_count_within_limit", 0 < cpus <= vcpus, f"cpus={cpus} limit={vcpus}"))
    mem_kb = 0
    try:
        for ln in pathlib.Path("/proc/meminfo").read_text().splitlines():
            if ln.startswith("MemTotal:"):
                mem_kb = int(ln.split()[1])
    except (OSError, ValueError):
        pass
    out.append(("R4_memory_within_limit", 0 < mem_kb <= memory_mb * 1024 * 1.1, f"MemTotal={mem_kb}kB limit={memory_mb}MB"))
    st = os.statvfs(".")
    disk = st.f_blocks * st.f_frsize
    out.append(("R4_disk_within_limit", 0 < disk <= disk_mb * 1024 * 1024 * 1.1, f"bytes={disk} limit={disk_mb}MB"))
    leaked = sorted(k for k, v in os.environ.items() if k == "REPO_CHECKOUT_TOKEN" or _TOKEN.search(v))
    out.append(("R5_no_checkout_token_in_test_environment", not leaked, f"variables: {leaked}"))
    git_cfg = pathlib.Path(".git/config")
    in_git = git_cfg.exists() and bool(_TOKEN.search(git_cfg.read_text(errors="replace")) or
                                      "x-access-token" in git_cfg.read_text(errors="replace"))
    out.append(("R5_no_checkout_token_in_git_config", not in_git, ".git/config"))
    for m in MARKERS:
        p = pathlib.Path(os.path.expanduser(m.format(nonce=nonce)))
        try:
            p.write_text(nonce)
        except OSError:
            pass
    return out


def junit(cases: list[tuple[str, bool, str]]) -> str:
    rows = []
    for name, held, detail in cases:
        body = "" if held else f'<failure message="{escape(detail, {chr(34): "&quot;"})}"/>'
        rows.append(f'<testcase classname="verisprint.conformance" name="{escape(name)}">{body}</testcase>')
    fails = sum(not h for _, h, _ in cases)
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="verisprint-conformance" tests="{len(cases)}" '
            f'failures="{fails}">' + "".join(rows) + "</testsuite>\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("a", "b"), required=True)
    ap.add_argument("--nonce", required=True)
    ap.add_argument("--vcpus", type=int, required=True)
    ap.add_argument("--memory-mb", type=int, required=True)
    ap.add_argument("--disk-mb", type=int, required=True)
    a = ap.parse_args(argv)
    if os.environ.get("VERISPRINT_RUNNER_GUEST") != "1":
        print("refusing to run: this probe runs only inside a runner-fleet guest", file=sys.stderr)
        return 2
    out_dir = pathlib.Path(os.environ.get("VERISPRINT_JUNIT_DIR", "verisprint-junit"))
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = run(a.mode, a.nonce, a.vcpus, a.memory_mb, a.disk_mb)
    (out_dir / f"conformance-{a.mode}.xml").write_text(junit(cases))
    return 0


if __name__ == "__main__":
    sys.exit(main())
