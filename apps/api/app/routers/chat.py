"""Repo chat ("Ask your codebase", VS-08): questions over one repository's
Evidence Ledger, answered with numbered, human-readable citations or not
answered at all (see app/repo_chat.py). Every question is logged to ChatQuery
under the authenticated user."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.public_errors import provider_failed, unavailable
from app.auth.dependencies import ensure_workspace_access, get_internal_user, get_repo_for_user
from app.billing_access import require_active_access
from app.db.models import ChatQuery, Repo, User
from app.db.session import get_db
from app.repo_chat import ChatProviderError, ChatUnavailable, answer_question
from app.schemas import ChatQueryOut, RepoChatAnswer, RepoChatQuery

router = APIRouter(prefix="/chat", tags=["chat"], dependencies=[Depends(require_active_access)])


def asker(user: User) -> str:
    return user.email or user.github_login or str(user.id)


@router.post("", response_model=RepoChatAnswer)
async def repo_chat(
    query: RepoChatQuery, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> RepoChatAnswer:
    repo = await db.get(Repo, query.repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repo not found")
    ensure_workspace_access(user, repo.workspace_id)
    try:
        return await answer_question(repo.id, query.question, asked_by=asker(user))
    except ChatUnavailable as exc:
        raise unavailable("Repo chat", exc) from exc
    except ChatProviderError as exc:
        raise provider_failed("The AI provider", exc) from exc


@router.get("/history", response_model=list[ChatQueryOut])
async def chat_history(repo: Repo = Depends(get_repo_for_user), db: AsyncSession = Depends(get_db)) -> list[ChatQuery]:
    result = await db.execute(
        select(ChatQuery).where(ChatQuery.repo_id == repo.id).order_by(ChatQuery.created_at.desc()).limit(50)
    )
    return list(result.scalars().all())
