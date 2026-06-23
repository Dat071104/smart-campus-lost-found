from __future__ import annotations

from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field
from app.schemas.post import PostPublicResponse


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sender_user_id: UUID | None
    message_type: str
    body: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationShortResponse(BaseModel):
    id: UUID
    match_id: UUID
    status: str
    created_at: datetime
    updated_at: datetime
    lost_post: PostPublicResponse
    found_post: PostPublicResponse
    last_message: MessageResponse | None = None

    model_config = {"from_attributes": True}


class ConversationDetailResponse(BaseModel):
    id: UUID
    match_id: UUID
    status: str
    created_at: datetime
    updated_at: datetime
    lost_post: PostPublicResponse
    found_post: PostPublicResponse
    messages: list[MessageResponse]

    model_config = {"from_attributes": True}


class SendMessageRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=2000)
