from __future__ import annotations

from datetime import datetime
from uuid import UUID
from pydantic import BaseModel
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
