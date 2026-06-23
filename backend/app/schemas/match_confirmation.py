from __future__ import annotations

from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field


class MatchConfirmationBase(BaseModel):
    user_id: UUID
    confirmation_type: str
    created_at: datetime

    model_config = {"from_attributes": True}


class MatchConfirmationSubmit(BaseModel):
    confirmation_type: str = Field(..., description="Type of confirmation: item_identity_confirmed or handover_completed")


class MatchConfirmationsStatusResponse(BaseModel):
    match_id: UUID
    match_status: str
    lost_owner_id: UUID
    found_owner_id: UUID
    confirmations: list[MatchConfirmationBase]

    model_config = {"from_attributes": True}
