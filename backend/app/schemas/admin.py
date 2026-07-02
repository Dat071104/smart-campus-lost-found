from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.models.enums import PostCategory, PostType, ReportReason, ReportStatus


class AdminReportPostSummary(BaseModel):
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


class AdminReportQueueItem(BaseModel):
    id: UUID
    reporter_user_id: UUID
    post_id: UUID
    reason_key: ReportReason
    status: ReportStatus
    created_at: datetime
    updated_at: datetime
    can_hide: bool
    can_restore: bool
    can_dismiss: bool
    post: AdminReportPostSummary


class AdminReportActionResponse(BaseModel):
    action: str
    report: AdminReportQueueItem
