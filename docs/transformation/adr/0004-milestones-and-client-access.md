# ADR-0004: Milestones are separate records with append-only history; clients get per-milestone grants

Status: accepted (Phase 4, 2026-12-11).

## Context
VS-07 asks for milestones with an agreed baseline, due date and contract reference; immutable delivery
submissions; reviewer decisions with reasons; client comments, disputes and recheck requests; immutable
decision history; and evidence shared with clients only when selected, redacted and revocable (A14, A15).
Before this, a milestone was four columns on `assurance_projects` plus one decision endpoint that
overwrote the previous decision, and CLIENT accounts could reach nothing except public share links.

## Decision
- New tables: `milestones`, `milestone_submissions`, `milestone_checks`, `milestone_events`,
  `milestone_client_access` (migration `e7a3c9d1f058`). The project-level fields and
  `/milestone-decision` endpoint stay as they were, so nothing existing breaks.
- A submission stores a **full commit SHA** resolved from an ingested commit, never a branch or tag.
- Each check runs the existing verification and freezes the result with the existing report-version
  machinery (`create_report_version`), so every check has a hash and a PDF. A recheck adds a new attempt
  and report version; earlier attempts are never changed.
- `milestone_events` is append-only: an ORM guard and a database trigger reject UPDATE, and DELETE of
  single events (whole-milestone deletion by cascade is still allowed for workspace deletion). Ordered by
  an identity column, because events in one transaction share a timestamp.
- Roles: create = admin/manager/reviewer; submit, comment, dispute = any internal writer; decide and
  recheck = reviewer/admin (`milestone_decisions`), and never the person who submitted the delivery;
  share/revoke client access = admin (`client_portal`). Accepting while the latest check is Not Ready or
  Not Audited needs an explicit override and a reason of 20+ characters.
- Clients use a separate router (`/client/milestones`) that only CLIENT accounts can call, scoped to
  active grants. Every miss (no grant, revoked, expired, other tenant) is the same 404. Evidence is the
  "summary" redaction (no file paths or evidence references); sharing events are hidden from clients.
- Clients may dispute and ask for a recheck; only a reviewer runs it, so a client can't spend audit budget.

## Consequences and known limits
- A check verifies against the evidence indexed when it runs, not a checkout of the submitted SHA. The
  SHA is recorded and must exist, but commits after it can still contribute evidence. Pinning evidence to
  the ref needs the sandboxed runner (ADR-0003).
- Comments are visible to everyone with access to the milestone, clients included.
- Client accounts are created through the existing invite flow (Client role now offered in Settings).
  Invites still depend on email delivery, which isn't configured locally (A06).
- No payments, accusations or legal certification: the export says it's a record, not a payment instruction.
