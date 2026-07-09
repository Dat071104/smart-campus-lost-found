from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Body, Depends
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user
from app.core.errors import ApiException
from app.db.session import get_db
from app.models.user import User
from app.schemas.matching import (
    MatchPreviewItem,
    MatchPreviewRequest,
    MatchPreviewResponse,
    MatchStartResponse,
)
from app.schemas.post import PostPublicResponse
from app.services.matches import MatchService
from app.services.matching import MatchingService

router = APIRouter(prefix="/match-candidates")


def _user_locale(user: User) -> str:
    locale = getattr(user, "locale", None)
    if locale is None:
        return "en"
    return locale.value if hasattr(locale, "value") else str(locale)


@router.post("/preview", response_model=MatchPreviewResponse)
def preview_match_candidates(
    payload: dict = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MatchPreviewResponse:
    """Stage D: deterministic ranked match preview before draft creation.

    AI is not used here. Callers should already have extracted public-safe
    structured hints (e.g. via text-ai/suggest). This route never persists
    posts, match_candidates, matches, or conversations.
    """
    forbidden_private_keys = {
        "private_identifying_info",
        "description_private",
        "raw_form_json_private",
    }
    seen_forbidden = [
        key for key in forbidden_private_keys if key in payload
    ]
    if seen_forbidden:
        raise ApiException(
            status_code=422,
            error_code="request_validation_error",
            message_key="errors.request_validation",
            details={
                "errors": [
                    {
                        "loc": ["body", key],
                        "msg": "extra field not permitted",
                        "type": "extra_forbidden",
                    }
                    for key in seen_forbidden
                ]
            },
        )

    try:
        parsed = MatchPreviewRequest.model_validate(payload)
    except ValidationError as exc:
        raise ApiException(
            status_code=422,
            error_code="request_validation_error",
            message_key="errors.request_validation",
            details={
                "errors": [
                    {
                        "loc": list(err.get("loc", ())),
                        "msg": err.get("msg", "Invalid request body."),
                        "type": err.get("type", "value_error"),
                    }
                    for err in exc.errors()
                ]
            },
        ) from exc

    ranked = MatchingService.run_match_preview(
        db,
        owner_user_id=current_user.id,
        post_type=parsed.post_type,
        category=parsed.category,
        description=parsed.description,
        location_text=parsed.location_text,
        event_time_start=parsed.event_time_start,
        event_time_end=parsed.event_time_end,
        locale=_user_locale(current_user),
    )

    items = [
        MatchPreviewItem(
            candidate_post_id=row["candidate_post_id"],
            score=row["score"],
            score_level=row["score_level"],
            score_breakdown_json=row["score_breakdown_json"],
            candidate_post=PostPublicResponse.model_validate(row["candidate_post"]),
        )
        for row in ranked
    ]
    return MatchPreviewResponse(
        count=len(items),
        items=items,
        message="Match preview completed." if items else "No suitable matches found.",
    )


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
