"""One engine-selection path for every caller that stores or returns a requirement verdict.

The dashboard re-verify, the push re-verify worker, the MCP `submit_claim` tool and the PR/agent check all go
through `EngineRunner`, so `VERIFICATION_ENGINE_VERSION` and `VERIFICATION_V3_SHADOW` mean the same thing
everywhere. Before this, only the dashboard honoured them and the other three always ran v1.

Rules (ADR-0008):
  * v3 is advisory: `settings_from_config` refuses anything but advisory enforcement.
  * If v3 is the primary engine and raises, the verdict is an explicit inconclusive/blocked result; it never falls
    back to another engine's approval.
  * Shadow runs never change the primary verdict and need a stored requirement (they reference its row).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app import config as app_config
from app.assurance import VerificationResult, verify_requirement_against_evidence
from app.verification.adapter import verify_requirement_v2
from app.verification.runtime_evidence import RuntimeEvidence, load_runtime_evidence
from app.verification.v3 import service as v3_service

V3_BLOCKED_VERSION = "3.0.0-alpha.1"


@dataclass
class EngineOutcome:
    result: VerificationResult
    engine_version: str
    details: dict[str, Any] | None


class EngineRunner:
    def __init__(self, engine: str, shadow: bool, v3_cfg: Any = None, v3_provider: Any = None,
                 use_ai_judge: bool = False) -> None:
        self.engine = engine
        self.shadow = shadow
        self.v3_cfg = v3_cfg
        self.v3_provider = v3_provider
        self.use_ai_judge = use_ai_judge
        self.evidence: RuntimeEvidence = RuntimeEvidence()

    async def attach_runtime_evidence(self, db: Any, *, workspace_id: Any, repo_id: Any, commits: list) -> None:
        """Load runtime-runner results for the commit v3 will analyse (the newest). v1/v2 do not use them."""
        if self.v3_cfg is None:
            return
        head = getattr(commits[0], "sha", None) if commits else None
        self.evidence = await load_runtime_evidence(db, workspace_id=workspace_id, repo_id=repo_id, commit_sha=head)

    @classmethod
    def for_repo(cls, installation_id: int | None, repo_full_name: str | None, *, allow_shadow: bool = True,
                 cfg: Any = None) -> EngineRunner:
        cfg = cfg or app_config.get_settings()
        engine = cfg.verification_engine_version.lower()
        shadow = bool(allow_shadow and cfg.verification_v3_shadow and engine != "v3")
        v3_cfg = v3_provider = None
        if engine == "v3" or shadow:
            v3_cfg = v3_service.settings_from_config(cfg)
            v3_provider = v3_service.provider_for(installation_id, repo_full_name, v3_cfg.max_context_files,
                                                  archive_max_mb=v3_cfg.archive_max_mb,
                                                  full_max_files=v3_cfg.full_max_files)
        return cls(engine, shadow, v3_cfg, v3_provider, use_ai_judge=cfg.verification_use_ai_judge)

    async def verify(self, req: Any, commits: list, evidence_items: list, tickets: list,
                     open_findings: list | None = None, unanalysed_commits: int = 0) -> EngineOutcome:
        if self.engine == "v3" and self.v3_cfg is not None:
            run = await v3_service.run_v3(req, commits, tickets, provider=self.v3_provider, cfg=self.v3_cfg,
                                          history_nonempty=bool(commits or evidence_items),
                                          runtime=self.evidence.for_requirement(getattr(req, "id", None)),
                                          test_runs=self.evidence.test_runs)
            if run is not None:
                return EngineOutcome(run.result, run.verdict.engine_version, run.verdict.to_dict())
            return EngineOutcome(
                VerificationResult(status="inconclusive", confidence_band="low", score=0, method="evidence_v3",
                                   rationale="Engine v3 could not complete this verification (blocked).",
                                   gaps=["verification blocked: engine error"]),
                V3_BLOCKED_VERSION, {"status": "blocked", "abstention_reason": "engine error"})
        if self.engine == "v2":
            result, v2 = verify_requirement_v2(req, commits, evidence_items, tickets, use_ai_judge=self.use_ai_judge)
            return EngineOutcome(result, v2.engine_version, v2.to_dict())
        result = verify_requirement_against_evidence(req, commits, evidence_items, tickets, open_findings,
                                                     unanalysed_commits=unanalysed_commits)
        return EngineOutcome(result, "1.0.0", None)

    async def shadow_row(self, req: Any, primary_row: Any, workspace_id: Any, primary: EngineOutcome,
                         commits: list, evidence_items: list, tickets: list) -> Any | None:
        """A VerificationShadowResult for a stored requirement, or None. Caller must have flushed primary_row."""
        if not self.shadow or self.v3_cfg is None or getattr(req, "id", None) is None:
            return None
        from app.db.models import VerificationShadowResult
        shadow = await v3_service.run_v3(req, commits, tickets, provider=self.v3_provider, cfg=self.v3_cfg,
                                         history_nonempty=bool(commits or evidence_items),
                                         runtime=self.evidence.for_requirement(req.id),
                                         test_runs=self.evidence.test_runs)
        if shadow is None:
            return None
        return VerificationShadowResult(
            workspace_id=workspace_id, requirement_id=req.id, primary_verification_id=primary_row.id,
            engine_version=shadow.verdict.engine_version, status=shadow.verdict.status,
            confidence=shadow.verdict.confidence, primary_engine_version=primary.engine_version,
            primary_status=primary.result.status, snapshot_complete=shadow.snapshot_complete,
            latency_ms=shadow.latency_ms, ai_cost_usd=shadow.verdict.ai.cost_usd,
            details_json=shadow.verdict.to_dict())
