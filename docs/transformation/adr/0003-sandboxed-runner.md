# ADR-0003: Untrusted builds, tests and browser journeys run in a disposable sandbox, never on the app host

Status: proposed (Phase 0). Blocked on staging infrastructure and owner choice of provider.

## Context
Today the engine never executes repository code: `static_auditor.py` scans diffs with regexes and
`runtime_auditor.py` makes HTTP requests to a staging URL with a private-IP block. The spec requires
build/lint/test execution and browser journeys against staging, with no host Docker socket, no privileged
mode, restricted egress, resource limits and metadata-endpoint blocking.

## Options
| Option | Isolation | Cost | Notes |
|---|---|---|---|
| Firecracker microVMs (e.g. a managed provider) | strong (VM) | per-second | Best fit for "disposable VM" requirement |
| gVisor containers on a dedicated runner host | strong-ish (user-space kernel) | fixed host | Needs a separate host, never the API host |
| Docker on the API host | weak | free | **Rejected**: violates spec |

## Decision (proposed)
Implement a `SandboxRunner` adapter interface in Phase 3 with one real backend chosen by the owner, plus a
local backend that refuses to run unless explicitly enabled for development. Until a backend is
configured, any audit step that needs execution is recorded as **blocked: no sandbox configured**, never
skipped silently and never run on the host.

## Owner decision needed
Choose a sandbox provider and budget. Until then, A13 and runtime build/test checks stay blocked.
