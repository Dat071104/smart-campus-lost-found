from __future__ import annotations

from uuid import UUID
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.matching import MatchStartResponse
from app.services.matches import MatchService

router = APIRouter(prefix="/match-candidates")


@router.post("/{candidate_id}/start", response_model=MatchStartResponse)
def start_matching(
    candidate_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MatchStartResponse:
    match = MatchService.start_match(db, candidate_id, current_user)
    return MatchStartResponse(
        match_id=match.id,
        conversation_id=match.conversation.id,
        status=match.status,
    )
