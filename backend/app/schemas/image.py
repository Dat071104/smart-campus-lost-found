from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ImageUploadResponse(BaseModel):
    """Returned after a successful image upload.

    Never includes raw filesystem paths or original filename in a path-relevant way.
    """

    id: UUID
    scope: str
    content_type: str
    size_bytes: int
    created_at: datetime
    # URL for retrieval via backend-mediated endpoint
    url: str
    # Durable provenance: true only for server-generated redacted derivatives.
    server_redaction_applied: bool = False
    redaction_rect_count: int | None = None

    model_config = {"from_attributes": True}


class NormalizedRedactionRect(BaseModel):
    """Normalized rectangle in image fraction space [0, 1]."""

    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    w: float = Field(..., gt=0.0, le=1.0)
    h: float = Field(..., gt=0.0, le=1.0)
