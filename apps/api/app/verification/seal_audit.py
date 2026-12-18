"""Re-check the integrity seal of every stored engine-v3 verdict (ADR-0011). Read-only.

v3 verdicts are stored in two places: `verification_shadow_results.details_json` (shadow mode) and
`requirement_verifications.verdict_details_json` when v3 is the primary engine (`engine_version` 3.x). Verdicts from
v1/v2 and manual overrides were never sealed and are counted separately, not as failures.

A `tampered` result means the stored verdict no longer matches what the engine sealed: treat that verdict as
untrustworthy and investigate how it was changed (the database refuses UPDATE, so it was rewritten some other way).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.verification.v3.integrity import verify_seal


@dataclass
class SealAudit:
    counts: Counter = field(default_factory=Counter)
    not_v3: int = 0
    problems: list[dict[str, Any]] = field(default_factory=list)   # tampered / unsealed / unverifiable rows

    def as_dict(self) -> dict[str, Any]:
        return {"checked": sum(self.counts.values()), "by_result": dict(self.counts), "not_v3": self.not_v3,
                "problems": self.problems[:200], "problems_total": len(self.problems)}


async def audit_stored_seals(db: AsyncSession, workspace_id: UUID | None = None, *,
                             key: bytes | None = None) -> SealAudit:
    from app.db.models import RequirementVerification, VerificationShadowResult

    audit = SealAudit()

    def check(table: str, row_id: Any, details: Any) -> None:
        result, why = verify_seal(details, key)
        audit.counts[result] += 1
        if result != "valid":
            audit.problems.append({"table": table, "id": str(row_id), "result": result, "reason": why})

    shadow = select(VerificationShadowResult.id, VerificationShadowResult.details_json)
    primary = select(RequirementVerification.id, RequirementVerification.engine_version,
                     RequirementVerification.verdict_details_json)
    if workspace_id is not None:
        shadow = shadow.where(VerificationShadowResult.workspace_id == workspace_id)
        primary = primary.where(RequirementVerification.workspace_id == workspace_id)
    for row_id, details in (await db.execute(shadow)).all():
        check("verification_shadow_results", row_id, details)
    for row_id, version, details in (await db.execute(primary)).all():
        if not (version or "").startswith("3."):
            audit.not_v3 += 1
            continue
        check("requirement_verifications", row_id, details)
    return audit
