/**
 * Validated 54-route VeriSprint 2.0 public website registry.
 * Generated from docs/VeriSprint_Public_Website/VeriSprint_Public_Website/{page-content.json,routes.csv,assets/ASSET_MANIFEST.csv}.
 * Do not fabricate claims, metrics, or availability outside this registry and capabilities.ts.
 */

export type PublicationStatus = "published" | "draft_legal" | "gated_p1" | "gated_p2";
export type PageTemplate =
  | "home"
  | "feature"
  | "hub"
  | "solution"
  | "pricing"
  | "form"
  | "report"
  | "article"
  | "docs"
  | "editorial"
  | "status"
  | "trust"
  | "legal";

export interface PageSectionSpec {
  kind: string;
  heading: string;
  copy: string;
}

export interface PageSpec {
  route: string;
  slug: string;
  name: string;
  h1: string;
  desc: string;
  template: PageTemplate;
  priority: "P0" | "P1" | "P2";
  intent: string;
  metaTitle: string;
  metaDescription: string;
  primaryAction: string;
  primaryTarget: string;
  secondaryTarget: string;
  heroAsset: string | null;
  heroAlt: string | null;
  ogImage: string;
  publicationGate: string;
  publicationStatus: PublicationStatus;
  noindex: boolean;
  sections: PageSectionSpec[];
  related: string[];
}

export const ALL_PAGES: readonly PageSpec[] = [
  {
    "route": "/",
    "slug": "home",
    "name": "Home",
    "h1": "Verify software before you ship it.",
    "desc": "Independent software delivery assurance for teams, agencies and AI builders. Turn promises into inspectable evidence from requirements, code and authorized runtime checks.",
    "template": "home",
    "priority": "P0",
    "intent": "software verification platform",
    "metaTitle": "Home | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Independent software delivery assurance for teams, agencies and AI builders. Turn promises into inspectable evidence from requirements, code and authorized runtime checks.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/sample-report",
    "heroAsset": "/marketing/overview.png",
    "heroAlt": "A delivery claim linked to requirements, code and runtime evidence.",
    "ogImage": "/marketing/og/home.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Don't just trust that it's built. Verify it.",
        "copy": "Connect your project, define what was promised, and see what the software demonstrably does. Know what passed, what failed and what remains unverified before approving a release."
      },
      {
        "kind": "proof",
        "heading": "A claim is not evidence.",
        "copy": "\u201cPayments are complete\u201d sounds reassuring. A sandbox transaction that fails tells a different story. Inspect both the claim and the result instead of accepting a confident summary."
      },
      {
        "kind": "grid",
        "heading": "One verification workflow, from requirement to release.",
        "copy": "Application audits: inspect in-scope surfaces. Requirement verification: compare delivered work with agreed criteria. Pull request verification: check claims at a specific revision. Continuous assurance: detect regressions."
      },
      {
        "kind": "steps",
        "heading": "From promise to proof in four steps.",
        "copy": "Connect an authorized repository. Confirm what should work. Run scoped code and runtime checks. Review the evidence and decide what happens next."
      },
      {
        "kind": "split",
        "heading": "See what is complete, partial or still unknown.",
        "copy": "Every verdict should link to observations, revision, scope and limitations. A missing credential is not a pass. A successful build is not proof of a working payment flow."
      },
      {
        "kind": "grid",
        "heading": "Built for people who need confidence in delivery.",
        "copy": "AI builders need validation beyond an agent's summary; agencies need client-ready evidence; founders need milestone visibility; engineering teams need repeatable checks."
      },
      {
        "kind": "split",
        "heading": "Keep the next change honest.",
        "copy": "Use advisory checks on new revisions to re-evaluate claims, surface regressions and retain earlier evidence."
      },
      {
        "kind": "plain",
        "heading": "Trust is earned through transparency.",
        "copy": "Review our methodology, data handling and current controls. Verification is decision support, not a guarantee or certification."
      },
      {
        "kind": "faq",
        "heading": "What should I know before starting?",
        "copy": "Can I use this without a staging URL? Static verification can proceed; runtime remains unverified. Does it fix my code? Findings guide remediation; fixes remain subject to review. Does it certify my app? No."
      },
      {
        "kind": "cta",
        "heading": "Make your next delivery evidence-backed.",
        "copy": "Request a scoped audit or explore an illustrative report before connecting a repository."
      }
    ],
    "related": [
      "/sample-report",
      "/product",
      "/solutions",
      "/pricing",
      "/trust",
      "/how-it-works"
    ]
  },
  {
    "route": "/product",
    "slug": "product",
    "name": "Platform overview",
    "h1": "One evidence layer for software delivery.",
    "desc": "A shared workflow for application audits, requirement verification, PR checks and client sign-off.",
    "template": "feature",
    "priority": "P0",
    "intent": "software delivery assurance",
    "metaTitle": "Platform overview | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "A shared workflow for application audits, requirement verification, PR checks and client sign-off.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/how-it-works",
    "heroAsset": "/marketing/overview.png",
    "heroAlt": "A delivery claim linked to requirements, code and runtime evidence.",
    "ogImage": "/marketing/og/product.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Move from implementation claims to evidence.",
        "copy": "Bring requirements, repository context, authorized runtime observations and reviewer decisions together."
      },
      {
        "kind": "grid",
        "heading": "The verification platform.",
        "copy": "Application Auditor; Requirements; PR verification; Continuous Assurance; Agent verification; Delivery milestones; Reports; Evidence explorer."
      },
      {
        "kind": "steps",
        "heading": "A connected lifecycle.",
        "copy": "Baseline criteria, submit revision, execute scoped checks, review findings, capture decisions, recheck changes."
      },
      {
        "kind": "split",
        "heading": "Understand the scope behind each verdict.",
        "copy": "See tested and blocked surfaces separately; trace observations to their revision instead of hiding gaps in a score."
      },
      {
        "kind": "plain",
        "heading": "Designed to complement your existing workflow.",
        "copy": "Connect supported tools, use approved staging access and retain human decision authority."
      },
      {
        "kind": "cta",
        "heading": "Explore a workflow for your team.",
        "copy": "View how it works or book a scoped walkthrough."
      }
    ],
    "related": [
      "/how-it-works"
    ]
  },
  {
    "route": "/how-it-works",
    "slug": "how-it-works",
    "name": "How it works",
    "h1": "From claim to reproducible evidence.",
    "desc": "Understand exactly how VeriSprint approaches a verification run, what it checks and what it cannot establish.",
    "template": "feature",
    "priority": "P0",
    "intent": "how software verification works",
    "metaTitle": "How it works | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Understand exactly how VeriSprint approaches a verification run, what it checks and what it cannot establish.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/sample-report",
    "heroAsset": "/marketing/workflow.png",
    "heroAlt": "Illustrative workflow from agreed criteria to evidence and human review.",
    "ogImage": "/marketing/og/how-it-works.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "How VeriSprint verifies delivery.",
        "copy": "A versioned requirement and a specific code revision establish the scope of every run."
      },
      {
        "kind": "steps",
        "heading": "Start with what matters.",
        "copy": "Choose the repository/ref, import a specification, confirm ambiguous criteria and agree on authorized test scope and usage budget."
      },
      {
        "kind": "split",
        "heading": "Gather code, tests and observed behavior.",
        "copy": "Inspect relevant code and changes, run configured deterministic checks and execute approved staging journeys where available."
      },
      {
        "kind": "proof",
        "heading": "Separate observations from interpretation.",
        "copy": "Evidence records what was observed. AI helps interpret it; conclusions must point back to evidence and disclose gaps."
      },
      {
        "kind": "grid",
        "heading": "Understand the verdicts.",
        "copy": "Verified: mandatory criteria supported. Partial: only some criteria supported. Contradicted: observed result disproves claim. Missing: scoped search supports absence. Inconclusive: insufficient evidence. Not assessed: not evaluated."
      },
      {
        "kind": "plain",
        "heading": "Review, remediate, recheck.",
        "copy": "A human reviews findings, resolves disputes, and submits a new revision. Prior decisions remain traceable."
      },
      {
        "kind": "cta",
        "heading": "Inspect an example before you connect.",
        "copy": "See how an illustrative report separates scope, evidence and limitations."
      }
    ],
    "related": [
      "/sample-report"
    ]
  },
  {
    "route": "/product/application-auditor",
    "slug": "product--application-auditor",
    "name": "Application auditor",
    "h1": "Audit what your application actually does.",
    "desc": "Inspect in-scope frontend, backend, authentication, persistence and integrations with a clear record of tested and blocked surfaces.",
    "template": "feature",
    "priority": "P0",
    "intent": "AI application audit",
    "metaTitle": "Application auditor | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Inspect in-scope frontend, backend, authentication, persistence and integrations with a clear record of tested and blocked surfaces.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/sample-report",
    "heroAsset": "/marketing/auditor.png",
    "heroAlt": "Fictional audit with supported, contradicted and blocked checks.",
    "ogImage": "/marketing/og/product--application-auditor.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "An audit that goes beyond whether your app builds.",
        "copy": "Define the revision, requirements and authorized environment. Review the planned checks before execution."
      },
      {
        "kind": "grid",
        "heading": "Assess the important surfaces.",
        "copy": "Public and authenticated pages; routes and APIs; forms and actions; permissions and tenant boundaries; database persistence; integrations and configuration."
      },
      {
        "kind": "steps",
        "heading": "From inventory to findings.",
        "copy": "Discover surfaces; confirm risk and scope; run deterministic and permitted runtime checks; consolidate findings and evidence."
      },
      {
        "kind": "proof",
        "heading": "Catch the difference between a button and a working flow.",
        "copy": "A form may display a success message while no record persists. Verify the saved record, retrieval and access boundary where the environment allows."
      },
      {
        "kind": "split",
        "heading": "Know what couldn't be tested.",
        "copy": "Track discovered, attempted, passed, failed, blocked and skipped surfaces. No staging access means no runtime claim."
      },
      {
        "kind": "faq",
        "heading": "Can this audit every application?",
        "copy": "Coverage depends on stack, repository scope, staging access and supported checks. Review actual supported capabilities before running."
      },
      {
        "kind": "cta",
        "heading": "Request a scoped application audit.",
        "copy": "Share project scope without sending credentials through the public form."
      }
    ],
    "related": [
      "/sample-report"
    ]
  },
  {
    "route": "/product/requirements-verification",
    "slug": "product--requirements-verification",
    "name": "Requirements verification",
    "h1": "Trace every requirement to implementation evidence.",
    "desc": "Turn an agreed PRD or backlog into reviewable criteria with explicit coverage and limitations.",
    "template": "feature",
    "priority": "P0",
    "intent": "requirement to code verification",
    "metaTitle": "Requirements verification | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Turn an agreed PRD or backlog into reviewable criteria with explicit coverage and limitations.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/sample-report",
    "heroAsset": "/marketing/requirements.png",
    "heroAlt": "Illustrative requirement statuses linked to evidence.",
    "ogImage": "/marketing/og/product--requirements-verification.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Stop losing requirements between prompt and production.",
        "copy": "Establish a versioned requirements baseline and link each criterion to the implementation evidence that supports it."
      },
      {
        "kind": "steps",
        "heading": "Create a defensible baseline.",
        "copy": "Import supported documents or tickets; extract candidate requirements; confirm ambiguity; freeze a version for review."
      },
      {
        "kind": "proof",
        "heading": "See the evidence behind each requirement.",
        "copy": "For password reset, inspect the route and token lifecycle, a valid reset test, and the actual delivery dependency. Missing provider credentials means runtime remains blocked."
      },
      {
        "kind": "split",
        "heading": "Understand coverage without misleading percentages.",
        "copy": "Show the denominator, statuses, excluded items and evidence gaps. A passing test on one criterion cannot erase a critical failure elsewhere."
      },
      {
        "kind": "grid",
        "heading": "Adapt as the specification changes.",
        "copy": "Version changed requirements; invalidate affected evidence; preserve prior reports; recheck only the relevant scope."
      },
      {
        "kind": "cta",
        "heading": "Compare your specification with the software.",
        "copy": "Explore an illustrative traceability report."
      }
    ],
    "related": [
      "/sample-report"
    ]
  },
  {
    "route": "/product/pull-request-verification",
    "slug": "product--pull-request-verification",
    "name": "Pull request verification",
    "h1": "Verify the PR claim, not just the diff.",
    "desc": "Compare claims against revision-specific evidence with a reviewable result in your development workflow.",
    "template": "feature",
    "priority": "P1",
    "intent": "pull request verification",
    "metaTitle": "Pull request verification | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Compare claims against revision-specific evidence with a reviewable result in your development workflow.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/integrations/github",
    "heroAsset": "/marketing/pull-request.png",
    "heroAlt": "Illustrative revision-bound PR claim comparison.",
    "ogImage": "/marketing/og/product--pull-request-verification.png",
    "publicationGate": "Gate until capability tested or clearly approved planned page; omit from nav/sitemap when draft",
    "publicationStatus": "gated_p1",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "A confident PR description deserves an independent check.",
        "copy": "Review the stated outcome against the changed and relevant unchanged code, tests and requirements."
      },
      {
        "kind": "proof",
        "heading": "Review the claim and the contradiction side by side.",
        "copy": "Claim: discounts persist after refresh. Evidence: the server returns the original price in an authorized test. Verdict: contradicted until the flow is repaired."
      },
      {
        "kind": "steps",
        "heading": "A revision-bound verification workflow.",
        "copy": "Submit PR head, extract assertions, gather evidence, publish an advisory check, supersede on new head."
      },
      {
        "kind": "split",
        "heading": "Keep reviewers in control.",
        "copy": "Checks report scope and limitations. Required checks are enabled only after evaluation and policy approval; timeout is not a pass."
      },
      {
        "kind": "plain",
        "heading": "Integrate with existing review tools.",
        "copy": "VeriSprint is not a replacement for human review, security scanning or code quality analysis."
      },
      {
        "kind": "cta",
        "heading": "Explore the GitHub integration.",
        "copy": "Review setup, permissions and verified compatibility."
      }
    ],
    "related": [
      "/integrations/github"
    ]
  },
  {
    "route": "/product/ai-agent-verification",
    "slug": "product--ai-agent-verification",
    "name": "AI agent verification",
    "h1": "Let coding agents build. Independently verify the outcome.",
    "desc": "Create a separate evidence loop for work delivered by AI coding assistants and human developers.",
    "template": "feature",
    "priority": "P1",
    "intent": "AI coding agent verification",
    "metaTitle": "AI agent verification | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Create a separate evidence loop for work delivered by AI coding assistants and human developers.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/integrations/agents",
    "heroAsset": "/marketing/agent.png",
    "heroAlt": "Conceptual agent feedback process; human approval remains separate.",
    "ogImage": "/marketing/og/product--ai-agent-verification.png",
    "publicationGate": "Gate until capability tested or clearly approved planned page; omit from nav/sitemap when draft",
    "publicationStatus": "gated_p1",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Your coding agent should not be its only reviewer.",
        "copy": "Submit a claim with a revision and scope. Receive an inspectable result that the agent can use to address gaps."
      },
      {
        "kind": "steps",
        "heading": "The verification loop.",
        "copy": "Agent proposes implementation; submits claim; verification runs in a scoped environment; agent receives findings; human reviews a new revision."
      },
      {
        "kind": "split",
        "heading": "Use structured integration methods.",
        "copy": "MCP, API, CLI and GitHub Action are planned entry points. Publish each setup only after testing the actual integration."
      },
      {
        "kind": "proof",
        "heading": "Make feedback actionable.",
        "copy": "Return the criterion, affected path, expected and observed behavior, evidence link and recheck instructions; never invent citations."
      },
      {
        "kind": "plain",
        "heading": "Separate creation from approval.",
        "copy": "Agents may submit and remediate, but cannot approve their own delivery or change reviewer policies."
      },
      {
        "kind": "cta",
        "heading": "See the integration workflow.",
        "copy": "Read documentation or request an agent verification pilot."
      }
    ],
    "related": [
      "/integrations/agents"
    ]
  },
  {
    "route": "/product/continuous-assurance",
    "slug": "product--continuous-assurance",
    "name": "Continuous assurance",
    "h1": "Keep verified work verified as software changes.",
    "desc": "Re-evaluate affected requirements and findings when revisions or deployments change.",
    "template": "feature",
    "priority": "P1",
    "intent": "continuous software assurance",
    "metaTitle": "Continuous assurance | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Re-evaluate affected requirements and findings when revisions or deployments change.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/product/pull-request-verification",
    "heroAsset": "/marketing/regression.png",
    "heroAlt": "Fictional comparison showing changed evidence across revisions.",
    "ogImage": "/marketing/og/product--continuous-assurance.png",
    "publicationGate": "Gate until capability tested or clearly approved planned page; omit from nav/sitemap when draft",
    "publicationStatus": "gated_p1",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Yesterday's evidence does not automatically cover today's release.",
        "copy": "Keep a history of exact revisions and recheck selected claims when changes warrant it."
      },
      {
        "kind": "steps",
        "heading": "Detect regressions without starting over.",
        "copy": "Freeze a baseline, trigger a policy-scoped run, compare evidence, reopen relevant findings and notify reviewers."
      },
      {
        "kind": "proof",
        "heading": "A previously passing flow can regress.",
        "copy": "If login passed on revision A but fails on revision B, retain both results and identify the new failing observation."
      },
      {
        "kind": "split",
        "heading": "Control cost and scope.",
        "copy": "Configure check frequency, budget caps, pause settings, severity thresholds and advisory policies."
      },
      {
        "kind": "plain",
        "heading": "Handle missing signals honestly.",
        "copy": "A failed integration, delayed job or stale revision must be visible; deployment events alone do not establish readiness."
      },
      {
        "kind": "cta",
        "heading": "Plan continuous checks for your project.",
        "copy": "Discuss supported triggers and policy needs."
      }
    ],
    "related": [
      "/product/pull-request-verification"
    ]
  },
  {
    "route": "/product/delivery-verification",
    "slug": "product--delivery-verification",
    "name": "Delivery verification",
    "h1": "Make milestone acceptance a reviewable decision.",
    "desc": "Give agencies, contractors and clients shared evidence of delivered scope without automating financial approval.",
    "template": "feature",
    "priority": "P0",
    "intent": "software milestone verification",
    "metaTitle": "Delivery verification | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Give agencies, contractors and clients shared evidence of delivered scope without automating financial approval.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/solutions/agencies",
    "heroAsset": "/marketing/milestone.png",
    "heroAlt": "Illustrative milestone review record with pending human decision.",
    "ogImage": "/marketing/og/product--delivery-verification.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Know what was delivered before signing off.",
        "copy": "Agree on a baseline, submit a revision, review evidence and record the human decision."
      },
      {
        "kind": "steps",
        "heading": "Delivery review, end to end.",
        "copy": "Define milestone and criteria; submit evidence; request verification; review findings; accept, reject or request changes with reasons."
      },
      {
        "kind": "split",
        "heading": "Share only what the client needs.",
        "copy": "A scoped portal can show the agreed criteria, selected redacted evidence and decision history without revealing unnecessary source code."
      },
      {
        "kind": "proof",
        "heading": "Handle disputes with observations.",
        "copy": "A disagreement over invoice exports becomes a testable criterion and documented recheck rather than a score about the contractor."
      },
      {
        "kind": "plain",
        "heading": "Human approval stays human.",
        "copy": "VeriSprint is not an escrow service, legal certification or automatic payment authorization tool."
      },
      {
        "kind": "cta",
        "heading": "Explore the agency workflow.",
        "copy": "Request a pilot milestone review."
      }
    ],
    "related": [
      "/solutions/agencies"
    ]
  },
  {
    "route": "/product/evidence-reports",
    "slug": "product--evidence-reports",
    "name": "Evidence and reports",
    "h1": "Evidence you can inspect, share and revisit.",
    "desc": "Make software delivery discussions concrete through scoped observations, report versions and human decisions.",
    "template": "feature",
    "priority": "P0",
    "intent": "software assurance report",
    "metaTitle": "Evidence and reports | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Make software delivery discussions concrete through scoped observations, report versions and human decisions.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/sample-report",
    "heroAsset": "/marketing/report.png",
    "heroAlt": "Fictional report with three named criteria and limited scope.",
    "ogImage": "/marketing/og/product--evidence-reports.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "A report should tell you what the evidence actually says.",
        "copy": "Understand verified criteria, unresolved findings, tested scope and the limitations of each run."
      },
      {
        "kind": "split",
        "heading": "Inspect every observation.",
        "copy": "Open a code location, test result, browser observation or redacted artifact with revision, provenance and timestamp."
      },
      {
        "kind": "grid",
        "heading": "A report for each audience.",
        "copy": "Engineering: reproduction and paths. Founder: scope and risks. Agency client: selected evidence and milestones. Reviewer: decisions and versions."
      },
      {
        "kind": "proof",
        "heading": "A finding stays traceable.",
        "copy": "The expected outcome, observed behavior, severity, remediation suggestion and recheck result belong together."
      },
      {
        "kind": "plain",
        "heading": "Share safely.",
        "copy": "Use approved, revocable access and explicit redaction. Never expose repository artifacts in indexable public reports."
      },
      {
        "kind": "cta",
        "heading": "View a sample report.",
        "copy": "Explore an entirely fictional example without connecting a project."
      }
    ],
    "related": [
      "/sample-report"
    ]
  },
  {
    "route": "/product/production-readiness",
    "slug": "product--production-readiness",
    "name": "Production readiness",
    "h1": "Know which release gates still need evidence.",
    "desc": "Review security, critical flows, integrations and operational prerequisites without confusing an audit with certification.",
    "template": "feature",
    "priority": "P0",
    "intent": "production readiness assessment",
    "metaTitle": "Production readiness | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Review security, critical flows, integrations and operational prerequisites without confusing an audit with certification.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/resources/production-readiness-checklist",
    "heroAsset": "/marketing/readiness.png",
    "heroAlt": "Illustrative release gate showing blocked evidence.",
    "ogImage": "/marketing/og/product--production-readiness.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Ready is a decision, not a percentage.",
        "copy": "Evaluate mandatory release criteria and show critical failures and blocked checks separately."
      },
      {
        "kind": "grid",
        "heading": "Evaluate the release gates.",
        "copy": "Authentication and permissions; database integrity; payments/email; staging journeys; deployment configuration; operational recovery and monitoring."
      },
      {
        "kind": "proof",
        "heading": "One critical failure can block a release.",
        "copy": "A successful build does not override a broken password-reset flow or an unverified payment integration."
      },
      {
        "kind": "steps",
        "heading": "Review a release candidate.",
        "copy": "Pin the revision, define gates, collect observations, disclose blockers, obtain authorized sign-off."
      },
      {
        "kind": "plain",
        "heading": "Scope and responsibility.",
        "copy": "The assessment is not a guarantee against defects or an automatic authorization to deploy."
      },
      {
        "kind": "cta",
        "heading": "Start with your readiness checklist.",
        "copy": "Read the guide or request a scoped assessment."
      }
    ],
    "related": [
      "/resources/production-readiness-checklist"
    ]
  },
  {
    "route": "/solutions",
    "slug": "solutions",
    "name": "Solutions",
    "h1": "Evidence for every delivery relationship.",
    "desc": "Choose a verification workflow based on how you build, commission or review software.",
    "template": "hub",
    "priority": "P0",
    "intent": "software assurance solutions",
    "metaTitle": "Solutions | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Choose a verification workflow based on how you build, commission or review software.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/contact",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/solutions.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "One platform, different reasons to verify.",
        "copy": "Whether you built the app yourself, deliver client work or lead a team, review evidence against the promised outcome."
      },
      {
        "kind": "grid",
        "heading": "Find your workflow.",
        "copy": "AI builders; agencies; founders; engineering teams; procurement and vendor review."
      },
      {
        "kind": "split",
        "heading": "Start with a real milestone or release.",
        "copy": "Scope one meaningful decision before expanding to continuous checks."
      },
      {
        "kind": "cta",
        "heading": "Tell us what you need to verify.",
        "copy": "Request a walkthrough."
      }
    ],
    "related": [
      "/demo",
      "/solutions/ai-builders",
      "/solutions/agencies",
      "/solutions/founders",
      "/solutions/engineering-teams",
      "/solutions/procurement"
    ]
  },
  {
    "route": "/solutions/ai-builders",
    "slug": "solutions--ai-builders",
    "name": "AI builders",
    "h1": "Built with AI? Verify before you go live.",
    "desc": "Turn your original prompt into scoped acceptance criteria and check what the generated application does.",
    "template": "solution",
    "priority": "P0",
    "intent": "vibe coding application verification",
    "metaTitle": "AI builders | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Turn your original prompt into scoped acceptance criteria and check what the generated application does.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/product/application-auditor",
    "heroAsset": "/marketing/auditor.png",
    "heroAlt": "Fictional audit with supported, contradicted and blocked checks.",
    "ogImage": "/marketing/og/solutions--ai-builders.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Your AI says it's done. Prove it before you deploy.",
        "copy": "Bring your project requirements, connected repository and an authorized staging environment."
      },
      {
        "kind": "grid",
        "heading": "Common gaps worth checking.",
        "copy": "Placeholder integrations; disconnected buttons; hardcoded dashboard records; missing authorization; incomplete workflows; configuration."
      },
      {
        "kind": "steps",
        "heading": "Your first verification run.",
        "copy": "Connect project, confirm the promised features, run authorized checks, review findings, send scoped feedback back to the coding agent."
      },
      {
        "kind": "proof",
        "heading": "A completed screen is not a completed feature.",
        "copy": "Check whether the submit action persists data and whether a second user can access it only with permission."
      },
      {
        "kind": "plain",
        "heading": "Use your existing builder and repository.",
        "copy": "Compatibility must be verified for each workflow; do not assume an integration with every AI tool."
      },
      {
        "kind": "cta",
        "heading": "Request your first audit.",
        "copy": "Start with one project and a clear question."
      }
    ],
    "related": [
      "/product/application-auditor"
    ]
  },
  {
    "route": "/solutions/agencies",
    "slug": "solutions--agencies",
    "name": "Software agencies",
    "h1": "Show clients what you delivered.",
    "desc": "Turn milestone requirements, evidence and reviewer decisions into a clear delivery record.",
    "template": "solution",
    "priority": "P0",
    "intent": "software agency delivery assurance",
    "metaTitle": "Software agencies | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Turn milestone requirements, evidence and reviewer decisions into a clear delivery record.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/product/delivery-verification",
    "heroAsset": "/marketing/milestone.png",
    "heroAlt": "Illustrative milestone review record with pending human decision.",
    "ogImage": "/marketing/og/solutions--agencies.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Deliver work with proof, not just progress reports.",
        "copy": "Give clients an understandable view of what met the agreed criteria and what still needs work."
      },
      {
        "kind": "steps",
        "heading": "A repeatable agency process.",
        "copy": "Set baseline; submit sprint or milestone; check evidence; share a redacted report; record acceptance or requested changes."
      },
      {
        "kind": "split",
        "heading": "Create a better client handover.",
        "copy": "Present verified requirements, open findings, scope and sign-off without giving unnecessary repository access."
      },
      {
        "kind": "grid",
        "heading": "Use cases for agency owners.",
        "copy": "Milestone review; client reporting; delivery disputes; regression checks before handoff."
      },
      {
        "kind": "plain",
        "heading": "No automatic contractor ratings or invoice release.",
        "copy": "Review the work, not a person's worth. Clients retain approval authority."
      },
      {
        "kind": "cta",
        "heading": "Pilot one client milestone.",
        "copy": "Request a delivery assurance walkthrough."
      }
    ],
    "related": [
      "/product/delivery-verification"
    ]
  },
  {
    "route": "/solutions/founders",
    "slug": "solutions--founders",
    "name": "Founders",
    "h1": "Understand what your software vendor actually delivered.",
    "desc": "Review agreed scope and evidence before accepting a milestone or authorizing deployment.",
    "template": "solution",
    "priority": "P0",
    "intent": "verify outsourced software development",
    "metaTitle": "Founders | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Review agreed scope and evidence before accepting a milestone or authorizing deployment.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/sample-report",
    "heroAsset": "/marketing/report.png",
    "heroAlt": "Fictional report with three named criteria and limited scope.",
    "ogImage": "/marketing/og/solutions--founders.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "You don't need to understand every line of code to ask for evidence.",
        "copy": "Turn your project agreement into reviewable criteria and use an authorized verification report to support acceptance."
      },
      {
        "kind": "grid",
        "heading": "Ask better questions.",
        "copy": "Does registration work? Is payment configured? Are protected pages really protected? What remains untested?"
      },
      {
        "kind": "steps",
        "heading": "From agreement to informed decision.",
        "copy": "Confirm scope with your developer, obtain authorized access, review findings and limitations, decide with your technical advisor."
      },
      {
        "kind": "split",
        "heading": "Understand what the report can and cannot tell you.",
        "copy": "Plain-language summaries link to observations. A blocked check stays blocked; a verdict is not a legal or financial guarantee."
      },
      {
        "kind": "cta",
        "heading": "Review an illustrative founder report.",
        "copy": "See an example or request a scoped audit."
      }
    ],
    "related": [
      "/sample-report"
    ]
  },
  {
    "route": "/solutions/engineering-teams",
    "slug": "solutions--engineering-teams",
    "name": "Engineering teams",
    "h1": "Keep delivery claims tied to revision-specific evidence.",
    "desc": "Complement code review and CI with requirement verification and continuous assurance.",
    "template": "solution",
    "priority": "P1",
    "intent": "engineering delivery verification",
    "metaTitle": "Engineering teams | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Complement code review and CI with requirement verification and continuous assurance.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/product/pull-request-verification",
    "heroAsset": "/marketing/pull-request.png",
    "heroAlt": "Illustrative revision-bound PR claim comparison.",
    "ogImage": "/marketing/og/solutions--engineering-teams.png",
    "publicationGate": "Gate until capability tested or clearly approved planned page; omit from nav/sitemap when draft",
    "publicationStatus": "gated_p1",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Make implementation claims reviewable in your existing workflow.",
        "copy": "Check outcomes, not developer activity or commit volume."
      },
      {
        "kind": "grid",
        "heading": "Embed verification in delivery.",
        "copy": "PR assertions; acceptance criteria; runtime regression checks; policy gates; audit history."
      },
      {
        "kind": "steps",
        "heading": "Adopt incrementally.",
        "copy": "Start advisory, calibrate on real cases, review false conclusions, enable required policies only after approval."
      },
      {
        "kind": "split",
        "heading": "Make missing evidence visible to reviewers.",
        "copy": "Inspect code and test provenance, stale revisions and blocked dependencies without relying on a universal score."
      },
      {
        "kind": "cta",
        "heading": "Explore PR verification.",
        "copy": "Request a team pilot."
      }
    ],
    "related": [
      "/product/pull-request-verification"
    ]
  },
  {
    "route": "/solutions/procurement",
    "slug": "solutions--procurement",
    "name": "Procurement and vendor teams",
    "h1": "Review delivered software against agreed acceptance criteria.",
    "desc": "Support technical due diligence and vendor handover with a human-reviewed evidence record.",
    "template": "solution",
    "priority": "P2",
    "intent": "software vendor delivery verification",
    "metaTitle": "Procurement and vendor teams | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Support technical due diligence and vendor handover with a human-reviewed evidence record.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/product/delivery-verification",
    "heroAsset": "/marketing/milestone.png",
    "heroAlt": "Illustrative milestone review record with pending human decision.",
    "ogImage": "/marketing/og/solutions--procurement.png",
    "publicationGate": "Gate until capability tested or clearly approved planned page; omit from nav/sitemap when draft",
    "publicationStatus": "gated_p2",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Make vendor acceptance traceable.",
        "copy": "Define the agreed scope and request evidence for the exact delivery revision."
      },
      {
        "kind": "steps",
        "heading": "An auditable acceptance workflow.",
        "copy": "Document criteria; authorize scope; review evidence; document exceptions; keep a versioned decision trail."
      },
      {
        "kind": "split",
        "heading": "Separate confidence from contractual approval.",
        "copy": "Verification results support review but do not determine contractual compliance, payment or legal liability."
      },
      {
        "kind": "plain",
        "heading": "Enterprise availability is deployment-dependent.",
        "copy": "Discuss access controls, retention, security review and contractual needs rather than implying certifications."
      },
      {
        "kind": "cta",
        "heading": "Discuss vendor review requirements.",
        "copy": "Contact sales for a scoped consultation."
      }
    ],
    "related": [
      "/product/delivery-verification"
    ]
  },
  {
    "route": "/pricing",
    "slug": "pricing",
    "name": "Pricing",
    "h1": "Start with the scope you need to verify.",
    "desc": "Choose a scoped audit or a recurring workflow once the product is available for your project.",
    "template": "pricing",
    "priority": "P0",
    "intent": "software verification pricing",
    "metaTitle": "Pricing | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Choose a scoped audit or a recurring workflow once the product is available for your project.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/sample-report",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/pricing.png",
    "publicationGate": "Publish quote-only fallback until catalog, checkout, entitlement and billing terms verified",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Pay for verification scope, not developer headcount.",
        "copy": "Project size, run frequency, runtime compute and evidence retention shape cost."
      },
      {
        "kind": "pricing",
        "heading": "Choose your starting point.",
        "copy": "One-time scoped audit: define scope and get a quote. Builder: recurring project verification. Agency: client milestones and shared reports. Team: PR and continuous policies. Show real configured plans only."
      },
      {
        "kind": "table",
        "heading": "Compare what each plan includes.",
        "copy": "Repository limit; included verification runs; runtime budget; report retention; client sharing; policy options; support. All values must come from the published entitlement catalog."
      },
      {
        "kind": "plain",
        "heading": "Usage and billing transparency.",
        "copy": "Display included units, overage or hard stop, renewal and cancellation policy before payment. No unlimited usage promise without measured economics."
      },
      {
        "kind": "faq",
        "heading": "How do I start?",
        "copy": "If checkout is unavailable, request a quote. Can I upgrade? Show actual catalog rules. Is there a trial? Display a trial only when configured and enforceable."
      },
      {
        "kind": "cta",
        "heading": "Find a plan for your project.",
        "copy": "Request a quote or sign up when live checkout and entitlements are verified."
      }
    ],
    "related": [
      "/sample-report"
    ]
  },
  {
    "route": "/demo",
    "slug": "demo",
    "name": "Request a demo",
    "h1": "Let's scope what you want to verify.",
    "desc": "Tell us about your project and the delivery decision you need to make; don't include credentials or confidential code.",
    "template": "form",
    "priority": "P0",
    "intent": "VeriSprint demo",
    "metaTitle": "Request a demo | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Tell us about your project and the delivery decision you need to make; don't include credentials or confidential code.",
    "primaryAction": "Submit request",
    "primaryTarget": "/demo",
    "secondaryTarget": "/sample-report",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/demo.png",
    "publicationGate": "Publish only with real persist/route/email handling and approved privacy link",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Request a verification walkthrough.",
        "copy": "We'll use your description to determine a suitable scope and identify required access."
      },
      {
        "kind": "form",
        "heading": "Tell us about the project.",
        "copy": "Work email, name, organization optional, role, project type, approximate repository size, verification goal, preferred contact, privacy acknowledgement."
      },
      {
        "kind": "plain",
        "heading": "What happens next?",
        "copy": "We review the request, clarify supported scope and explain next steps. Do not promise a response time that operations cannot meet."
      },
      {
        "kind": "cta",
        "heading": "Prefer to explore first?",
        "copy": "Open the illustrative sample report without sharing project data."
      }
    ],
    "related": [
      "/sample-report"
    ]
  },
  {
    "route": "/sample-report",
    "slug": "sample-report",
    "name": "Example report",
    "h1": "See the evidence behind a verification result.",
    "desc": "Explore a clearly labelled fictional project report: not actual customer results and not a product certification.",
    "template": "report",
    "priority": "P0",
    "intent": "sample software audit report",
    "metaTitle": "Example report | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Explore a clearly labelled fictional project report: not actual customer results and not a product certification.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/resources/evidence-guide",
    "heroAsset": "/marketing/report.png",
    "heroAlt": "Fictional report with three named criteria and limited scope.",
    "ogImage": "/marketing/og/sample-report.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Example: a checkout workflow audit.",
        "copy": "Illustrative only. Three fictional criteria reviewed on example revision; one supported, one contradicted, one blocked."
      },
      {
        "kind": "report",
        "heading": "Scope and results.",
        "copy": "Discount visible: verified in example test. Price persisted after refresh: contradicted. Payment callback: blocked because sandbox credentials are absent. Coverage: 3 assessed, 1 blocked; no release approval."
      },
      {
        "kind": "proof",
        "heading": "Inspect a sample finding.",
        "copy": "Expected: discounted total retained after refresh. Observed: example response restores original price. Suggested next step: review persistence and recheck using authorized sandbox."
      },
      {
        "kind": "plain",
        "heading": "How to read a real report.",
        "copy": "Check revision, scope, evidence source, severity, status, unverified checks and reviewer decision. Sample values never appear as customer metrics."
      },
      {
        "kind": "cta",
        "heading": "Request the same workflow for your project.",
        "copy": "Discuss scope and access requirements."
      }
    ],
    "related": [
      "/resources/evidence-guide"
    ]
  },
  {
    "route": "/integrations",
    "slug": "integrations",
    "name": "Integrations",
    "h1": "Connect your development workflow to verification.",
    "desc": "Explore integration methods with documented permissions, supported events and actual availability.",
    "template": "hub",
    "priority": "P0",
    "intent": "software verification integrations",
    "metaTitle": "Integrations | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Explore integration methods with documented permissions, supported events and actual availability.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/docs",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/integrations.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Bring evidence from your existing tools.",
        "copy": "Use supported repository, ticket and agent connections. Each integration must accurately show availability."
      },
      {
        "kind": "grid",
        "heading": "Integration directory.",
        "copy": "GitHub; Jira; Linear; MCP; API and CLI; GitHub Actions. Cards display verified availability and link to specific docs."
      },
      {
        "kind": "plain",
        "heading": "Control the access you grant.",
        "copy": "Connect only authorized projects; review scopes, revocation procedures and data handling."
      },
      {
        "kind": "cta",
        "heading": "Find the right integration.",
        "copy": "Read the setup guide or contact us about an unsupported workflow."
      }
    ],
    "related": [
      "/docs",
      "/integrations/github",
      "/integrations/jira",
      "/integrations/linear",
      "/integrations/agents"
    ]
  },
  {
    "route": "/integrations/github",
    "slug": "integrations--github",
    "name": "GitHub integration",
    "h1": "Verify work at a specific GitHub revision.",
    "desc": "Connect authorized repositories and review scoped claims, checks and evidence.",
    "template": "feature",
    "priority": "P0",
    "intent": "GitHub software verification",
    "metaTitle": "GitHub integration | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Connect authorized repositories and review scoped claims, checks and evidence.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/docs/github",
    "heroAsset": "/marketing/pull-request.png",
    "heroAlt": "Illustrative revision-bound PR claim comparison.",
    "ogImage": "/marketing/og/integrations--github.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "From repository to reviewable evidence.",
        "copy": "Select repositories and approve only the permissions required for the supported workflow."
      },
      {
        "kind": "steps",
        "heading": "Connect and verify.",
        "copy": "Install approved GitHub App; select repositories; confirm import budget; create project; run verification."
      },
      {
        "kind": "split",
        "heading": "Checks tied to the commit.",
        "copy": "A PR result must correspond to the exact head revision; new changes supersede earlier results."
      },
      {
        "kind": "plain",
        "heading": "Permissions and events.",
        "copy": "Display real required scopes, installation identity, supported webhook events, removal and data retention; link official GitHub docs."
      },
      {
        "kind": "cta",
        "heading": "Read the GitHub setup guide.",
        "copy": "Connect only after configuration and permissions are validated."
      }
    ],
    "related": [
      "/docs/github"
    ]
  },
  {
    "route": "/integrations/jira",
    "slug": "integrations--jira",
    "name": "Jira integration",
    "h1": "Turn agreed Jira tickets into verification criteria.",
    "desc": "Link supported issue fields and ticket versions to a requirement baseline.",
    "template": "feature",
    "priority": "P1",
    "intent": "Jira requirement verification",
    "metaTitle": "Jira integration | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Link supported issue fields and ticket versions to a requirement baseline.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/product/requirements-verification",
    "heroAsset": "/marketing/requirements.png",
    "heroAlt": "Illustrative requirement statuses linked to evidence.",
    "ogImage": "/marketing/og/integrations--jira.png",
    "publicationGate": "Gate until capability tested or clearly approved planned page; omit from nav/sitemap when draft",
    "publicationStatus": "gated_p1",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Verify the acceptance criteria behind the ticket.",
        "copy": "Import selected authorized issues when the connector is verified and enabled."
      },
      {
        "kind": "steps",
        "heading": "From ticket to baseline.",
        "copy": "Connect workspace; select project; map fields; confirm criteria; submit revision."
      },
      {
        "kind": "split",
        "heading": "Keep ticket changes traceable.",
        "copy": "Sync changes as new requirement versions and show sync errors or stale state."
      },
      {
        "kind": "plain",
        "heading": "Control permissions.",
        "copy": "Publish actual scopes, supported Jira deployment types and disconnect behavior only after testing."
      },
      {
        "kind": "cta",
        "heading": "Discuss Jira setup.",
        "copy": "Request integration availability or view docs."
      }
    ],
    "related": [
      "/product/requirements-verification"
    ]
  },
  {
    "route": "/integrations/linear",
    "slug": "integrations--linear",
    "name": "Linear integration",
    "h1": "Connect your issue backlog to implementation evidence.",
    "desc": "Use selected Linear issues as candidate requirements and preserve changes over time.",
    "template": "feature",
    "priority": "P1",
    "intent": "Linear issue verification",
    "metaTitle": "Linear integration | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Use selected Linear issues as candidate requirements and preserve changes over time.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/product/requirements-verification",
    "heroAsset": "/marketing/requirements.png",
    "heroAlt": "Illustrative requirement statuses linked to evidence.",
    "ogImage": "/marketing/og/integrations--linear.png",
    "publicationGate": "Gate until capability tested or clearly approved planned page; omit from nav/sitemap when draft",
    "publicationStatus": "gated_p1",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "A done issue is a claim, not a verified outcome.",
        "copy": "Link accepted requirements to exact code revisions and observations."
      },
      {
        "kind": "steps",
        "heading": "Connect, map and review.",
        "copy": "Authorize team; select issues; extract acceptance criteria; confirm baseline; run checks."
      },
      {
        "kind": "split",
        "heading": "Handle changed scope explicitly.",
        "copy": "A new issue version can invalidate affected evidence; retries and sync failures stay visible."
      },
      {
        "kind": "plain",
        "heading": "Access and limits.",
        "copy": "Document confirmed scopes and supported states; do not imply successful sync before provider testing."
      },
      {
        "kind": "cta",
        "heading": "Explore issue-based verification.",
        "copy": "Request availability."
      }
    ],
    "related": [
      "/product/requirements-verification"
    ]
  },
  {
    "route": "/integrations/agents",
    "slug": "integrations--agents",
    "name": "Agent integrations",
    "h1": "An independent verification interface for coding agents.",
    "desc": "Explore MCP, REST, CLI and workflow automation methods as they become supported.",
    "template": "feature",
    "priority": "P1",
    "intent": "MCP coding agent verification",
    "metaTitle": "Agent integrations | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Explore MCP, REST, CLI and workflow automation methods as they become supported.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/docs/agent-verification",
    "heroAsset": "/marketing/agent.png",
    "heroAlt": "Conceptual agent feedback process; human approval remains separate.",
    "ogImage": "/marketing/og/integrations--agents.png",
    "publicationGate": "Gate until capability tested or clearly approved planned page; omit from nav/sitemap when draft",
    "publicationStatus": "gated_p1",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Build with your agent. Review with evidence.",
        "copy": "Submit a scoped claim and retrieve a structured result from a separate verifier."
      },
      {
        "kind": "code",
        "heading": "A structured request and result.",
        "copy": "Example request: claim, repository reference, requirement IDs and budget. Example response: queued run ID and status URL; verdict arrives asynchronously. Examples are conceptual until contract tests pass."
      },
      {
        "kind": "steps",
        "heading": "Integrate without granting approval authority.",
        "copy": "Create scoped service credentials; submit a claim; poll result; retrieve findings; submit recheck after remediation."
      },
      {
        "kind": "plain",
        "heading": "Security and compatibility.",
        "copy": "Keep keys out of logs and prompts; each client integration must be validated and versioned."
      },
      {
        "kind": "cta",
        "heading": "Read the agent integration docs.",
        "copy": "Ask about a supported pilot."
      }
    ],
    "related": [
      "/docs/agent-verification"
    ]
  },
  {
    "route": "/resources",
    "slug": "resources",
    "name": "Resources",
    "h1": "Practical guides for evidence-backed delivery.",
    "desc": "Learn how to scope audits, review AI-generated apps and verify milestones.",
    "template": "hub",
    "priority": "P0",
    "intent": "software verification resources",
    "metaTitle": "Resources | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Learn how to scope audits, review AI-generated apps and verify milestones.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/docs",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/resources.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Make verification part of the way you build.",
        "copy": "Explore practical checklists and examples that focus on outcomes, not hype."
      },
      {
        "kind": "grid",
        "heading": "Start with a guide.",
        "copy": "Production readiness checklist; verifying AI-generated apps; contractor milestone acceptance; understanding verification evidence."
      },
      {
        "kind": "split",
        "heading": "Learn with an example.",
        "copy": "Read the fictional checkout report and see how blocked checks differ from failed checks."
      },
      {
        "kind": "cta",
        "heading": "Explore documentation.",
        "copy": "Find setup instructions and product limits."
      }
    ],
    "related": [
      "/docs",
      "/resources/production-readiness-checklist",
      "/resources/verify-ai-generated-apps",
      "/resources/milestone-acceptance",
      "/resources/evidence-guide"
    ]
  },
  {
    "route": "/resources/production-readiness-checklist",
    "slug": "resources--production-readiness-checklist",
    "name": "Production readiness checklist",
    "h1": "A practical checklist before your software goes live.",
    "desc": "Review functional, data, security, dependency and operational checks before approving a release.",
    "template": "article",
    "priority": "P0",
    "intent": "production readiness checklist",
    "metaTitle": "Production readiness checklist | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Review functional, data, security, dependency and operational checks before approving a release.",
    "primaryAction": "Read related page",
    "primaryTarget": "/product/production-readiness",
    "secondaryTarget": "/product/production-readiness",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/resources--production-readiness-checklist.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Before you ship, check the outcomes.",
        "copy": "Use this checklist as a starting point; tailor it to your application and risk."
      },
      {
        "kind": "checklist",
        "heading": "Functionality and data.",
        "copy": "Run key journeys by role. Verify persistence and reload. Check validation, error recovery and duplicate submissions. Confirm integrations with real authorized sandbox services."
      },
      {
        "kind": "checklist",
        "heading": "Security and privacy.",
        "copy": "Test cross-tenant access, session boundaries and permissions. Review secret handling, dependency findings and data retention. Resolve critical exploitable issues."
      },
      {
        "kind": "checklist",
        "heading": "Deployment and operations.",
        "copy": "Pin release revision; validate environment settings; test backup restore, rollback, monitoring and incident ownership."
      },
      {
        "kind": "plain",
        "heading": "Document what remains unknown.",
        "copy": "Record environment, evidence, test version and skipped or blocked checks. A checklist alone is not certification."
      },
      {
        "kind": "cta",
        "heading": "Turn the checklist into a scoped audit.",
        "copy": "Request verification for one release."
      }
    ],
    "related": [
      "/product/production-readiness"
    ]
  },
  {
    "route": "/resources/verify-ai-generated-apps",
    "slug": "resources--verify-ai-generated-apps",
    "name": "Verify AI-generated apps",
    "h1": "How to verify an AI-generated application.",
    "desc": "Use the original requirements and observable behavior to validate work delivered by coding agents.",
    "template": "article",
    "priority": "P0",
    "intent": "how to verify AI generated code",
    "metaTitle": "Verify AI-generated apps | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Use the original requirements and observable behavior to validate work delivered by coding agents.",
    "primaryAction": "Read related page",
    "primaryTarget": "/product/application-auditor",
    "secondaryTarget": "/product/application-auditor",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/resources--verify-ai-generated-apps.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Start with the promises your agent made.",
        "copy": "Save the original specification, identify the revision and agree on what success means."
      },
      {
        "kind": "steps",
        "heading": "Build your verification plan.",
        "copy": "Inventory routes, buttons and integrations. Translate claims into acceptance criteria. Test authorized runtime paths. Inspect permission boundaries."
      },
      {
        "kind": "proof",
        "heading": "Watch for false confidence.",
        "copy": "A static dashboard with sample records may look complete; check its actual API and persisted data."
      },
      {
        "kind": "plain",
        "heading": "Escalate uncertainty.",
        "copy": "When tools or access are missing, mark unverified rather than accepting a confident explanation. Review with a qualified developer for high-risk flows."
      },
      {
        "kind": "cta",
        "heading": "Explore application auditing.",
        "copy": "See the process and request a first scoped check."
      }
    ],
    "related": [
      "/product/application-auditor"
    ]
  },
  {
    "route": "/resources/milestone-acceptance",
    "slug": "resources--milestone-acceptance",
    "name": "Milestone acceptance guide",
    "h1": "Review software milestones before acceptance.",
    "desc": "A founder and agency guide to baseline criteria, evidence, exceptions and human sign-off.",
    "template": "article",
    "priority": "P0",
    "intent": "software milestone acceptance checklist",
    "metaTitle": "Milestone acceptance guide | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "A founder and agency guide to baseline criteria, evidence, exceptions and human sign-off.",
    "primaryAction": "Read related page",
    "primaryTarget": "/product/delivery-verification",
    "secondaryTarget": "/product/delivery-verification",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/resources--milestone-acceptance.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Make acceptance criteria concrete before the work begins.",
        "copy": "Describe observable outcomes instead of relying on broad labels like \u201cbackend done.\u201d"
      },
      {
        "kind": "steps",
        "heading": "Create the review record.",
        "copy": "Agree criteria, record delivery revision, authorize checks, review evidence, note exceptions, record the decision."
      },
      {
        "kind": "proof",
        "heading": "Example criterion: invoice export.",
        "copy": "A successful export produces a file, includes the expected records and denies access to unrelated tenants. Verify the relevant scope."
      },
      {
        "kind": "plain",
        "heading": "Use reports as decision support.",
        "copy": "Contract terms, legal obligations and payment decisions remain with authorized people and advisors."
      },
      {
        "kind": "cta",
        "heading": "Explore delivery verification.",
        "copy": "See how a client-facing evidence workflow could work."
      }
    ],
    "related": [
      "/product/delivery-verification"
    ]
  },
  {
    "route": "/resources/evidence-guide",
    "slug": "resources--evidence-guide",
    "name": "Understanding evidence",
    "h1": "How to read a software verification report.",
    "desc": "Understand verdicts, evidence sources, coverage and confidence limitations.",
    "template": "article",
    "priority": "P0",
    "intent": "software verification evidence",
    "metaTitle": "Understanding evidence | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Understand verdicts, evidence sources, coverage and confidence limitations.",
    "primaryAction": "Read related page",
    "primaryTarget": "/sample-report",
    "secondaryTarget": "/sample-report",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/resources--evidence-guide.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Read the evidence before you read the conclusion.",
        "copy": "A verdict applies to a scoped requirement, environment and revision."
      },
      {
        "kind": "grid",
        "heading": "Recognize evidence types.",
        "copy": "Code path and diff; test output; authorized browser observation; API response; configured integration record; reviewer decision."
      },
      {
        "kind": "table",
        "heading": "Interpret the statuses.",
        "copy": "Verified, partial, contradicted, missing, inconclusive and not assessed have distinct meanings. Blocked checks are not automatically failures or passes."
      },
      {
        "kind": "plain",
        "heading": "Ask about uncertainty.",
        "copy": "What was excluded? Was the service real or mocked? Is the revision current? Is evidence reproducible?"
      },
      {
        "kind": "cta",
        "heading": "Open the fictional report.",
        "copy": "Practice reviewing a complete illustrative finding."
      }
    ],
    "related": [
      "/sample-report"
    ]
  },
  {
    "route": "/docs",
    "slug": "docs",
    "name": "Documentation",
    "h1": "Get started with VeriSprint.",
    "desc": "Read supported setup steps, verification concepts and integration references.",
    "template": "docs",
    "priority": "P0",
    "intent": "VeriSprint documentation",
    "metaTitle": "Documentation | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Read supported setup steps, verification concepts and integration references.",
    "primaryAction": "Read related page",
    "primaryTarget": "/docs/quickstart",
    "secondaryTarget": "/docs/quickstart",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/docs.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Documentation for verification workflows.",
        "copy": "Find current setup instructions and learn what the product supports."
      },
      {
        "kind": "grid",
        "heading": "Start here.",
        "copy": "Quickstart; GitHub setup; agent verification; API reference; evidence and troubleshooting."
      },
      {
        "kind": "plain",
        "heading": "Version and availability matter.",
        "copy": "Each document records supported release, prerequisites, known limits and last review. Unreleased endpoints must not be presented as live."
      },
      {
        "kind": "cta",
        "heading": "Read the quickstart.",
        "copy": "Follow the actual supported onboarding path."
      }
    ],
    "related": [
      "/docs/quickstart"
    ]
  },
  {
    "route": "/docs/quickstart",
    "slug": "docs--quickstart",
    "name": "Quickstart",
    "h1": "Run your first scoped verification.",
    "desc": "Prepare an authorized project, confirm claims and inspect available evidence.",
    "template": "docs",
    "priority": "P0",
    "intent": "VeriSprint quickstart",
    "metaTitle": "Quickstart | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Prepare an authorized project, confirm claims and inspect available evidence.",
    "primaryAction": "Read related page",
    "primaryTarget": "/resources/evidence-guide",
    "secondaryTarget": "/resources/evidence-guide",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/docs--quickstart.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Start with a repository and one meaningful claim.",
        "copy": "You need authorized access and an agreed test scope; staging is optional for static-only review."
      },
      {
        "kind": "steps",
        "heading": "Set up the project.",
        "copy": "Create verified account, workspace, repository connection, project and confirmed requirements baseline. Confirm usage before running."
      },
      {
        "kind": "steps",
        "heading": "Run and inspect.",
        "copy": "Select revision and audit profile, review plan, submit run, follow status, inspect findings and blocked checks."
      },
      {
        "kind": "plain",
        "heading": "Troubleshoot onboarding.",
        "copy": "No repos: review installation scopes and selection. Missing staging: use static scope. Failed run: capture correlation ID and contact support."
      },
      {
        "kind": "cta",
        "heading": "Read the evidence guide.",
        "copy": "Understand how to interpret results."
      }
    ],
    "related": [
      "/resources/evidence-guide"
    ]
  },
  {
    "route": "/docs/github",
    "slug": "docs--github",
    "name": "GitHub setup",
    "h1": "Configure the GitHub connection safely.",
    "desc": "Review permissions, repository selection, event delivery and troubleshooting.",
    "template": "docs",
    "priority": "P0",
    "intent": "VeriSprint GitHub setup",
    "metaTitle": "GitHub setup | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Review permissions, repository selection, event delivery and troubleshooting.",
    "primaryAction": "Read related page",
    "primaryTarget": "/integrations/github",
    "secondaryTarget": "/integrations/github",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/docs--github.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Connect only repositories you are authorized to verify.",
        "copy": "Install the actual published app and review the displayed scopes before consent."
      },
      {
        "kind": "steps",
        "heading": "Install and select.",
        "copy": "Follow the verified installation URL; choose repositories; confirm permissions and import budget; check connection status."
      },
      {
        "kind": "plain",
        "heading": "Webhook and check behavior.",
        "copy": "Document tested events and required scopes; checks must attach to the head revision; failed deliveries require explicit retry or reconciliation."
      },
      {
        "kind": "plain",
        "heading": "Revoke and troubleshoot.",
        "copy": "Verify installation ownership, delivery logs and quotas. Disconnect through the workspace and provider; follow the retention policy."
      },
      {
        "kind": "cta",
        "heading": "See the integration overview.",
        "copy": "Contact support if installation remains blocked."
      }
    ],
    "related": [
      "/integrations/github"
    ]
  },
  {
    "route": "/docs/agent-verification",
    "slug": "docs--agent-verification",
    "name": "Agent verification docs",
    "h1": "Submit claims and inspect verification results.",
    "desc": "Developer guidance for scoped service credentials and asynchronous verification workflows.",
    "template": "docs",
    "priority": "P1",
    "intent": "VeriSprint MCP API CLI",
    "metaTitle": "Agent verification docs | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Developer guidance for scoped service credentials and asynchronous verification workflows.",
    "primaryAction": "Read related page",
    "primaryTarget": "/docs/api",
    "secondaryTarget": "/docs/api",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/docs--agent-verification.png",
    "publicationGate": "Gate until capability tested or clearly approved planned page; omit from nav/sitemap when draft",
    "publicationStatus": "gated_p1",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "A separate verification loop for agents.",
        "copy": "Use only published, tested methods and contract versions."
      },
      {
        "kind": "code",
        "heading": "Conceptual tool sequence.",
        "copy": "submit_claim, get_verification, list_findings, get_evidence, request_recheck; examples labelled conceptual until published."
      },
      {
        "kind": "steps",
        "heading": "Authorize and integrate.",
        "copy": "Create scoped credential, pin project and revision, submit claim, poll within rate limits, inspect findings, recheck after changes."
      },
      {
        "kind": "plain",
        "heading": "Do not grant agents approval privileges.",
        "copy": "Protect credentials, restrict scopes, handle errors and never treat timeout as a pass."
      },
      {
        "kind": "cta",
        "heading": "Open the API reference.",
        "copy": "Check current published contracts and limits."
      }
    ],
    "related": [
      "/docs/api"
    ]
  },
  {
    "route": "/docs/api",
    "slug": "docs--api",
    "name": "API reference",
    "h1": "Integrate with the verified API contract.",
    "desc": "Find versioned schemas, authentication, error semantics and usage limits.",
    "template": "docs",
    "priority": "P1",
    "intent": "VeriSprint API documentation",
    "metaTitle": "API reference | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Find versioned schemas, authentication, error semantics and usage limits.",
    "primaryAction": "Read related page",
    "primaryTarget": "/contact",
    "secondaryTarget": "/contact",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/docs--api.png",
    "publicationGate": "Gate until capability tested or clearly approved planned page; omit from nav/sitemap when draft",
    "publicationStatus": "gated_p1",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Build against the actual contract.",
        "copy": "Generate the reference from the backend's versioned OpenAPI specification."
      },
      {
        "kind": "code",
        "heading": "Authentication and requests.",
        "copy": "Display supported authorization, base URL and version, redacted examples, idempotency keys and correlation IDs. Never include live secrets."
      },
      {
        "kind": "table",
        "heading": "Endpoint groups.",
        "copy": "Projects, baselines, audits, claims, findings, evidence, milestones, policies, webhooks and usage. Render only implemented operations from schema."
      },
      {
        "kind": "plain",
        "heading": "Errors, limits and compatibility.",
        "copy": "Document 401/403/404, 409 stale state, 429 throttling, asynchronous 202 and retry behavior according to live contract."
      },
      {
        "kind": "cta",
        "heading": "Request integration support.",
        "copy": "Contact us about the verified API version."
      }
    ],
    "related": [
      "/contact"
    ]
  },
  {
    "route": "/changelog",
    "slug": "changelog",
    "name": "Changelog",
    "h1": "Follow actual product changes.",
    "desc": "See released improvements, fixes and known limitations, tied to real release records.",
    "template": "hub",
    "priority": "P1",
    "intent": "VeriSprint changelog",
    "metaTitle": "Changelog | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "See released improvements, fixes and known limitations, tied to real release records.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/docs",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/changelog.png",
    "publicationGate": "Gate until capability tested or clearly approved planned page; omit from nav/sitemap when draft",
    "publicationStatus": "gated_p1",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "What's changed in VeriSprint.",
        "copy": "Read published release notes for verified versions rather than fabricated product milestones."
      },
      {
        "kind": "feed",
        "heading": "Release notes.",
        "copy": "Render real release date/version, summary, impacted workflows, migration notes and known limitations. Empty state: no public release notes yet."
      },
      {
        "kind": "plain",
        "heading": "Stay informed.",
        "copy": "Subscribe only with consent and verified email delivery; link status for incidents."
      },
      {
        "kind": "cta",
        "heading": "View documentation.",
        "copy": "Review current supported workflows."
      }
    ],
    "related": [
      "/docs"
    ]
  },
  {
    "route": "/about",
    "slug": "about",
    "name": "About",
    "h1": "Software delivery should be verifiable.",
    "desc": "VeriSprint focuses on helping people make informed decisions about delivered software using inspectable evidence.",
    "template": "editorial",
    "priority": "P0",
    "intent": "about VeriSprint",
    "metaTitle": "About | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "VeriSprint focuses on helping people make informed decisions about delivered software using inspectable evidence.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/contact",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/about.png",
    "publicationGate": "Publish after content approval and capability checks; example visuals labelled",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "We believe software claims should be backed by evidence.",
        "copy": "Building software is increasingly accessible. Understanding whether it fulfills the agreed scope remains a separate challenge."
      },
      {
        "kind": "split",
        "heading": "Our product direction.",
        "copy": "Focus on the work and its evidence, not employee surveillance or dashboards that simply count activity."
      },
      {
        "kind": "grid",
        "heading": "Our principles.",
        "copy": "Transparency about uncertainty; human control over decisions; authorized scope; privacy-conscious evidence; measured reliability."
      },
      {
        "kind": "plain",
        "heading": "What we are building.",
        "copy": "Application audits, requirement verification, revision checks and delivery reports; publish current availability rather than promising an unshipped feature."
      },
      {
        "kind": "cta",
        "heading": "Talk to us.",
        "copy": "Share your verification problem or request a pilot."
      }
    ],
    "related": [
      "/contact"
    ]
  },
  {
    "route": "/contact",
    "slug": "contact",
    "name": "Contact",
    "h1": "Get in touch with VeriSprint.",
    "desc": "Ask about audits, partnerships, support or privacy without sending sensitive code or credentials.",
    "template": "form",
    "priority": "P0",
    "intent": "contact VeriSprint",
    "metaTitle": "Contact | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Ask about audits, partnerships, support or privacy without sending sensitive code or credentials.",
    "primaryAction": "Send message",
    "primaryTarget": "/demo",
    "secondaryTarget": "/demo",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/contact.png",
    "publicationGate": "Publish only with real persist/route/email handling and approved privacy link",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Let's talk about your verification needs.",
        "copy": "Select a reason so the request reaches the right team."
      },
      {
        "kind": "form",
        "heading": "Contact form.",
        "copy": "Name, email, optional organization, topic, message, privacy acknowledgement. Provide separate verified security and privacy contact paths."
      },
      {
        "kind": "plain",
        "heading": "Safe communication.",
        "copy": "Do not include API keys, passwords, private repository contents or personal customer records."
      },
      {
        "kind": "cta",
        "heading": "Looking for a walkthrough?",
        "copy": "Request a scoped demo instead."
      }
    ],
    "related": [
      "/demo"
    ]
  },
  {
    "route": "/status",
    "slug": "status",
    "name": "Service status",
    "h1": "Check current service availability.",
    "desc": "Service health must come from observed monitoring data, not a hardcoded operational badge.",
    "template": "status",
    "priority": "P0",
    "intent": "VeriSprint service status",
    "metaTitle": "Service status | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Service health must come from observed monitoring data, not a hardcoded operational badge.",
    "primaryAction": "Read related page",
    "primaryTarget": "/contact",
    "secondaryTarget": "/contact",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/status.png",
    "publicationGate": "Publish monitored components or explicit unknown; never fabricate",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Service availability and incidents.",
        "copy": "Show last observed timestamp and status source. If data cannot be retrieved, display unavailable or unknown."
      },
      {
        "kind": "status",
        "heading": "Service components.",
        "copy": "Web app, API, queue/workers, repository integration, evidence storage, billing and email when monitored. Show degraded, incident, maintenance, operational or unknown based on source."
      },
      {
        "kind": "feed",
        "heading": "Incident updates.",
        "copy": "Display real incident timelines and planned maintenance. No invented uptime percentage or history."
      },
      {
        "kind": "plain",
        "heading": "Get help.",
        "copy": "Link support and status subscription only if configured."
      }
    ],
    "related": [
      "/contact"
    ]
  },
  {
    "route": "/trust",
    "slug": "trust",
    "name": "Trust center",
    "h1": "Understand how verification handles your software and data.",
    "desc": "Review current security controls, privacy documentation, AI limitations and service transparency.",
    "template": "trust",
    "priority": "P0",
    "intent": "VeriSprint trust center",
    "metaTitle": "Trust center | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Review current security controls, privacy documentation, AI limitations and service transparency.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/trust/security",
    "heroAsset": "/marketing/trust.png",
    "heroAlt": "Illustrative trust register; not a claim of implemented controls.",
    "ogImage": "/marketing/og/trust.png",
    "publicationGate": "Publish after verified control/owner review; fallback no claim",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Trust starts with what can be demonstrated.",
        "copy": "Review implemented controls and current documentation before connecting a private project."
      },
      {
        "kind": "grid",
        "heading": "Explore trust topics.",
        "copy": "Security; data handling; AI transparency; compliance; subprocessors; vulnerability disclosure; status; legal documents."
      },
      {
        "kind": "table",
        "heading": "Control evidence and availability.",
        "copy": "Show status for control families only with owner-approved evidence. Not assessed, planned and implemented are distinct; no certification badge unless verified."
      },
      {
        "kind": "plain",
        "heading": "Request more detail.",
        "copy": "Enterprise security documents may be shared through an approved request process with appropriate access."
      },
      {
        "kind": "cta",
        "heading": "Review security and data handling.",
        "copy": "Understand the scope of current protections."
      }
    ],
    "related": [
      "/trust/security"
    ]
  },
  {
    "route": "/trust/security",
    "slug": "trust--security",
    "name": "Security",
    "h1": "Security controls and shared responsibilities.",
    "desc": "Learn how repository access, execution isolation, evidence and account security are intended to be governed.",
    "template": "trust",
    "priority": "P0",
    "intent": "VeriSprint security",
    "metaTitle": "Security | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Learn how repository access, execution isolation, evidence and account security are intended to be governed.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/trust/vulnerability-disclosure",
    "heroAsset": "/marketing/trust.png",
    "heroAlt": "Illustrative trust register; not a claim of implemented controls.",
    "ogImage": "/marketing/og/trust--security.png",
    "publicationGate": "Publish after verified control/owner review; fallback no claim",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Keep verification within authorized boundaries.",
        "copy": "The product must demonstrate least-privilege access, tenant isolation and controlled execution before publishing those claims."
      },
      {
        "kind": "grid",
        "heading": "Security control families.",
        "copy": "Account and access; repository scopes; runner isolation; encryption and secret handling; evidence redaction; monitoring and recovery."
      },
      {
        "kind": "table",
        "heading": "Current controls and evidence.",
        "copy": "Publish tested control status, review date and limitations from an approved register. Do not list encryption standards, MFA or penetration tests as deployed without evidence."
      },
      {
        "kind": "plain",
        "heading": "Shared responsibility.",
        "copy": "Customers authorize repositories and staging scope; VeriSprint operates its own documented controls. Verification does not replace the customer's secure development process."
      },
      {
        "kind": "cta",
        "heading": "Report a security issue.",
        "copy": "Use the approved vulnerability disclosure channel."
      }
    ],
    "related": [
      "/trust/vulnerability-disclosure"
    ]
  },
  {
    "route": "/trust/compliance",
    "slug": "trust--compliance",
    "name": "Compliance",
    "h1": "Compliance information, without unearned claims.",
    "desc": "Understand the product's control maturity, applicable review and available documentation.",
    "template": "trust",
    "priority": "P0",
    "intent": "VeriSprint compliance",
    "metaTitle": "Compliance | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Understand the product's control maturity, applicable review and available documentation.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/legal",
    "heroAsset": "/marketing/trust.png",
    "heroAlt": "Illustrative trust register; not a claim of implemented controls.",
    "ogImage": "/marketing/og/trust--compliance.png",
    "publicationGate": "Publish after verified control/owner review; fallback no claim",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Transparency about compliance readiness.",
        "copy": "Our public statements must reflect current verified controls and reviewed legal obligations."
      },
      {
        "kind": "table",
        "heading": "Compliance and assurance register.",
        "copy": "NDPA/GDPR applicability assessments, accessibility target, security control review and third-party audits. Publish only approved status and scope; no SOC 2 or ISO badge without applicable verified credential."
      },
      {
        "kind": "grid",
        "heading": "Documentation for your review.",
        "copy": "Privacy notice; DPA; subprocessors; retention; AI transparency; terms."
      },
      {
        "kind": "plain",
        "heading": "Not a certification service.",
        "copy": "VeriSprint verification reports do not certify regulatory compliance. Seek appropriate legal or security advice for applicable obligations."
      },
      {
        "kind": "cta",
        "heading": "Request compliance information.",
        "copy": "Submit a scoped request through contact."
      }
    ],
    "related": [
      "/legal"
    ]
  },
  {
    "route": "/trust/data-handling",
    "slug": "trust--data-handling",
    "name": "Data handling and retention",
    "h1": "Know what happens to your project data.",
    "desc": "Review the categories, processing purposes, access, retention and deletion process approved for the actual service.",
    "template": "trust",
    "priority": "P0",
    "intent": "VeriSprint data retention",
    "metaTitle": "Data handling and retention | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Review the categories, processing purposes, access, retention and deletion process approved for the actual service.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/legal/privacy",
    "heroAsset": "/marketing/trust.png",
    "heroAlt": "Illustrative trust register; not a claim of implemented controls.",
    "ogImage": "/marketing/og/trust--data-handling.png",
    "publicationGate": "Publish after verified control/owner review; fallback no claim",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "Understand the data lifecycle before connecting a project.",
        "copy": "Document the information the service needs, how evidence is produced, and what happens when access is revoked or a workspace is deleted."
      },
      {
        "kind": "steps",
        "heading": "Data lifecycle.",
        "copy": "Authorize connection; collect scoped repository and requirements data; process checks; store necessary redacted evidence; export or delete according to validated policy."
      },
      {
        "kind": "table",
        "heading": "Retention and deletion register.",
        "copy": "Account, repository cache, artifacts, logs, billing records, backups and support requests. Actual duration, legal exceptions, deletion method and owner must be approved."
      },
      {
        "kind": "plain",
        "heading": "Data location and transfers.",
        "copy": "Publish actual hosting/model regions, subprocessors and applicable safeguards; no assumed geography or blanket no-training assertion."
      },
      {
        "kind": "cta",
        "heading": "Review privacy and subprocessors.",
        "copy": "Contact the verified privacy channel for requests."
      }
    ],
    "related": [
      "/legal/privacy"
    ]
  },
  {
    "route": "/trust/ai-transparency",
    "slug": "trust--ai-transparency",
    "name": "AI transparency",
    "h1": "Understand how AI contributes to verification.",
    "desc": "Learn where models assist, how evidence is evaluated and where human decisions remain essential.",
    "template": "trust",
    "priority": "P0",
    "intent": "AI verification transparency",
    "metaTitle": "AI transparency | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Learn where models assist, how evidence is evaluated and where human decisions remain essential.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/resources/evidence-guide",
    "heroAsset": "/marketing/workflow.png",
    "heroAlt": "Illustrative workflow from agreed criteria to evidence and human review.",
    "ogImage": "/marketing/og/trust--ai-transparency.png",
    "publicationGate": "Publish after verified control/owner review; fallback no claim",
    "publicationStatus": "published",
    "noindex": false,
    "sections": [
      {
        "kind": "hero",
        "heading": "AI can help interpret evidence. It cannot make evidence true.",
        "copy": "Model output is one input in a workflow that should expose its observations and limitations."
      },
      {
        "kind": "steps",
        "heading": "How the verification engine uses AI.",
        "copy": "Extract assertions; retrieve relevant evidence; interpret inconsistencies; validate structured output; aggregate against deterministic rules."
      },
      {
        "kind": "grid",
        "heading": "Limits and safeguards.",
        "copy": "Hallucinations, incomplete context, prompt injection, model changes, false approvals and false rejections; expose uncertainty and rerun against new revisions."
      },
      {
        "kind": "plain",
        "heading": "Human decision authority.",
        "copy": "No employment ranking, automatic payments or autonomous approval. Publish model provider/data handling details only after reviewing actual configuration and terms."
      },
      {
        "kind": "cta",
        "heading": "Read the evidence guide.",
        "copy": "Understand verdicts and limitations."
      }
    ],
    "related": [
      "/resources/evidence-guide"
    ]
  },
  {
    "route": "/trust/subprocessors",
    "slug": "trust--subprocessors",
    "name": "Subprocessors",
    "h1": "Know which providers process service data.",
    "desc": "A current, reviewed register of providers, purposes, locations and relevant safeguards.",
    "template": "legal",
    "priority": "P0",
    "intent": "VeriSprint subprocessors",
    "metaTitle": "Subprocessors | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "A current, reviewed register of providers, purposes, locations and relevant safeguards.",
    "primaryAction": "Read related page",
    "primaryTarget": "/legal/dpa",
    "secondaryTarget": "/legal/dpa",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/trust--subprocessors.png",
    "publicationGate": "DRAFT until counsel approves; noindex, omit nav",
    "publicationStatus": "draft_legal",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Subprocessor register.",
        "copy": "The live list must match the actual production service and contracts."
      },
      {
        "kind": "table",
        "heading": "Provider register.",
        "copy": "Legal entity, service purpose, data categories, processing locations, safeguards, effective date and applicable change notification mechanism; show approved records only."
      },
      {
        "kind": "plain",
        "heading": "Changes and questions.",
        "copy": "Explain actual notice process under contract and privacy law, with verified contact and version archive."
      },
      {
        "kind": "cta",
        "heading": "Read the data processing terms.",
        "copy": "Review the DPA and privacy notice."
      }
    ],
    "related": [
      "/legal/dpa"
    ]
  },
  {
    "route": "/trust/vulnerability-disclosure",
    "slug": "trust--vulnerability-disclosure",
    "name": "Vulnerability disclosure",
    "h1": "Report a security vulnerability responsibly.",
    "desc": "Share issues affecting VeriSprint through an approved private channel.",
    "template": "legal",
    "priority": "P0",
    "intent": "VeriSprint vulnerability disclosure",
    "metaTitle": "Vulnerability disclosure | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Share issues affecting VeriSprint through an approved private channel.",
    "primaryAction": "Read related page",
    "primaryTarget": "/contact",
    "secondaryTarget": "/contact",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/trust--vulnerability-disclosure.png",
    "publicationGate": "DRAFT until counsel approves; noindex, omit nav",
    "publicationStatus": "draft_legal",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Help us investigate security issues safely.",
        "copy": "Provide a high-level description, affected area and reproducible evidence without exposing private data."
      },
      {
        "kind": "plain",
        "heading": "Scope and authorization.",
        "copy": "Only test systems explicitly authorized by the published policy; no denial-of-service, data extraction, persistence or testing unrelated customers."
      },
      {
        "kind": "plain",
        "heading": "How to report.",
        "copy": "Use the confirmed security address or form. Include affected URL, impact, minimal reproduction and contact preference; redact secrets."
      },
      {
        "kind": "plain",
        "heading": "What to expect.",
        "copy": "Publish actual triage process, communication and disclosure coordination. No bounty or safe-harbor guarantee unless approved."
      },
      {
        "kind": "cta",
        "heading": "Contact the security team.",
        "copy": "Use the verified reporting channel; if unavailable, do not pretend a report was sent."
      }
    ],
    "related": [
      "/contact"
    ]
  },
  {
    "route": "/legal",
    "slug": "legal",
    "name": "Legal center",
    "h1": "Legal and policy documents.",
    "desc": "Find the current approved agreements and notices governing use of VeriSprint.",
    "template": "hub",
    "priority": "P0",
    "intent": "VeriSprint legal",
    "metaTitle": "Legal center | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Find the current approved agreements and notices governing use of VeriSprint.",
    "primaryAction": "Request demo",
    "primaryTarget": "/demo",
    "secondaryTarget": "/legal/privacy",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/legal.png",
    "publicationGate": "DRAFT until counsel approves; noindex, omit nav",
    "publicationStatus": "draft_legal",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Review our legal documents.",
        "copy": "Use the effective date and version to identify which terms apply."
      },
      {
        "kind": "grid",
        "heading": "Documents.",
        "copy": "Terms of service, privacy notice, cookie notice, DPA, acceptable use, billing and refunds, accessibility, subprocessor register and data handling."
      },
      {
        "kind": "plain",
        "heading": "Questions and version history.",
        "copy": "Provide verified legal contact, publication history and applicable acceptance flow."
      }
    ],
    "related": [
      "/legal/privacy",
      "/legal/terms",
      "/legal/cookies",
      "/legal/dpa",
      "/legal/acceptable-use",
      "/legal/billing-refunds",
      "/legal/accessibility"
    ]
  },
  {
    "route": "/legal/privacy",
    "slug": "legal--privacy",
    "name": "Privacy notice",
    "h1": "Privacy notice.",
    "desc": "Explain personal data handling, individual rights and ways to contact the responsible entity.",
    "template": "legal",
    "priority": "P0",
    "intent": "VeriSprint privacy policy",
    "metaTitle": "Privacy notice | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Explain personal data handling, individual rights and ways to contact the responsible entity.",
    "primaryAction": "Read related page",
    "primaryTarget": "/trust/data-handling",
    "secondaryTarget": "/trust/data-handling",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/legal--privacy.png",
    "publicationGate": "DRAFT until counsel approves; noindex, omit nav",
    "publicationStatus": "draft_legal",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Privacy notice.",
        "copy": "Publication requires verified legal identity, contact, effective date and actual processing inventory."
      },
      {
        "kind": "plain",
        "heading": "Who we are and the data we collect.",
        "copy": "Identify controller and processor roles for account, site, contact, repository metadata, evidence, usage and billing data. Describe sources and required versus optional data."
      },
      {
        "kind": "plain",
        "heading": "Purposes and lawful bases.",
        "copy": "Specify actual purpose and applicable legal basis per activity; identify recipients, model vendors, payment providers and hosting."
      },
      {
        "kind": "plain",
        "heading": "Retention, transfers and safeguards.",
        "copy": "State approved periods or criteria, relevant regions and transfer safeguards. Describe deletion limits including backups."
      },
      {
        "kind": "plain",
        "heading": "Rights and choices.",
        "copy": "Explain applicable access, correction, deletion, objection, restriction, portability, consent withdrawal and complaint routes; actual identity verification and response process."
      },
      {
        "kind": "plain",
        "heading": "AI and updates.",
        "copy": "Describe automated processing and human authority; include children/eligibility where applicable, change notices, effective date and verified privacy contact."
      }
    ],
    "related": [
      "/trust/data-handling"
    ]
  },
  {
    "route": "/legal/terms",
    "slug": "legal--terms",
    "name": "Terms of service",
    "h1": "Terms of service.",
    "desc": "Set clear conditions for account use, authorized verification and commercial relationships.",
    "template": "legal",
    "priority": "P0",
    "intent": "VeriSprint terms of service",
    "metaTitle": "Terms of service | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Set clear conditions for account use, authorized verification and commercial relationships.",
    "primaryAction": "Read related page",
    "primaryTarget": "/legal/billing-refunds",
    "secondaryTarget": "/legal/billing-refunds",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/legal--terms.png",
    "publicationGate": "DRAFT until counsel approves; noindex, omit nav",
    "publicationStatus": "draft_legal",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Terms of service.",
        "copy": "Draft must be reviewed for the actual contracting entity, jurisdiction and service."
      },
      {
        "kind": "plain",
        "heading": "Agreement and service scope.",
        "copy": "Identify parties, eligibility, accounts, approved service description, authorized repositories and permitted testing scope."
      },
      {
        "kind": "plain",
        "heading": "Customer and service responsibilities.",
        "copy": "Customer retains rights and authorizes data access; service delivers scoped decision support. Explain confidentiality, intellectual property and third-party integrations."
      },
      {
        "kind": "plain",
        "heading": "Subscriptions and changes.",
        "copy": "Define actual pricing, taxes, renewal, cancellation, payment failures, usage, suspension and notice. Link approved billing terms."
      },
      {
        "kind": "plain",
        "heading": "Limitations and disputes.",
        "copy": "Counsel must draft enforceable warranties, liability, indemnity, governing law, disputes and termination; no blanket legal claims."
      },
      {
        "kind": "plain",
        "heading": "Effective date and acceptance.",
        "copy": "Version the terms, archive changes and record authenticated acceptance of required agreements when appropriate."
      }
    ],
    "related": [
      "/legal/billing-refunds"
    ]
  },
  {
    "route": "/legal/cookies",
    "slug": "legal--cookies",
    "name": "Cookie notice",
    "h1": "Cookies and tracking choices.",
    "desc": "Explain actual site storage, tracking categories and consent controls.",
    "template": "legal",
    "priority": "P0",
    "intent": "VeriSprint cookie policy",
    "metaTitle": "Cookie notice | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Explain actual site storage, tracking categories and consent controls.",
    "primaryAction": "Read related page",
    "primaryTarget": "/legal/privacy",
    "secondaryTarget": "/legal/privacy",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/legal--cookies.png",
    "publicationGate": "DRAFT until counsel approves; noindex, omit nav",
    "publicationStatus": "draft_legal",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Cookie notice.",
        "copy": "Build the cookie inventory from the deployed site, not from a generic template."
      },
      {
        "kind": "table",
        "heading": "Cookie and storage register.",
        "copy": "Name, provider, purpose, category, duration, first/third-party, required/optional and actual storage method."
      },
      {
        "kind": "plain",
        "heading": "Manage preferences.",
        "copy": "Block nonessential trackers until applicable consent; give reject, accept and granular choices with equal prominence and a persistent settings link."
      },
      {
        "kind": "plain",
        "heading": "Changes and contact.",
        "copy": "Explain how to withdraw or update consent, what changes affect functionality and how to contact privacy support."
      }
    ],
    "related": [
      "/legal/privacy"
    ]
  },
  {
    "route": "/legal/dpa",
    "slug": "legal--dpa",
    "name": "Data processing addendum",
    "h1": "Data processing addendum.",
    "desc": "The contractual terms for processing customer personal data must match actual service operations.",
    "template": "legal",
    "priority": "P0",
    "intent": "VeriSprint DPA",
    "metaTitle": "Data processing addendum | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "The contractual terms for processing customer personal data must match actual service operations.",
    "primaryAction": "Read related page",
    "primaryTarget": "/trust/subprocessors",
    "secondaryTarget": "/trust/subprocessors",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/legal--dpa.png",
    "publicationGate": "DRAFT until counsel approves; noindex, omit nav",
    "publicationStatus": "draft_legal",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Data processing addendum.",
        "copy": "Make the reviewed version available for eligible customer agreements; draft only until counsel approval."
      },
      {
        "kind": "plain",
        "heading": "Processing instructions and roles.",
        "copy": "Define subject matter, duration, nature, purpose, categories, data subjects, documented instructions and confidentiality."
      },
      {
        "kind": "plain",
        "heading": "Security and assistance.",
        "copy": "Document technical and organizational measures, incident notification, rights requests, audits, DPIA assistance and return/deletion obligations."
      },
      {
        "kind": "plain",
        "heading": "Subprocessors and transfers.",
        "copy": "Specify authorization, notice, objections, applicable transfer mechanisms and actual processing locations."
      },
      {
        "kind": "plain",
        "heading": "Annexes and precedence.",
        "copy": "Include appropriate annexes and contractual precedence; exact signatures/acceptance must follow legal approval."
      }
    ],
    "related": [
      "/trust/subprocessors"
    ]
  },
  {
    "route": "/legal/acceptable-use",
    "slug": "legal--acceptable-use",
    "name": "Acceptable use policy",
    "h1": "Acceptable use policy.",
    "desc": "Define responsible use of repository analysis, runtime testing and verification systems.",
    "template": "legal",
    "priority": "P0",
    "intent": "VeriSprint acceptable use",
    "metaTitle": "Acceptable use policy | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Define responsible use of repository analysis, runtime testing and verification systems.",
    "primaryAction": "Read related page",
    "primaryTarget": "/legal/terms",
    "secondaryTarget": "/legal/terms",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/legal--acceptable-use.png",
    "publicationGate": "DRAFT until counsel approves; noindex, omit nav",
    "publicationStatus": "draft_legal",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Use VeriSprint only on authorized systems and data.",
        "copy": "Customers must have permission for the projects, environments and accounts used in verification."
      },
      {
        "kind": "plain",
        "heading": "Prohibited activity.",
        "copy": "Unauthorized testing, credential misuse, malware, intentional service disruption, data extraction, evasion, harassment and unlawful content or processing."
      },
      {
        "kind": "plain",
        "heading": "Verification misuse.",
        "copy": "Do not use outputs to automate employment decisions, impersonate certification or release payments without authorized human review."
      },
      {
        "kind": "plain",
        "heading": "Enforcement and reporting.",
        "copy": "Explain review, suspension, appeal or contact procedures and current abuse reporting channel. Counsel approves final wording."
      }
    ],
    "related": [
      "/legal/terms"
    ]
  },
  {
    "route": "/legal/billing-refunds",
    "slug": "legal--billing-refunds",
    "name": "Billing and refunds",
    "h1": "Billing and refund policy.",
    "desc": "Describe actual paid plans, charges, usage and customer options before checkout.",
    "template": "legal",
    "priority": "P0",
    "intent": "VeriSprint refund and billing policy",
    "metaTitle": "Billing and refunds | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Describe actual paid plans, charges, usage and customer options before checkout.",
    "primaryAction": "Read related page",
    "primaryTarget": "/pricing",
    "secondaryTarget": "/pricing",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/legal--billing-refunds.png",
    "publicationGate": "DRAFT until counsel approves; noindex, omit nav",
    "publicationStatus": "draft_legal",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "Billing and refunds.",
        "copy": "Publish terms only once actual products, currencies, providers and procedures are verified."
      },
      {
        "kind": "plain",
        "heading": "Charges and included usage.",
        "copy": "Describe plan costs, taxes, billing cycle, included units, caps and any expressly agreed overage."
      },
      {
        "kind": "plain",
        "heading": "Trial, renewal and cancellation.",
        "copy": "State actual trial and renewal rules, effective cancellation date, access changes and applicable obligations."
      },
      {
        "kind": "plain",
        "heading": "Refunds and disputes.",
        "copy": "Specify reviewed eligibility, request route, processing expectations, provider handling and consumer rights where applicable. Do not invent a refund period."
      }
    ],
    "related": [
      "/pricing"
    ]
  },
  {
    "route": "/legal/accessibility",
    "slug": "legal--accessibility",
    "name": "Accessibility statement",
    "h1": "Accessibility statement.",
    "desc": "Share accessibility targets, verified findings, known barriers and ways to request assistance.",
    "template": "legal",
    "priority": "P0",
    "intent": "VeriSprint accessibility statement",
    "metaTitle": "Accessibility statement | VeriSprint \u2014 Software Delivery Assurance",
    "metaDescription": "Share accessibility targets, verified findings, known barriers and ways to request assistance.",
    "primaryAction": "Read related page",
    "primaryTarget": "/contact",
    "secondaryTarget": "/contact",
    "heroAsset": null,
    "heroAlt": null,
    "ogImage": "/marketing/og/legal--accessibility.png",
    "publicationGate": "DRAFT until counsel approves; noindex, omit nav",
    "publicationStatus": "draft_legal",
    "noindex": true,
    "sections": [
      {
        "kind": "hero",
        "heading": "An accessible verification experience.",
        "copy": "Target WCAG 2.2 AA. Do not claim conformance until the relevant scope has been independently assessed."
      },
      {
        "kind": "plain",
        "heading": "Current assessment.",
        "copy": "Publish evaluated pages/release, testing method, date and current findings. Identify unassessed areas and known limitations."
      },
      {
        "kind": "plain",
        "heading": "Assistive technology and feedback.",
        "copy": "Provide a verified accessible contact method, supported alternatives and actual response process."
      },
      {
        "kind": "plain",
        "heading": "Ongoing improvement.",
        "copy": "Document review schedule and remediation progress. Keep the statement current with releases."
      }
    ],
    "related": [
      "/contact"
    ]
  }
] as const;

export const PAGE_BY_ROUTE: ReadonlyMap<string, PageSpec> = new Map(
  ALL_PAGES.map((p) => [p.route, p]),
);

export function getPageByRoute(route: string): PageSpec | undefined {
  return PAGE_BY_ROUTE.get(route);
}

export function getPagesByPrefix(prefix: string): PageSpec[] {
  return ALL_PAGES.filter((p) => p.route.startsWith(prefix + "/") && p.route !== prefix);
}

export function getPublishedPages(): PageSpec[] {
  return ALL_PAGES.filter((p) => !p.noindex && p.publicationStatus === "published");
}
