"""
Single source of truth for the documented 5-role RBAC matrix (spec
Section 6 / the User model docstrings in app/db/models.py):

    WORKSPACE_ADMIN — full control within their own workspace
                      (billing, integrations, users, structure)
    MANAGER        — full read of dashboards/alerts/reports; cannot manage
                      billing or workspace structure
    DEVELOPER      — read access plus write to their own standup drafts
                      and their own pulse-survey responses
    CLIENT         — read-only Client Portal via public share link only;
                      no dashboards, no raw code
    SUPER_ADMIN    — deprecated/historical, never assignable, never checked

2.0 roles (docs/VeriSprint_2/01_PRODUCT_REQUIREMENTS.md §3), additive:

    OWNER          — every WORKSPACE_ADMIN permission (require_role adds it
                      wherever WORKSPACE_ADMIN is allowed); only owners grant
                      or remove owner; a workspace always keeps one owner
    REVIEWER       — internal read access; records milestone decisions
    VIEWER         — read-only everywhere, enforced centrally on HTTP method
                      in get_internal_user

Before this module existed, `get_internal_user` (which only excludes CLIENT)
was the sole gate on most mutating endpoints, so DEVELOPER and MANAGER could
mutate teams, services, goals, sprints, flags, integrations, SSO config,
etc. Every router now enforces the role tuples defined here instead of
ad-hoc role lists, so the matrix below is the one place to change policy.

Decision defaults used throughout (recorded per-capability in `notes`):

- Anything that changes *workspace structure or configuration* (teams,
  services, repo grouping, SSO/SCIM, integrations, settings, feature-flag
  resolution, goals, sprints, share-link minting) is WORKSPACE_ADMIN only.
  docs/PHASE_2_3_FEATURES.md gives no evidence that any of these are a
  manager's job, and the User model docstring says the manager "cannot
  manage ... workspace structure" — so the conservative default wins.
- MANAGER write is preserved only where a pre-existing deliberate gate
  already allowed it and the capability is team-process, not structure:
  authoring pulse surveys and upserting working agreements.
- Read/derivation actions (GETs, report *generation*, computation/digest
  job triggers, repo chat) stay available to every internal role —
  MANAGER's documented job is exactly "read dashboards/alerts/reports",
  and DEVELOPER's is read-plus-own-drafts. Generating a report or kicking
  a worker computes data; it configures nothing and touches nobody else's
  records. The one exception is POST /reports/client-portal, which *mints
  a public share link* — that's a security-relevant configuration action,
  so it's admin-only like the rest of the structure column.
- Developer-owns-own-resource rules: standup draft edit/delete matches the
  draft's author_github_login against the caller's own User.github_login
  (StandupUpdate has no user_id — GitHub login *is* the person key, see
  its model docstring); pulse responses are own-only by construction
  (PulseSurveyResponse.user_id is always the caller's id). A
  WORKSPACE_ADMIN may edit/delete any standup draft in their workspace —
  content moderation is workspace management, which is squarely the
  admin's documented role.
- CLIENT never passes `get_internal_user`; its entire surface is the
  public, token-keyed /portal/{token} endpoint (plus SCIM, which is
  authenticated by the workspace's SCIM bearer token, not user roles).
"""
from app.db.models import UserRole

# Common role tuples, referenced by the routers via `require_role(*X)`.
ADMIN_ONLY: tuple[UserRole, ...] = (UserRole.WORKSPACE_ADMIN,)
ADMIN_AND_MANAGER: tuple[UserRole, ...] = (UserRole.WORKSPACE_ADMIN, UserRole.MANAGER)
# Every internal (non-CLIENT) role — the read tier for dashboards/alerts/reports.
# VIEWER reads too, but get_internal_user rejects every non-GET request it makes.
ALL_INTERNAL: tuple[UserRole, ...] = (
    UserRole.OWNER, UserRole.WORKSPACE_ADMIN, UserRole.MANAGER, UserRole.DEVELOPER, UserRole.REVIEWER, UserRole.VIEWER,
)


class CapabilityRule:
    """One row of the matrix: who may read and who may write a capability area."""

    __slots__ = ("notes", "read", "write")

    def __init__(self, *, read: tuple[UserRole, ...], write: tuple[UserRole, ...], notes: str = ""):
        self.read = read
        self.write = write
        self.notes = notes


#: The matrix proper. Keys name capability areas, not URL prefixes — several
#: routers share one row (e.g. "workspace_structure" covers teams + services
#: + repo grouping). `read` here means "may call the area's GET endpoints";
#: CLIENT never appears because `get_internal_user` already excludes it and
#: the Client Portal is public-token, not role, gated.
RBAC_MATRIX: dict[str, CapabilityRule] = {
    "workspace_settings": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_ONLY,
        notes="WorkspaceSettings (branding, ROI inputs) — workspace configuration.",
    ),
    "integrations": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_ONLY,
        notes="Connecting/disconnecting external tools is workspace configuration.",
    ),
    "sso_scim_config": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_ONLY,
        notes="SSO config + SCIM token rotation. SCIM requests themselves authenticate with the SCIM bearer token, not a user role.",
    ),
    "feature_flags": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_ONLY,
        notes=(
            "Resolving a ReconciliationFlag. Ambiguity resolved conservatively: MANAGER reads all alerts, "
            "but docs/PHASE_2_3_FEATURES.md gives no manager-write evidence, so resolution is admin-only."
        ),
    ),
    "workspace_structure": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_ONLY,
        notes="Teams, Services, and a repo's service grouping / Slack channel (PATCH /repos) — workspace structure per the manager docstring.",
    ),
    "goals": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_ONLY,
        notes=(
            "Team goals define workspace-level OKR structure. Deliberate decision: no manager authorship — "
            "PHASE_2_3_FEATURES.md describes goals only as a read/computed feature, and the manager role "
            "docstring excludes workspace management."
        ),
    ),
    "sprints": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_ONLY,
        notes="Creating sprint windows is workspace planning structure — same conservative default as goals.",
    ),
    "working_agreements": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_AND_MANAGER,
        notes="Pre-existing deliberate gate preserved: agreements are team-authored process, a manager coordination job, not workspace structure.",
    ),
    "pulse_surveys": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_AND_MANAGER,
        notes=(
            "Authoring: pre-existing deliberate gate preserved (team health is a manager's job). "
            "Responding: every internal role, own response only — enforced by construction, "
            "PulseSurveyResponse.user_id is always the caller's id."
        ),
    ),
    "standup_drafts": CapabilityRule(
        read=ALL_INTERNAL,
        write=ALL_INTERNAL,  # but own-only for non-admins — see notes
        notes=(
            "generate/edit/delete: DEVELOPER and MANAGER only for their own draft (author_github_login "
            "== caller's github_login); WORKSPACE_ADMIN may edit/delete any draft (content moderation) "
            "and generate for anyone. Send-digest-style job triggers aside, this is the developer's one write surface."
        ),
    ),
    "evidence_triage": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_ONLY,
        notes="Retroactively linking an orphan commit to a ticket rewrites evidence/commit rows and auto-resolves flags — admin-only by the conservative default.",
    ),
    "tickets": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_ONLY,
        notes="app/routers/tickets.py is owned by a parallel workstream; matrix records the intent for when it adopts these gates.",
    ),
    "billing": CapabilityRule(
        read=ADMIN_ONLY,
        write=ADMIN_ONLY,
        notes="app/routers/billing.py — already admin/authed separately; the manager docstring explicitly excludes billing.",
    ),
    "reports_dashboards": CapabilityRule(
        read=ALL_INTERNAL,
        write=ALL_INTERNAL,
        notes=(
            "Report *generation* is a read/derivation (queues a worker, configures nothing) so every "
            "internal role may trigger it — MANAGER's documented job is reports. Exception: minting a "
            "Client Portal share link (POST /reports/client-portal) is admin-only, see 'client_portal'."
        ),
    ),
    "client_portal": CapabilityRule(
        read=(UserRole.CLIENT,),  # via the public share token — plus any unauthenticated visitor
        write=ADMIN_ONLY,
        notes=(
            "CLIENT reaches only the public /portal/{token} endpoint (token-keyed, not role-keyed). "
            "Minting/revoking share links is a security-relevant workspace configuration action: admin-only."
        ),
    ),
    "milestone_decisions": CapabilityRule(
        read=ALL_INTERNAL,
        write=(UserRole.WORKSPACE_ADMIN, UserRole.REVIEWER),  # + OWNER implicitly (require_role)
        notes=(
            "Accept/reject/request-changes on a contractor or agency milestone (VS-07). Reviewer role per "
            "01_PRODUCT_REQUIREMENTS §3. MANAGER and DEVELOPER deliberately excluded: an engineer must not "
            "approve their own delivery. Never authorizes payment."
        ),
    ),
    "milestones": CapabilityRule(
        read=ALL_INTERNAL,
        write=(UserRole.WORKSPACE_ADMIN, UserRole.MANAGER, UserRole.REVIEWER),  # + OWNER implicitly
        notes=(
            "Creating a milestone (scope, due date, contract reference). Submitting a delivery, commenting and "
            "disputing are open to every internal writer; deciding and rechecking use 'milestone_decisions'; "
            "sharing with a client uses 'client_portal'. CLIENT accounts use /client/milestones only, scoped "
            "to active grants."
        ),
    ),
    "audit_trail": CapabilityRule(
        read=ADMIN_AND_MANAGER,
        write=ADMIN_ONLY,
        notes="Append-only by construction; browsing/exporting is an admin/manager compliance concern (pre-existing gate preserved).",
    ),
    "ai_tool_costs": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_ONLY,
        notes="Subscription rows are billing-adjacent configuration; the spend report itself is a read.",
    ),
    "runtime_jobs": CapabilityRule(
        read=ALL_INTERNAL,
        write=(UserRole.WORKSPACE_ADMIN, UserRole.MANAGER, UserRole.REVIEWER),  # + OWNER implicitly
        notes=(
            "Requesting/cancelling an isolated runtime run of a repository (ADR-0009). It spends the workspace's "
            "runner budget and produces evidence used to judge a delivery, so DEVELOPER is excluded (an engineer "
            "should not commission the evidence for their own work); every internal role can read results."
        ),
    ),
    "runtime_test_targets": CapabilityRule(
        read=ALL_INTERNAL,
        write=ADMIN_ONLY,
        notes=(
            "Confirming a URL as a test environment authorises VeriSprint to drive HTTP/browser traffic at it. "
            "Security-relevant workspace configuration: admin-only."
        ),
    ),
    "job_triggers": CapabilityRule(
        read=ALL_INTERNAL,
        write=ALL_INTERNAL,
        notes=(
            "Computation/delivery triggers (detect-orphans, send-digest) enqueue workers that derive data "
            "already readable to the caller — read-equivalent, so no extra role gate beyond get_internal_user."
        ),
    ),
}


def write_roles(area: str) -> tuple[UserRole, ...]:
    """The roles allowed to mutate within a capability area — routers use
    `require_role(*write_roles("..."))` so this module stays the only place
    the actual role tuples live."""
    return RBAC_MATRIX[area].write
