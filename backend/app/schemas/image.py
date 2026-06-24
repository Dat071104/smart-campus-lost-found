from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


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

    model_config = {"from_attributes": True}
