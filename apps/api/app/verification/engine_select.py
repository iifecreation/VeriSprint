"""One engine-selection path for every caller that stores or returns a requirement verdict.

The dashboard re-verify, the push re-verify worker, the MCP `submit_claim` tool and the PR/agent check all go
through `EngineRunner`, so `VERIFICATION_ENGINE_VERSION` means the same thing everywhere. Before this, only the
dashboard honoured it and the other three always ran v1.

Rules (ADR-0008):
  * v3 is advisory: `settings_from_config` refuses anything but advisory enforcement.
  * If v3 is the primary engine and raises, the verdict is an explicit inconclusive/blocked result; it never falls
    back to another engine's approval.
  * Shadow runs are not made here: they are a separate job over stored verdicts (pilot.py, ADR-0015).

Cost (ADR-0014): a runner serves one run. It analyses the change once for all requirements, downloads each stored diff
once, and adds every AI call to `spend`. `limit_ai` ties it to what the workspace has left.
Engines run in a worker thread: they read storage, call models and use the CPU, none of which may stall the server.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app import config as app_config
from app.assurance import VerificationResult, verify_requirement_against_evidence
from app.llm_usage import AIBudgetReached, AISpend
from app.verification.adapter import verify_requirement_v2
from app.verification.ai_judge import judge_worst_case_usd
from app.verification.runtime_evidence import RuntimeEvidence, load_runtime_evidence
from app.verification.v3 import service as v3_service
from app.verification.v3.model import AIUsage
from app.verification.v3.session import AnalysisSession

V3_BLOCKED_VERSION = "3.0.0-alpha.1"


@dataclass
class EngineOutcome:
    result: VerificationResult
    engine_version: str
    details: dict[str, Any] | None


class EngineRunner:
    def __init__(self, engine: str, v3_cfg: Any = None, v3_provider: Any = None,
                 use_ai_judge: bool = False, cache_scope: str | None = None) -> None:
        self.engine = engine
        self.v3_cfg = v3_cfg
        self.v3_provider = v3_provider
        self.use_ai_judge = use_ai_judge
        self.evidence: RuntimeEvidence = RuntimeEvidence()
        self.cache_scope = cache_scope
        self.session = AnalysisSession()
        self.spend = AISpend()
        self._allowance: Callable[[], float] | None = None
        self._diffs: dict[str, str] = {}

    @property
    def may_use_ai(self) -> bool:
        return bool((self.v3_cfg is not None and self.v3_cfg.use_ai) or (self.engine == "v2" and self.use_ai_judge))

    def limit_ai(self, spend: AISpend, allowance: Callable[[], float]) -> None:
        """Add AI spend to `spend`, and never start a call that `allowance()` (USD left) could not cover."""
        self.spend, self._allowance = spend, allowance

    def _left(self) -> float | None:
        return self._allowance() if self._allowance is not None else None

    def _diff(self, object_key: str) -> str:
        if object_key not in self._diffs:     # a failed download raises and is retried by the next requirement
            self._diffs[object_key] = v3_service.get_raw_diff(object_key)
        return self._diffs[object_key]

    async def _run_v3(self, req: Any, commits: list, evidence_items: list, tickets: list) -> Any | None:
        usage = AIUsage()
        try:
            return await v3_service.run_v3(
                req, commits, tickets, provider=self.v3_provider, cfg=self.v3_cfg,
                history_nonempty=bool(commits or evidence_items),
                runtime=self.evidence.for_requirement(getattr(req, "id", None)), test_runs=self.evidence.test_runs,
                session=self.session, usage=usage, ai_allowance_usd=self._left(), cache_scope=self.cache_scope,
                diff_loader=self._diff)
        finally:
            self.spend.add(calls=usage.calls, input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
                           usd=usage.cost_usd)

    async def _run_v2(self, req: Any, commits: list, evidence_items: list, tickets: list) -> EngineOutcome:
        judge_fn = None
        left = self._left()
        if self.use_ai_judge and left is not None and \
                judge_worst_case_usd(len(f"{req.title}{req.description}{req.acceptance_criteria}")) > left:
            def judge_fn(*_: Any) -> Any:     # recorded by v2 as "AI semantic judge unavailable"
                raise AIBudgetReached("monthly budget cannot cover another AI call")
        result, v2 = await asyncio.to_thread(verify_requirement_v2, req, commits, evidence_items, tickets,
                                             diff_loader=self._diff, use_ai_judge=self.use_ai_judge, judge_fn=judge_fn)
        used = v2.judge_usage or {}
        tin, tout = int(used.get("input_tokens") or 0), int(used.get("output_tokens") or 0)
        self.spend.add(calls=1 if tin or tout else 0, input_tokens=tin, output_tokens=tout,
                       usd=float(used.get("cost_usd") or 0.0))
        return EngineOutcome(result, v2.engine_version, v2.to_dict())

    async def attach_runtime_evidence(self, db: Any, *, workspace_id: Any, repo_id: Any, commits: list) -> None:
        """Load runtime-runner results for the commit v3 will analyse (the newest). v1/v2 do not use them."""
        if self.v3_cfg is None:
            return
        head = getattr(commits[0], "sha", None) if commits else None
        self.evidence = await load_runtime_evidence(db, workspace_id=workspace_id, repo_id=repo_id, commit_sha=head)

    @classmethod
    def for_repo(cls, installation_id: int | None, repo_full_name: str | None, *,
                 cfg: Any = None) -> EngineRunner:
        cfg = cfg or app_config.get_settings()
        engine = cfg.verification_engine_version.lower()
        v3_cfg = v3_provider = None
        if engine == "v3":
            v3_cfg = v3_service.settings_from_config(cfg)
            v3_provider = v3_service.provider_for(installation_id, repo_full_name, v3_cfg.max_context_files,
                                                  archive_max_mb=v3_cfg.archive_max_mb,
                                                  full_max_files=v3_cfg.full_max_files)
        scope = f"{installation_id}:{repo_full_name}" if installation_id and repo_full_name else None
        return cls(engine, v3_cfg, v3_provider, use_ai_judge=cfg.verification_use_ai_judge, cache_scope=scope)

    async def verify(self, req: Any, commits: list, evidence_items: list, tickets: list,
                     open_findings: list | None = None, unanalysed_commits: int = 0) -> EngineOutcome:
        if self.engine == "v3" and self.v3_cfg is not None:
            run = await self._run_v3(req, commits, evidence_items, tickets)
            if run is not None:
                return EngineOutcome(run.result, run.verdict.engine_version, run.verdict.to_dict())
            return EngineOutcome(
                VerificationResult(status="inconclusive", confidence_band="low", score=0, method="evidence_v3",
                                   rationale="Engine v3 could not complete this verification (blocked).",
                                   gaps=["verification blocked: engine error"]),
                V3_BLOCKED_VERSION, {"status": "blocked", "abstention_reason": "engine error"})
        if self.engine == "v2":
            return await self._run_v2(req, commits, evidence_items, tickets)
        result = await asyncio.to_thread(verify_requirement_against_evidence, req, commits, evidence_items, tickets,
                                         open_findings, unanalysed_commits=unanalysed_commits)
        return EngineOutcome(result, "1.0.0", None)
