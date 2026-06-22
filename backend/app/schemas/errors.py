from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    error_code: str
    message_key: str
    details: Any | None = None
