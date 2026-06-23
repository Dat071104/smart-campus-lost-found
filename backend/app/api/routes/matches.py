from __future__ import annotations

from uuid import UUID
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.match_confirmation import (
    MatchConfirmationSubmit,
    MatchConfirmationsStatusResponse,
)
from app.services.matches import MatchService

router = APIRouter(prefix="/matches")


@router.get("/{match_id}/confirmations", response_model=MatchConfirmationsStatusResponse)
def get_match_confirmations(
    match_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MatchConfirmationsStatusResponse:
    confirmations = MatchService.get_confirmation_status(db, match_id, current_user)
    from app.models.match import Match
    match = db.get(Match, match_id)
    return MatchConfirmationsStatusResponse(
        match_id=match.id,
        match_status=match.status,
        lost_owner_id=match.lost_post.owner_user_id,
        found_owner_id=match.found_post.owner_user_id,
        confirmations=confirmations,
    )


@router.post("/{match_id}/confirmations", response_model=MatchConfirmationsStatusResponse)
def submit_match_confirmation(
    match_id: UUID,
    payload: MatchConfirmationSubmit,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MatchConfirmationsStatusResponse:
    match = MatchService.submit_confirmation(
        db, match_id, current_user, payload.confirmation_type
    )
    confirmations = MatchService.get_confirmation_status(db, match_id, current_user)
    return MatchConfirmationsStatusResponse(
        match_id=match.id,
        match_status=match.status,
        lost_owner_id=match.lost_post.owner_user_id,
        found_owner_id=match.found_post.owner_user_id,
        confirmations=confirmations,
    )
