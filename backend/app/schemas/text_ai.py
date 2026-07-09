from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TextSuggestionRequest(BaseModel):
    description: str = Field(min_length=1, max_length=2000)


class TextSuggestionResponse(BaseModel):
    ok: bool
    category: str = Field(default="")
    description: str = Field(default="")
    source: Literal["ai", "fallback", "disabled"]
    reason: str
    latency_ms: int | None = None
    # Stage B — expanded autofill fields (all optional, nullable)
    location_text: str | None = None
    event_time_start: str | None = None
    event_time_end: str | None = None
    assistant_hint: str | None = None
    missing_fields: list[str] | None = None
