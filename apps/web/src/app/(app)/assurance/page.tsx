"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  Download,
  ExternalLink,
  FileCheck2,
  FileCode2,
  Globe,
  Pencil,
  Play,
  Plus,
  Share2,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  XCircle,
} from "lucide-react";
import {
  api,
  apiErrorDetail,
  type AssuranceProject,
  type AssuranceProjectDetail,
  type AssuranceReport,
  type ProjectRequirement,
} from "@/lib/api";
import { MilestonesPanel } from "@/components/MilestonesPanel";
import { PrChecksPanel } from "@/components/PrChecksPanel";
import { BaselineReview } from "@/components/BaselineReview";
import { RepoPicker } from "@/components/RepoPicker";
import { canRecordMilestoneDecision, useAccessTokenClaims } from "@/lib/auth";
import { FadeIn, StaggerGroup, StaggerItem } from "@/components/Reveal";
import { PanelGridSkeleton, StatGridSkeleton } from "@/components/Skeletons";
import {
  Badge,
  Card,
  ConfidenceRing,
  ConnectRepoPrompt,
  EmptyState,
  ErrorState,
  Input,
  PageContainer,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  Select,
} from "@/components/ui";

type StatusFilter = "all" | "verified" | "partial" | "contradicted" | "missing" | "inconclusive" | "pending";
type SeverityFilter = "all" | "critical" | "high" | "medium" | "low";
type MethodFilter = "all" | "static_scan" | "runtime_probe";

const STATUS_BADGE: Record<
  string,
  { label: string; tone: "success" | "warning" | "danger" | "default" }
> = {
  verified: { label: "Verified", tone: "success" },
  partial: { label: "Partial", tone: "warning" },
  missing: { label: "Missing", tone: "danger" },
  contradicted: { label: "Contradicted", tone: "danger" },
  inconclusive: { label: "Inconclusive", tone: "default" },
  unverifiable: { label: "Unverifiable", tone: "default" },
  pending: { label: "Not verified", tone: "default" },
  not_assessed: { label: "Changed, recheck", tone: "warning" },
};

// Evidence levels are deliberately distinct: finding code is not running a test, and a test file that was never run
// is not a passing test. Never present them as equivalent.
const EVIDENCE_LEVEL: Record<
  string,
  { label: string; tone: "success" | "warning" | "default"; detail: string }
> = {
  runtime: {
    label: "Runtime evidence",
    tone: "success",
    detail: "An authorised check of the running application produced the expected outcome.",
  },
  executed_test: {
    label: "Executed test",
    tone: "success",
    detail: "A relevant test ran and passed against this revision.",
  },
  test: {
    label: "Test found, not run",
    tone: "warning",
    detail: "A meaningful test exists, but no result shows it ran against this revision.",
  },
  static: {
    label: "Static code only",
    tone: "warning",
    detail: "Relevant code was found in the source. Nothing was executed.",
  },
  none: {
    label: "No qualifying evidence",
    tone: "default",
    detail: "No relevant code, test or runtime result supports this.",
  },
  unassessed: {
    label: "Evidence not graded",
    tone: "default",
    detail: "Produced by an earlier engine that does not grade evidence. Advisory only.",
  },
};

// A "verified" says what it rests on; implementation evidence is never shown as observed behaviour.
const VERIFIED_LABEL: Record<string, string> = {
  runtime: "Verified (behaviour observed)",
  executed_test: "Verified (test executed)",
  test: "Verified (implementation only)",
  static: "Verified (implementation only)",
  none: "Verified (implementation only)",
  unassessed: "Verified (evidence not graded)",
};

const RELEVANCE_LABEL: Record<string, string> = {
  relevant: "cited lines address it",
  weak: "cited lines only partly address it",
  irrelevant: "cited lines do not address it",
  unassessed: "relevance not checked",
};

const READINESS_BADGE: Record<
  string,
  { label: string; tone: "success" | "warning" | "danger" | "default" }
> = {
  not_ready: { label: "Not Ready", tone: "danger" },
  needs_review: { label: "Needs Review", tone: "warning" },
  ready_static_only: { label: "Static Checks Clear", tone: "success" },
  ready_verified: { label: "Static + Runtime Clear", tone: "success" },
  not_audited: { label: "Not Audited", tone: "default" },
};

const SEVERITY_BADGE: Record<
  string,
  { label: string; tone: "danger" | "warning" | "default" }
> = {
  critical: { label: "Critical", tone: "danger" },
  high: { label: "High", tone: "danger" },
  medium: { label: "Medium", tone: "warning" },
  low: { label: "Low", tone: "default" },
};

const CATEGORY_LABEL: Record<string, string> = {
  security_secret: "Security / Secret",
  placeholder_mock: "Placeholder / Stub",
  missing_tests: "Missing Tests",
  dead_code_todo: "Dead Code / TODO",
  unreviewed_pr: "Unreviewed PR",
  runtime_auth_boundary: "Auth Boundary Leak",
  runtime_error: "Runtime Error",
  runtime_broken_route: "Broken Route",
  runtime_security_header: "Security Header",
  runtime_dead_form: "Dead Form",
  dead_ui_action: "Dead UI Action",
  database_persistence: "DB / Persistence",
  security_vulnerability: "Security Vulnerability",
  env_config: "Environment Config",
  deployment_readiness: "Deployment Readiness",
  payment_integration: "Payment Integration",
};

const DIMENSION_BADGE: Record<
  string,
  { label: string; tone: "success" | "warning" | "danger" | "default" }
> = {
  pass: { label: "Pass", tone: "success" },
  warning: { label: "Warning", tone: "warning" },
  fail: { label: "Fail", tone: "danger" },
  not_checked: { label: "Not Checked", tone: "default" },
};

const APPROVAL_BADGE: Record<
  string,
  { label: string; tone: "success" | "warning" | "danger" | "default" }
> = {
  pending_review: { label: "Pending Human Review", tone: "default" },
  approved: { label: "Milestone Approved", tone: "success" },
  changes_requested: { label: "Changes Requested", tone: "warning" },
  disputed: { label: "Flagged for Review", tone: "danger" },
};

const SAMPLE_SPEC = `## Core Requirements
- [ ] User registration: Email and password signup with validation
- [ ] Role-based permissions: Enforce workspace admin vs developer RBAC checks
- [ ] Subscription billing: Stripe checkout and webhook handling
- [ ] Automated refunds: Process refund requests and update invoice status`;

export default function AssurancePage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [projects, setProjects] = useState<AssuranceProject[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<AssuranceProjectDetail | null>(null);
  const [loadingList, setLoadingList] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Create project form
  const [createOpen, setCreateOpen] = useState(false);
  const [projName, setProjName] = useState("");
  const [stagingUrl, setStagingUrl] = useState("");
  const [contractorName, setContractorName] = useState("");
  const [milestoneName, setMilestoneName] = useState("");
  const [milestoneAmount, setMilestoneAmount] = useState("");
  const [contractValue, setContractValue] = useState("");
  const [specMarkdown, setSpecMarkdown] = useState("");
  const [creating, setCreating] = useState(false);

  // Milestone human sign-off state
  const [decisionNotes, setDecisionNotes] = useState("");
  const [overrideBlockers, setOverrideBlockers] = useState(false);
  const [savingDecision, setSavingDecision] = useState(false);
  // Owners, admins and reviewers decide milestones; the API enforces this too.
  const claims = useAccessTokenClaims();
  const mayDecideMilestone = canRecordMilestoneDecision(claims?.role);
  // Viewers are read-only; the API rejects their writes, so don't offer forms that will fail.
  const readOnly = claims?.role === "viewer";
  const blockedByReadiness = detail?.readiness_status === "not_ready";

  // Verify, static audit, runtime probe, shareable report & filter state
  const [verifying, setVerifying] = useState(false);
  const [auditing, setAuditing] = useState(false);
  const [runtimeAuditing, setRuntimeAuditing] = useState(false);
  const [publishingReport, setPublishingReport] = useState(false);
  const [publishedReport, setPublishedReport] = useState<AssuranceReport | null>(null);
  const [copiedLink, setCopiedLink] = useState(false);
  const [importingTickets, setImportingTickets] = useState(false);
  const [importNotice, setImportNotice] = useState<string | null>(null);
  const [runtimeUrl, setRuntimeUrl] = useState("");
  const [runtimePaths, setRuntimePaths] = useState("");
  const [confirmNonProd, setConfirmNonProd] = useState(false);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [severityFilter, setSeverityFilter] = useState<SeverityFilter>("all");
  const [methodFilter, setMethodFilter] = useState<MethodFilter>("all");
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});

  // Add requirement inline form
  const [newReqTitle, setNewReqTitle] = useState("");
  const [newReqDesc, setNewReqDesc] = useState("");
  const [newReqCategory, setNewReqCategory] = useState("general");
  const [addingReq, setAddingReq] = useState(false);

  // Edit requirement inline
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editDesc, setEditDesc] = useState("");

  const loadProjects = useCallback(async () => {
    if (!repoId) return;
    setLoadingList(true);
    setError(null);
    setSelectedId(null);
    setDetail(null);
    try {
      const list = await api.listAssuranceProjects(repoId);
      setProjects(list);
      if (list.length > 0) {
        // Deep link from the overview's risk list: /assurance?project=<id>
        const wanted = new URLSearchParams(window.location.search).get("project");
        setSelectedId(list.find((p) => p.id === wanted)?.id ?? list[0].id);
      }
    } catch {
      setError("Couldn't load requirement audits for this repository.");
    } finally {
      setLoadingList(false);
    }
  }, [repoId]);

  const loadDetail = useCallback(async (projectId: string) => {
    setLoadingDetail(true);
    setActionError(null);
    try {
      const d = await api.getAssuranceProject(projectId);
      setDetail(d);
      setRuntimeUrl(d.staging_url ?? "");
      setConfirmNonProd(false);
      setPublishedReport(null);
      setCopiedLink(false);
      setImportNotice(null);
      setDecisionNotes(d.approval_notes ?? "");
    } catch {
      setActionError("Couldn't load audit project details.");
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      loadProjects();
    });
  }, [loadProjects]);

  useEffect(() => {
    if (!selectedId) return;
    queueMicrotask(() => {
      loadDetail(selectedId);
    });
  }, [selectedId, loadDetail]);

  async function handleCreateProject() {
    if (!repoId || !projName.trim()) return;
    setCreating(true);
    setActionError(null);
    try {
      const created = await api.createAssuranceProject({
        repo_id: repoId,
        name: projName.trim(),
        staging_url: stagingUrl.trim() || null,
        contractor_name: contractorName.trim() || null,
        milestone_name: milestoneName.trim() || null,
        milestone_amount_usd: milestoneAmount.trim() ? Number(milestoneAmount) : null,
        contract_value_usd: contractValue.trim() ? Number(contractValue) : null,
        spec_markdown: specMarkdown.trim() || null,
        auto_extract: true,
      });
      setProjName("");
      setStagingUrl("");
      setContractorName("");
      setMilestoneName("");
      setMilestoneAmount("");
      setContractValue("");
      setSpecMarkdown("");
      setCreateOpen(false);
      setProjects((prev) => [created, ...prev]);
      setSelectedId(created.id);
      setDetail(created);
    } catch {
      setActionError("Couldn't create requirement audit project.");
    } finally {
      setCreating(false);
    }
  }

  async function handleVerify() {
    if (!detail) return;
    setVerifying(true);
    setActionError(null);
    try {
      const updated = await api.verifyAssuranceProject(detail.id);
      setDetail(updated);
      setProjects((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
    } catch (e) {
      setActionError(apiErrorDetail(e, "Verification run failed — try again in a moment."));
    } finally {
      setVerifying(false);
    }
  }

  async function handleRunStaticAudit() {
    if (!detail) return;
    setAuditing(true);
    setActionError(null);
    try {
      const updated = await api.auditAssuranceProject(detail.id);
      setDetail(updated);
      setProjects((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
    } catch {
      setActionError("Static application audit failed — try again in a moment.");
    } finally {
      setAuditing(false);
    }
  }

  async function handleRunRuntimeAudit() {
    if (!detail || !confirmNonProd || !runtimeUrl.trim()) return;
    setRuntimeAuditing(true);
    setActionError(null);
    try {
      const parsedPaths = runtimePaths
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const updated = await api.runRuntimeAudit(detail.id, {
        staging_url: runtimeUrl.trim(),
        probe_paths: parsedPaths,
        confirm_non_production: true,
      });
      setDetail(updated);
      setProjects((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
    } catch (err) {
      setActionError(apiErrorDetail(err, "Runtime staging probe failed."));
    } finally {
      setRuntimeAuditing(false);
    }
  }

  async function handlePublishClientReport() {
    if (!detail) return;
    setPublishingReport(true);
    setActionError(null);
    setCopiedLink(false);
    try {
      const rep = await api.publishAssuranceReport(detail.id, 30);
      setPublishedReport(rep);
    } catch {
      setActionError("Couldn't publish shareable client assurance report.");
    } finally {
      setPublishingReport(false);
    }
  }

  function handleCopyPortalLink() {
    if (!publishedReport) return;
    const url =
      typeof window !== "undefined"
        ? `${window.location.origin}${publishedReport.portal_path}`
        : publishedReport.portal_path;
    navigator.clipboard?.writeText(url).catch(() => {});
    setCopiedLink(true);
  }

  async function handleImportTickets() {
    if (!detail) return;
    setImportingTickets(true);
    setActionError(null);
    setImportNotice(null);
    try {
      const res = await api.importProjectTickets(detail.id);
      setDetail(res.project);
      setProjects((prev) => prev.map((p) => (p.id === res.project.id ? res.project : p)));
      if (res.imported_count > 0) {
        setImportNotice(
          `Added ${res.imported_count} Jira/Linear ticket(s) to a draft requirements version. Review and confirm it below before they count${
            res.skipped_count > 0 ? ` (${res.skipped_count} already imported or awaiting review skipped)` : ""
          }.`,
        );
      } else if (res.skipped_count > 0) {
        setImportNotice(`All ${res.skipped_count} synced Jira/Linear ticket(s) are already in this audit or awaiting review.`);
      } else {
        setImportNotice("No synced Jira or Linear tickets found for this repository yet.");
      }
    } catch {
      setActionError("Couldn't import Jira/Linear tickets for this repository.");
    } finally {
      setImportingTickets(false);
    }
  }

  async function handleMilestoneDecision(decision: "approved" | "changes_requested" | "disputed") {
    if (!detail) return;
    setSavingDecision(true);
    setActionError(null);
    try {
      const updated = await api.recordMilestoneDecision(detail.id, {
        decision,
        notes: decisionNotes.trim(),
        override_blockers: decision === "approved" && overrideBlockers,
      });
      setOverrideBlockers(false);
      setDetail(updated);
      setProjects((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
    } catch (err) {
      const forbidden = err instanceof Error && /failed: 403/.test(err.message);
      setActionError(
        forbidden
          ? "Only reviewers, admins and owners can record a milestone decision."
          : apiErrorDetail(err, "Couldn't record milestone sign-off decision."),
      );
    } finally {
      setSavingDecision(false);
    }
  }

  async function handleAddRequirement() {
    if (!detail || !newReqTitle.trim()) return;
    setAddingReq(true);
    setActionError(null);
    try {
      await api.addProjectRequirement(detail.id, {
        title: newReqTitle.trim(),
        description: newReqDesc.trim(),
        category: newReqCategory,
      });
      setNewReqTitle("");
      setNewReqDesc("");
      await loadDetail(detail.id);
    } catch {
      setActionError("Couldn't add requirement.");
    } finally {
      setAddingReq(false);
    }
  }

  async function handleSaveEdit(reqId: string) {
    if (!detail || !editTitle.trim()) return;
    setActionError(null);
    try {
      await api.updateProjectRequirement(reqId, {
        title: editTitle.trim(),
        description: editDesc.trim(),
      });
      setEditingId(null);
      await loadDetail(detail.id);
    } catch {
      setActionError("Couldn't update requirement.");
    }
  }

  async function handleDeleteRequirement(reqId: string) {
    if (!detail) return;
    setActionError(null);
    try {
      await api.deleteProjectRequirement(reqId);
      await loadDetail(detail.id);
    } catch {
      setActionError("Couldn't delete requirement.");
    }
  }

  const filteredRequirements = useMemo(() => {
    if (!detail) return [];
    if (statusFilter === "all") return detail.requirements;
    return detail.requirements.filter((r) => {
      const st = r.latest_verification?.status ?? "pending";
      return (st === "not_assessed" ? "pending" : st) === statusFilter;
    });
  }, [detail, statusFilter]);

  const filteredFindings = useMemo(() => {
    if (!detail) return [];
    return detail.findings.filter((f) => {
      if (severityFilter !== "all" && f.severity !== severityFilter) return false;
      if (methodFilter !== "all" && f.method !== methodFilter) return false;
      return true;
    });
  }, [detail, severityFilter, methodFilter]);

  function toggleExpand(id: string) {
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));
  }

  function startEdit(req: ProjectRequirement) {
    setEditingId(req.id);
    setEditTitle(req.title);
    setEditDesc(req.description);
  }

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Software Delivery Assurance"
        icon={<FileCheck2 className="h-5 w-5" aria-hidden />}
        title="Requirements & Audits"
        subtitle="Upload a PRD, README, or checklist and independently verify each requirement against real commits, tests, and code evidence."
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <RepoPicker selectedRepoId={repoId} onChange={setRepoId} />
            {repoId && (
              <PrimaryButton onClick={() => setCreateOpen((o) => !o)} className="text-xs">
                <Plus className="h-4 w-4" aria-hidden />
                New Spec Audit
              </PrimaryButton>
            )}
          </div>
        }
      />

      {!repoId && !loadingList && !error && (
        <div className="mt-8">
          <ConnectRepoPrompt context="requirement-to-implementation verification" />
        </div>
      )}

      {createOpen && repoId && (
        <FadeIn className="mt-8">
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--line)] pb-3">
              <div>
                <h2 className="text-sm font-semibold text-[var(--foreground)]">Create Requirement Audit</h2>
                <p className="text-xs text-[var(--text-muted)]">
                  Paste your PRD, checklist, or README below — VeriSprint extracts editable requirements automatically.
                </p>
              </div>
              <SecondaryButton
                onClick={() => {
                  setProjName((n) => n || "Launch Readiness Audit");
                  setSpecMarkdown(SAMPLE_SPEC);
                }}
                className="px-3 py-1.5 text-xs"
              >
                Load sample PRD
              </SecondaryButton>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-[var(--text-dim)]">Audit / Milestone Name</label>
                <Input aria-label="Audit / Milestone Name"
                  className="mt-1.5 w-full"
                  placeholder="e.g. Milestone 2 — Checkout & Auth"
                  value={projName}
                  onChange={(e) => setProjName(e.target.value)}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[var(--text-dim)]">Staging URL (optional)</label>
                <Input aria-label="Staging URL (optional)"
                  className="mt-1.5 w-full"
                  placeholder="https://staging.example.com"
                  value={stagingUrl}
                  onChange={(e) => setStagingUrl(e.target.value)}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[var(--text-dim)]">
                  Contractor / Agency (optional)
                </label>
                <Input aria-label="Contractor / Agency (optional)"
                  className="mt-1.5 w-full"
                  placeholder="e.g. Acme Dev Studio"
                  value={contractorName}
                  onChange={(e) => setContractorName(e.target.value)}
                />
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-xs font-semibold text-[var(--text-dim)]">Milestone ($)</label>
                  <Input aria-label="Milestone ($)"
                    type="number"
                    min="0"
                    className="mt-1.5 w-full"
                    placeholder="1500"
                    value={milestoneAmount}
                    onChange={(e) => setMilestoneAmount(e.target.value)}
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[var(--text-dim)]">Contract ($)</label>
                  <Input aria-label="Contract ($)"
                    type="number"
                    min="0"
                    className="mt-1.5 w-full"
                    placeholder="5000"
                    value={contractValue}
                    onChange={(e) => setContractValue(e.target.value)}
                  />
                </div>
              </div>
            </div>
            <div>
              <label className="block text-xs font-semibold text-[var(--text-dim)]">
                Requirements Spec (Markdown bullets, checklists, or numbered list)
              </label>
              <textarea aria-label="Requirements Spec (Markdown bullets, checklists, or numbered list)"
                rows={6}
                className="mt-1.5 w-full rounded-xl border border-[var(--line-strong)] bg-[var(--surface)] px-3.5 py-2.5 font-mono text-xs text-[var(--foreground)] focus:border-[var(--accent-neon-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-neon)]/25"
                placeholder="- [ ] User registration: Email and password validation&#10;- [ ] Stripe billing: Checkout and webhook persistence"
                value={specMarkdown}
                onChange={(e) => setSpecMarkdown(e.target.value)}
              />
            </div>
            <div className="flex items-center gap-2.5">
              <PrimaryButton onClick={handleCreateProject} disabled={creating || !projName.trim()}>
                {creating ? "Extracting…" : "Create & Extract Requirements"}
              </PrimaryButton>
              <SecondaryButton onClick={() => setCreateOpen(false)}>Cancel</SecondaryButton>
            </div>
          </Card>
        </FadeIn>
      )}

      {actionError && (
        <div className="mt-6">
          <ErrorState title="Assurance action failed" message={actionError} />
        </div>
      )}

      {loadingList && (
        <div className="mt-8">
          <StatGridSkeleton count={3} />
        </div>
      )}

      {!loadingList && error && (
        <div className="mt-8">
          <ErrorState title="Couldn't load audits" message={error} onRetry={loadProjects} />
        </div>
      )}

      {!loadingList && !error && repoId && projects.length === 0 && !createOpen && (
        <div className="mt-8">
          <EmptyState
            icon={<FileCheck2 className="h-5 w-5" aria-hidden />}
            title="No requirement audits yet"
            body="Create your first Spec Audit above by pasting a PRD, README, or milestone checklist to verify what's actually built in this repository."
            action={
              <PrimaryButton onClick={() => setCreateOpen(true)} className="text-xs">
                <Plus className="h-4 w-4" aria-hidden />
                New Spec Audit
              </PrimaryButton>
            }
          />
        </div>
      )}

      {!loadingList && projects.length > 0 && (
        <div className="mt-8 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <Select
                aria-label="Select assurance project"
                value={selectedId ?? ""}
                onChange={(e) => setSelectedId(e.target.value)}
              >
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.coverage.coverage_pct}% coverage)
                  </option>
                ))}
              </Select>
              {detail?.staging_url && (
                <span className="font-mono text-xs text-[var(--text-dim)]">Staging: {detail.staging_url}</span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {/* Sharing outside the workspace is a reviewer/admin decision; the API enforces the same roles. */}
              {mayDecideMilestone && (
                <SecondaryButton onClick={handlePublishClientReport} disabled={publishingReport || !detail}>
                  <Share2 className="h-4 w-4" aria-hidden />
                  {publishingReport ? "Publishing…" : "Publish Client Report"}
                </SecondaryButton>
              )}
              <SecondaryButton onClick={handleRunStaticAudit} disabled={auditing || !detail}>
                <ShieldAlert className="h-4 w-4" aria-hidden />
                {auditing ? "Scanning Repository…" : "Run Static Audit"}
              </SecondaryButton>
              <PrimaryButton onClick={handleVerify} disabled={verifying || !detail || detail.requirements.length === 0}>
                <Play className="h-4 w-4" aria-hidden />
                {verifying ? "Verifying Repository…" : "Run Verification"}
              </PrimaryButton>
            </div>
          </div>

          {loadingDetail && !detail && <PanelGridSkeleton count={2} />}

          {publishedReport && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#b9d9e0] bg-[#f2f9fb] px-4 py-3.5 text-xs text-[#014251]">
              <div className="min-w-0 flex-1">
                <p className="font-semibold">Shareable Client Assurance Report Published</p>
                <p className="mt-0.5 truncate font-mono text-[11px] text-[var(--text-muted)]">
                  {publishedReport.portal_path}
                  {publishedReport.expires_at
                    ? ` · expires ${new Date(publishedReport.expires_at).toLocaleDateString()}`
                    : ""}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <SecondaryButton onClick={handleCopyPortalLink} className="px-3 py-1.5 text-xs">
                  <Copy className="h-3.5 w-3.5" aria-hidden />
                  {copiedLink ? "Copied Link" : "Copy Link"}
                </SecondaryButton>
                <a
                  href={publishedReport.portal_path}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#014251] px-3.5 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#025568]"
                >
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                  Open / Print PDF
                </a>
              </div>
            </div>
          )}

          {detail && (
            <>
              <FadeIn>
                <div className="rounded-2xl border border-[#232734] bg-[#111318] p-6 text-white shadow-lg">
                  <div className="flex flex-wrap items-center justify-between gap-6">
                    <div className="flex items-center gap-5">
                      <ConfidenceRing
                        score={detail.coverage.total > 0 ? Math.round(detail.coverage.coverage_pct) : null}
                        size={96}
                        label="Coverage"
                        dark
                      />
                      <div>
                        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                          Requirement Coverage Report
                        </span>
                        <h2 className="mt-2 text-lg font-semibold tracking-tight text-white">{detail.name}</h2>
                        <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-400">
                          Method: <strong className="text-slate-200">Static repository evidence</strong> (commits, file
                          paths, and test signals). Runtime execution is not tested yet.
                        </p>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <div className="rounded-xl border border-white/10 bg-white/5 px-3.5 py-2.5">
                        <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">Verified</p>
                        <p className="mt-1 font-mono text-xl font-bold tabular-nums text-emerald-400">
                          {detail.coverage.verified}
                        </p>
                      </div>
                      <div className="rounded-xl border border-white/10 bg-white/5 px-3.5 py-2.5">
                        <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">Partial</p>
                        <p className="mt-1 font-mono text-xl font-bold tabular-nums text-amber-300">
                          {detail.coverage.partial}
                        </p>
                      </div>
                      <div className="rounded-xl border border-white/10 bg-white/5 px-3.5 py-2.5">
                        <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">Missing</p>
                        <p className="mt-1 font-mono text-xl font-bold tabular-nums text-rose-400">
                          {detail.coverage.missing}
                        </p>
                      </div>
                      <div className="rounded-xl border border-white/10 bg-white/5 px-3.5 py-2.5">
                        <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">Pending</p>
                        <p className="mt-1 font-mono text-xl font-bold tabular-nums text-slate-300">
                          {detail.coverage.pending}
                        </p>
                      </div>
                    </div>
                  </div>

                  {detail.coverage.total > 0 && (
                    <div className="mt-5 flex h-2.5 w-full overflow-hidden rounded-full bg-white/10">
                      {detail.coverage.verified > 0 && (
                        <div
                          className="h-full bg-emerald-400 transition-all duration-500"
                          style={{ width: `${(detail.coverage.verified / detail.coverage.total) * 100}%` }}
                        />
                      )}
                      {detail.coverage.partial > 0 && (
                        <div
                          className="h-full bg-amber-400 transition-all duration-500"
                          style={{ width: `${(detail.coverage.partial / detail.coverage.total) * 100}%` }}
                        />
                      )}
                      {detail.coverage.missing > 0 && (
                        <div
                          className="h-full bg-rose-500 transition-all duration-500"
                          style={{ width: `${(detail.coverage.missing / detail.coverage.total) * 100}%` }}
                        />
                      )}
                    </div>
                  )}

                  {detail.cost_summary && detail.cost_summary.total_runs > 0 && (
                    <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-white/10 pt-3 font-mono text-[11px] text-slate-400">
                      <span>Audit runs: {detail.cost_summary.total_runs}</span>
                      <span>Compute: {detail.cost_summary.total_duration_ms}ms</span>
                      <span>LLM tokens: {detail.cost_summary.total_llm_tokens.toLocaleString()}</span>
                      <span>Est. cost: ${detail.cost_summary.total_estimated_cost_usd.toFixed(4)}</span>
                      {detail.cost_summary.monthly_runs_limit != null && (
                        <span>
                          Monthly quota: {detail.cost_summary.monthly_runs_used ?? 0}/{detail.cost_summary.monthly_runs_limit}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              </FadeIn>

              {detail.latest_run?.status === "stopped_budget" && (
                <div role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  <p className="font-semibold">
                    Last run stopped early: monthly budget reached ({detail.latest_run.items_completed} of{" "}
                    {detail.latest_run.items_planned} {detail.latest_run.run_type === "runtime_probe" ? "probes" : "checks"} done)
                  </p>
                  <p className="mt-0.5">{detail.latest_run.stop_reason}</p>
                  <p className="mt-0.5">Results not reached keep their earlier values. Upgrade or wait for next month to finish.</p>
                </div>
              )}

              {detail.latest_regression?.has_previous_snapshot && (
                <div
                  className={`flex flex-wrap items-start justify-between gap-3 rounded-2xl border px-4 py-3.5 text-xs ${
                    detail.latest_regression.has_regression
                      ? "border-rose-200 bg-rose-50/90 text-rose-950"
                      : "border-emerald-200 bg-emerald-50/70 text-emerald-900"
                  }`}
                >
                  <div className="flex items-start gap-2.5">
                    {detail.latest_regression.has_regression ? (
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" aria-hidden />
                    ) : (
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" aria-hidden />
                    )}
                    <div>
                      <p className="font-semibold">
                        {detail.latest_regression.has_regression
                          ? "Continuous Assurance Regression Detected"
                          : "Continuous Assurance Stable"}
                      </p>
                      <p className="mt-0.5 leading-relaxed">{detail.latest_regression.summary}</p>
                    </div>
                  </div>
                  <span className="rounded-md border border-current/20 bg-white/70 px-2 py-0.5 font-mono text-[11px] font-semibold">
                    Coverage Δ {detail.latest_regression.coverage_delta_pct >= 0 ? "+" : ""}
                    {detail.latest_regression.coverage_delta_pct}%
                  </span>
                </div>
              )}

              <BaselineReview
                projectId={detail.id}
                baselines={detail.baselines ?? []}
                canConfirm={canRecordMilestoneDecision(claims?.role)}
                readOnly={readOnly}
                onChanged={() => loadDetail(detail.id)}
              />

              <MilestonesPanel projectId={detail.id} role={claims?.role} />

              {repoId && <PrChecksPanel repoId={repoId} />}

              <Card className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="inline-flex flex-wrap items-center gap-1 rounded-full border border-[var(--line)] bg-[#fafbfd] p-1">
                    {(
                      [
                        { id: "all", label: `All (${detail.coverage.total})` },
                        { id: "verified", label: `Verified (${detail.coverage.verified})` },
                        { id: "partial", label: `Partial (${detail.coverage.partial})` },
                        ...(detail.coverage.contradicted
                          ? [{ id: "contradicted", label: `Contradicted (${detail.coverage.contradicted})` }]
                          : []),
                        { id: "missing", label: `Missing (${detail.coverage.missing})` },
                        ...(detail.coverage.inconclusive
                          ? [{ id: "inconclusive", label: `Inconclusive (${detail.coverage.inconclusive})` }]
                          : []),
                        { id: "pending", label: `Pending (${detail.coverage.pending})` },
                      ] as { id: StatusFilter; label: string }[]
                    ).map((tab) => (
                      <button
                        key={tab.id}
                        type="button"
                        onClick={() => setStatusFilter(tab.id)}
                        className={`rounded-full px-3 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                          statusFilter === tab.id
                            ? "bg-[#014251] text-white"
                            : "text-[var(--text-muted)] hover:bg-white hover:text-[var(--foreground)]"
                        }`}
                      >
                        {tab.label}
                      </button>
                    ))}
                  </div>
                  <SecondaryButton
                    onClick={handleImportTickets}
                    disabled={importingTickets}
                    className="px-3.5 py-1.5 text-xs"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden />
                    {importingTickets ? "Importing…" : "Import Jira / Linear Tickets"}
                  </SecondaryButton>
                </div>

                {importNotice && (
                  <div className="rounded-xl border border-[#b9d9e0] bg-[#f2f9fb] px-3.5 py-2.5 text-xs font-medium text-[#014251]">
                    {importNotice}
                  </div>
                )}

                {readOnly ? (
                  <p role="note" className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3 text-xs text-[var(--muted)]">
                    You have read-only access. Ask a workspace admin to add or change requirements.
                  </p>
                ) : (
                <div className="grid gap-2.5 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3.5 sm:grid-cols-[1.2fr_1.4fr_auto_auto]">
                  <Input
                    placeholder="Add requirement title…"
                    value={newReqTitle}
                    onChange={(e) => setNewReqTitle(e.target.value)}
                    className="bg-white text-xs"
                  />
                  <Input
                    placeholder="Acceptance criteria / expected behavior…"
                    value={newReqDesc}
                    onChange={(e) => setNewReqDesc(e.target.value)}
                    className="bg-white text-xs"
                  />
                  <Select
                    aria-label="Requirement category"
                    value={newReqCategory}
                    onChange={(e) => setNewReqCategory(e.target.value)}
                    className="bg-white text-xs"
                  >
                    <option value="general">General</option>
                    <option value="auth">Auth</option>
                    <option value="billing">Billing</option>
                    <option value="api">API</option>
                    <option value="ui">UI</option>
                    <option value="data">Data</option>
                    <option value="security">Security</option>
                  </Select>
                  <SecondaryButton
                    onClick={handleAddRequirement}
                    disabled={addingReq || !newReqTitle.trim()}
                    className="px-4 py-2 text-xs"
                  >
                    <Plus className="h-3.5 w-3.5" aria-hidden />
                    Add
                  </SecondaryButton>
                </div>
                )}

                {filteredRequirements.length === 0 ? (
                  <EmptyState
                    icon={<ShieldCheck className="h-5 w-5" aria-hidden />}
                    title="No requirements in this view"
                    body="Add a requirement above or switch back to All."
                  />
                ) : (
                  <StaggerGroup className="space-y-2.5">
                    {filteredRequirements.map((req) => {
                      const ver = req.latest_verification;
                      const statusKey = ver?.status ?? "pending";
                      const badge = STATUS_BADGE[statusKey] ?? STATUS_BADGE.pending;
                      const isExpanded = !!expandedIds[req.id];
                      const isEditing = editingId === req.id;

                      return (
                        <StaggerItem key={req.id}>
                          <div className="rounded-xl border border-[var(--line)] bg-white p-4 transition-colors hover:border-[#cde0e4]">
                            {isEditing ? (
                              <div className="space-y-2.5">
                                <Input
                                  value={editTitle}
                                  onChange={(e) => setEditTitle(e.target.value)}
                                  className="w-full text-sm"
                                />
                                <Input
                                  value={editDesc}
                                  onChange={(e) => setEditDesc(e.target.value)}
                                  className="w-full text-xs"
                                />
                                <div className="flex gap-2">
                                  <PrimaryButton onClick={() => handleSaveEdit(req.id)} className="px-3.5 py-1.5 text-xs">
                                    Save
                                  </PrimaryButton>
                                  <SecondaryButton onClick={() => setEditingId(null)} className="px-3.5 py-1.5 text-xs">
                                    Cancel
                                  </SecondaryButton>
                                </div>
                              </div>
                            ) : (
                              <>
                                <div className="flex flex-wrap items-start justify-between gap-3">
                                  <div className="min-w-0 flex-1">
                                    <div className="flex flex-wrap items-center gap-2">
                                      <span className="rounded-md border border-[var(--line)] bg-[#fafbfd] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#014251]">
                                        {req.key}
                                      </span>
                                      <Badge tone={badge.tone}>
                                        {statusKey === "verified"
                                          ? VERIFIED_LABEL[ver?.evidence_level ?? "unassessed"] ?? VERIFIED_LABEL.unassessed
                                          : badge.label}
                                      </Badge>
                                      <Badge>{req.category}</Badge>
                                      {req.source_ref?.startsWith("TICKET:") && (
                                        <span className="rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-indigo-700">
                                          {req.source_ref.slice(7)}
                                        </span>
                                      )}
                                      {ver && ver.status !== "not_assessed" && (
                                        <span className="font-mono text-xs font-semibold text-[var(--text-muted)]">
                                          {ver.score}/100 · {ver.confidence_band} confidence
                                        </span>
                                      )}
                                      {ver && ver.status !== "not_assessed" && (
                                        <span
                                          title={(EVIDENCE_LEVEL[ver.evidence_level ?? "unassessed"] ?? EVIDENCE_LEVEL.unassessed).detail}
                                          data-testid={`evidence-level-${req.key}`}
                                        >
                                          <Badge tone={(EVIDENCE_LEVEL[ver.evidence_level ?? "unassessed"] ?? EVIDENCE_LEVEL.unassessed).tone}>
                                            {(EVIDENCE_LEVEL[ver.evidence_level ?? "unassessed"] ?? EVIDENCE_LEVEL.unassessed).label}
                                          </Badge>
                                        </span>
                                      )}
                                      {ver?.repository_view === "partial" && ver.status !== "not_assessed" && (
                                        <span title="Only selected files were analysed, so callers, routes and settings outside them are unknown.">
                                          <Badge tone="warning">Partial repository view</Badge>
                                        </span>
                                      )}
                                      {ver?.needs_human_review && ver.status !== "verified" && (
                                        <Badge tone="warning">Human review required</Badge>
                                      )}
                                    </div>
                                    <h3 className="mt-2 text-sm font-semibold text-[var(--foreground)]">{req.title}</h3>
                                    {req.description && req.description !== req.title && (
                                      <p className="mt-0.5 text-xs leading-relaxed text-[var(--text-muted)]">
                                        {req.description}
                                      </p>
                                    )}
                                  </div>

                                  <div className="flex items-center gap-1.5">
                                    <button
                                      type="button"
                                      onClick={() => startEdit(req)}
                                      aria-label={`Edit ${req.key}`}
                                      className="rounded-lg p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)] cursor-pointer"
                                    >
                                      <Pencil className="h-3.5 w-3.5" aria-hidden />
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => handleDeleteRequirement(req.id)}
                                      aria-label={`Delete ${req.key}`}
                                      className="rounded-lg p-1.5 text-[var(--text-dim)] hover:bg-rose-50 hover:text-rose-600 cursor-pointer"
                                    >
                                      <Trash2 className="h-3.5 w-3.5" aria-hidden />
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => toggleExpand(req.id)}
                                      aria-label={`Toggle evidence for ${req.key}`}
                                      className="inline-flex items-center gap-1 rounded-lg border border-[var(--line)] bg-[#fafbfd] px-2.5 py-1 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--foreground)] cursor-pointer"
                                    >
                                      Evidence
                                      {isExpanded ? (
                                        <ChevronUp className="h-3.5 w-3.5" aria-hidden />
                                      ) : (
                                        <ChevronDown className="h-3.5 w-3.5" aria-hidden />
                                      )}
                                    </button>
                                  </div>
                                </div>

                                {isExpanded && (
                                  <div className="mt-3.5 space-y-3 border-t border-[var(--line)] pt-3 text-xs">
                                    {!ver ? (
                                      <p className="text-[var(--text-dim)]">
                                        Not verified yet — click <strong>Run Verification</strong> above to check this
                                        requirement against repository commits and tests.
                                      </p>
                                    ) : (
                                      <>
                                        <p className="leading-relaxed text-[var(--text-muted)]">{ver.rationale}</p>
                                        {(ver.criteria_evidence?.length ?? 0) > 0 && (
                                          <div>
                                            <p className="mb-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                                              Evidence by criterion
                                            </p>
                                            <ul className="space-y-1.5">
                                              {ver.criteria_evidence!.map((c) => {
                                                const lvl = EVIDENCE_LEVEL[c.evidence_level] ?? EVIDENCE_LEVEL.none;
                                                return (
                                                  <li
                                                    key={c.index}
                                                    className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-[var(--line)] bg-[#fafbfd] px-2.5 py-1.5"
                                                  >
                                                    <span className="min-w-0 flex-1 text-[var(--foreground)]">
                                                      {c.text}
                                                      {!c.mandatory && (
                                                        <span className="ml-1 text-[var(--text-dim)]">(optional)</span>
                                                      )}
                                                      <span className="block text-[11px] text-[var(--text-dim)]">
                                                        {c.status.replace(/_/g, " ")} · {RELEVANCE_LABEL[c.relevance] ?? c.relevance}
                                                      </span>
                                                    </span>
                                                    <span title={lvl.detail}>
                                                      <Badge tone={lvl.tone}>{lvl.label}</Badge>
                                                    </span>
                                                  </li>
                                                );
                                              })}
                                            </ul>
                                          </div>
                                        )}
                                        {ver.needs_human_review && (ver.review_reasons?.length ?? 0) > 0 && (
                                          <div className="rounded-xl border border-[var(--line)] bg-white p-3">
                                            <p className="mb-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                                              Why a person needs to review this
                                            </p>
                                            <ul className="space-y-0.5 text-[var(--text-muted)]">
                                              {ver.review_reasons!.map((r) => (
                                                <li key={r}>• {r}</li>
                                              ))}
                                            </ul>
                                          </div>
                                        )}
                                        {ver.matched_files.length > 0 && (
                                          <div>
                                            <p className="mb-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                                              Matched Files ({ver.matched_files.length})
                                            </p>
                                            <div className="flex flex-wrap gap-1.5">
                                              {ver.matched_files.map((file) => (
                                                <span
                                                  key={file}
                                                  className="inline-flex items-center gap-1 rounded-md border border-[var(--line)] bg-[#fafbfd] px-2 py-0.5 font-mono text-[11px] text-[var(--foreground)]"
                                                >
                                                  <FileCode2 className="h-3 w-3 text-[#014251]" aria-hidden />
                                                  {file}
                                                </span>
                                              ))}
                                            </div>
                                          </div>
                                        )}
                                        {ver.gaps.length > 0 && (
                                          <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3">
                                            <p className="mb-1.5 flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-amber-900">
                                              {statusKey === "missing" ? (
                                                <XCircle className="h-3.5 w-3.5 text-rose-600" aria-hidden />
                                              ) : (
                                                <AlertTriangle className="h-3.5 w-3.5 text-amber-600" aria-hidden />
                                              )}
                                              Detected Gaps
                                            </p>
                                            <ul className="space-y-1 text-amber-950">
                                              {ver.gaps.map((gap) => (
                                                <li key={gap}>• {gap}</li>
                                              ))}
                                            </ul>
                                          </div>
                                        )}
                                        {ver.gaps.length === 0 && statusKey === "verified" && (
                                          <p className="inline-flex items-center gap-1.5 font-medium text-emerald-700">
                                            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />
                                            {ver.evidence_level && ver.evidence_level !== "unassessed"
                                              ? `Every mandatory criterion has evidence. Strongest level reached by all: ${(EVIDENCE_LEVEL[ver.evidence_level] ?? EVIDENCE_LEVEL.none).label.toLowerCase()}.`
                                              : "No static implementation or test-evidence gaps detected."}
                                          </p>
                                        )}
                                      </>
                                    )}
                                  </div>
                                )}
                              </>
                            )}
                          </div>
                        </StaggerItem>
                      );
                    })}
                  </StaggerGroup>
                )}
              </Card>

              <Card className="space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--line)] pb-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-sm font-semibold text-[var(--foreground)]">Static Application Audit</h2>
                      <Badge tone={(READINESS_BADGE[detail.readiness_status] ?? READINESS_BADGE.not_audited).tone}>
                        {(READINESS_BADGE[detail.readiness_status] ?? READINESS_BADGE.not_audited).label}
                      </Badge>
                      <span className="rounded-md border border-[var(--line)] bg-[#fafbfd] px-2 py-0.5 font-mono text-[10px] font-semibold text-[var(--text-dim)]">
                        static_scan
                      </span>
                      {detail.last_runtime_audited_at && (
                        <span className="rounded-md border border-sky-200 bg-sky-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-sky-700">
                          runtime_probe
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-[var(--text-muted)]">
                      Deterministic static scan over stored diffs, code evidence, and PR reviews — plus opt-in,
                      sandboxed read-only HTTP runtime probes against a confirmed staging URL.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 font-mono text-xs font-semibold text-rose-700">
                      Critical: {detail.finding_counts.critical}
                    </span>
                    <span className="rounded-lg border border-orange-200 bg-orange-50 px-2.5 py-1 font-mono text-xs font-semibold text-orange-700">
                      High: {detail.finding_counts.high}
                    </span>
                    <span className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 font-mono text-xs font-semibold text-amber-800">
                      Medium: {detail.finding_counts.medium}
                    </span>
                    <span className="rounded-lg border border-[var(--line)] bg-[#fafbfd] px-2.5 py-1 font-mono text-xs font-semibold text-[var(--text-muted)]">
                      Low: {detail.finding_counts.low}
                    </span>
                  </div>
                </div>

                <div className="space-y-3 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Globe className="h-4 w-4 text-[#014251]" aria-hidden />
                      <h3 className="text-xs font-semibold text-[var(--foreground)]">
                        Opt-in Runtime Staging Probe (Sandboxed)
                      </h3>
                    </div>
                    <span className="font-mono text-[10px] text-[var(--text-dim)]">
                      GET-only · SSRF-blocked · Never runs against prod by default
                    </span>
                  </div>
                  <div className="grid gap-2.5 sm:grid-cols-[1.3fr_1fr_auto]">
                    <Input
                      aria-label="Staging URL for runtime probe"
                      placeholder="https://staging.your-app.com"
                      value={runtimeUrl}
                      onChange={(e) => setRuntimeUrl(e.target.value)}
                      className="bg-white text-xs"
                    />
                    <Input
                      aria-label="Optional routes to probe"
                      placeholder="Extra routes (e.g. /login, /pricing)"
                      value={runtimePaths}
                      onChange={(e) => setRuntimePaths(e.target.value)}
                      className="bg-white text-xs"
                    />
                    <SecondaryButton
                      onClick={handleRunRuntimeAudit}
                      disabled={runtimeAuditing || !confirmNonProd || !runtimeUrl.trim()}
                      className="px-4 py-2 text-xs"
                    >
                      <Globe className="h-3.5 w-3.5" aria-hidden />
                      {runtimeAuditing ? "Probing Staging…" : "Run Runtime Probe"}
                    </SecondaryButton>
                  </div>
                  <label className="flex cursor-pointer items-center gap-2 text-xs text-[var(--text-muted)]">
                    <input
                      type="checkbox"
                      checked={confirmNonProd}
                      onChange={(e) => setConfirmNonProd(e.target.checked)}
                      className="h-3.5 w-3.5 rounded border-[var(--line-strong)] accent-[#014251]"
                    />
                    I confirm this is a non-production staging URL safe for read-only HTTP probes.
                  </label>
                </div>

                {detail.readiness_status === "not_audited" ? (
                  <EmptyState
                    icon={<ShieldAlert className="h-5 w-5" aria-hidden />}
                    title="Static application audit has not been run yet"
                    body="Click Run Static Audit above to scan indexed diffs, code evidence, and merged pull requests for placeholders, leaked credentials, missing tests, and unreviewed changes."
                    action={
                      <SecondaryButton onClick={handleRunStaticAudit} disabled={auditing} className="text-xs">
                        <ShieldAlert className="h-4 w-4" aria-hidden />
                        {auditing ? "Scanning Repository…" : "Run Static Audit"}
                      </SecondaryButton>
                    }
                  />
                ) : (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="inline-flex flex-wrap items-center gap-1 rounded-full border border-[var(--line)] bg-[#fafbfd] p-1">
                        {(
                          [
                            { id: "all", label: `All (${detail.finding_counts.total})` },
                            { id: "critical", label: `Critical (${detail.finding_counts.critical})` },
                            { id: "high", label: `High (${detail.finding_counts.high})` },
                            { id: "medium", label: `Medium (${detail.finding_counts.medium})` },
                            { id: "low", label: `Low (${detail.finding_counts.low})` },
                          ] as { id: SeverityFilter; label: string }[]
                        ).map((tab) => (
                          <button
                            key={tab.id}
                            type="button"
                            onClick={() => setSeverityFilter(tab.id)}
                            className={`rounded-full px-3 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                              severityFilter === tab.id
                                ? "bg-[#014251] text-white"
                                : "text-[var(--text-muted)] hover:bg-white hover:text-[var(--foreground)]"
                            }`}
                          >
                            {tab.label}
                          </button>
                        ))}
                      </div>
                      <div className="inline-flex flex-wrap items-center gap-1 rounded-full border border-[var(--line)] bg-[#fafbfd] p-1">
                        {(
                          [
                            { id: "all", label: "All Methods" },
                            { id: "static_scan", label: "Static Scan" },
                            { id: "runtime_probe", label: "Runtime Probe" },
                          ] as { id: MethodFilter; label: string }[]
                        ).map((tab) => (
                          <button
                            key={tab.id}
                            type="button"
                            onClick={() => setMethodFilter(tab.id)}
                            className={`rounded-full px-3 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                              methodFilter === tab.id
                                ? "bg-[#014251] text-white"
                                : "text-[var(--text-muted)] hover:bg-white hover:text-[var(--foreground)]"
                            }`}
                          >
                            {tab.label}
                          </button>
                        ))}
                      </div>
                    </div>

                    {filteredFindings.length === 0 ? (
                      <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-xs font-medium text-emerald-800">
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden />
                        {detail.finding_counts.total === 0
                          ? "No static issues detected in indexed diffs or evidence items. Runtime checks are still recommended before release."
                          : "No findings match the selected severity filter."}
                      </div>
                    ) : (
                      <div className="space-y-2.5">
                        {filteredFindings.map((finding) => {
                          const sev = SEVERITY_BADGE[finding.severity] ?? SEVERITY_BADGE.low;
                          return (
                            <div
                              key={finding.id}
                              className="rounded-xl border border-[var(--line)] bg-white p-4 transition-colors hover:border-[#cde0e4]"
                            >
                              <div className="flex flex-wrap items-center gap-2">
                                <Badge tone={sev.tone}>{sev.label}</Badge>
                                <Badge>{CATEGORY_LABEL[finding.category] ?? finding.category}</Badge>
                                <span className="rounded-md border border-[var(--line)] bg-[#fafbfd] px-2 py-0.5 font-mono text-[10px] text-[var(--text-dim)]">
                                  {finding.method}
                                </span>
                                {finding.file_path && (
                                  <span className="inline-flex items-center gap-1 rounded-md border border-[var(--line)] bg-[#fafbfd] px-2 py-0.5 font-mono text-[11px] text-[var(--foreground)]">
                                    <FileCode2 className="h-3 w-3 text-[#014251]" aria-hidden />
                                    {finding.file_path}
                                  </span>
                                )}
                                {finding.evidence_ref && (
                                  <span className="font-mono text-[11px] text-[var(--text-dim)]">
                                    ref: {finding.evidence_ref}
                                  </span>
                                )}
                                {(finding.reopened_count ?? 0) > 0 && (
                                  <span className="rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
                                    Reopened{finding.reopened_count! > 1 ? ` ${finding.reopened_count} times` : ""}
                                  </span>
                                )}
                                {finding.first_seen_at && (
                                  <span className="text-[11px] text-[var(--text-dim)]">
                                    first seen {new Date(finding.first_seen_at).toLocaleDateString()}
                                  </span>
                                )}
                              </div>
                              <h3 className="mt-2 text-sm font-semibold text-[var(--foreground)]">{finding.title}</h3>
                              <p className="mt-0.5 text-xs leading-relaxed text-[var(--text-muted)]">
                                {finding.description}
                              </p>
                              <p className="mt-2 rounded-lg border border-[var(--line)] bg-[#fafbfd] px-3 py-2 text-xs text-[var(--foreground)]">
                                <span className="font-semibold text-[#014251]">Recommended fix: </span>
                                {finding.recommendation}
                              </p>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </>
                )}

                {detail.audit_dimensions && detail.audit_dimensions.length > 0 && (
                  <div className="space-y-2.5 border-t border-[var(--line)] pt-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="text-xs font-semibold text-[var(--foreground)]">
                        12-Dimension Application Audit Scorecard
                      </h3>
                      <span className="font-mono text-[10px] text-[var(--text-dim)]">
                        Frontend · API · UI Actions · Auth · DB · Mocks · Logic · Payments · Routes · Security · Env · Prod
                      </span>
                    </div>
                    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                      {detail.audit_dimensions.map((dim) => {
                        const dbadge = DIMENSION_BADGE[dim.status] ?? DIMENSION_BADGE.not_checked;
                        return (
                          <div
                            key={dim.key}
                            className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3 text-xs"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-[var(--foreground)]">{dim.label}</span>
                              <Badge tone={dbadge.tone}>{dbadge.label}</Badge>
                            </div>
                            <p className="mt-1 text-[11px] leading-relaxed text-[var(--text-muted)]">{dim.summary}</p>
                            <span className="mt-1.5 inline-block font-mono text-[10px] text-[var(--text-dim)]">
                              method: {dim.method}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </Card>

              <Card className="space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--line)] pb-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-sm font-semibold text-[var(--foreground)]">
                        Contractor &amp; Agency Milestone Sign-Off
                      </h2>
                      <Badge
                        tone={
                          (APPROVAL_BADGE[detail.approval_status ?? "pending_review"] ?? APPROVAL_BADGE.pending_review)
                            .tone
                        }
                      >
                        {
                          (APPROVAL_BADGE[detail.approval_status ?? "pending_review"] ?? APPROVAL_BADGE.pending_review)
                            .label
                        }
                      </Badge>
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-[var(--text-muted)]">
                      Independent evidence for human milestone review. VeriSprint never auto-authorizes payment or
                      concludes contractor dishonesty based on an automated score.
                    </p>
                  </div>
                  {(detail.contractor_name || detail.milestone_amount_usd != null) && (
                    <div className="text-right font-mono text-xs text-[var(--foreground)]">
                      {detail.contractor_name && <p className="font-semibold">{detail.contractor_name}</p>}
                      {detail.milestone_amount_usd != null && (
                        <p className="text-[var(--text-muted)]">
                          Milestone: ${detail.milestone_amount_usd.toLocaleString()}
                          {detail.contract_value_usd != null
                            ? ` / $${detail.contract_value_usd.toLocaleString()} contract`
                            : ""}
                        </p>
                      )}
                    </div>
                  )}
                </div>

                {detail.approved_by_email && (
                  <p className="font-mono text-[11px] text-[var(--text-dim)]">
                    Last recorded decision by {detail.approved_by_email}
                    {detail.approved_at ? ` on ${new Date(detail.approved_at).toLocaleString()}` : ""}
                  </p>
                )}

                {!mayDecideMilestone ? (
                  <p className="text-xs text-[var(--text-dim)]">
                    Only reviewers, admins and owners can record a milestone decision. Ask one to review this delivery.
                  </p>
                ) : (
                <>
                {blockedByReadiness && (
                  <div role="note" className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-900">
                    <p className="font-semibold">Readiness is Not Ready</p>
                    <p className="mt-0.5">
                      {detail.finding_counts.critical} critical and {detail.finding_counts.high} high findings are open.
                      Critical failures block readiness whatever the requirement coverage.
                    </p>
                    <label className="mt-2 flex items-center gap-1.5 font-medium">
                      <input type="checkbox" checked={overrideBlockers}
                             onChange={(e) => setOverrideBlockers(e.target.checked)} />
                      Approve anyway: I accept these risks (reason of at least 20 characters required in the notes)
                    </label>
                  </div>
                )}
                <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
                  <Input
                    aria-label="Milestone review notes"
                    placeholder="Add human review notes (e.g. 'Stripe webhook refund still missing — hold milestone release')…"
                    value={decisionNotes}
                    onChange={(e) => setDecisionNotes(e.target.value)}
                    className="bg-white text-xs"
                  />
                  <div className="flex flex-wrap items-center gap-2">
                    <PrimaryButton
                      onClick={() => handleMilestoneDecision("approved")}
                      disabled={savingDecision || (blockedByReadiness && (!overrideBlockers || decisionNotes.trim().length < 20))}
                      className="px-3.5 py-2 text-xs"
                    >
                      Approve Milestone
                    </PrimaryButton>
                    <SecondaryButton
                      onClick={() => handleMilestoneDecision("changes_requested")}
                      disabled={savingDecision}
                      className="px-3.5 py-2 text-xs"
                    >
                      Request Changes
                    </SecondaryButton>
                    <SecondaryButton
                      onClick={() => handleMilestoneDecision("disputed")}
                      disabled={savingDecision}
                      className="px-3.5 py-2 text-xs"
                    >
                      Flag for Review
                    </SecondaryButton>
                  </div>
                </div>
                </>
                )}
              </Card>
            </>
          )}
        </div>
      )}
    </PageContainer>
  );
}
