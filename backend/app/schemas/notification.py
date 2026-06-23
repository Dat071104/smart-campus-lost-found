from __future__ import annotations

from datetime import datetime
from uuid import UUID
from pydantic import BaseModel


class NotificationResponse(BaseModel):
    id: UUID
    recipient_user_id: UUID
    actor_user_id: UUID | None
    notification_type: str
    entity_type: str
    entity_id: UUID
    title_key: str
    message_key: str
    metadata_json: dict | None
    read_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationUnreadCountResponse(BaseModel):
    unread_count: int
