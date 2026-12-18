"""Engine v3 inside the application: primary (opt-in) and shadow mode. Always advisory.

Rollback: set VERIFICATION_ENGINE_VERSION back to v1/v2 and VERIFICATION_V3_SHADOW=false. No stored
verdict needs rewriting; v3 rows carry engine_version 3.x and stay as history.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass

from app.integrations.object_storage import get_raw_diff
from app.verification.v3.adapter import GitHubContextProvider, RepoContextProvider, V3Run, verify_requirement_v3
from app.verification.v3.ai_entailment import JUDGEMENTS, configured_model
from app.verification.v3.model import AIUsage
from app.verification.v3.pipeline import EngineOptions
from app.verification.v3.session import AnalysisSession

logger = logging.getLogger(__name__)


@dataclass
class V3Settings:
    use_ai: bool
    ai_budget_usd: float
    max_context_files: int
    archive_max_mb: int = 0
    full_max_files: int = 0


def settings_from_config(cfg) -> V3Settings:
    if cfg.verification_enforcement != "advisory":   # also rejected at startup; defence in depth
        raise RuntimeError("verification enforcement is not permitted before the release gates pass")
    return V3Settings(use_ai=cfg.verification_v3_use_ai, ai_budget_usd=cfg.verification_v3_ai_budget_usd,
                      max_context_files=cfg.verification_v3_max_context_files,
                      archive_max_mb=cfg.verification_v3_archive_max_mb,
                      full_max_files=cfg.verification_v3_full_snapshot_max_files)


def provider_for(installation_id: int | None, repo_full_name: str | None, max_files: int,
                 archive_max_mb: int = 0, full_max_files: int = 0) -> RepoContextProvider | None:
    if not installation_id or not repo_full_name or installation_id <= 0:
        return None
    return GitHubContextProvider(int(installation_id), repo_full_name, max_files,
                                 archive_max_mb=archive_max_mb, full_max_files=full_max_files)


async def run_v3(requirement, commits: list, tickets: list, *, provider: RepoContextProvider | None,
                 cfg: V3Settings, history_nonempty: bool, runtime: list | None = None,
                 test_runs: list | None = None, session: AnalysisSession | None = None,
                 usage: AIUsage | None = None, ai_allowance_usd: float | None = None,
                 cache_scope: str | None = None, diff_loader: Callable[[str], str] | None = None) -> V3Run | None:
    """Run v3 off the event loop. Returns None only if the engine itself raised (logged).

    `ai_allowance_usd` is what the workspace has left this month; the smaller of it and the per-verification budget
    applies. AI answers are reused only with a `cache_scope` (one repository of one installation)."""
    budget = cfg.ai_budget_usd if ai_allowance_usd is None else min(cfg.ai_budget_usd, max(0.0, ai_allowance_usd))
    opts = EngineOptions(use_ai=cfg.use_ai, ai_budget_usd=budget, ai_model=configured_model(), ai_usage=usage,
                         ai_cache=JUDGEMENTS if cache_scope else None, ai_cache_scope=cache_scope or "",
                         session=session)
    try:
        return await asyncio.to_thread(verify_requirement_v3, requirement, commits, tickets, provider=provider,
                                       diff_loader=diff_loader or get_raw_diff, options=opts, history_nonempty=history_nonempty,
                                       runtime=runtime, test_runs=test_runs)
    except Exception:
        logger.exception("engine v3 failed for requirement %s", getattr(requirement, "id", "?"))
        return None
