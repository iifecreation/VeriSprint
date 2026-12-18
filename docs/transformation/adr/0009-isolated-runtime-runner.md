# ADR-0009: Isolated runtime runner for customer repositories

- **Status:** Accepted (API side implemented; runner host not yet provisioned)
- **Date:** 2026-12-16
- **Supersedes:** ADR-0003 (sandboxed runner, proposed)
- **Related:** ADR-0008 (evidence-first engine v3: evidence levels runtime > executed_test > test > static > none)

## Context

Engine v3 grades each requirement by the strongest evidence it has. Today almost every requirement stops at
`static` or `test`, because nothing executes a customer's repository: `static_auditor.py` reads diffs and
`runtime_auditor.py` makes read-only GET probes against a staging URL. An external assessment named the
missing runner as the most important gap in the product.

Executing a customer's repository means running **untrusted code**: their install scripts, their test
suite, their application server, and whatever an AI coding tool put into any of those. That code must be
assumed hostile. It may try to:

1. escape the sandbox to reach the host kernel, other tenants' jobs, or VeriSprint's own infrastructure;
2. read VeriSprint secrets (database URL, GitHub App key, JWT secret) or other customers' data;
3. reach production databases, cloud metadata endpoints (169.254.169.254) or internal services;
4. exfiltrate the repository checkout token, or use the runner to attack third parties (egress abuse);
5. exhaust CPU, memory, disk or time to deny service to other jobs;
6. **forge evidence**: print a fake "all tests passed", tamper with JUnit/HAR output, or make the
   runner report success for checks that never ran, so that the engine marks a requirement
   "Verified (behaviour observed)";
7. persist after the job (a backdoored cache, a daemon that outlives the job, a leaked credential).

Separately, the *people* requesting runs can misuse the feature: point browser and HTTP checks at a
production system, or at somebody else's system, and have VeriSprint drive traffic at it.

## Requirements

| # | Requirement |
|---|---|
| R1 | Customer code never runs on the API host, the worker host, or any host holding customer data or VeriSprint secrets. |
| R2 | The runner has no Docker socket, no privileged containers, no host mounts, and no credentials to VeriSprint's databases. |
| R3 | Default-deny egress. Per-job allowlist of package registries only, plus the one confirmed test target for HTTP/browser jobs. Metadata endpoints and private ranges are always blocked. |
| R4 | Hard CPU, memory, disk and wall-clock limits per job, enforced by the runner host, not by the guest. |
| R5 | Per-job secrets (repository checkout token) live only for that job and are destroyed at the end; the API stores their names, never their values. |
| R6 | Cancellation at any point. Guaranteed cleanup, including when the API worker crashes mid-job. |
| R7 | Full execution audit log: every state change, every command the runner ran, egress denials, teardown. |
| R8 | Evidence is attested: every artifact is stored with its sha256, and pass/fail for HTTP and browser checks is computed by the API from the raw artifacts against expectations the API set, not taken from the runner's word. |
| R9 | HTTP/browser checks only run against targets the workspace confirmed as test environments; everything is advisory. |

## Options for isolation

| Option | Isolation boundary | Kernel attack surface | Start time | Fits R2/R4? | Operational cost |
|---|---|---|---|---|---|
| **Firecracker microVM** (one VM per job) | Hardware virtualisation (KVM) + minimal VMM in Rust, jailer with seccomp/cgroups/chroot | Guest has its own kernel; host exposure is the small virtio device model | ~125–300 ms boot; seconds with a rootfs snapshot | Yes: limits are VM vCPU/RAM, disk is a sized block device, network is a tap device we filter on the host | Needs bare-metal or nested-virt hosts (e.g. `.metal` instances); we build rootfs images |
| **Kata Containers** (VM per pod, Firecracker or Cloud Hypervisor) | Hardware virtualisation behind an OCI/Kubernetes interface | Same class as Firecracker | ~1 s | Yes | Brings Kubernetes; heavier to run for a small team |
| **gVisor (runsc)** | User-space kernel (Sentry) intercepting syscalls; no hardware boundary | Much smaller than runc, larger than a VM; some syscalls/filesystems unsupported, so some test suites break | Fast (container-like) | Yes with cgroups | Easy on a normal host; compatibility gaps with native test tooling |
| **Rootless containers** (Podman/rootless Docker + seccomp + user namespaces) | Linux namespaces + seccomp on a **shared host kernel** | Full host kernel syscall surface; one kernel bug = escape | Fast | Partly: no daemon socket needed, but isolation rests on the kernel | Cheapest; weakest |
| Docker on the API host | Shared kernel, root daemon | Full | Fast | **No** (violates R1, R2) | Rejected (as in ADR-0003) |

### Decision

1. **Firecracker microVMs, one fresh VM per job, on a dedicated runner fleet** (separate cloud account /
   project, separate VPC, no peering to the application VPC). The fleet is the only place customer code
   runs. Kata is the fallback if we later move the fleet onto Kubernetes; the API contract below does not
   change. gVisor is acceptable only as an inner second layer inside the VM, never as the only boundary.
   Rootless containers are rejected as the boundary for untrusted, possibly AI-generated code: a shared
   kernel is one CVE away from the host, and the fleet would hold the checkout tokens of many tenants.
2. **Throwaway databases run inside the same microVM** (Postgres/Redis/MySQL started from the image),
   bound to the VM's loopback. They never touch a VeriSprint or customer database, and they are destroyed
   with the VM.
3. **The API never executes anything.** It talks to the fleet through the `RunnerDriver` interface
   (`app/runtime_runner/driver.py`). Two implementations exist:
   - `FakeRunnerDriver` (in-process, tests only): returns scripted states and artifacts; it executes no
     code at all and refuses to load when `ENV` is production-like.
   - `RemoteRunnerDriver`: HTTPS + mTLS + HMAC-signed requests **and responses** to the runner control
     plane. It refuses loopback runner URLs and the API's own hostname.
   With no driver configured (the default), job requests are refused with 503 "no isolated runner is
   configured", which keeps the ADR-0003 rule: execution is blocked, never silently run elsewhere.

## Architecture

```
 API host (FastAPI)                Worker host (arq)                     Runner fleet (separate account/VPC)
 ───────────────────               ─────────────────                     ───────────────────────────────────
 POST /runtime/jobs  ──outbox──▶   run_runtime_job                        control plane (no customer code)
  validates RBAC, target,            │ build JobSpec + egress allowlist     │ verifies mTLS + HMAC
  limits; stores queued job          │ mint per-job checkout token ───────▶ │ starts jailer + Firecracker VM
                                     │ (held in memory only)                │   guest: checkout@commit, install,
                                     │ poll status / honour cancel ◀──────  │   start app + throwaway DBs, run
                                     │ fetch artifacts, verify sha256       │   tests / Playwright / HTTP checks
                                     │ parse evidence (JUnit/PW/HAR)        │ host-side nftables egress filter
                                     │ teardown (always) ─────────────────▶ │ destroy VM, disk, tap, token
 GET /runtime/jobs/{id} ◀── DB ──    reap_runtime_jobs (cron, 1/min)      │ host watchdog kills VM at deadline
```

- The worker host only does HTTP to the control plane and parses files; parsing untrusted XML/JSON is
  hardened (size caps, no DOCTYPE/entities, count caps).
- The control plane runs outside the guest. Guest output (JUnit XML, HAR, Playwright reports, logs) is
  **data**: the control plane hashes it, the API re-hashes it and computes verdicts itself.

## Threat model and mitigations

| Threat | Mitigation |
|---|---|
| Guest escape to host | Firecracker VM boundary + jailer (seccomp, cgroups, chroot, unprivileged uid); guest kernel minimal; no virtio-vsock services beyond the agent; hosts patched and recycled. |
| Lateral movement to VeriSprint | Fleet in a separate account and VPC with no route to app VPC/DBs; control plane holds no DB credentials; API→fleet is one-way (the fleet never calls the API). |
| Docker socket / privileged mode | None exist on fleet hosts; images are built offline and booted as raw rootfs. |
| Metadata endpoint / SSRF | Host nftables drop 169.254.0.0/16, RFC1918, loopback-of-host, link-local, IPv6 ULA for all guest traffic; IMDSv2 hop-limit 1 on hosts. |
| Egress abuse / exfiltration | Default-deny. Allowlist per job = chosen package registries (`app/runtime_runner/egress.py`, fixed host list, no wildcards from users) + the confirmed target host for http/browser jobs. DNS through a filtering resolver that only answers allowlisted names. Denials are logged as runner events. |
| Resource exhaustion | vCPU/RAM fixed at VM creation; disk is a sized sparse block device; wall-clock enforced three times: control-plane watchdog destroys the VM at `deadline`, worker cancels at `deadline`, reaper cron finalises anything past `deadline + grace`. API caps limits at hard maxima (`limits.py`). |
| Checkout token theft | Token is a GitHub installation token scoped to the one repository, `contents:read`, ~1 h expiry; minted at dispatch, passed in memory, never written to the DB or logs (only the secret's *name* is recorded); the control plane injects it for the clone step only and destroys it at teardown; teardown report must say `secrets_destroyed: true` or cleanup is marked failed and retried. |
| Forged evidence | Artifacts are hashed by the control plane and re-hashed by the API (mismatch = artifact rejected and logged). HTTP pass/fail is recomputed from the HAR against the expectation the API itself set; browser results come from Playwright's report with screenshot/trace attachments resolved to hashes. `authorized` is set by the API from the workspace's confirmed-target record, never by the runner. A passing observation without an artifact does not count (engine v3 `runtime.admit`). |
| Impostor runner / MITM | mTLS with a private CA; every request and response carries an HMAC-SHA256 signature over timestamp, nonce, method, path and body hash; responses with a bad signature or a timestamp skew > 5 min are rejected. |
| Persistence after job | Fresh VM per job from a read-only base image; no shared caches between tenants (package caches are per-workspace, read-through only, or disabled); teardown destroys disk and tap device and is retried by the reaper until confirmed. |
| Targeting production / third parties | HTTP/browser jobs only reference a **confirmed test target** by id (`runtime_test_targets`, admin-only, explicit `confirm_test_environment=true`, SSRF-validated, revocable). Raw URLs are never accepted on a job. Requests against confirmed external targets are restricted to GET/HEAD/OPTIONS; state-changing methods are allowed only against the throwaway in-VM app. |
| Misuse by members | Requesting/cancelling a job needs owner/admin/manager/reviewer; developers and viewers can read results; clients have no access. Every request/cancel is in the workspace audit log. |
| Customer data leakage | The API stores only artifacts and parsed results under the workspace; workspace erasure deletes jobs, events, artifacts and blobs. Nothing personal is sent to the runner except the repo checkout token. |

## Job model and state machine

Tables (migration `c4e8a2f61d97`): `runtime_test_targets`, `runtime_jobs`, `runtime_job_artifacts`,
`runtime_job_events` (append-only: UPDATE is rejected by trigger).

```
queued ──▶ dispatched ──▶ running ──▶ completed
  │            │  │           │  └──▶ failed | timed_out
  │            │  └──▶ completed | failed | timed_out
  │            └──▶ cancelling ◀────┘
  │                     └──▶ cancelled | failed | timed_out
  └──▶ cancelled | failed
```

- `completed` means the run finished and evidence was collected; failing tests are **evidence**, not a job
  failure. `failed` means install/start/runner error; planned checks become `blocked` observations.
- Every transition goes through `states.transition()`, which rejects illegal moves and appends a
  `runtime_job_events` row in the same transaction. Rows are locked `FOR UPDATE` by both the API (cancel)
  and the worker.
- `cleanup_status` (`pending | confirmed | failed | not_needed`) is tracked separately from the state: a
  job can be `cancelled` with cleanup still `failed`, and the reaper keeps retrying teardown.

## Runner control-plane API (what `RemoteRunnerDriver` speaks)

| Call | Purpose |
|---|---|
| `POST /v1/jobs` `{spec, secrets}` → `{runner_job_id}` | Create VM and start the job. |
| `GET /v1/jobs/{id}` → `{state, reason, artifacts[], events[]}` | Poll. `state` ∈ queued, running, completed, failed, timed_out, cancelled. |
| `POST /v1/jobs/{id}/cancel` | Stop the guest now. |
| `GET /v1/jobs/{id}/artifacts/{sha256}` → bytes | Download one artifact. |
| `DELETE /v1/jobs/{id}` → `{destroyed, secrets_destroyed, detail}` | Teardown; idempotent. |

Headers: `X-VeriSprint-Timestamp`, `X-VeriSprint-Nonce`, `X-VeriSprint-Signature: v1=<hex hmac>` over
`timestamp\nnonce\nMETHOD\npath\nsha256(body)`; the response is signed the same way with the response
body. Settings: `RUNTIME_RUNNER_DRIVER` (`disabled` | `remote` | `fake`), `RUNTIME_RUNNER_URL`,
`RUNTIME_RUNNER_HMAC_KEY`, `RUNTIME_RUNNER_CLIENT_CERT`, `RUNTIME_RUNNER_CLIENT_KEY`,
`RUNTIME_RUNNER_CA_BUNDLE`.

### Contract additions (Phase 4 hardening)

- **The API chooses the runner job id.** `spec.job_id` (the API's job id) must be returned as `runner_job_id`, and
  `POST /v1/jobs` is idempotent under it. The driver refuses any other id.
- **Lost dispatch replies.** Any failure after the create request was sent is treated as "a VM holding the checkout token may exist":
  - the job is failed with `dispatch_outcome_unknown`;
  - its reference is recorded first;
  - it is torn down by that id, and the reaper retries until teardown is confirmed.

  Before this, the job was marked "nothing to clean up" and the VM could not be addressed. `DELETE /v1/jobs/{id}` on an id the fleet does not know must answer `{destroyed: true, secrets_destroyed: true}`.
- **Bounded status.** The driver refuses a status with:
  - more than 500 events or 1,000 artifacts;
  - non-integer or boolean sequence numbers or sizes;
  - artifacts reported larger than 25 MB.

  The orchestrator records at most 1,000 runner events per job, plus one `runner_events_capped` event. Each detail is limited to 4 KB (larger ones are replaced by a truncated preview), and GitHub tokens are redacted from details, reasons and errors before anything reaches the append-only audit log.
- **Guest environment.** The fleet sets `VERISPRINT_RUNNER_GUEST=1` and `VERISPRINT_JUNIT_DIR` in the guest, and collects `*.xml` written there as `junit` artifacts.
- **Runner URL.** Numeric hosts the resolver would read as IPv4 are refused (`2130706433`, `127.1`, `0x7f000001`, `0177.0.0.1`), and IPv4-mapped IPv6 addresses are checked as IPv4.

### Conformance check (release gate for enabling `remote`)

`app/runtime_runner/conformance.py`, `scripts/runner_conformance.py`. Three probe jobs run through the same signed
driver:
- `a` runs `conformance_probe.py`, which tries to break egress, DNS, mounts, the container-runtime socket, resource limits and checkout-token exposure from inside the VM, then leaves marker files;
- `b` checks that the markers are gone;
- `wall_clock` sleeps past its limit.

A requirement passes only with evidence. Where the host can see the result, the host's own record must agree:
- an `egress_denied` event for each denied destination;
- the final state `timed_out` within the limit plus the grace period;
- a confirmed teardown;
- the job is gone afterwards.

Missing evidence is `not_run`. Results from the fake driver are marked `simulated` and are never conformant.

**`RUNTIME_RUNNER_DRIVER=remote` is not to be enabled for customers until this check has passed against that fleet**, and it should be re-run after every fleet image or host change. Not yet run: no fleet exists.

## Evidence produced

- **Test results** (from JUnit XML): `{name, path, outcome: passed|failed|skipped|error, source: "verisprint_runner", artifact}` →
  engine v3 `TestRunResult` → `executed_test`.
- **Observations** (from HAR and Playwright reports): `{requirement_id, criterion_index, result: pass|fail|blocked,
  method, target, authorized, artifact, detail}` → engine v3 `RuntimeObservation` → `runtime`.

### How the engine uses it (`app/verification/runtime_evidence.py`)

Every engine-v3 verdict (dashboard, push worker, MCP claim, PR check — through `EngineRunner`) loads the results
of finished jobs for the **exact commit it analyses**; results for any other commit, and unfinished jobs, are not
evidence.

- Test results are commit-wide; the engine decides which executed test, if any, exercises the requirement.
- An HTTP or browser check is evidence only for the requirement it was linked to when the job was created
  (`requirement_id`, checked to be an active requirement of the job's project) and only for the criterion it named.
  `criterion_index` must exist among the requirement's written acceptance criteria; a requirement without written
  criteria can only be linked as a whole, because the engine's derived criteria are not stable identifiers.
  Unlinked observations stay on the job and support no verdict.
- The link is control-plane metadata: `build_spec` strips `requirement_id` and `criterion_index` before the spec
  goes to the fleet.
- Authorization is re-checked at verification time (a target revoked since the job ran no longer authorizes its
  observations), and an observation's artifact must be one of the hashes the API recorded for that job; anything
  else is dropped, and a pass without an artifact does not count.

Migration `d5f1a3c7e902` merges this branch's `c4e8a2f61d97` with engine v3's `b7e2c4d91a30` (both revise
`a1d7e3b9c640`; the tables are disjoint).

## Consequences

- Until the fleet exists, `RUNTIME_RUNNER_DRIVER=disabled` and requests return 503; nothing changes for
  customers, and reports keep saying "behaviour not observed".
- The fleet is new infrastructure to own (image builds, host patching, nftables rules, a filtering DNS
  resolver, a watchdog). Its own implementation is out of scope for this repository's API; this ADR fixes the
  contract and the security properties it must meet.
- All results stay advisory. A runtime pass never approves payment or merges code.

## Owner decisions still needed

1. Hosting for the fleet (bare-metal cloud instances vs a managed microVM provider exposing the same API).
2. Budget per job and default limits (code defaults: 2 vCPU, 4 GiB RAM, 10 GiB disk, 15 min; maxima 4 vCPU,
   8 GiB, 20 GiB, 45 min).
3. Whether package caches may be shared within one workspace (faster) or never (stricter).
