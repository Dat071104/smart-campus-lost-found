from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import PostCategory, PostType, ReportReason


class DraftCreateRequest(BaseModel):
    post_type: PostType
    category: PostCategory
    description: str | None = Field(default=None, max_length=2000)
    location_text: str | None = Field(default=None, max_length=255)
    event_time_start: datetime | None = None
    event_time_end: datetime | None = None
    private_identifying_info: str | None = Field(default=None, max_length=2000)
    raw_form_json_private: dict | None = None


class DraftDetailResponse(BaseModel):
    id: UUID
    owner_user_id: UUID
    post_type: PostType
    category: PostCategory
    title_public: str
    description_public: str | None
    description_private: str | None
    raw_form_json_private: dict | None
    location_text: str | None
    location_normalized: str | None
    event_time_start: datetime | None
    event_time_end: datetime | None
    status: str
    public_image_ids: list[UUID]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DraftListResponse(BaseModel):
    id: UUID
    post_type: PostType
    category: PostCategory
    title_public: str
    description_public: str | None
    location_text: str | None
    event_time_start: datetime | None
    event_time_end: datetime | None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DraftPreviewResponse(BaseModel):
    id: UUID
    post_type: PostType
    category: PostCategory
    title_public: str
    description_public: str | None
    location_public: str | None
    preview_token: str
    event_time_start: datetime | None
    event_time_end: datetime | None
    status: str

    model_config = {"from_attributes": True}


class PublishRequest(BaseModel):
    confirm: bool = Field(..., description="Confirm preview has been reviewed")
    preview_token: str | None = Field(default=None, min_length=1)


class PublishResponse(BaseModel):
    id: UUID
    owner_user_id: UUID
    post_type: PostType
    category: PostCategory
    title_public: str
    description_public: str | None
    location_public: str | None
    event_time_start: datetime | None
    event_time_end: datetime | None
    status: str
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class PostPublicResponse(BaseModel):
    id: UUID
    owner_user_id: UUID
    post_type: PostType
    category: PostCategory
    title_public: str
    description_public: str | None
    location_public: str | None
    event_time_start: datetime | None
    event_time_end: datetime | None
    status: str
    public_image_ids: list[UUID]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PostPublicPaginationResponse(BaseModel):
    items: list[PostPublicResponse]
    total: int
    page: int
    size: int
    pages: int


class ReportCreateRequest(BaseModel):
    reason_key: ReportReason


class ReportResponse(BaseModel):
    id: UUID
    reporter_user_id: UUID
    post_id: UUID
    reason_key: ReportReason
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
