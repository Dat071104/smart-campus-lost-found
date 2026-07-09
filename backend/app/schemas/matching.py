from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import PostCategory, PostType
from app.schemas.post import PostPublicResponse


class MatchCandidateResponse(BaseModel):
    id: UUID
    source_post_id: UUID
    candidate_post_id: UUID
    score: float
    score_level: str
    score_breakdown_json: dict
    system_status: str
    user_action: str | None
    candidate_post: PostPublicResponse
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MatchCandidateRunResponse(BaseModel):
    count: int
    message: str | None = None


class MatchStartResponse(BaseModel):
    match_id: UUID
    conversation_id: UUID
    status: str

    model_config = {"from_attributes": True}


class MatchPreviewRequest(BaseModel):
    """Structured public-safe search hints for Stage D match-first preview.

    Does not accept private_identifying_info. AI remains advisory only for
    producing these fields; scoring stays deterministic and rule-based.
    """

    post_type: PostType
    category: PostCategory
    description: str | None = Field(default=None, max_length=2000)
    location_text: str | None = Field(default=None, max_length=255)
    event_time_start: datetime | None = None
    event_time_end: datetime | None = None

    model_config = {"extra": "forbid"}


class MatchPreviewItem(BaseModel):
    """Public-safe ranked candidate for pre-draft match preview.

    Close to MatchCandidateResponse shape, but without a persisted source post
    or match_candidates row (no id / source_post_id / start-matching handle).
    """

    candidate_post_id: UUID
    score: float
    score_level: str
    score_breakdown_json: dict
    candidate_post: PostPublicResponse


class MatchPreviewResponse(BaseModel):
    count: int
    items: list[MatchPreviewItem]
    message: str | None = None
